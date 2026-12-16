"""Rotinas e tarefas (sessao 15).

DETERMINISTICOS: persistencia, condicoes (janela, uma vez por dia, dias), agenda no fuso, execucoes perdidas,
permissao de internet por rotina, sem duplicidade, estados de tarefa (agente nao conclui).
SIMULADOS (Ollama falso): deteccao pelo modelo e apresentacao pelos agentes. Nao provam a qualidade do briefing."""
from __future__ import annotations

import datetime as dt
import json

import pytest

from test_nucleo import FakeOllama, _collect, camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.rotinas import BOM_DIA


def _ts(h, m=0, dia=3):
    return dt.datetime(2026, 12, dia, h, m, tzinfo=dt.timezone.utc).timestamp()


@pytest.fixture()
def rot(camp):
    camp.update_settings({"fuso": "UTC"})
    camp.rotinas.agora = lambda: _ts(8)
    return camp.rotinas


def test_bom_dia_semeado_uma_vez_e_editavel(camp, rot):
    rot.semear()
    rot.semear()
    rs = [r for r in rot.list() if r["padrao"] == "bom_dia"]
    assert len(rs) == 1 and rs[0]["nome"] == "Bom dia" and not rs[0]["internet"]
    r = rot.atualizar(rs[0]["id"], {"condicoes": {"janela": ["06:00", "10:00"], "uma_vez_por_dia": True}})
    assert r["condicoes"]["janela"] == ["06:00", "10:00"]
    rot.apagar(r["id"])
    rot.semear()                                     # apagada pela pessoa: nao volta sozinha
    assert not [x for x in rot.list() if x["padrao"] == "bom_dia"]


def test_validacao(rot):
    with pytest.raises(ValueError):
        rot.criar({"nome": "x", "acoes": [{"tipo": "formatar_disco"}]})
    with pytest.raises(ValueError):
        rot.criar({"nome": "x", "acoes": [{"tipo": "data_hora"}], "gatilhos": [{"tipo": "horario", "hora": "25:00"}]})
    with pytest.raises(ValueError):
        rot.criar({"nome": "", "acoes": [{"tipo": "data_hora"}]})


def test_condicoes_janela_dias_e_uma_vez_por_dia(camp, rot):
    r = rot.criar({**BOM_DIA, "agentes": ["morgana"]})
    assert rot.condicoes_ok(r) == (True, "")
    rot.agora = lambda: _ts(12)
    assert rot.condicoes_ok(r)[1] == "fora da janela"
    rot.agora = lambda: _ts(8)
    rot.executar(r["id"], apresentar=False)
    assert rot.condicoes_ok(rot.get(r["id"]))[1] == "ja rodou hoje"
    rot.agora = lambda: _ts(8, dia=4)                 # dia seguinte
    assert rot.condicoes_ok(rot.get(r["id"]))[0]
    r2 = rot.criar({"nome": "So segunda", "acoes": [{"tipo": "data_hora"}], "condicoes": {"dias": [0]}})
    assert rot.condicoes_ok(r2)[1] == "fora dos dias"   # 04/12/2026 e sexta


