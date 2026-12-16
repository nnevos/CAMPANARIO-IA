"""Interface web local do Campanario (FastAPI). Escuta so em 127.0.0.1.

As respostas chegam por streaming (Server-Sent Events): raciocinio, texto, ferramentas e o resultado final.
"""
from __future__ import annotations

import json
import queue
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from pydantic import BaseModel

from .percepcao import media_kind
from .service import ALLOWED_EXT, Campanario, SemInterlocutor

STATIC = Path(__file__).parent / "static"


# Versao do contrato da API do nucleo. A interface e o lancador comparam com a deles: um servidor antigo ainda aberto
# (que serve os arquivos novos do disco sem as rotas novas) e detectado em vez de responder "Not Found" (sessao 13).
API_VERSION = 21            # 21: /api/execucao (M17, Cerebro Executor: tarefas, aprovacoes, eventos); 20: /api/aprendizado (M16.11, procedimentos aprendidos com a pessoa); 19: /api/conversas/{id}/evidencias/{wN|wN:pM} (rc9, fontes da internet com id); 18: motor v4 (autor sistema, meta.v4, /api/documentos/{id}/estado|metadados, /api/planos/{id}/executar, /api/v4/turnos/{id}, /api/v4/backup); 17: /api/documentos/{id}/estudo e documents[].estudo (M16.6); 16: /api/cognicao, /api/planos, /api/projetos, /api/investigacoes; 15: /api/sobre, memoria com natureza/topico/pendencia, fuso; 14: sem conversa neutra (409 sem agente), /api/interlocutor, conversa nova com integrantes


class MessageIn(BaseModel):
    content: str
    para: list[str] | None = None          # mencao pela interface (@Nome): prioridade, nao composicao do grupo
    somente: bool = False                  # a pessoa pediu que so o(s) mencionado(s) responda(m)


class TitleIn(BaseModel):
    title: str | None = None
    archived: bool | None = None


class MemoryIn(BaseModel):
    text: str
    kind: str | None = None
    persona: str | None = None
    topico: str | None = None


class RotinaIn(BaseModel):
    nome: str | None = None
    descricao: str | None = None
    ativa: bool | None = None
    gatilhos: list | None = None
    condicoes: dict | None = None
    acoes: list | None = None
    agentes: list | None = None
    internet: bool | None = None          # autorizacao da propria pessoa, pela interface
    perdidas: str | None = None


class ExecutarIn(BaseModel):
    conversa: int | None = None


class TarefaIn(BaseModel):
    titulo: str | None = None
    descricao: str | None = None
    projeto: str | None = None
    prioridade: str | None = None
    prazo: str | None = None
    estado: str | None = None
    pai: int | None = None
    responsavel: str | None = None
    evidencia: str | None = None


class ItemAprendidoIn(BaseModel):
    estado: str | None = None          # ativo | revogado
    texto: str | None = None


class PlanoEstadoIn(BaseModel):
    estado: str | None = None
    motivo: str = ""
    materializar: bool = False


class AprovacaoIn(BaseModel):
    aprovar: bool


class RetomarIn(BaseModel):
    refazer_incertas: bool = False


class PlanoExecIn(BaseModel):
    conv_id: int
    max_etapas: int = 3


class MetadadosIn(BaseModel):
    versao: str | None = None
    data: str | None = None
    autoridade: str | None = None
    autor: str | None = None
    substituido_por: int | None = None


class ProjetoIn(BaseModel):
    nome: str | None = None
    descricao: str | None = None
    estado: str | None = None


class ConsolidarIn(BaseModel):
    aplicar: bool = False


class SobreIn(BaseModel):
    tratamento: str | None = None
    descricao: str | None = None


class PullIn(BaseModel):
    model: str


class PersonaIn(BaseModel):
    nome: str | None = None
    resumo: str | None = None
    identidade: str | None = None
    fala: str | None = None
    acento: str | None = None
    valores: str | None = None
    motivacoes: str | None = None
    interesses: str | None = None
    desgostos: str | None = None
    inspiracao: str | None = None
    modo: str | None = None
    simbolo: str | None = None
    exemplos: str | None = None
    tracos: dict | None = None
    iniciativa: int | None = None
    voz: dict | None = None
    habilitado: bool | None = None


class ParticipanteIn(BaseModel):
    agente: str
    silenciado: bool | None = None


class PersonaSel(BaseModel):
    persona: str = ""


class WebIn(BaseModel):
    on: bool


class NoteIn(BaseModel):
    title: str
    text: str


class UrlIn(BaseModel):
    url: str


class PerfilIn(BaseModel):
    nome: str | None = None
    descricao: str | None = None
    tratamento: str | None = None


class NovaConversaIn(BaseModel):
    participantes: list[str] | None = None     # None = todos os agentes habilitados (padrao de conversa nova)
    reconhecimento: bool = False
    anonima: bool = False


class PerfilAtual(BaseModel):
    id: int | None = None


