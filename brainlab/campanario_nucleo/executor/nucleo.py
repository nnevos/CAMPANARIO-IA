"""Cerebro Executor (M17): executor central, gerenciador de tarefas (capacidade 6) e persistencia.

Fluxo: pessoa -> habitante (Morgana/Todd, laco unico do V4) -> ferramenta de capacidade (tools.py) -> Executor.operar
-> autorizacao -> operacao -> verificacao -> registro -> resultado para o habitante responder.

- Operacao DIRETA (pausar, abrir video, ler arquivo): roda dentro do turno, sem plano.
- TAREFA (objetivo com etapas, dependencias, longa): gravada (exec_tarefas/exec_etapas), roda numa thread propria
  (a conversa nao espera), pode ser acompanhada, pausada, cancelada e retomada. Etapa = operacao do registro ou
  `instrucao` (um turno normal do V4 que pode usar as ferramentas, para etapas que dependem do resultado anterior).
- Autorizacao por etapa, na hora de executar: etapa acima do nivel livre para a tarefa em `aguardando_autorizacao`
  ate a pessoa decidir; aprovar uma etapa nao aprova as seguintes.
- Reinicio: tarefas `em_execucao` viram `interrompida`; a etapa que estava rodando, se repetir duplica efeitos
  (`idempotente=False`), fica `incerta` e so e refeita se a pessoa confirmar (`retomar(refazer_incertas=True)`).
- Conclusao exige conferencia: tarefa so e `concluida` com todas as etapas ok E conferidas; ok sem conferencia
  possivel = `concluida_com_ressalvas` (dito qual etapa nao pode ser conferida).
"""
from __future__ import annotations

import json
import threading
import time
import traceback
from pathlib import Path

from . import arquivos, codigo, computador, dados, midia, web  # noqa: F401 - registram as operacoes
from .autorizacao import Autorizacao, PrecisaAprovacao
from .registro import NIVEIS, REGISTRO, Ctx, Falha

SCHEMA = """
CREATE TABLE IF NOT EXISTS exec_tarefas(id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id INTEGER, user_id INTEGER,
  objetivo TEXT NOT NULL, estado TEXT NOT NULL, criada REAL, atualizada REAL, iniciada REAL, terminada REAL,
  autor TEXT DEFAULT '', web INTEGER DEFAULT 0, aprovacao INTEGER, resumo TEXT DEFAULT '', erro TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS exec_etapas(id INTEGER PRIMARY KEY AUTOINCREMENT, tarefa INTEGER NOT NULL, ordem INTEGER,
  titulo TEXT, operacao TEXT DEFAULT '', args TEXT DEFAULT '{}', instrucao TEXT DEFAULT '', depende TEXT DEFAULT '[]',
  nivel INTEGER DEFAULT 0, idempotente INTEGER DEFAULT 1, estado TEXT DEFAULT 'pendente', resultado TEXT DEFAULT '',
  verificado INTEGER DEFAULT 0, verificacao TEXT DEFAULT '', dados TEXT DEFAULT '', erro TEXT DEFAULT '',
  iniciada REAL, terminada REAL, aprovacao INTEGER);
CREATE INDEX IF NOT EXISTS ix_exec_etapas ON exec_etapas(tarefa, ordem);
CREATE TABLE IF NOT EXISTS exec_eventos(id INTEGER PRIMARY KEY AUTOINCREMENT, quando REAL, conv_id INTEGER,
  tarefa INTEGER, etapa INTEGER, operacao TEXT, nivel INTEGER, evento TEXT, detalhe TEXT);
CREATE INDEX IF NOT EXISTS ix_exec_eventos ON exec_eventos(conv_id, id);
CREATE TABLE IF NOT EXISTS exec_estado(chave TEXT PRIMARY KEY, valor TEXT, quando REAL);
"""
ESTADOS = ("planejada", "aguardando_autorizacao", "em_execucao", "pausada", "concluida", "concluida_com_ressalvas",
           "falhou", "cancelada", "interrompida")
ABERTAS = ("planejada", "aguardando_autorizacao", "em_execucao", "pausada", "interrompida")
MAX_ETAPAS = 30


def _j(v) -> str:
    return json.dumps(v, ensure_ascii=False, default=str)