def test_internet_por_rotina_e_falhas_registradas(camp, rot, monkeypatch):
    from campanario_nucleo import atualidades
    monkeypatch.setattr(atualidades, "clima", lambda local, **k: f"CLIMA REAL DE {local}")
    r = rot.criar({"nome": "Manha", "acoes": [{"tipo": "data_hora"}, {"tipo": "clima", "local": "Recife"},
                                              {"tipo": "noticias"}]})
    out = rot.executar(r["id"], apresentar=False)
    assert out["status"] == "parcial" and out["passos"][0]["ok"]
    assert "nao autorizado" in out["passos"][1]["erro"] and "nao autorizado" in out["passos"][2]["erro"]
    assert camp.settings.internet_default is False          # a global nao mudou
    rot.atualizar(r["id"], {}, internet_autorizada=True)
    monkeypatch.setattr(atualidades, "noticias", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sem rede")))
    out = rot.executar(r["id"], apresentar=False)
    assert out["passos"][1]["saida"] == "CLIMA REAL DE Recife" and "sem rede" in out["passos"][2]["erro"]
    assert out["status"] == "parcial"
    ex = rot.execucoes(r["id"])
    assert [e["status"] for e in ex] == ["parcial", "parcial"] and ex[0]["passos"][1]["ok"]
    ctx = rot.contexto(rot.get(r["id"]), out["passos"])
    assert "Nao obtido: Notícias" in ctx and "sem inventar" in ctx and "nenhum dado de Notícias" in ctx


def test_sem_duplicidade(camp, rot):
    r = rot.criar({"nome": "x", "acoes": [{"tipo": "data_hora"}]})
    rot.executando[r["id"]] = {"execucao": 0, "nome": "x", "passo": "", "cancel": None, "conv_id": None}
    with pytest.raises(RuntimeError):
        rot.executar(r["id"], apresentar=False)
    assert rot.condicoes_ok(rot.get(r["id"]))[1] == "ja em execucao"


def test_agenda_no_fuso_e_execucao_perdida(camp, rot, monkeypatch):
    disparos = []
    monkeypatch.setattr(rot, "_rodar_seguro", lambda rid, g: disparos.append((rid, g)))
    r = rot.criar({"nome": "Cafe", "acoes": [{"tipo": "data_hora"}],
                   "gatilhos": [{"tipo": "horario", "hora": "09:30", "dias": []}], "perdidas": "ignorar"})
    assert rot.get(r["id"])["proxima_execucao"] == _ts(9, 30)
    rot.agora = lambda: _ts(9, 31)
    rot.tick()
    import time
    time.sleep(0.1)
    assert disparos == [(r["id"], "horario")]
    # aplicativo fechado ate as 15h: com 'ignorar', registra perdida e reagenda para amanha
    rot.agora = lambda: _ts(8)
    rot.reagendar(r["id"])
    rot.agora = lambda: _ts(15)
    rot.tick()
    assert rot.execucoes(r["id"])[0]["status"] == "perdida"
    assert rot.get(r["id"])["proxima_execucao"] == _ts(9, 30, dia=4)
    # com 'executar_ao_abrir', roda uma vez no mesmo dia
    rot.atualizar(r["id"], {"perdidas": "executar_ao_abrir"})
    rot.agora = lambda: _ts(8, dia=4)
    rot.reagendar(r["id"])
    rot.agora = lambda: _ts(15, dia=4)
    rot.tick()
    time.sleep(0.1)
    assert disparos[-1] == (r["id"], "horario (execucao perdida, feita ao abrir)")


def test_deteccao_pelo_modelo_e_apresentacao_pelos_agentes(camp, rot):
    r = rot.criar({**BOM_DIA, "acoes": [{"tipo": "data_hora"}, {"tipo": "tarefas"}]})
    camp.tarefas.criar("Pagar a conta de luz", prazo="2026-12-03", user_id=camp.usuarios.current_id())
    conv = camp.db.create_conversation()
    camp.participantes.add(conv["id"], "morgana")
    FakeOllama.coord = [json.dumps({"rotina": r["id"]})]
    events, emit = _collect()
    out = camp.send(conv["id"], "Bom dia!", emit)
    assert out["status"] == "ok" and out["agentes"] == ["morgana"]
    msgs = camp.db.messages(conv["id"])
    assert msgs[-1]["author"] == "agente:morgana" and msgs[-1]["meta"]["rotina"]["nome"] == "Bom dia"
    assert [s["name"] for s in msgs[-1]["meta"]["steps"]][:2] == ["rotina:data_hora", "rotina:tarefas"]
    sysp = [q for q in FakeOllama.requests if "## Persona ativa: Morgana" in q["messages"][0]["content"]][-1]["messages"][0]["content"]
    assert 'Rotina "Bom dia" executada' in sysp and "Pagar a conta de luz" in sysp
    assert [e[1]["fase"] for e in events if e[0] == "rotina"] == ["inicio", "passo", "passo", "fim"]
    # segunda saudacao no mesmo dia: a rotina nao e candidata (uma vez por dia) e nem ha chamada de deteccao
    n = len(FakeOllama.requests)
    camp.send(conv["id"], "Bom dia de novo", _collect()[1])
    assert not any("aciona uma rotina" in q["messages"][0]["content"] for q in FakeOllama.requests[n:])


def test_citacao_nao_aciona_quando_o_modelo_diz_que_nao(camp, rot):
    rot.criar({**BOM_DIA, "acoes": [{"tipo": "data_hora"}]})
    conv = camp.db.create_conversation()
    camp.participantes.add(conv["id"], "morgana")
    FakeOllama.coord = [json.dumps({"rotina": None})]
    out = camp.send(conv["id"], 'Meu chefe escreveu "bom dia" no relatorio, acha formal?', _collect()[1])
    assert "rotina" not in out.get("meta", {}) and not rot.execucoes()


def test_rotina_agendada_cria_conversa_com_os_agentes(camp, rot):
    r = rot.criar({"nome": "Resumo", "acoes": [{"tipo": "data_hora"}], "agentes": ["todd"]})
    out = rot.executar(r["id"], gatilho="horario")
    conv = camp.db.conversation(out["conv_id"])
    assert conv["origin"] == "rotina" and conv["title"].startswith("Resumo")
    assert [p["agente"] for p in camp.participantes.list(out["conv_id"])] == ["todd"]
    assert camp.db.messages(out["conv_id"])[-1]["author"] == "agente:todd"


def test_rotina_sem_agentes_fica_registrada_como_erro(camp, rot):
    for p in camp.personas.list():
        camp.personas.delete(p["slug"])
    r = rot.criar({"nome": "x", "acoes": [{"tipo": "data_hora"}]})
    out = rot.executar(r["id"])
    assert out["status"] == "erro" and "sem agente" in out["erro"]
    assert out["passos"][0]["ok"]                         # o que foi obtido continua no historico


def test_tarefas_estados_e_agente_nao_conclui(camp):
    T = camp.tarefas
    t = T.criar("Escrever relatorio", prioridade="alta", prazo="2026-12-01", projeto="Obra")
    sub = T.criar("Revisar tabelas", pai=t["id"])
    assert T.listar(hoje="2026-12-03")[0]["grupo"] == "atrasada"
    assert T.atualizar(t["id"], autor="agente:todd", estado="concluida")["estado"] == "revisao"
    assert T.atualizar(t["id"], autor="usuario", estado="concluida")["estado"] == "concluida"
    assert T.get(t["id"])["concluida_por"] == "usuario"
    with pytest.raises(ValueError):
        T.atualizar(sub["id"], prazo="amanha")
    hist = [h["autor"] for h in T.historico(t["id"])]
    assert hist == ["usuario", "agente:todd", "usuario"]
    T.apagar(t["id"])
    assert T.get(sub["id"]) is None


def test_ferramentas_tarefas_e_rotinas(camp, rot):
    tb = camp.toolbox(camp.db.create_conversation()["id"])
    tb.persona = "todd"
    out = tb.call("tarefas", {"operacao": "criar", "titulo": "Comprar pilhas", "responsavel": "Morgana"})
    tid = int(out.split("[t")[1].split("]")[0])
    assert camp.tarefas.get(tid)["responsavel"] == "agente:morgana"
    out = tb.call("tarefas", {"operacao": "atualizar", "id": tid, "estado": "concluida"})
    assert "revisao" in out and camp.tarefas.get(tid)["estado"] == "revisao"
    out = tb.call("rotinas", {"operacao": "criar", "definicao": {"nome": "Noite", "acoes": [{"tipo": "noticias"}],
                                                                 "internet": True}})
    r = [x for x in rot.list() if x["nome"] == "Noite"][0]
    assert not r["internet"] and "autorizar" in out          # agente nunca concede internet a uma rotina
    out = tb.call("rotinas", {"operacao": "executar", "rotina": "Noite"})
    assert "Nao obtido: Notícias" in out and "não tem permissão de internet" in out and rot.execucoes(r["id"])[0]["gatilho"] == "pedido na conversa"


def test_api_rotinas_e_tarefas(camp, rot):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app
    cl = TestClient(create_app(camp))
    r = cl.post("/api/rotinas", json={"nome": "Teste", "acoes": [{"tipo": "data_hora"}], "internet": True}).json()
    assert r["internet"] is True                               # pela interface, a pessoa autoriza
    assert cl.put(f"/api/rotinas/{r['id']}", json={"internet": False}).json()["internet"] is False
    assert cl.post("/api/rotinas", json={"nome": "x", "acoes": [{"tipo": "zzz"}]}).status_code == 400
    body = cl.post(f"/api/rotinas/{r['id']}/executar", json={}).text
    assert "event: rotina" in body and "event: done" in body
    assert cl.get("/api/atividade").json()[0]["nome"] == "Teste"
    t = cl.post("/api/tarefas", json={"titulo": "Ligar para o banco", "prazo": "2026-12-03"}).json()
    assert cl.put(f"/api/tarefas/{t['id']}", json={"estado": "concluida"}).json()["estado"] == "concluida"
    assert any(x["id"] == t["id"] for x in cl.get("/api/tarefas").json()["tarefas"])
    assert cl.delete(f"/api/tarefas/{t['id']}").json()["ok"]


def test_rotina_dentro_de_conversa_com_internet_usa_essa_internet(camp, rot, monkeypatch):
    """Decisao da pessoa (11/12/2026): a conversa com internet ligada ja e a autorizacao; fora dela, so a da rotina."""
    from campanario_nucleo import atualidades
    monkeypatch.setattr(atualidades, "clima", lambda local, **k: f"CLIMA REAL DE {local}")
    r = rot.criar({"nome": "Manha2", "acoes": [{"tipo": "clima", "local": "Recife"}]})
    assert not rot.get(r["id"])["internet"]
    ligada = camp.db.create_conversation()["id"]
    camp.db.set_web(ligada, True)
    out = rot.executar(r["id"], conv_id=ligada, apresentar=False)
    assert out["passos"][0]["ok"] and out["passos"][0]["saida"] == "CLIMA REAL DE Recife"
    assert out["passos"][0]["internet"] == "conversa"
    assert "internet desta conversa" in rot.contexto(rot.get(r["id"]), out["passos"])
    assert not rot.get(r["id"])["internet"]                       # a permissao da rotina nao mudou
    desligada = camp.db.create_conversation()["id"]
    camp.db.set_web(desligada, False)
    rot.c.execute("DELETE FROM rotina_execucoes"); rot.c.commit()
    out = rot.executar(r["id"], conv_id=desligada, apresentar=False)
    assert "nao autorizado" in out["passos"][0]["erro"]
    rot.c.execute("DELETE FROM rotina_execucoes"); rot.c.commit()
    out = rot.executar(r["id"], apresentar=False)                 # fora de conversa (agendada)
    assert "nao autorizado" in out["passos"][0]["erro"]
