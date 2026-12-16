"""M17 — Cerebro Executor: testes deterministicos (sem modelo, sem internet, sem tocar no Windows real).

O controle do Windows (sessoes de midia, janelas, UI Automation) e substituido por uma ponte falsa: aqui se testa a
LOGICA (autorizacao, escolha da sessao, contexto da midia, conferencia, tarefas, retomada). O uso real esta em
viability/executor_real.py e no relatorio docs/EXECUTOR_M17.md.
"""
from __future__ import annotations

import json
import sys
import time

import pytest

from campanario_nucleo.executor import PrecisaAprovacao, REGISTRO, Falha
from campanario_nucleo.executor import ferramentas, midia, win
from campanario_nucleo.service import Campanario
from test_m17_v4 import Roteiro, _comp


@pytest.fixture()
def ex(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rot = Roteiro()
    c = Campanario(tmp_path / "dados", backend_factory=lambda s: rot)
    c.update_settings({"embed_model": "off", "pdf_engine": "pdfplumber", "motor": "v4", "auto_titles": False,
                       "reflexao": False, "memoria_automatica": False})
    c.rotinas.candidatas_conversa = lambda: []
    yield c, rot
    c.close()


def _conv(camp):
    conv = camp.db.create_conversation()
    camp.participantes.add(conv["id"], "morgana")
    return conv["id"]


def _esperar(fn, tempo=20.0):
    fim = time.monotonic() + tempo
    while time.monotonic() < fim:
        v = fn()
        if v:
            return v
        time.sleep(0.05)
    raise AssertionError("condicao nao atingida")


# ------------------------------------------------------------------ registro e capacidades
def test_sete_capacidades_registradas():
    caps = {k.split(".")[0] for k in REGISTRO}
    assert {"arquivos", "codigo", "computador", "web", "dados", "midia"} <= caps
    nomes = [s["function"]["name"] for s in ferramentas.schemas(True)]
    assert nomes == ["arquivos", "codigo", "computador", "midia", "dados", "execucao", "dossie_web"]
    assert "dossie_web" not in [s["function"]["name"] for s in ferramentas.schemas(False)]


def test_ferramentas_no_motor_v4():
    from campanario_nucleo.v4.motor import FERRAMENTAS
    assert {"arquivos", "codigo", "computador", "midia", "dados", "execucao"} <= set(FERRAMENTAS["tarefa"])
    assert not {"midia", "computador"} & set(FERRAMENTAS["conversa"])  # conversa segue com poucas ferramentas
    assert "midia" in FERRAMENTAS["atualidade"]                            # "fulano esta ao vivo?"


# ------------------------------------------------------------------ arquivos
def test_arquivos_criar_editar_versao_e_sem_sobrescrever(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    r = E.operar(ctx, "arquivos.criar", {"caminho": "notas/a.md", "conteudo": "linha um\n"})
    assert r["ok"] and r["verificado"] and r["nivel"] == 1
    with pytest.raises(Falha):                                   # existe: nunca sobrescreve sem pedido
        E.operar(ctx, "arquivos.criar", {"caminho": "notas/a.md", "conteudo": "outro"})
    r = E.operar(ctx, "arquivos.editar", {"caminho": "notas/a.md", "trocar": "um", "por": "1"})
    assert r["ok"] and r["verificado"] and r["nivel"] == 2
    assert (ctx.area / "notas/a.md").read_text(encoding="utf-8") == "linha 1\n"
    versoes = list((ctx.dados / "versoes").rglob("*"))
    assert any(p.is_file() and p.read_bytes() == b"linha um\n" for p in versoes)
    with pytest.raises(Falha):                                   # trecho ausente nao "edita"
        E.operar(ctx, "arquivos.editar", {"caminho": "notas/a.md", "trocar": "inexistente", "por": "x"})


def test_arquivos_fora_das_pastas_pede_aprovacao_e_nunca_dados_do_campanario(ex, tmp_path):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    fora = tmp_path / "fora" / "x.txt"
    with pytest.raises(PrecisaAprovacao) as e:
        E.operar(ctx, "arquivos.criar", {"caminho": str(fora), "conteudo": "oi"})
    assert e.value.pedido["nivel"] >= 3 and not fora.exists()
    # banco do Campanario: protegido (critico), nunca apagado sem aprovacao
    with pytest.raises(PrecisaAprovacao) as e:
        E.operar(ctx, "arquivos.excluir", {"caminho": str(camp.root / "campanario.sqlite3")})
    assert e.value.pedido["nivel"] == 4


def test_excluir_vai_para_lixeira_e_restaura_com_aprovacao_unica(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    E.operar(ctx, "arquivos.criar", {"caminho": "lixo.txt", "conteudo": "abc"})
    with pytest.raises(PrecisaAprovacao) as e:
        E.operar(ctx, "arquivos.excluir", {"caminho": "lixo.txt"})
    aid = e.value.pedido["id"]
    assert (ctx.area / "lixo.txt").exists()
    E.aut.decidir(aid, True)
    r = E.operar(ctx, "arquivos.excluir", {"caminho": "lixo.txt"})
    assert r["ok"] and not (ctx.area / "lixo.txt").exists() and r["aprovacao"] == aid
    assert E.aut.get(aid)["estado"] == "usada"
    E.operar(ctx, "arquivos.criar", {"caminho": "lixo.txt", "conteudo": "abc"})
    with pytest.raises(PrecisaAprovacao):                        # aprovacao nao vale de novo
        E.operar(ctx, "arquivos.excluir", {"caminho": "lixo.txt"})


def test_aprovacao_vale_so_para_os_mesmos_argumentos(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    for n in ("a.txt", "b.txt"):
        E.operar(ctx, "arquivos.criar", {"caminho": n, "conteudo": n})
    with pytest.raises(PrecisaAprovacao) as e:
        E.operar(ctx, "arquivos.excluir", {"caminho": "a.txt"})
    E.aut.decidir(e.value.pedido["id"], True)
    with pytest.raises(PrecisaAprovacao):
        E.operar(ctx, "arquivos.excluir", {"caminho": "b.txt"})
    assert (ctx.area / "b.txt").exists()


def test_organizar_sem_aplicar_so_mostra_o_plano(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    for n in ("a.pdf", "b.jpg", "c.txt"):
        E.operar(ctx, "arquivos.criar", {"caminho": f"bagunca/{n}", "conteudo": "x"})
    r = E.operar(ctx, "arquivos.organizar", {"pasta": "bagunca"})
    assert r["nivel"] == 0 and (ctx.area / "bagunca/a.pdf").exists()
    r = E.operar(ctx, "arquivos.organizar", {"pasta": "bagunca", "aplicar": True})
    assert r["ok"] and not (ctx.area / "bagunca/a.pdf").exists()


# ------------------------------------------------------------------ codigo
def test_codigo_roda_script_e_mostra_o_erro(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    E.operar(ctx, "arquivos.criar", {"caminho": "p/ok.py", "conteudo": "print(2+3)\n"})
    r = E.operar(ctx, "codigo.rodar_python", {"arquivo": "p/ok.py"})
    assert r["ok"] and "5" in r["resumo"] and r["verificado"]
    E.operar(ctx, "arquivos.criar", {"caminho": "p/erro.py", "conteudo": "x = {}\nprint(x['falta'])\n"})
    r = E.operar(ctx, "codigo.rodar_python", {"arquivo": "p/erro.py"})
    assert not r["ok"] and "KeyError" in r["resumo"]


def test_codigo_comando_livre_sempre_pede_aprovacao(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    with pytest.raises(PrecisaAprovacao) as e:
        E.operar(E.contexto(cid), "codigo.comando", {"comando": "dir"})
    assert e.value.pedido["nivel"] >= 3


def test_codigo_git_push_e_critico(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    with pytest.raises(PrecisaAprovacao) as e:
        E.operar(E.contexto(cid), "codigo.git", {"acao": "push", "pasta": "."})
    assert e.value.pedido["nivel"] == 4


# ------------------------------------------------------------------ dados
def test_dados_perfil_e_exportar(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    csv = "cidade,valor\nA,10\nB,20\nA,10\nC,\nD,1000\n"
    E.operar(ctx, "arquivos.criar", {"caminho": "t.csv", "conteudo": csv})
    r = E.operar(ctx, "dados.perfil", {"arquivo": "t.csv"})
    assert r["ok"] and "duplicad" in r["resumo"].lower() and "ausent" in r["resumo"].lower()
    r = E.operar(ctx, "dados.exportar", {"arquivo": "t.csv", "formato": "xlsx", "filtro": "valor > 15"})
    assert r["ok"] and r["arquivos"]


# ------------------------------------------------------------------ midia (ponte falsa)
class PonteFalsa:
    def __init__(self, sess):
        self.sess = sess
        self.chamadas = []

    def chamar(self, cmd, **kw):
        self.chamadas.append((cmd, kw))
        if cmd == "sessoes":
            return [dict(s) for s in self.sess]
        if cmd == "controlar":
            s = next(x for x in self.sess if x["app"] == kw["app"])
            if kw["acao"] == "pausar":
                s["estado"] = "Paused"
            elif kw["acao"] == "continuar":
                s["estado"] = "Playing"
            elif kw["acao"] == "proxima":
                s["titulo"] = "Faixa seguinte"
            elif kw["acao"] == "posicao":
                s["posicao"] = kw["segundos"]
            return True
        raise AssertionError(cmd)


def _sess(app, estado, titulo, artista="", pos=10.0, dur=200.0):
    return {"app": app, "estado": estado, "titulo": titulo, "artista": artista, "album": "", "posicao": pos,
            "duracao": dur, "atual": False, "pode": {"proxima": True, "anterior": True, "posicao": True}}


SPOT, OPERA = "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", "OperaSoftware.OperaWebBrowser.1751146354"


def test_pausa_age_na_unica_midia_tocando_e_continua_lembra_qual(ex, monkeypatch):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    p = PonteFalsa([_sess(SPOT, "Playing", "One More Time", "Daft Punk"), _sess(OPERA, "Paused", "Video X")])
    monkeypatch.setattr(win, "PONTE", p)
    ctx = E.contexto(cid)
    r = E.operar(ctx, "midia.controlar", {"acao": "pausar"})
    assert r["ok"] and r["verificado"] and p.sess[0]["estado"] == "Paused" and r["nivel"] == 2
    r = E.operar(ctx, "midia.controlar", {"acao": "continuar"})        # duas pausadas: volta a ultima controlada
    assert r["ok"] and p.sess[0]["estado"] == "Playing" and p.sess[1]["estado"] == "Paused"
    r = E.operar(ctx, "midia.controlar", {"acao": "proxima"})
    assert r["ok"] and "Faixa seguinte" in r["resumo"]
    r = E.operar(ctx, "midia.controlar", {"acao": "voltar", "segundos": 5})
    assert p.sess[0]["posicao"] == 5


def test_duas_midias_tocando_pergunta_qual(ex, monkeypatch):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    p = PonteFalsa([_sess(SPOT, "Playing", "Musica"), _sess(OPERA, "Playing", "Video")])
    monkeypatch.setattr(win, "PONTE", p)
    with pytest.raises(Falha, match="mais de uma"):
        E.operar(E.contexto(cid), "midia.controlar", {"acao": "pausar"})
    r = E.operar(E.contexto(cid), "midia.controlar", {"acao": "pausar", "alvo": "youtube"})
    assert r["ok"] and p.sess[1]["estado"] == "Paused" and p.sess[0]["estado"] == "Playing"


def test_pausa_sem_efeito_nao_e_dita_como_feita(ex, monkeypatch):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    p = PonteFalsa([_sess(SPOT, "Playing", "Musica")])
    p.chamar_orig = p.chamar
    monkeypatch.setattr(p, "chamar", lambda cmd, **kw: True if cmd == "controlar" else p.chamar_orig(cmd, **kw))
    monkeypatch.setattr(win, "PONTE", p)
    monkeypatch.setattr(midia, "esperar_sessao", lambda cond, tempo=0: next((s for s in midia.sessoes() if cond(s)), None))
    r = E.operar(E.contexto(cid), "midia.controlar", {"acao": "pausar"})
    assert not r["ok"] and not r["verificado"]
    assert "NAO CONFERIDO" in ferramentas.texto_resultado(r)


def test_youtube_sem_internet_abre_a_busca_e_diz_que_nao_conferiu(ex, monkeypatch):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    abertos = []
    monkeypatch.setattr(win, "abrir", lambda alvo: abertos.append(alvo))
    r = E.operar(E.contexto(cid), "midia.tocar", {"servico": "youtube", "busca": "gameplay cellbit"})
    assert abertos and "youtube.com/results" in abertos[0] and not r["verificado"]
    assert "internet" in r["resumo"]


def test_live_sem_internet_falha_honestamente(ex):
    camp, _ = ex
    cid = _conv(camp)
    with pytest.raises(Falha, match="internet"):
        camp.executor.operar(camp.executor.contexto(cid), "midia.live", {"nome": "Cellbit"})


def test_resultados_spotify_le_a_estrutura_da_busca(monkeypatch):
    els = [{"tipo": "DataGrid", "nome": "Search results"},
           {"tipo": "Hyperlink", "nome": "One More Time"}, {"tipo": "Hyperlink", "nome": "Daft Punk"},
           {"tipo": "Button", "nome": "Mais opções para One More Time"}, {"tipo": "Button", "nome": "Play"},
           {"tipo": "Button", "nome": "Tocar Digital Love"}, {"tipo": "Hyperlink", "nome": "Digital Love"},
           {"tipo": "Hyperlink", "nome": "Daft Punk"}, {"tipo": "Button", "nome": "Mais opções para Digital Love"},
           {"tipo": "Button", "nome": "Tocar Aerodynamic"}, {"tipo": "Hyperlink", "nome": "Aerodynamic"},
           {"tipo": "Hyperlink", "nome": "Daft Punk"}]
    monkeypatch.setattr(win, "PONTE", type("P", (), {"chamar": lambda self, cmd, **kw: els})())
    principal, musicas, _ = midia.resultados_spotify(1, tempo=1)
    assert principal["titulo"] == "One More Time" and principal["artistas"] == ["Daft Punk"]
    assert [m["titulo"] for m in musicas] == ["Digital Love", "Aerodynamic"]
    assert musicas[0]["artistas"] == ["Daft Punk"]


# ------------------------------------------------------------------ tarefas
def test_tarefa_varias_etapas_em_segundo_plano_com_conferencia(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    t = E.criar_tarefa(ctx, "preparar relatorio", [
        {"titulo": "criar dados", "operacao": "arquivos.criar", "args": {"caminho": "r/d.csv", "conteudo": "a,b\n1,2\n"}},
        {"titulo": "perfil", "operacao": "dados.perfil", "args": {"arquivo": "r/d.csv"}, "depende": [1]},
        {"titulo": "relatorio", "operacao": "arquivos.documento",
         "args": {"caminho": "r/rel.md", "conteudo": "# Relatorio\nok"}, "depende": [2]}])
    t = _esperar(lambda: (x := E.tarefa(t["id"]))["estado"] not in ("em_execucao", "planejada") and x)
    assert t["estado"] in ("concluida", "concluida_com_ressalvas"), t
    assert t["progresso"]["concluidas"] == 3
    _esperar(lambda: any("Tarefa #" in m["content"] and m["author"] == "sistema" for m in camp.db.messages(cid)))


def test_tarefa_para_na_etapa_sensivel_e_continua_depois_da_aprovacao(ex, tmp_path):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    fora = tmp_path / "fora" / "saida.txt"
    t = E.criar_tarefa(ctx, "gravar fora", [
        {"titulo": "local", "operacao": "arquivos.criar", "args": {"caminho": "x.txt", "conteudo": "1"}},
        {"titulo": "fora", "operacao": "arquivos.criar", "args": {"caminho": str(fora), "conteudo": "2"}, "depende": [1]}])
    t = _esperar(lambda: (x := E.tarefa(t["id"]))["estado"] == "aguardando_autorizacao" and x)
    assert not fora.exists() and t["aprovacao"]
    E.aut.decidir(t["aprovacao"], True)
    E.executar_aprovada(t["aprovacao"])
    t = _esperar(lambda: (x := E.tarefa(t["id"]))["estado"] not in ("em_execucao", "aguardando_autorizacao") and x)
    assert t["estado"].startswith("concluida") and fora.read_text() == "2"


def test_cancelar_encerra_o_processo_em_curso(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    E.operar(ctx, "arquivos.criar", {"caminho": "longo.py", "conteudo": "import time\ntime.sleep(60)\n"})
    t = E.criar_tarefa(ctx, "demorado", [{"titulo": "dorme", "operacao": "codigo.rodar_python",
                                          "args": {"arquivo": "longo.py"}}])
    _esperar(lambda: E.tarefa(t["id"])["etapas"][0]["estado"] == "em_execucao")
    time.sleep(0.5)
    t0 = time.monotonic()
    t = E.cancelar(t["id"])
    assert t["estado"] == "cancelada" and time.monotonic() - t0 < 10
    assert t["etapas"][0]["estado"] == "cancelada"


def test_reinicio_marca_interrompida_e_etapa_nao_idempotente_fica_incerta(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    t = E.criar_tarefa(ctx, "x", [{"titulo": "rodar", "operacao": "codigo.rodar_python", "args": {"arquivo": "a.py"}},
                                  {"titulo": "ler", "operacao": "arquivos.listar", "args": {}}], iniciar=False)
    # simula o Campanario fechado no meio da etapa 1
    E.db.execute("UPDATE exec_tarefas SET estado='em_execucao' WHERE id=?", (t["id"],))
    E.db.execute("UPDATE exec_etapas SET estado='em_execucao' WHERE tarefa=? AND ordem=1", (t["id"],))
    E.db.commit()
    E.recuperar()
    t = E.tarefa(t["id"])
    assert t["estado"] == "interrompida" and t["etapas"][0]["estado"] == "incerta"
    with pytest.raises(Falha, match="duplicar"):
        E.retomar(t["id"])


def test_persistencia_sobrevive_a_novo_executor(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    t = E.criar_tarefa(E.contexto(cid), "persistir", [{"titulo": "l", "operacao": "arquivos.listar", "args": {}}],
                       iniciar=False)
    from campanario_nucleo.executor import Executor
    E2 = Executor(camp)
    assert E2.tarefa(t["id"])["objetivo"] == "persistir"


# ------------------------------------------------------------------ integracao com o laco (V4)
def test_ferramenta_pelo_laco_v4_e_aprovacao_no_meta(ex):
    camp, rot = ex
    cid = _conv(camp)
    rot.estruturadas = [_comp(("tarefa",))]
    rot.respostas = [[("arquivos", {"acao": "criar", "caminho": "oi.md", "conteudo": "ola"})],
                     [("arquivos", {"acao": "excluir", "caminho": "oi.md"})],
                     "Criei oi.md. Para excluir preciso da sua aprovacao."]
    out = camp.motor_v4.send(cid, "cria oi.md e depois apaga", lambda *a: None)
    assert out["meta"]["status"] == "ok"
    passos = [s for s in out["meta"]["steps"] if s.get("type") == "tool"]
    assert "CONFERIDO" in passos[0]["output"] and "AGUARDANDO APROVACAO" in passos[1]["output"]
    assert out["meta"]["v4"]["execucao"]["aprovacoes"]
    assert (camp.executor.contexto(cid).area / "oi.md").exists()


def test_rotas_da_api(ex):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from campanario_nucleo.web import API_VERSION, create_router
    camp, _ = ex
    assert API_VERSION >= 21
    cid = _conv(camp)
    E = camp.executor
    with pytest.raises(PrecisaAprovacao) as e:
        E.operar(E.contexto(cid), "codigo.comando", {"comando": "echo oi"})
    app = FastAPI()
    app.include_router(create_router(camp))
    cl = TestClient(app)
    d = cl.get(f"/api/execucao?conv_id={cid}").json()
    assert d["aprovacoes"][0]["id"] == e.value.pedido["id"]
    r = cl.post(f"/api/execucao/aprovacoes/{e.value.pedido['id']}", json={"aprovar": False})
    assert r.json()["estado"] == "negada"
    assert cl.post(f"/api/execucao/aprovacoes/{e.value.pedido['id']}", json={"aprovar": True}).status_code == 409


def test_etapa_por_instrucao_e_um_turno_v4_com_os_resultados_anteriores(ex):
    camp, rot = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    rot.estruturadas = [_comp(("tarefa",))]
    rot.respostas = [[("arquivos", {"acao": "ler", "caminho": "base.txt"})], "O arquivo diz 42."]
    t = E.criar_tarefa(ctx, "ler e resumir", [
        {"titulo": "criar", "operacao": "arquivos.criar", "args": {"caminho": "base.txt", "conteudo": "valor 42"}},
        {"titulo": "resumir", "instrucao": "Leia base.txt e diga o valor.", "depende": [1]}])
    t = _esperar(lambda: (x := E.tarefa(t["id"]))["estado"] not in ("em_execucao", "planejada") and x)
    assert t["estado"] == "concluida", t
    e2 = t["etapas"][1]
    assert "42" in e2["resultado"] and e2["verificado"] and "arquivos" in e2["verificacao"]
    pedido = [m for m in camp.db.messages(cid) if m["role"] == "user"]
    assert pedido and pedido[0]["author"] == "sistema" and "Tarefa #" in pedido[0]["content"]


# ------------------------------------------------------------------ correcoes da validacao real (16/12)
def test_digitar_em_janela_de_outro_programa_pede_aprovacao_e_mostra_o_titulo(ex, monkeypatch):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    j = {"hwnd": 77, "titulo": "* PROMPT genially.txt - Bloco de notas", "processo": "Notepad.exe", "pid": 1,
         "frente": True, "minimizada": False}
    monkeypatch.setattr(win, "achar_janela", lambda ref: j)
    digitado = []
    monkeypatch.setattr(win, "digitar", lambda t: digitado.append(t))
    with pytest.raises(PrecisaAprovacao) as e:
        E.operar(E.contexto(cid), "computador.digitar", {"janela": "Bloco de notas", "texto": "oi"})
    assert e.value.pedido["nivel"] == 3 and "PROMPT genially" in e.value.pedido["explicacao"] and not digitado
    with pytest.raises(PrecisaAprovacao):
        E.operar(E.contexto(cid), "computador.teclas", {"janela": "Bloco de notas", "combinacao": "ctrl+s"})


def test_digitar_na_janela_de_arquivo_do_campanario_nao_pede_aprovacao(ex, monkeypatch):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    E.operar(ctx, "arquivos.criar", {"caminho": "poema.txt", "conteudo": ""})
    j = {"hwnd": 88, "titulo": "poema.txt - Bloco de notas", "processo": "Notepad.exe", "pid": 1, "frente": True,
         "minimizada": False}
    E.estado_set("janelas_proprias", {"88": str(ctx.area / "poema.txt")})
    monkeypatch.setattr(win, "achar_janela", lambda ref: j)
    monkeypatch.setattr(win, "focar", lambda h: True)
    monkeypatch.setattr(win, "janelas", lambda: [j])
    digitado = []
    monkeypatch.setattr(win, "digitar", lambda t: digitado.append(t))
    r = E.operar(ctx, "computador.digitar", {"janela": "poema", "texto": "verso"})
    assert r["nivel"] == 2 and digitado == ["verso"]


def test_spotify_nao_toca_resultado_da_busca_anterior(monkeypatch):
    velhos = [{"tipo": "DataGrid", "nome": "Search results"}, {"tipo": "Hyperlink", "nome": "Around the World"},
              {"tipo": "Hyperlink", "nome": "Daft Punk"}, {"tipo": "Button", "nome": "Play"},
              {"tipo": "Button", "nome": "Tocar Around the World"}, {"tipo": "Hyperlink", "nome": "Around the World"},
              {"tipo": "Hyperlink", "nome": "Daft Punk"}]
    monkeypatch.setattr(win, "PONTE", type("P", (), {"chamar": lambda self, cmd, **kw: velhos})())
    antes = midia._assinatura(velhos)
    principal, musicas, _ = midia.resultados_spotify(1, tempo=1.2, busca="Get Lucky", antes=antes)
    assert principal is None and musicas == []


def test_live_confere_o_nome_exibido_nao_o_endereco(ex, monkeypatch):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    monkeypatch.setattr(midia, "_twitch", lambda c, h: None)
    monkeypatch.setattr(midia, "_youtube_canal", lambda c, h: {"plataforma": "youtube", "canal": h, "nome": "Ellen Sagi",
                                                               "ao_vivo": True, "url": "https://www.youtube.com/@cellbit"})
    abertos = []
    monkeypatch.setattr(win, "abrir", lambda u: abertos.append(u))
    from campanario_nucleo import web_acesso
    monkeypatch.setattr(web_acesso, "search", lambda *a, **k: [])
    r = E.operar(E.contexto(cid, web={"provider": "duckduckgo"}), "midia.live", {"nome": "Cellbit"})
    assert not r["ok"] and "Ellen Sagi" in r["resumo"] and not abertos


def test_proxima_com_repetir_uma_faixa_explica_e_nao_finge(ex, monkeypatch):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    p = PonteFalsa([_sess(SPOT, "Playing", "Around the World")])
    orig = p.chamar
    monkeypatch.setattr(p, "chamar", lambda cmd, **kw: True if (cmd, kw.get("acao")) == ("controlar", "proxima")
                        else orig(cmd, **kw))
    monkeypatch.setattr(win, "PONTE", p)
    monkeypatch.setattr(midia, "esperar_sessao", lambda cond, tempo=0: next((s for s in midia.sessoes() if cond(s)), None))
    monkeypatch.setattr(midia, "_repeticao", lambda: {"nome": "Repetir uma faixa", "marcado": "On", "tipo": "CheckBox",
                                                      "hwnd": 1})
    r = E.operar(E.contexto(cid), "midia.controlar", {"acao": "proxima"})
    assert not r["ok"] and "Repetir uma faixa" in r["resumo"] and r["dados"]["repetir_uma"]


# ------------------------------------------------------------------ acao sem ferramenta (uso real com o 9b, 16/12)
def test_acao_pedida_sem_ferramenta_vai_para_a_correcao_e_rastro_inventado_sai(ex, monkeypatch):
    camp, rot = ex
    cid = _conv(camp)
    p = PonteFalsa([_sess(SPOT, "Playing", "Get Lucky")])
    monkeypatch.setattr(win, "PONTE", p)
    rot.estruturadas = [_comp(("tarefa",))]
    falso = ("Pausado.\n\n*(midia {\"acao\": \"controlar\"} -> [midia.controlar — ok; nivel 2; 0.01 s] "
             "Spotify: pausado)*")
    rot.respostas = [falso, [("midia", {"acao": "controlar", "acao_midia": "pausar"})], "Pausei o Spotify."]
    out = camp.motor_v4.send(cid, "pausa", lambda *a: None)
    v4 = out["meta"]["v4"]
    assert p.sess[0]["estado"] == "Paused"                         # a correcao chamou a ferramenta de verdade
    assert "rastro_inventado" in v4["correcao"]["problemas_antes"]
    assert "acao_nao_executada" in v4["correcao"]["problemas_antes"]
    assert "[midia.controlar" not in out["content"]


def test_rastro_do_executor_nunca_fica_no_texto(ex, monkeypatch):
    from campanario_nucleo.v4 import verificacao
    txt, fora = verificacao.sem_rastros("Feito.\n*(x -> [midia.controlar — ok; nivel 2; 0.5 s] pausado)*\nAbraco")
    assert txt == "Feito.\nAbraco" and fora
    probs = verificacao.acoes("ok [arquivos.criar — ok; nivel 1; 0.0 s]", [{"type": "tool", "name": "arquivos"}],
                              ["tarefa"])
    assert probs == []                                            # ferramenta chamada: nao e invencao


def test_registro_do_historico_descreve_o_resultado_do_executor():
    from campanario_nucleo.service import registro_de_fontes
    meta = {"steps": [{"type": "tool", "name": "midia", "args": {"acao": "controlar"},
                       "output": "[midia.controlar — ok; nivel 2; 0.5 s]\npausado: Spotify\n[CONFERIDO: sessao]"}]}
    r = registro_de_fontes(meta, "Pausei.")
    assert "feito e conferido: pausado: Spotify" in r and "— ok; nivel" not in r


def test_chamada_escrita_como_texto_e_detectada_e_sai_do_texto():
    from campanario_nucleo.v4 import verificacao
    resp = 'Pausado!\n(midia {"acao": "controlar", "acao_midia": "pausar"})'
    probs = verificacao.acoes(resp, [], ["tarefa"])
    assert {p["tipo"] for p in probs} == {"rastro_inventado", "acao_nao_executada"}
    assert verificacao.sem_rastros(resp)[0] == "Pausado!"


def test_acao_sem_ferramenta_depois_da_correcao_avisa_que_nada_foi_feito(ex, monkeypatch):
    from campanario_nucleo.v4.motor import AVISO_SEM_ACAO
    camp, rot = ex
    cid = _conv(camp)
    monkeypatch.setattr(win, "PONTE", PonteFalsa([_sess(SPOT, "Playing", "Get Lucky")]))
    rot.estruturadas = [_comp(("tarefa",))]
    rot.respostas = ["Pausado!", "Pausado sim!"]
    out = camp.motor_v4.send(cid, "pausa", lambda *a: None)
    assert out["content"].endswith(AVISO_SEM_ACAO) and out["meta"]["v4"]["acao_nao_executada"]


def test_registro_do_executor_sem_json_da_chamada():
    from campanario_nucleo.service import registro_de_fontes
    meta = {"steps": [{"type": "tool", "name": "midia", "args": {"acao": "controlar", "acao_midia": "pausar"},
                       "output": "[midia.controlar — ok; nivel 2; 0.5 s]\npausado: Spotify\n[CONFERIDO: sessao]"}]}
    r = registro_de_fontes(meta, "Pausei.")
    assert "midia (controlar, pausar)" in r and "{" not in r


# ------------------------------------------------------------------ M17 finalizacao (diagnostico com o 9b, 16/12)
def test_historico_leva_as_chamadas_reais_do_executor(ex, monkeypatch):
    camp, rot = ex
    cid = _conv(camp)
    p = PonteFalsa([_sess(SPOT, "Playing", "Get Lucky")])
    monkeypatch.setattr(win, "PONTE", p)
    rot.estruturadas = [_comp(("tarefa",)), {}, _comp(("tarefa",))]
    rot.respostas = [[("midia", {"acao": "controlar", "acao_midia": "pausar"})], "Pausei.",
                     [("midia", {"acao": "controlar", "acao_midia": "continuar"})], "Voltou."]
    camp.motor_v4.send(cid, "pausa", lambda *a: None)
    rot.chamadas.clear()
    camp.motor_v4.send(cid, "continua", lambda *a: None)
    laco = next(c for c in rot.chamadas if c["tools"])
    msgs = laco["messages"]
    i = next(k for k, m in enumerate(msgs) if m.get("tool_calls"))
    assert msgs[i]["tool_calls"][0]["function"]["name"] == "midia"
    assert msgs[i + 1]["role"] == "tool" and "pausado" in msgs[i + 1]["content"]
    assert msgs[i + 2] == {"role": "assistant", "content": msgs[i + 2]["content"]} and "Pausei" in msgs[i + 2]["content"]


def test_falha_do_executor_aparece_com_o_estado_real():
    from campanario_nucleo.v4 import verificacao
    passos = [{"type": "tool", "name": "midia", "error": True,
               "output": "ERRO: ha mais de uma midia tocando; diga qual: Spotify: X [tocando]; navegador: Y [tocando]"}]
    nota = verificacao.estado_real_do_executor(passos)
    assert "nao foi feito: ha mais de uma midia tocando" in nota
    ok_depois = passos + [{"type": "tool", "name": "midia", "output": "[midia.controlar — ok; nivel 2; 0.5 s]\npausado"}]
    assert verificacao.estado_real_do_executor(ok_depois) == ""            # a ultima tentativa deu certo
    apr = [{"type": "tool", "name": "arquivos", "output": "[AGUARDANDO APROVACAO #3 — nada foi feito] Exclui..."}]
    assert "aguardando a sua aprovacao" in verificacao.estado_real_do_executor(apr)


def test_duas_midias_tocando_o_contexto_resolve_pela_ultima_controlada(ex, monkeypatch):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    p = PonteFalsa([_sess(SPOT, "Playing", "Get Lucky"), _sess(OPERA, "Playing", "Video da pessoa")])
    monkeypatch.setattr(win, "PONTE", p)
    with pytest.raises(Falha):                                 # sem contexto: pergunta qual
        E.operar(E.contexto(cid), "midia.controlar", {"acao": "pausar"})
    E.estado_set("midia", {"app": SPOT, "servico": "spotify"})
    r = E.operar(E.contexto(cid), "midia.controlar", {"acao": "pausar"})
    assert r["ok"] and p.sess[0]["estado"] == "Paused" and p.sess[1]["estado"] == "Playing"


def test_retomar_limpa_o_motivo_da_parada_anterior(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    t = E.criar_tarefa(ctx, "duas leituras", [{"titulo": "lista", "operacao": "arquivos.listar", "args": {"caminho": "."}}],
                       iniciar=False)
    E._mudar(t["id"], "interrompida", erro="o Campanario foi fechado durante a execucao")
    E.retomar(t["id"])
    _esperar(lambda: E.tarefa(t["id"])["estado"].startswith("concluida"))
    assert E.tarefa(t["id"])["erro"] == ""
    fim = [m for m in camp.db.messages(cid) if m["role"] == "assistant"]
    assert fim and "Motivo" not in fim[-1]["content"]


def test_cancelar_avisa_na_conversa(ex):
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    t = E.criar_tarefa(E.contexto(cid), "cancelar", [{"titulo": "lista", "operacao": "arquivos.listar",
                                                      "args": {"caminho": "."}}], iniciar=False)
    E.cancelar(t["id"])
    ult = [m for m in camp.db.messages(cid) if m["role"] == "assistant"][-1]
    assert "cancelada" in ult["content"] and ult["author"] == "sistema"


def test_estado_factual_das_operacoes_vem_do_banco(ex):
    """Concluida (conferida), pendente, recusada e falha: o texto e do sistema, lido das tabelas do executor."""
    from campanario_nucleo.executor import estado
    camp, _ = ex
    cid = _conv(camp)
    E = camp.executor
    ctx = E.contexto(cid)
    assert estado.operacoes(camp.db.db, cid) == []                     # conversa sem operacoes
    E.operar(ctx, "arquivos.criar", {"caminho": "a.md", "conteudo": "x"})
    ops = estado.operacoes(camp.db.db, cid)
    assert ops[0]["estado"] == "concluida" and "a.md" in ops[0]["texto"] and "feita e conferida" in ops[0]["texto"]
    with pytest.raises(PrecisaAprovacao) as e:
        E.operar(ctx, "arquivos.excluir", {"caminho": "a.md"})
    ops = estado.operacoes(camp.db.db, cid)
    assert ops[0]["estado"] == "pendente" and "Ainda não foi feita" in ops[0]["texto"]
    E.aut.decidir(e.value.pedido["id"], False)
    ops = estado.operacoes(camp.db.db, cid)
    assert ops[0]["estado"] == "recusada" and "Não foi executada" in ops[0]["texto"]
    assert (ctx.area / "a.md").exists()
    with pytest.raises(Falha):
        E.operar(ctx, "arquivos.editar", {"caminho": "nao_existe.md", "conteudo": "y"})
    ops = estado.operacoes(camp.db.db, cid)
    assert ops[0]["estado"] == "falhou" and "nao_existe.md" in ops[0]["texto"], ops
    assert len(ops) == 3 and estado.operacoes(camp.db.db, _conv(camp)) == []   # outra conversa: nada


def _comp_ops(camp, cid, texto, sobre):
    """Compreensao simulada: o campo sobre_operacoes vem do 'modelo'; o resto e o fluxo real do motor."""
    import json
    from campanario_nucleo.llm import Reply
    m = camp.motor_v4
    chamadas = {}

    class Aux:
        def chat(self, msgs, cancel=None, formato=None, **k):
            chamadas["entrada"], chamadas["schema"] = msgs[-1]["content"], formato
            d = {"pergunta_autonoma": texto, "estrategias": ["conversa"], "consultas": [], "documentos": [],
                 "papeis": [], "destinatarios": [], "somente": False, "debate": False, "fonte_pedida": "",
                 "continua_pesquisa": False, "fontes": [], "assunto_novo": False, "sobre_operacoes": sobre}
            return Reply(content=json.dumps(d))
    m.aux = lambda: Aux()
    return m.compreender(camp.db.conversation(cid), texto, [], None), chamadas


def test_compreensao_so_ganha_o_campo_quando_ha_operacoes(ex):
    camp, _ = ex
    cid = _conv(camp)
    c, ch = _comp_ops(camp, cid, "oi, tudo bem?", True)
    assert "sobre_operacoes" not in ch["schema"]["properties"] and not c.sobre_operacoes and c.operacoes == []
    E = camp.executor
    ctx = E.contexto(cid)
    E.operar(ctx, "arquivos.criar", {"caminho": "notas.md", "conteudo": "x"})
    with pytest.raises(PrecisaAprovacao):
        E.operar(ctx, "arquivos.excluir", {"caminho": "notas.md"})
    c, ch = _comp_ops(camp, cid, "valeu, tudo certo?", True)
    assert "sobre_operacoes" in ch["schema"]["properties"] and "arquivos.excluir notas.md" in ch["entrada"]
    assert c.sobre_operacoes and c.operacoes[0]["estado"] == "pendente"
    c, _ = _comp_ops(camp, cid, "me conta uma curiosidade sobre corujas", False)
    assert not c.sobre_operacoes                                          # conversa comum: nada muda


def test_registro_copiado_pelo_modelo_sai_antes_da_nota_verdadeira():
    from campanario_nucleo.v4 import verificacao
    t = "Ainda nao.\n\n_(Registro do sistema: a aprovacao #1 (x) continua esperando; nada foi feito.)_\n\nMais algo."
    assert verificacao.sem_registro_do_executor(t) == "Ainda nao.\n\nMais algo."
    assert verificacao.sem_registro_do_executor("Ok.\n_(Registro do sistema: y)_") == "Ok."


def _laco(rot):
    """Mensagens da ultima chamada do laco (sem formato estruturado)."""
    return [ch for ch in rot.chamadas if ch["formato"] is None][-1]["messages"]


def test_estado_entra_como_consulta_do_sistema_sem_depender_da_compreensao(ex):
    """M17 §36.3: 'tudo certo?' logo depois do pedido de exclusao (compreensao NAO ligou a mensagem a operacao):
    o estado entra pelo criterio de tempo, como consulta ao registro; mensagem sem mudanca nao recebe nada."""
    camp, rot = ex
    cid = _conv(camp)
    (camp.executor.contexto(cid).area / "a.md").write_text("x", encoding="utf-8")
    rot.estruturadas = [_comp(("tarefa",))]
    rot.respostas = [[("arquivos", {"acao": "excluir", "caminho": "a.md"})], "Preciso da sua aprovacao."]
    camp.motor_v4.send(cid, "apaga o a.md", lambda *a: None)
    rot.estruturadas = [_comp()]                      # pendente, pergunta indireta, compreensao sem o vinculo
    rot.respostas = ["Tudo certo!"]
    out = camp.motor_v4.send(cid, "valeu, tudo certo?", lambda *a: None)
    msgs = _laco(rot)
    assert msgs[-1]["role"] == "tool" and "esperando a sua aprovação" in msgs[-1]["content"]
    assert msgs[-2]["tool_calls"][0]["function"]["name"] == "estado_das_operacoes"
    assert out["meta"]["v4"]["estado_operacoes"][0]["estado"] == "pendente"      # quadro do sistema para a pessoa
    rot.estruturadas = [_comp()]                      # nada mudou desde a mensagem anterior: conversa intacta
    rot.respostas = ["Corujas giram a cabeca."]
    out = camp.motor_v4.send(cid, "me conta de corujas", lambda *a: None)
    assert _laco(rot)[-1]["role"] == "user" and "estado_operacoes" not in out["meta"]["v4"]
    a = camp.executor.aut.listar(cid, "pendente")[0]
    camp.executor.aut.decidir(a["id"], False)         # recusada: o turno seguinte recebe o novo estado
    rot.estruturadas = [_comp()]
    rot.respostas = ["Nao apaguei."]
    camp.motor_v4.send(cid, "e ai?", lambda *a: None)
    assert "foi recusada. Não foi executada" in _laco(rot)[-1]["content"]


def test_pergunta_ligada_pela_compreensao_recebe_estado_de_falha(ex):
    camp, rot = ex
    cid = _conv(camp)
    E = camp.executor
    with pytest.raises(Falha):
        E.operar(E.contexto(cid), "arquivos.editar", {"caminho": "nao_existe.md", "conteudo": "y"})
    camp.db.add_message(cid, "user", "antes")         # a falha e anterior a mensagem anterior: so o vinculo traz
    rot.estruturadas = [dict(_comp(), sobre_operacoes=True)]
    rot.respostas = ["Falhou."]
    out = camp.motor_v4.send(cid, "deu certo aquilo?", lambda *a: None)
    assert "falhou" in _laco(rot)[-1]["content"] and out["meta"]["v4"]["estado_operacoes"][0]["estado"] == "falhou"