class Executor:
    def __init__(self, camp):
        self.camp = camp
        self.dbo = camp.db
        self.db.executescript(SCHEMA)
        self.aut = Autorizacao(camp.db)
        self.dados = Path(camp.root) / "execucao"
        self.dados.mkdir(parents=True, exist_ok=True)
        self._ctl: dict[int, dict] = {}
        self._lock = threading.Lock()
        self.recuperar()

    @property
    def db(self):
        return self.dbo.db

    # ------------------------------------------------------------------ contexto e estado
    def contexto(self, conv_id: int | None, toolbox=None, tarefa: int | None = None, etapa: int | None = None,
                 web: dict | None | bool = False, cancel: threading.Event | None = None) -> Ctx:
        camp, s = self.camp, self.camp.settings
        area = Path(camp.files_root) / str(conv_id if conv_id is not None else "executor")
        area.mkdir(parents=True, exist_ok=True)
        extras = [Path(p).expanduser().resolve() for p in (getattr(s, "executor_pastas", None) or []) if str(p).strip()]
        pastas = arquivos.pastas_padrao(area.resolve()) + extras
        tb = toolbox if toolbox is not None else (camp.toolbox(conv_id) if conv_id is not None else None)
        if web is False:
            conv = camp.db.conversation(conv_id) if conv_id is not None else None
            web = camp.web_config() if conv and camp.web_enabled(conv) else None
        user_id = None
        if conv_id is not None:
            c = camp.db.conversation(conv_id) or {}
            user_id = None if c.get("anonima") else c.get("user_id")
        return Ctx(camp=camp, conv_id=conv_id, user_id=user_id, toolbox=tb, cancel=cancel or threading.Event(),
                   web=web or None, area=area.resolve(), pastas=pastas,
                   protegidas=[Path(camp.root).resolve()], dados=self.dados, executor=self, tarefa=tarefa, etapa=etapa)

    def estado_get(self, chave: str):
        r = self.db.execute("SELECT valor FROM exec_estado WHERE chave=?", (chave,)).fetchone()
        return json.loads(r[0]) if r else None

    def estado_set(self, chave: str, valor) -> None:
        self.db.execute("INSERT OR REPLACE INTO exec_estado(chave, valor, quando) VALUES(?,?,?)",
                        (chave, _j(valor), time.time()))
        self.db.commit()

    def _evento(self, ctx: Ctx, operacao: str, nivel, evento: str, detalhe) -> None:
        self.db.execute("INSERT INTO exec_eventos(quando, conv_id, tarefa, etapa, operacao, nivel, evento, detalhe) "
                        "VALUES(?,?,?,?,?,?,?,?)", (time.time(), ctx.conv_id, ctx.tarefa, ctx.etapa, operacao, nivel,
                                                     evento, (detalhe if isinstance(detalhe, str) else _j(detalhe))[:4000]))
        self.db.commit()

    def eventos(self, conv_id: int | None = None, limite: int = 100) -> list[dict]:
        q = "SELECT * FROM exec_eventos" + (" WHERE conv_id=?" if conv_id is not None else "") + " ORDER BY id DESC LIMIT ?"
        return [dict(r) for r in self.db.execute(q, ((conv_id, limite) if conv_id is not None else (limite,)))]

    @property
    def livre(self) -> int:
        return max(0, min(2, int(getattr(self.camp.settings, "executor_nivel_livre", 2))))

    # ------------------------------------------------------------------ operacao direta
    def operar(self, ctx: Ctx, nome: str, args: dict | None = None) -> dict:
        """Executa UMA operacao com autorizacao, registro e verificacao. Levanta Falha ou PrecisaAprovacao."""
        if not getattr(self.camp.settings, "executor", True):
            raise Falha("o executor esta desligado em Configuracoes")
        op = REGISTRO.get(nome)
        if not op:
            cap = nome.split(".")[0]
            acoes_ = sorted(k.split(".", 1)[1] for k in REGISTRO if k.startswith(cap + "."))
            if acoes_:
                raise Falha(f"acao inexistente em {cap}: {nome.split('.', 1)[-1]}. Acoes de {cap}: {', '.join(acoes_)}")
            caps = sorted({k.split('.')[0] for k in REGISTRO})
            raise Falha(f"operacao inexistente: {nome}. Capacidades: {', '.join(caps)}")
        args = {k: v for k, v in (args or {}).items() if v is not None}
        if op.precisa_web and not ctx.web:
            raise Falha("esta operacao usa a internet, que esta desligada nesta conversa (botao 🌐)")
        try:
            nivel = op.nivel_para(ctx, args)
        except Falha:
            raise
        except Exception as exc:  # noqa: BLE001
            raise Falha(f"argumentos invalidos: {exc}") from None
        try:
            aprov = self.aut.exigir(ctx, op, args, nivel, self.livre, explicacao=self.explicar(op, args, nivel))
        except PrecisaAprovacao as p:
            self._evento(ctx, nome, nivel, "aguardando_aprovacao", {"aprovacao": p.pedido["id"], "args": args})
            raise
        self._evento(ctx, nome, nivel, "inicio", {"args": args, "aprovacao": aprov})
        t0 = time.monotonic()
        try:
            res = op.fn(ctx, args)
        except Falha as exc:
            self._evento(ctx, nome, nivel, "falha", str(exc))
            if aprov:
                self.aut.registrar_resultado(aprov, {"ok": False, "erro": str(exc)})
            raise
        except Exception as exc:  # noqa: BLE001 - erro inesperado vira falha com o tipo, nunca sucesso
            self._evento(ctx, nome, nivel, "erro", traceback.format_exc()[-3000:])
            if aprov:
                self.aut.registrar_resultado(aprov, {"ok": False, "erro": f"{type(exc).__name__}: {exc}"})
            raise Falha(f"{type(exc).__name__}: {exc}") from None
        res.update(operacao=nome, nivel=nivel, segundos=round(time.monotonic() - t0, 2), aprovacao=aprov)
        self._evento(ctx, nome, nivel, "fim", {k: res[k] for k in ("ok", "verificado", "verificacao", "segundos")} |
                     {"resumo": res["resumo"][:600]})
        if aprov:
            self.aut.registrar_resultado(aprov, {k: res[k] for k in ("ok", "resumo", "verificado", "verificacao")})
        if res.get("arquivos") and ctx.toolbox is not None:
            nomes = {f["name"] for f in res["arquivos"]}
            ctx.toolbox.files = [f for f in ctx.toolbox.files if f["name"] not in nomes] + list(res["arquivos"])
        return res

    def explicar(self, op, args: dict, nivel: int) -> str:
        alvo = ", ".join(f"{k}={str(v)[:120]}" for k, v in args.items() if not str(k).startswith("_"))
        if args.get("_alvo"):
            alvo += f"; alvo: {args['_alvo']}"
        return (f"{op.descricao} ({alvo}). Nivel {nivel}: {NIVEIS[nivel]}."
                + (f" Efeito: {op.efeitos}." if op.efeitos else "") + (f" Risco: {op.riscos}." if op.riscos else ""))

    def executar_aprovada(self, aid: int) -> dict:
        """Depois que a PESSOA aprova pela interface: executa a operacao exata (ou retoma a tarefa que esperava)."""
        a = self.aut.get(aid)
        if not a or a["estado"] != "aprovada":
            raise ValueError("so uma aprovacao aprovada pela pessoa pode ser executada")
        if a.get("tarefa"):
            self.retomar(a["tarefa"])
            return {"retomada": a["tarefa"]}
        ctx = self.contexto(a["conv_id"])
        try:
            res = self.operar(ctx, a["operacao"], a["args"])
        except Falha as exc:
            res = {"ok": False, "resumo": str(exc), "verificado": False}
        self._avisar(a["conv_id"], f"Operacao aprovada #{aid} ({a['operacao']}): " +
                     ("feita" if res.get("ok") else "falhou") + f". {res.get('resumo', '')[:1500]}",
                     {"aprovacao": aid, "resultado": {k: res.get(k) for k in ("ok", "verificado", "verificacao")}})
        return res

    # ------------------------------------------------------------------ tarefas (capacidade 6)
    def criar_tarefa(self, ctx: Ctx, objetivo: str, etapas: list[dict], autor: str = "", iniciar: bool = True) -> dict:
        if not objetivo or not etapas:
            raise Falha("uma tarefa precisa de objetivo e de pelo menos uma etapa")
        if len(etapas) > MAX_ETAPAS:
            raise Falha(f"no maximo {MAX_ETAPAS} etapas por tarefa")
        linhas = []
        for i, e in enumerate(etapas, 1):
            if not isinstance(e, dict):
                raise Falha(f"etapa {i} invalida")
            op, instr = (e.get("operacao") or "").strip(), (e.get("instrucao") or "").strip()
            if not op and not instr:
                raise Falha(f"etapa {i}: diga a operacao (ex.: arquivos.listar) ou uma instrucao")
            if op and op not in REGISTRO:
                raise Falha(f"etapa {i}: operacao inexistente {op}")
            dep = [int(x) for x in (e.get("depende") or []) if str(x).isdigit()]
            if any(d >= i or d < 1 for d in dep):
                raise Falha(f"etapa {i}: so depende de etapas anteriores (1..{i - 1})")
            nivel, idem = 2, False
            if op:
                o = REGISTRO[op]
                try:
                    nivel = o.nivel_para(ctx, e.get("args") or {})
                except Falha as exc:
                    raise Falha(f"etapa {i}: {exc}") from None
                idem = o.idempotente
            linhas.append((i, (e.get("titulo") or op or instr)[:300], op, _j(e.get("args") or {}), instr[:4000],
                           _j(dep), nivel, int(idem)))
        agora = time.time()
        cur = self.db.execute("INSERT INTO exec_tarefas(conv_id,user_id,objetivo,estado,criada,atualizada,autor,web) "
                              "VALUES(?,?,?,?,?,?,?,?)", (ctx.conv_id, ctx.user_id, objetivo[:1000], "planejada", agora,
                                                          agora, autor, int(bool(ctx.web))))
        tid = cur.lastrowid
        self.db.executemany("INSERT INTO exec_etapas(tarefa,ordem,titulo,operacao,args,instrucao,depende,nivel,"
                            "idempotente) VALUES(?,?,?,?,?,?,?,?,?)", [(tid, *ln) for ln in linhas])
        self.db.commit()
        self._evento(Ctx(conv_id=ctx.conv_id, tarefa=tid), "tarefa", None, "criada", objetivo[:300])
        if iniciar:
            self.iniciar(tid)
        return self.tarefa(tid)

    def tarefa(self, tid: int) -> dict | None:
        r = self.db.execute("SELECT * FROM exec_tarefas WHERE id=?", (int(tid),)).fetchone()
        if not r:
            return None
        t = dict(r)
        t["etapas"] = []
        for e in self.db.execute("SELECT * FROM exec_etapas WHERE tarefa=? ORDER BY ordem", (tid,)):
            d = dict(e)
            d["args"] = json.loads(d["args"] or "{}")
            d["depende"] = json.loads(d["depende"] or "[]")
            d["dados"] = json.loads(d["dados"]) if d.get("dados") else {}
            t["etapas"].append(d)
        t["progresso"] = {"total": len(t["etapas"]),
                          "concluidas": sum(1 for e in t["etapas"] if e["estado"] == "concluida"),
                          "falhas": sum(1 for e in t["etapas"] if e["estado"] == "falhou")}
        t["rodando"] = tid in self._ctl and self._ctl[tid]["thread"].is_alive()
        return t

    def tarefas(self, conv_id: int | None = None, abertas: bool = False, limite: int = 30) -> list[dict]:
        q, p = "SELECT id FROM exec_tarefas WHERE 1=1", []
        if conv_id is not None:
            q += " AND conv_id=?"
            p.append(conv_id)
        if abertas:
            q += f" AND estado IN ({','.join('?' * len(ABERTAS))})"
            p += list(ABERTAS)
        return [self.tarefa(r[0]) for r in self.db.execute(q + " ORDER BY id DESC LIMIT ?", (*p, limite))]

    def _mudar(self, tid: int, estado: str, **campos) -> None:
        sets = ", ".join(f"{k}=?" for k in campos)
        self.db.execute(f"UPDATE exec_tarefas SET estado=?, atualizada=?{', ' + sets if sets else ''} WHERE id=?",
                        (estado, time.time(), *campos.values(), tid))
        self.db.commit()

    def _etapa(self, eid: int, estado: str, **campos) -> None:
        sets = ", ".join(f"{k}=?" for k in campos)
        self.db.execute(f"UPDATE exec_etapas SET estado=?{', ' + sets if sets else ''} WHERE id=?",
                        (estado, *campos.values(), eid))
        self.db.commit()

    def iniciar(self, tid: int) -> dict:
        with self._lock:
            ctl = self._ctl.get(tid)
            if ctl and ctl["thread"].is_alive():
                return self.tarefa(tid)
            t = self.tarefa(tid)
            if not t:
                raise KeyError(tid)
            if t["estado"] in ("concluida", "concluida_com_ressalvas", "cancelada"):
                return t
            ctl = {"cancel": threading.Event(), "pausar": threading.Event()}
            ctl["thread"] = threading.Thread(target=self._rodar, args=(tid, ctl), daemon=True, name=f"exec-tarefa-{tid}")
            self._ctl[tid] = ctl
            self._mudar(tid, "em_execucao", iniciada=t.get("iniciada") or time.time())
            ctl["thread"].start()
        return self.tarefa(tid)

    def pausar(self, tid: int) -> dict:
        ctl = self._ctl.get(tid)
        if ctl and ctl["thread"].is_alive():
            ctl["pausar"].set()          # a etapa em curso termina; a seguinte nao comeca
        else:
            t = self.tarefa(tid)
            if t and t["estado"] in ("planejada", "interrompida", "aguardando_autorizacao"):
                self._mudar(tid, "pausada")
        return self.tarefa(tid)

    def cancelar(self, tid: int) -> dict:
        ctl = self._ctl.get(tid)
        if ctl and ctl["thread"].is_alive():
            ctl["cancel"].set()          # a etapa em curso recebe o cancelamento (processos sao encerrados)
            ctl["thread"].join(15)
        t = self.tarefa(tid)
        if t and t["estado"] not in ("concluida", "concluida_com_ressalvas", "falhou"):
            self._mudar(tid, "cancelada", terminada=time.time())
            for e in t["etapas"]:
                if e["estado"] in ("pendente", "em_execucao", "aguardando_autorizacao", "incerta"):
                    self._etapa(e["id"], "cancelada")
            self._avisar_fim(tid)
        return self.tarefa(tid)

    def retomar(self, tid: int, refazer_incertas: bool = False) -> dict:
        t = self.tarefa(tid)
        if not t:
            raise KeyError(tid)
        if t["estado"] in ("concluida", "concluida_com_ressalvas", "cancelada"):
            raise Falha(f"a tarefa #{tid} ja esta {t['estado']}")
        incertas = [e for e in t["etapas"] if e["estado"] == "incerta"]
        if incertas and not refazer_incertas:
            raise Falha(f"a etapa {incertas[0]['ordem']} ('{incertas[0]['titulo']}') estava rodando quando o Campanario "
                        "parou e repeti-la pode duplicar o efeito. Confira o resultado e use 'Refazer a etapa incerta' "
                        "(refazer_incertas=true), ou cancele.")
        for e in incertas:
            self._etapa(e["id"], "pendente")
        for e in t["etapas"]:
            if e["estado"] == "falhou":
                self._etapa(e["id"], "pendente", erro="")
        if t.get("erro"):            # o motivo da parada anterior nao vale mais (aparecia no aviso de conclusao)
            self._mudar(tid, t["estado"], erro="")
        return self.iniciar(tid)

    def recuperar(self) -> None:
        """Na partida: nada fica 'em execucao' sem thread. Etapa nao idempotente interrompida = incerta."""
        for r in self.db.execute("SELECT id FROM exec_tarefas WHERE estado='em_execucao'").fetchall():
            for e in self.db.execute("SELECT id, idempotente FROM exec_etapas WHERE tarefa=? AND estado='em_execucao'",
                                     (r[0],)).fetchall():
                self._etapa(e[0], "pendente" if e[1] else "incerta")
            self._mudar(r[0], "interrompida", erro="o Campanario foi fechado durante a execucao")
            self._avisar_fim(r[0])        # a pessoa ve na conversa que parou e o que fazer (Retomar / Refazer)

    # ------------------------------------------------------------------ execucao das etapas
    def _rodar(self, tid: int, ctl: dict) -> None:
        try:
            self._rodar_etapas(tid, ctl)
        except Exception as exc:  # noqa: BLE001 - erro do proprio executor: a tarefa falha com o motivo
            self._mudar(tid, "falhou", erro=f"{type(exc).__name__}: {exc}", terminada=time.time())
            self._avisar_fim(tid)

    def _rodar_etapas(self, tid: int, ctl: dict) -> None:
        while True:
            t = self.tarefa(tid)
            if ctl["cancel"].is_set():
                return
            if ctl["pausar"].is_set():
                self._mudar(tid, "pausada")
                return
            feitas = {e["ordem"] for e in t["etapas"] if e["estado"] == "concluida"}
            falhas = [e for e in t["etapas"] if e["estado"] == "falhou"]
            if falhas:
                self._mudar(tid, "falhou", erro=f"etapa {falhas[0]['ordem']}: {falhas[0]['erro'][:300]}",
                            terminada=time.time())
                self._avisar_fim(tid)
                return
            prontas = [e for e in t["etapas"] if e["estado"] in ("pendente", "aguardando_autorizacao")
                       and set(e["depende"]) <= feitas]
            if not prontas:
                if all(e["estado"] == "concluida" for e in t["etapas"]):
                    sem = [e for e in t["etapas"] if not e["verificado"]]
                    self._mudar(tid, "concluida_com_ressalvas" if sem else "concluida", terminada=time.time(),
                                resumo=("etapas sem conferencia possivel: " + ", ".join(str(e["ordem"]) for e in sem))
                                if sem else "todas as etapas conferidas")
                else:
                    self._mudar(tid, "falhou", erro="etapas bloqueadas por dependencias que nao concluiram",
                                terminada=time.time())
                self._avisar_fim(tid)
                return
            e = prontas[0]
            if not self._rodar_etapa(t, e, ctl):
                return

    def _rodar_etapa(self, t: dict, e: dict, ctl: dict) -> bool:
        tid = t["id"]
        self._etapa(e["id"], "em_execucao", iniciada=time.time())
        if e["instrucao"]:
            return self._etapa_modelo(t, e)
        ctx = self.contexto(t["conv_id"], tarefa=tid, etapa=e["id"], cancel=ctl["cancel"])
        if not t["web"]:
            ctx.web = None                           # a tarefa usa a internet so se estava ligada ao ser criada
        try:
            res = self.operar(ctx, e["operacao"], e["args"])
        except PrecisaAprovacao as p:
            self._etapa(e["id"], "aguardando_autorizacao", aprovacao=p.pedido["id"])
            self._mudar(tid, "aguardando_autorizacao", aprovacao=p.pedido["id"])
            self._avisar(t["conv_id"], f"A tarefa #{tid} («{t['objetivo'][:80]}») parou na etapa {e['ordem']} esperando "
                         f"sua aprovacao: {p.pedido['explicacao'][:400]}", {"aprovacao": p.pedido["id"], "tarefa": tid})
            return False
        except Falha as exc:
            if ctl["cancel"].is_set():
                self._etapa(e["id"], "cancelada", erro=str(exc)[:1000], terminada=time.time())
                return False
            self._etapa(e["id"], "falhou", erro=str(exc)[:2000], terminada=time.time())
            return True
        if ctl["cancel"].is_set():
            self._etapa(e["id"], "cancelada", resultado=res["resumo"][:6000], terminada=time.time())
            return False
        self._etapa(e["id"], "concluida" if res["ok"] else "falhou", resultado=res["resumo"][:6000],
                    verificado=int(bool(res["verificado"])), verificacao=res["verificacao"][:500],
                    dados=_j(res.get("dados") or {})[:20000], erro="" if res["ok"] else res["resumo"][:1000],
                    terminada=time.time())
        return True

    def _etapa_modelo(self, t: dict, e: dict) -> bool:
        """Etapa por instrucao: um turno normal do V4 (com as ferramentas), com os resultados das etapas anteriores."""
        anteriores = "\n".join(f"- etapa {x['ordem']} ({x['titulo']}): {x['resultado'][:1500]}"
                               for x in t["etapas"] if x["estado"] == "concluida")
        texto = (f"[Tarefa #{t['id']} «{t['objetivo'][:200]}», etapa {e['ordem']} de {len(t['etapas'])}] "
                 f"{e['instrucao']}" + (f"\nResultados das etapas anteriores:\n{anteriores}" if anteriores else "") +
                 "\nUse as ferramentas para fazer a etapa e diga o resultado; nao diga que fez o que nao fez.")
        try:
            out = self.camp.motor_v4.send(t["conv_id"], texto, lambda *a: None, origem="execucao")
        except Exception as exc:  # noqa: BLE001
            self._etapa(e["id"], "falhou", erro=f"{type(exc).__name__}: {exc}"[:1000], terminada=time.time())
            return True
        meta = out.get("meta") or {}
        v4 = meta.get("v4") or {}
        probs = [x["tipo"] for x in (v4.get("verificacao") or {}).get("problemas", []) if x["tipo"] != "evidencia_vazia"]
        passos = [s for s in meta.get("steps") or [] if s.get("type") == "tool"]
        erros = [s for s in passos if s.get("error") or str(s.get("output", "")).startswith(("ERRO", "Erro"))]
        ok = bool(out.get("content", "").strip()) and meta.get("status") == "ok"
        verif = ok and not probs and bool(passos) and not erros
        self._etapa(e["id"], "concluida" if ok else "falhou", resultado=(out.get("content") or "")[:6000],
                    verificado=int(verif), verificacao=(f"resposta #{out.get('id')}; ferramentas: "
                                                        f"{', '.join(s['name'] for s in passos) or 'nenhuma'}"
                                                        + (f"; problemas: {', '.join(probs)}" if probs else "")
                                                        + (f"; {len(erros)} ferramentas com erro" if erros else ""))[:500],
                    erro="" if ok else f"status {meta.get('status')}", terminada=time.time())
        return True

    # ------------------------------------------------------------------ avisos na conversa
    def _avisar(self, conv_id: int | None, texto: str, meta: dict | None = None) -> None:
        if conv_id is None or not self.camp.db.conversation(conv_id):
            return
        try:
            self.camp.db.add_message(conv_id, "assistant", texto, {"status": "ok", "motor": "execucao",
                                                                   "execucao": meta or {}}, author="sistema")
        except Exception:  # noqa: BLE001 - o aviso e conveniencia; o estado ja esta gravado
            pass

    def _avisar_fim(self, tid: int) -> None:
        t = self.tarefa(tid)
        linhas = [f"Tarefa #{tid} «{t['objetivo'][:120]}»: {t['estado'].replace('_', ' ')} "
                  f"({t['progresso']['concluidas']}/{t['progresso']['total']} etapas)."]
        for e in t["etapas"]:
            marca = {"concluida": "ok" if e["verificado"] else "ok, sem conferencia", "falhou": "FALHOU"}.get(e["estado"],
                                                                                                         e["estado"])
            linhas.append(f"{e['ordem']}. {e['titulo'][:80]} — {marca}" + (f": {e['erro'][:200]}" if e["erro"] else ""))
        if t.get("erro"):
            linhas.append(f"Motivo: {t['erro'][:300]}")
        self._avisar(t["conv_id"], "\n".join(linhas), {"tarefa": tid, "estado": t["estado"]})

    # ------------------------------------------------------------------ texto para o modelo
    def resumo_tarefa(self, t: dict) -> str:
        linhas = [f"Tarefa #{t['id']} — {t['objetivo'][:200]} — estado: {t['estado']} "
                  f"({t['progresso']['concluidas']}/{t['progresso']['total']} etapas)"]
        for e in t["etapas"]:
            linhas.append(f"  {e['ordem']}. [{e['estado']}{', conferida' if e['verificado'] else ''}] {e['titulo'][:100]}"
                          + (f" (nivel {e['nivel']})" if e["nivel"] >= 3 else "")
                          + (f" — {e['resultado'][:300]}" if e["resultado"] else "")
                          + (f" — ERRO: {e['erro'][:200]}" if e["erro"] else ""))
        if t.get("aprovacao") and t["estado"] == "aguardando_autorizacao":
            linhas.append(f"  Esperando a aprovacao #{t['aprovacao']} da pessoa (botao na conversa).")
        return "\n".join(linhas)