def _sse(gen_target) -> StreamingResponse:
    """Roda `gen_target(emit)` numa thread e transmite os eventos como SSE."""
    q: queue.Queue = queue.Queue()
    END = object()

    def emit(kind: str, data: dict) -> None:
        q.put((kind, data))

    def worker():
        try:
            gen_target(emit)
        except SemInterlocutor as exc:         # composicao mudou durante o envio: aviso do sistema, nao resposta
            q.put(("sistema", {"codigo": exc.codigo, "message": str(exc)}))
        except Exception as exc:  # noqa: BLE001
            q.put(("error", {"message": f"{type(exc).__name__}: {exc}"}))
        finally:
            q.put(END)

    threading.Thread(target=worker, daemon=True).start()

    def stream():
        while True:
            try:
                item = q.get(timeout=15)
            except queue.Empty:
                yield ": ping\n\n"            # mantem a conexao viva durante raciocinios longos
                continue
            if item is END:
                break
            kind, data = item
            yield f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def create_app(app_state: Campanario | None = None) -> FastAPI:
    """Aplicativo isolado do nucleo (modo de desenvolvimento e diagnostico: `python -m campanario_nucleo`).
    O produto usa `create_router` dentro do aplicativo do Campanario."""
    camp = app_state or Campanario()

    @asynccontextmanager
    async def lifespan(_app):
        camp.start_background()
        yield
        camp.close()          # encerra os processos de sandbox

    app = FastAPI(title="Campanario (nucleo)", lifespan=lifespan)
    app.state.camp = camp
    # ------------------------------------------------------------ pagina
    @app.get("/", response_class=HTMLResponse)
    def index():
        return (STATIC / "index.html").read_text(encoding="utf-8")

    @app.get("/favicon.ico")
    def favicon():
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><text y=".9em" font-size="90">'
               '\U0001F514</text></svg>')
        return Response(svg, media_type="image/svg+xml")

    @app.get("/static/{name}")
    def static(name: str):
        p = (STATIC / Path(name).name)
        if not p.exists():
            raise HTTPException(404)
        return FileResponse(p, headers={"Cache-Control": "no-cache"})

    app.include_router(create_router(camp))
    return app


def create_router(camp: Campanario) -> APIRouter:
    """Rotas /api do nucleo (conversas, documentos, conhecimento, memoria, configuracoes)."""
    r = APIRouter()
    imports: dict[str, dict] = {}
    pulls: dict[str, dict] = {}

    @r.get("/api/whoami")
    def whoami():
        return {"app": "campanario-nucleo", "api": API_VERSION}

    # ------------------------------------------------------------ estado e configuracoes
    @r.get("/api/estado")
    def estado():
        return {**camp.status(), "api": API_VERSION, "agentes": len(camp.personas.list()),
                "agentes_disponiveis": len(camp.personas.disponiveis())}

    @r.get("/api/config")
    def get_config():
        from dataclasses import asdict
        return asdict(camp.settings)

    @r.put("/api/config")
    def put_config(values: dict):
        from dataclasses import asdict
        return asdict(camp.update_settings(values))

    @r.post("/api/modelos/baixar")
    def pull(body: PullIn):
        """Baixa um modelo pelo Ollama (so quando o usuario pede, pela interface)."""
        import httpx

        job = uuid.uuid4().hex[:8]
        pulls[job] = {"model": body.model, "status": "iniciando", "fraction": None, "done": False, "error": ""}

        def work():
            url = (camp.settings.url or "http://127.0.0.1:11434").rstrip("/")
            try:
                with httpx.stream("POST", f"{url}/api/pull", json={"model": body.model, "stream": True},
                                  timeout=httpx.Timeout(None, connect=10)) as r:
                    for line in r.iter_lines():
                        if not line.strip():
                            continue
                        d = json.loads(line)
                        if d.get("error"):
                            raise RuntimeError(d["error"])
                        frac = d["completed"] / d["total"] if d.get("total") and d.get("completed") else None
                        pulls[job].update(status=d.get("status", ""), fraction=frac)
                pulls[job].update(done=True, status="concluido", fraction=1.0)
            except Exception as exc:  # noqa: BLE001
                pulls[job].update(done=True, error=str(exc))

        threading.Thread(target=work, daemon=True).start()
        return {"job": job}

    @r.get("/api/modelos/baixar/{job}")
    def pull_status(job: str):
        if job not in pulls:
            raise HTTPException(404)
        return pulls[job]

    # ------------------------------------------------------------ conversas
    def _perfil(perfil: str):
        return "*" if perfil == "todos" else camp.usuarios.current_id()

    @r.get("/api/conversas")
    def conversas(q: str = "", arquivadas: bool = False, limite: int = 0, inicio: int = 0, perfil: str = "atual"):
        return camp.db.conversations(q, arquivadas, max(0, min(limite, 500)), max(0, inicio), user=_perfil(perfil))

    @r.get("/api/conversas-contagem")
    def contagem(perfil: str = "atual"):
        u = _perfil(perfil)
        return {"ativas": camp.db.count_conversations(False, u), "arquivadas": camp.db.count_conversations(True, u)}

    def _sem_interlocutor(situ: dict) -> JSONResponse:
        """Mensagem OPERACIONAL do sistema (deterministica): nao ha agente para conversar. Nada e gerado."""
        return JSONResponse(status_code=409, content={"detail": situ["mensagem"], "codigo": situ["codigo"],
                                                      "sistema": True})

    @r.get("/api/interlocutor")
    def interlocutor(conversa: int | None = None):
        if conversa is not None and not camp.db.conversation(conversa):
            raise HTTPException(404, "conversa inexistente")
        return camp.interlocutor(conversa)

    @r.post("/api/conversas")
    def nova(anonima: bool = False, body: NovaConversaIn | None = None):
        b = body or NovaConversaIn(anonima=anonima)
        c = camp.db.create_conversation(anonima=b.anonima or anonima,
                                        modo="reconhecimento" if b.reconhecimento else "")
        ps = camp.participantes.preencher_padrao(c["id"], b.participantes)
        return {**camp.db.conversation(c["id"]), "participantes": ps}

    # ------------------------------------------------------------ perfis (sessao 12)
    @r.get("/api/usuarios")
    def usuarios():
        return {"perfis": camp.usuarios.list(), "atual": camp.usuarios.current_id()}

    @r.post("/api/usuarios")
    def novo_usuario(body: PerfilIn):
        try:
            return camp.usuarios.create(body.nome or "", body.descricao or "")
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @r.put("/api/usuarios/atual")
    def usuario_atual(body: PerfilAtual):
        try:
            return {"atual": camp.usuarios.set_current(body.id)}
        except KeyError:
            raise HTTPException(404, "perfil inexistente") from None

    @r.put("/api/usuarios/{uid}")
    def editar_usuario(uid: int, body: PerfilIn):
        try:
            u = camp.usuarios.update(uid, body.nome, body.descricao)
            if body.tratamento is not None:
                u = camp.usuarios.set_tratamento(uid, body.tratamento)
            return u
        except KeyError:
            raise HTTPException(404, "perfil inexistente") from None
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    # ------------------------------------------------------------ rotinas (sessao 15)
    @r.get("/api/rotinas")
    def rotinas():
        from .rotinas import ACOES, GATILHOS
        return {"rotinas": camp.rotinas.list(), "acoes": ACOES, "gatilhos": GATILHOS,
                "executando": camp.rotinas.estado()}

    @r.post("/api/rotinas")
    def nova_rotina(body: RotinaIn):
        try:
            return camp.rotinas.criar(body.model_dump(exclude_none=True), internet_autorizada=bool(body.internet))
        except (ValueError, TypeError) as exc:
            raise HTTPException(400, str(exc)) from None

    @r.put("/api/rotinas/{rid}")
    def editar_rotina(rid: int, body: RotinaIn):
        try:
            return camp.rotinas.atualizar(rid, body.model_dump(exclude_none=True), internet_autorizada=body.internet)
        except KeyError:
            raise HTTPException(404, "rotina inexistente") from None
        except (ValueError, TypeError) as exc:
            raise HTTPException(400, str(exc)) from None

    @r.delete("/api/rotinas/{rid}")
    def apagar_rotina(rid: int):
        if not camp.rotinas.apagar(rid):
            raise HTTPException(404, "rotina inexistente")
        return {"ok": True}

    @r.post("/api/rotinas/{rid}/executar")
    def executar_rotina(rid: int, body: ExecutarIn | None = None):
        if not camp.rotinas.get(rid):
            raise HTTPException(404, "rotina inexistente")
        if rid in camp.rotinas.executando:
            raise HTTPException(409, "esta rotina ja esta em execucao")
        cid = body.conversa if body else None
        if cid is not None:
            if not camp.db.conversation(cid):
                raise HTTPException(404, "conversa inexistente")
            if cid in camp.cancels:
                raise HTTPException(409, "esta conversa ainda esta respondendo")
        return _sse(lambda emit: camp.rotinas.executar(rid, emit, conv_id=cid, gatilho="manual"))

    @r.post("/api/rotinas/{rid}/parar")
    def parar_rotina(rid: int):
        return {"ok": camp.rotinas.parar(rid)}

    @r.get("/api/rotinas/{rid}/execucoes")
    def execucoes_rotina(rid: int):
        return camp.rotinas.execucoes(rid)

    @r.get("/api/atividade")
    def atividade(limite: int = 60):
        """Historico de rotinas executadas (auditoria), mais recente primeiro."""
        nomes = {x["id"]: x["nome"] for x in camp.rotinas.list()}
        return [{**e, "nome": nomes.get(e["rotina"], f"rotina {e['rotina']} (apagada)")}
                for e in camp.rotinas.execucoes(None, max(1, min(limite, 300)))]

    @r.get("/api/sistema")
    def sistema_diag():
        """Central do Sistema: so valores reais; o que nao puder ser lido vem como 'indisponivel'."""
        from . import sistema
        return sistema.diagnostico(camp)

    # ------------------------------------------------------------ tarefas (sessao 15)
    @r.get("/api/tarefas")
    def tarefas():
        from . import tempo
        return {"tarefas": camp.tarefas.listar(camp.usuarios.current_id(), tempo.agora(camp.settings.fuso).date().isoformat()),
                "agentes": [{"slug": p["slug"], "nome": p["nome"]} for p in camp.personas.list()]}

    @r.post("/api/tarefas")
    def nova_tarefa(body: TarefaIn):
        d = body.model_dump(exclude_none=True)
        try:
            return camp.tarefas.criar(d.pop("titulo", ""), autor="usuario", user_id=camp.usuarios.current_id(), **d)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @r.put("/api/tarefas/{tid}")
    def editar_tarefa(tid: int, body: TarefaIn):
        try:
            return camp.tarefas.atualizar(tid, autor="usuario", **body.model_dump(exclude_none=True))
        except KeyError:
            raise HTTPException(404, "tarefa inexistente") from None
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @r.delete("/api/tarefas/{tid}")
    def apagar_tarefa(tid: int):
        if not camp.tarefas.apagar(tid):
            raise HTTPException(404, "tarefa inexistente")
        return {"ok": True}

    @r.get("/api/tarefas/{tid}/historico")
    def historico_tarefa(tid: int):
        return camp.tarefas.historico(tid)

    # ------------------------------------------------------------ cognicao (macrossessao 16)
    def _catalogo() -> dict:
        p = Path(__file__).resolve().parents[2] / "docs" / "COMPETENCIAS_COGNITIVAS.json"
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"competencias": [], "aviso": "catalogo indisponivel nesta instalacao"}

    @r.get("/api/cognicao")
    def cognicao():
        """Central cognitiva: catalogo (documentado, com nivel e evidencia) + estado REAL lido agora."""
        from .metacognicao import autoconhecimento, consolidar, diagnostico
        return {"catalogo": _catalogo(), "contagens": camp.cognicao.contagens(),
                "autoconhecimento": autoconhecimento(camp), "diagnostico": diagnostico(camp, 200),
                "consolidacao": consolidar(camp, aplicar=False)}

    @r.post("/api/cognicao/consolidar")
    def cognicao_consolidar(body: ConsolidarIn):
        from .metacognicao import consolidar
        return consolidar(camp, aplicar=body.aplicar, autor="usuario")

    @r.get("/api/aprendizado")
    def aprendizado_listar():
        """M16.11: o que o Campanario aprendeu com a pessoa (perfil atual), por atividade, com origem e historico."""
        return {"procedimentos": camp.motor_v4.aprendizado.listar(camp.usuarios.current_id())}

    @r.put("/api/aprendizado/{pid}/itens/{iid}")
    def aprendizado_item(pid: int, iid: int, body: ItemAprendidoIn):
        """So a pessoa revoga, reativa ou reescreve um item que ela ensinou (fica no historico)."""
        try:
            return camp.motor_v4.aprendizado.revisar_item(pid, iid, camp.usuarios.current_id(), body.estado, body.texto)
        except KeyError:
            raise HTTPException(404, "item inexistente") from None
        except PermissionError as exc:
            raise HTTPException(403, str(exc)) from None

    # ---------------------------------------------------------------- M17: Cerebro Executor
    @r.get("/api/execucao")
    def execucao(conv_id: int | None = None):
        """Tarefas, aprovacoes pendentes e ultimos eventos (de uma conversa, ou de todas)."""
        from .executor import REGISTRO
        ex = camp.executor
        return {"tarefas": ex.tarefas(conv_id, limite=30),
                "aprovacoes": ex.aut.listar(conv_id, "pendente", 30),
                "eventos": ex.eventos(conv_id, 40),
                "operacoes": {k: {"descricao": o.descricao, "nivel": o.nivel if not callable(o.nivel) else None}
                              for k, o in sorted(REGISTRO.items())}}

    @r.get("/api/execucao/tarefas/{tid}")
    def execucao_tarefa(tid: int):
        t = camp.executor.tarefa(tid)
        if not t:
            raise HTTPException(404, "tarefa inexistente")
        return t

    @r.post("/api/execucao/tarefas/{tid}/{acao}")
    def execucao_tarefa_acao(tid: int, acao: str, body: RetomarIn | None = None):
        ex = camp.executor
        if not ex.tarefa(tid):
            raise HTTPException(404, "tarefa inexistente")
        from .executor import Falha
        try:
            if acao == "pausar":
                return ex.pausar(tid)
            if acao == "cancelar":
                return ex.cancelar(tid)
            if acao == "retomar":
                return ex.retomar(tid, bool(body and body.refazer_incertas))
        except Falha as exc:
            raise HTTPException(409, str(exc)) from None
        raise HTTPException(404, "acao inexistente")

    @r.post("/api/execucao/aprovacoes/{aid}")
    def execucao_aprovacao(aid: int, body: AprovacaoIn):
        """So a pessoa, pela interface, aprova ou recusa. Aprovar executa a operacao EXATA pedida (em segundo plano);
        o resultado aparece na conversa como aviso do sistema."""
        ex = camp.executor
        a = ex.aut.get(aid)
        if not a:
            raise HTTPException(404, "aprovacao inexistente")
        try:
            a = ex.aut.decidir(aid, body.aprovar, "usuario")
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        if body.aprovar:
            threading.Thread(target=ex.executar_aprovada, args=(aid,), daemon=True, name=f"exec-aprov-{aid}").start()
        elif a.get("tarefa"):
            ex.cancelar(a["tarefa"])
        return a

    @r.get("/api/planos")
    def planos():
        uid = camp.usuarios.current_id()
        out = []
        for p in camp.cognicao.planos(uid):
            pr = camp.cognicao.progresso(p["id"])
            out.append({**p, "etapas": camp.cognicao.etapas(p["id"]),
                        "prontas": [e["id"] for e in pr["prontas"]], "bloqueadas": [e["id"] for e in pr["bloqueadas"]],
                        "revisoes": [dict(x) for x in camp.db.db.execute(
                            "SELECT * FROM plano_revisoes WHERE plano=? ORDER BY id DESC LIMIT 20", (p["id"],))]})
        return {"planos": out}

    @r.put("/api/planos/{plid}")
    def plano_estado(plid: int, body: PlanoEstadoIn):
        """So aqui (a pessoa, na interface) um plano e aprovado. Materializar cria uma tarefa por etapa-folha."""
        if not camp.cognicao.plano(plid):
            raise HTTPException(404, "plano inexistente")
        try:
            if body.estado:
                camp.cognicao.mudar_plano(plid, body.estado, "usuario", body.motivo)
            n = camp.cognicao.materializar(plid, camp.tarefas, camp.usuarios.current_id()) if body.materializar else 0
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        return {**camp.cognicao.plano(plid), "tarefas_criadas": n}

    @r.post("/api/planos/{plid}/executar")
    def plano_executar(plid: int, body: PlanoExecIn):
        """M17: o sistema executa as proximas etapas de um plano aprovado (SSE); para em etapa sem evidencia."""
        if not camp.cognicao.plano(plid):
            raise HTTPException(404, "plano inexistente")
        if camp.cognicao.plano(plid)["estado"] not in ("aprovado", "em_execucao"):
            raise HTTPException(400, "so um plano aprovado pela pessoa pode ser executado")

        def run(emit):
            out = camp.executar_plano(plid, body.conv_id, emit, body.max_etapas)
            emit("plano", out)
        return _sse(run)

    @r.get("/api/v4/turnos/{msg_id}")
    def v4_turno(msg_id: int):
        """Rastro do motor v4 de uma resposta (compreensao, evidencia, verificacao, tempos)."""
        try:
            row = camp.db.db.execute("SELECT * FROM v4_turnos WHERE msg_id=?", (msg_id,)).fetchone()
        except Exception:  # noqa: BLE001 - tabela criada no primeiro uso do motor v4
            row = None
        if not row:
            raise HTTPException(404, "sem rastro do motor v4 para esta mensagem")
        d = dict(row)
        for k, v in list(d.items()):
            if isinstance(v, str) and v[:1] in "[{":
                try:
                    d[k] = json.loads(v)
                except ValueError:
                    pass
        return d

    @r.post("/api/v4/backup")
    def v4_backup():
        """Backup consistente (nunca sobrescreve) com manifesto verificado."""
        from .v4 import migracao
        pasta = migracao.backup(camp.root, motivo="pedido na interface")
        return {"pasta": str(pasta), **migracao.verificar(pasta)}

    @r.get("/api/projetos")
    def projetos():
        uid = camp.usuarios.current_id()
        out = []
        for p in camp.cognicao.projetos(uid):
            itens = camp.cognicao.itens(p["id"])
            out.append({**p, "itens": itens, "conversas": [dict(x) for x in camp.db.db.execute(
                "SELECT id, title FROM conversations WHERE projeto=? ORDER BY updated DESC LIMIT 20", (p["id"],))]})
        return {"projetos": out}

    @r.get("/api/projetos/{pid}")
    def projeto(pid: int):
        p = camp.cognicao.projeto(pid, camp.usuarios.current_id())
        if not p:
            raise HTTPException(404, "projeto inexistente")
        return {**p, "resumo": camp.cognicao.resumo_projeto(p, camp.tarefas, limite_chars=20000),
                "itens": camp.cognicao.itens(pid, todos=True)}

    @r.put("/api/projetos/{pid}")
    def editar_projeto(pid: int, body: ProjetoIn):
        if not camp.cognicao.projeto(pid, camp.usuarios.current_id()):
            raise HTTPException(404, "projeto inexistente")
        try:
            return camp.cognicao.atualizar_projeto(pid, "usuario", **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @r.get("/api/investigacoes")
    def investigacoes():
        uid = camp.usuarios.current_id()
        return {"investigacoes": [{**i, "detalhes": camp.cognicao.detalhes_investigacao(i["id"])}
                                  for i in camp.cognicao.investigacoes(uid)]}

    # ------------------------------------------------------------ Sobre voce (sessao 15)
    @r.get("/api/sobre")
    def sobre():
        """Tudo o que o Campanario guarda sobre a pessoa do perfil local atual: tratamento, memorias (declaradas e
        inferidas, por topico, com origem e data), pendencias, o que cada agente registrou da relacao com ela e as
        conversas de Reconhecimento. E a tela para revisar, corrigir e apagar."""
        uid = camp.usuarios.current_id()
        u = camp.usuarios.get(uid) if uid else None
        if not u:
            return {"perfil": None, "memorias": [], "pendencias": [], "relacoes": [], "reconhecimento": [], "topicos": []}
        nomes = {p["slug"]: p["nome"] for p in camp.personas.list()}

        def item(m):
            a = m.get("author") or ""
            k, _, ref = a.partition(":")
            origem = ("voce" if a == "usuario" or k == "usuario" else nomes.get(ref, ref) if k in ("agente", "reflexao")
                      else {"importado": "Campanario anterior (importada)", "anterior": "antes dos perfis"}.get(a, a))
            conv = camp.db.conversation(m["source_conv"]) if m.get("source_conv") else None
            return {"id": m["id"], "texto": m["text"], "tipo": m["kind"], "topico": m.get("topico") or "",
                    "natureza": m.get("natureza") or "declarada", "origem": origem, "autor": a,
                    "confirmada": a not in ("importado", "anterior") and (m.get("natureza") or "declarada") == "declarada",
                    "criada": m["created"], "atualizada": m.get("updated"), "agente": nomes.get(m.get("persona") or "", ""),
                    "conversa": {"id": conv["id"], "titulo": conv.get("title") or ""} if conv else None}
        mems = [item(m) for m in camp.memory.active(user_id=uid) if m["kind"] in ("usuario", "episodio")]
        pend = [item(m) for m in camp.memory.active("pendencia", user_id=uid)]
        rel = [item(m) for m in camp.memory.active("relacao") if (m.get("about") or "") == f"usuario:{uid}"]
        recon = [dict(r) for r in camp.db.db.execute(
            "SELECT id, title, created, updated FROM conversations WHERE modo='reconhecimento' AND user_id=? "
            "ORDER BY updated DESC", (uid,))]
        ult = camp.ultima_interacao(uid, -1)
        return {"perfil": {"id": u["id"], "tratamento": u.get("tratamento") or "", "descricao": u.get("descricao") or "",
                           "criador": bool(u.get("criador")), "criado": u.get("created")},
                "memorias": mems, "pendencias": pend, "relacoes": rel, "reconhecimento": recon,
                "topicos": camp.memory.topicos(uid), "ultima_interacao": ult,
                "perfis": len(camp.usuarios.list())}

    @r.put("/api/sobre")
    def sobre_editar(body: SobreIn):
        uid = camp.usuarios.current_id()
        if not uid:
            raise HTTPException(404, "sem perfil local")
        if body.descricao is not None:
            camp.usuarios.update(uid, None, body.descricao)
        if body.tratamento is not None:
            camp.usuarios.set_tratamento(uid, body.tratamento)
        return sobre()

    @r.delete("/api/usuarios/{uid}")
    def apagar_usuario(uid: int, esquecer: bool = True):
        try:
            if not camp.usuarios.delete(uid, esquecer):
                raise HTTPException(404, "perfil inexistente")
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        return {"ok": True, "atual": camp.usuarios.current_id()}

    @r.get("/api/conversas/{cid}")
    def conversa(cid: int):
        c = camp.db.conversation(cid)
        if not c:
            raise HTTPException(404, "conversa inexistente")
        docs = {d["id"]: d["name"] for d in camp.store.documents()}
        return {**c, "web": camp.web_enabled(c), "messages": camp.db.messages(cid),
                "attached": [{"id": i, "name": docs[i]} for i in camp.db.attached(cid) if i in docs],
                "media": [_media_out(m) for m in camp.db.media(cid)],
                "busy": cid in camp.cancels, "participantes": camp.participantes.list(cid)}

    def _media_out(m: dict) -> dict:
        return {"id": m["id"], "kind": m["kind"], "name": m["name"], "url": f"/api/midia/{m['id']}"}

    @r.get("/api/midia/{mid}")
    def midia(mid: int):
        m = camp.db.media_item(mid)
        if not m or not Path(m["path"]).exists():
            raise HTTPException(404, "midia inexistente")
        return FileResponse(m["path"], filename=m["name"])

    @r.delete("/api/midia/{mid}")
    def remover_midia(mid: int):
        m = camp.db.media_item(mid)
        if not m:
            raise HTTPException(404, "midia inexistente")
        camp.db.remove_media(mid)
        Path(m["path"]).unlink(missing_ok=True)
        return {"ok": True}

    @r.patch("/api/conversas/{cid}")
    def renomear(cid: int, body: TitleIn):
        if not camp.db.conversation(cid):
            raise HTTPException(404, "conversa inexistente")
        if body.title is not None:
            camp.db.rename(cid, body.title, "usuario")       # titulo do usuario nunca e trocado sozinho
        if body.archived is not None:
            camp.db.set_archived(cid, body.archived)
        return camp.db.conversation(cid)

    @r.post("/api/conversas/{cid}/titulo")
    def novo_titulo(cid: int):
        """Volta ao titulo automatico (o usuario pede um novo titulo gerado)."""
        c = camp.db.conversation(cid)
        if not c:
            raise HTTPException(404, "conversa inexistente")
        camp.db.db.execute("UPDATE conversations SET title_source='provisorio' WHERE id=?", (cid,))
        camp.db.db.commit()
        return {"queued": camp.queue_title(cid)}

    @r.delete("/api/conversas/{cid}")
    def apagar(cid: int):
        camp.stop(cid)
        camp.db.delete_conversation(cid)
        return {"ok": True}

    @r.post("/api/conversas/{cid}/mensagens")
    def enviar(cid: int, body: MessageIn):
        if not camp.db.conversation(cid):
            raise HTTPException(404, "conversa inexistente")
        if not body.content.strip():
            raise HTTPException(400, "mensagem vazia")
        if cid in camp.cancels:
            raise HTTPException(409, "esta conversa ainda esta respondendo")
        situ = camp.interlocutor(cid)
        if not situ["ok"]:
            return _sem_interlocutor(situ)
        return _sse(lambda emit: camp.send(cid, body.content, emit, para=body.para, somente=body.somente))

    # ------------------------------------------------------------ conversa em grupo (sessao 12)
    @r.get("/api/conversas/{cid}/participantes")
    def participantes(cid: int):
        if not camp.db.conversation(cid):
            raise HTTPException(404, "conversa inexistente")
        return camp.participantes.list(cid)

    @r.post("/api/conversas/{cid}/participantes")
    def entrar(cid: int, body: ParticipanteIn):
        if not camp.db.conversation(cid):
            raise HTTPException(404, "conversa inexistente")
        try:
            return camp.participantes.add(cid, body.agente)
        except KeyError:
            raise HTTPException(404, "agente inexistente") from None

    @r.patch("/api/conversas/{cid}/participantes/{slug}")
    def silenciar(cid: int, slug: str, body: ParticipanteIn):
        return camp.participantes.mute(cid, slug, bool(body.silenciado))

    @r.delete("/api/conversas/{cid}/participantes/{slug}")
    def sair(cid: int, slug: str):
        return camp.participantes.remove(cid, slug)

    @r.post("/api/conversas/{cid}/continuar")
    def continuar(cid: int):
        if not camp.db.conversation(cid):
            raise HTTPException(404, "conversa inexistente")
        if cid in camp.cancels:
            raise HTTPException(409, "esta conversa ainda esta respondendo")
        situ = camp.interlocutor(cid)
        if not situ["ok"]:
            return _sem_interlocutor(situ)
        return _sse(lambda emit: camp.continuar(cid, emit))

    @r.post("/api/conversas/{cid}/refazer")
    def refazer(cid: int):
        if cid in camp.cancels:
            raise HTTPException(409, "esta conversa ainda esta respondendo")
        situ = camp.interlocutor(cid)
        if not situ["ok"]:
            return _sem_interlocutor(situ)
        return _sse(lambda emit: camp.regenerate(cid, emit))

    @r.put("/api/conversas/{cid}/internet")
    def internet(cid: int, body: WebIn):
        if not camp.db.conversation(cid):
            raise HTTPException(404, "conversa inexistente")
        camp.db.set_web(cid, body.on)
        return {"web": body.on}

    @r.put("/api/conversas/{cid}/persona")
    def escolher_persona(cid: int, body: PersonaSel):
        if not camp.db.conversation(cid):
            raise HTTPException(404, "conversa inexistente")
        if body.persona and not camp.personas.get(body.persona):
            raise HTTPException(404, "persona inexistente")
        camp.db.set_persona(cid, body.persona)
        return {"persona": body.persona}

    # ------------------------------------------------------------ voz: fala curta -> texto (local)
    @r.post("/api/voz/transcrever")
    async def voz_transcrever(request: Request, idioma: str = "pt", conversa: int | None = None):
        ctype = request.headers.get("content-type", "")
        if not any(x in ctype for x in ("audio/", "application/octet-stream")):
            raise HTTPException(415, "envie o audio no corpo (audio/wav, audio/webm...)")
        data = await request.body()
        if not data or len(data) > 15_000_000:
            raise HTTPException(413, "audio vazio ou acima de 15 MB")
        if not camp.perception.stt_available():
            raise HTTPException(503, "reconhecimento de fala local nao instalado (pip install faster-whisper)")
        suffix = ".wav" if "wav" in ctype else ".webm" if "webm" in ctype else ".ogg" if "ogg" in ctype else ".bin"
        tmp = camp.root / "tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        path = tmp / f"voz-{uuid.uuid4().hex}{suffix}"      # apagado logo apos a transcricao: nenhum audio fica guardado
        try:
            path.write_bytes(data)
            return await run_in_threadpool(camp.perception.transcribe_text, path, idioma if idioma != "auto" else None,
                                           camp.voice_prompt(conversa))
        except Exception as exc:  # noqa: BLE001 - erro de modelo/decodificacao vira 503 com JSON, nunca 500 opaco
            raise HTTPException(503, f"transcricao indisponivel: {str(exc)[:300]}") from None
        finally:
            path.unlink(missing_ok=True)

    # ------------------------------------------------------------ personas (opcionais)
    @r.get("/api/personas")
    def personas():
        return camp.personas.list()

    @r.post("/api/personas")
    def criar_persona(body: PersonaIn):
        try:
            return camp.personas.create(body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @r.put("/api/personas/{slug}")
    def editar_persona(slug: str, body: PersonaIn):
        try:
            return camp.personas.update(slug, body.model_dump(exclude_none=True))
        except KeyError:
            raise HTTPException(404, "persona inexistente") from None
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @r.delete("/api/personas/{slug}")
    def remover_persona(slug: str, esquecer: bool = True):
        if not camp.personas.delete(slug, forget=esquecer):
            raise HTTPException(404, "persona inexistente")
        return {"ok": True}

    @r.post("/api/conversas/{cid}/parar")
    def parar(cid: int):
        return {"stopped": camp.stop(cid)}

    @r.post("/api/conversas/{cid}/anexos/{doc_id}")
    def anexar(cid: int, doc_id: int):
        camp.db.attach(cid, doc_id)
        return {"ok": True}

    @r.delete("/api/conversas/{cid}/anexos/{doc_id}")
    def desanexar(cid: int, doc_id: int):
        camp.db.detach(cid, doc_id)
        return {"ok": True}

    @r.get("/api/arquivos")
    def arquivos():
        """Arquivos gerados em todas as conversas (mais recentes primeiro)."""
        out = []
        titles = {c["id"]: c["title"] for c in camp.db.conversations(archived=None)}
        if camp.files_root.exists():
            for d in camp.files_root.iterdir():
                if d.is_dir() and d.name.isdigit():
                    for f in d.iterdir():
                        if f.is_file():
                            st = f.stat()
                            out.append({"conversa": int(d.name), "titulo": titles.get(int(d.name), ""),
                                        "name": f.name, "size": st.st_size, "modified": st.st_mtime,
                                        "url": f"/api/arquivos/{d.name}/{f.name}"})
        return sorted(out, key=lambda x: -x["modified"])

    @r.get("/api/arquivos/{cid}/{name}")
    def arquivo(cid: int, name: str):
        p = camp.files_root / str(int(cid)) / Path(name).name
        if not p.exists():
            raise HTTPException(404, "arquivo inexistente")
        return FileResponse(p, filename=p.name)

    # ------------------------------------------------------------ documentos
    @r.get("/api/documentos")
    def documentos():
        docs = camp.store.documents()
        for d in docs:                              # M16.6: estado do estudo (fichas prontas e se esta rodando)
            job = camp.estudos.get(d["id"])
            d["estudo"] = {"fichadas": len(camp.estudo.assuntos(d["id"])),
                           "em_andamento": bool(job and job["thread"].is_alive())}
        return {"documents": docs, "imports": list(imports.values())[-20:]}

    def _estudo(fn, doc_id: int):
        try:
            return fn(doc_id)
        except KeyError:
            raise HTTPException(404, "documento inexistente")

    @r.get("/api/documentos/{doc_id}/estado")
    def estado_documental(doc_id: int):
        return _estudo(camp.estado_documental, doc_id)

    @r.put("/api/documentos/{doc_id}/metadados")
    def metadados(doc_id: int, body: MetadadosIn):
        valores = {k: v for k, v in body.model_dump().items() if v is not None}
        try:
            camp.store.set_metadados(doc_id, **valores)
        except KeyError:
            raise HTTPException(404, "documento inexistente")
        return _estudo(camp.estado_documental, doc_id)

    @r.get("/api/documentos/{doc_id}/estudo")
    def estado_estudo(doc_id: int):
        return _estudo(camp.estado_estudo, doc_id)

    @r.post("/api/documentos/{doc_id}/estudo")
    def iniciar_estudo(doc_id: int):
        return _estudo(camp.estudar_documento, doc_id)

    @r.delete("/api/documentos/{doc_id}/estudo")
    def cancelar_estudo(doc_id: int):
        return _estudo(camp.cancelar_estudo, doc_id)

    @r.post("/api/documentos")
    async def enviar_documento(file: UploadFile = File(...), conversa: int | None = None):
        name = Path(file.filename or "").name
        if media_kind(name):                       # imagem/audio: anexo da conversa, lido pelas ferramentas de percepcao
            if not conversa or not camp.db.conversation(conversa):
                raise HTTPException(400, "imagens e audios sao anexados a uma conversa")
            data = await file.read()
            if not data:
                raise HTTPException(400, f"arquivo vazio: {name}")
            m = camp.save_media(conversa, name, data)
            return {"job": None, "name": m["name"], "status": "ready", "stage": "anexado", "media": _media_out(m)}
        if Path(name).suffix.lower() not in ALLOWED_EXT:
            raise HTTPException(400, f"formato nao suportado: {name or '(sem nome)'}. Aceitos: "
                                     f"{', '.join(sorted(ALLOWED_EXT))}, imagens e audios")
        job = uuid.uuid4().hex[:8]
        dest = camp.root / "uploads" / job / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        size = 0
        with dest.open("wb") as fh:
            while chunk := await file.read(1 << 20):
                fh.write(chunk)
                size += len(chunk)
        if size == 0:
            raise HTTPException(400, f"arquivo vazio: {name}")
        info = {"job": job, "name": name, "stage": "na fila", "fraction": None, "status": "processing",
                "error": "", "doc_id": None, "started": time.time(), "conversa": conversa}
        imports[job] = info

        def work():
            def progress(stage, fraction, detail=""):
                info.update(stage=stage, fraction=fraction, detail=detail)
            try:
                res = camp.import_file(dest, name, progress)
                info.update(status="ready", stage="disponivel", fraction=1.0, doc_id=res.get("doc_id"),
                            already=res.get("status") == "ja_indexado")
                if conversa and res.get("doc_id"):
                    camp.db.attach(conversa, res["doc_id"])
            except Exception as exc:  # noqa: BLE001
                info.update(status="error", stage="falhou", error=f"{type(exc).__name__}: {exc}")

        threading.Thread(target=work, daemon=True).start()
        return info

    @r.get("/api/documentos/importacoes/{job}")
    def importacao(job: str):
        if job not in imports:
            raise HTTPException(404)
        return imports[job]

    @r.delete("/api/documentos/{doc_id}")
    def apagar_documento(doc_id: int):
        return {"ok": camp.delete_document(doc_id)}

    @r.get("/api/conversas/{conv_id}/evidencias/{eid}")
    def evidencia_da_conversa(conv_id: int, eid: str):
        """rc9: fonte ([wN]) ou passagem de pagina lida ([wN:pM]) desta conversa, como foi lida."""
        import re as _re
        from .v4 import evidencias as _ev
        m = _re.fullmatch(r"w(\d+)(?::p(\d+))?", eid)
        f = _ev.fonte(camp.db.db, conv_id, int(m.group(1))) if m else None
        if not f:
            raise HTTPException(404, "fonte inexistente nesta conversa")
        texto = _ev.texto_de(camp.db.db, conv_id, eid) if m.group(2) else (f["texto"] or f["resumo"] or "")
        if texto is None:
            raise HTTPException(404, "passagem inexistente (a pagina nao foi lida)")
        return {"id": eid, "url": f["url"], "titulo": f["titulo"], "site": f["site"], "publicado": f["publicado"],
                "lida": f["lida"], "texto": texto if m.group(2) else texto[:4000]}

    @r.get("/api/trechos/{chunk_id}")
    def trecho(chunk_id: str):
        h = camp.store.chunk(chunk_id)
        if not h:
            raise HTTPException(404, "trecho inexistente")
        return {"id": h.chunk_id, "doc": h.doc, "page": h.page, "section": h.section, "text": h.text}

    @r.post("/api/documentos/importar-brainlab")
    async def importar_brainlab():
        try:
            n = await run_in_threadpool(camp.import_brainlab_library)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"documents": n}

    # ------------------------------------------------------------ base de conhecimento
    @r.get("/api/conhecimento/{doc_id}")
    def item(doc_id: int):
        d = camp.knowledge_item(doc_id)
        if not d:
            raise HTTPException(404, "item inexistente")
        return d

    @r.put("/api/conhecimento/{doc_id}")
    def editar_nota(doc_id: int, body: NoteIn):
        try:
            return camp.edit_note(doc_id, body.title, body.text)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @r.post("/api/conhecimento/pagina")
    async def salvar_pagina(body: UrlIn):
        from .web_acesso import WebError
        try:
            return await run_in_threadpool(camp.save_page, body.url)
        except (WebError, ValueError) as exc:
            raise HTTPException(400, str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - rede
            raise HTTPException(502, f"nao foi possivel acessar a pagina: {type(exc).__name__}: {exc}") from exc

    # ------------------------------------------------------------ memoria
    @r.get("/api/memorias")
    def memorias(perfil: int | None = None, agente: str | None = None, tipo: str | None = None):
        """Inspecao: todas as memorias ativas (com dono, autor e origem), com filtros opcionais."""
        out = camp.memory.active(tipo or None, agente if agente is not None else None, user_id=perfil)
        return out

    @r.post("/api/memorias")
    def nova_memoria(body: MemoryIn):
        if not body.text.strip():
            raise HTTPException(400, "texto vazio")
        # escrita pela pessoa na interface: declarada por ela
        return camp.memory.add(body.text, body.kind or "usuario", body.persona or "", topico=body.topico or "")

    @r.put("/api/memorias/{mid}")
    def corrigir_memoria(mid: int, body: MemoryIn):
        try:
            # corrigida pela pessoa na interface: a nova versao e confirmada por ela (autor 'usuario')
            return camp.memory.correct(mid, body.text, author="usuario")
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc

    @r.post("/api/memorias/{mid}/confirmar")
    def confirmar_memoria(mid: int):
        try:
            return camp.memory.confirm(mid)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc

    @r.get("/api/memorias/{mid}/historico")
    def historico_memoria(mid: int):
        return camp.memory.history(mid)

    @r.delete("/api/memorias/{mid}")
    def apagar_memoria(mid: int):
        camp.memory.delete(mid)
        return {"ok": True}

    return r
