"""Sessao 15: tempo real, memoria declarada x inferida, pendencias, Reconhecimento persistente e Sobre voce.

Testes DETERMINISTICOS (contratos, persistencia, datas) e SIMULADOS (Ollama falso so para montar o prompt). Nao provam
naturalidade das conversas, que depende do modelo real."""
from __future__ import annotations

import datetime as dt
import time

from test_nucleo import FakeOllama, _collect, camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo import tempo


def test_tempo_fuso_periodo_e_intervalo():
    ts = dt.datetime(2026, 12, 3, 8, 30, tzinfo=dt.timezone.utc).timestamp()
    d = tempo.agora("America/Sao_Paulo", ts)
    if tempo.zona("America/Sao_Paulo") is not None:        # base tzdata disponivel
        assert d.hour == 5 and tempo.periodo(d.hour) == "manha"
        assert tempo.fuso_info("America/Sao_Paulo")["utc"] == "UTC-03:00"
    assert tempo.zona("Nao/Existe") is None and tempo.fuso_info("Nao/Existe")["valido"] is False
    assert tempo.periodo(3) == "madrugada" and tempo.periodo(13) == "tarde" and tempo.periodo(20) == "noite"
    assert tempo.intervalo(30) == "menos de 2 minutos" and tempo.intervalo(3 * 86400) == "3 dias"
    ini, fim = tempo.janela_hoje("UTC", ts)
    assert fim - ini == 86400 and ini <= ts < fim
    b = tempo.bloco("UTC", ultima=ts - 3 * 86400, ts=ts)
    assert "quinta-feira, 03/12/2026 as 08:30" in b and "3 dias" in b and "nao fez nada" in b


def test_prompt_tem_hora_fuso_e_tempo_desde_a_ultima_mensagem(camp):
    camp.update_settings({"fuso": "UTC"})
    conv = camp.db.create_conversation()
    camp.participantes.add(conv["id"], "morgana")
    camp.send(conv["id"], "oi", _collect()[1])
    uid = camp.usuarios.current_id()
    # mensagem antiga, ha 2 dias, simulada no banco
    camp.db.db.execute("UPDATE messages SET created=? WHERE author=?", (time.time() - 2 * 86400, f"usuario:{uid}"))
    camp.db.db.commit()
    camp.send(conv["id"], "voltei", _collect()[1])
    sysp = FakeOllama.requests[-1]["messages"][0]["content"]
    assert "## Tempo" in sysp and "fuso UTC" in sysp and "2 dias" in sysp


def test_memoria_inferida_pendencia_e_topicos(camp):
    uid = camp.usuarios.current_id()
    m = camp.memory
    a = m.add("Toca violao desde os 15 anos", "usuario", user_id=uid, author="agente:morgana", topico="Musica")
    b = m.add("Parece preferir conversas curtas de manha", "usuario", user_id=uid, author="agente:todd",
              natureza="inferida", topico="rotina")
    p = m.add("Ficou de contar qual livro esta lendo", "pendencia", user_id=uid, author="agente:morgana")
    assert m.get(a["id"])["topico"] == "musica" and m.get(b["id"])["natureza"] == "inferida"
    tops = {t["topico"]: t for t in m.topicos(uid)}
    assert tops["musica"]["memorias"] == 1 and tops["rotina"]["inferidas"] == 1
    from campanario_nucleo.memoria import Escopo
    bloco, ids = m.context_block("oi", escopo=Escopo(uid, "morgana"))
    assert "inferencia de um agente" in bloco and "Pendencias em aberto" in bloco and p["id"] in ids
    # pendencia e pessoal: outro perfil nao ve
    outro = camp.usuarios.create("Visita")["id"]
    assert "Pendencias" not in m.context_block("oi", escopo=Escopo(outro, "morgana"))[0]
    # confirmar torna declarada; corrigir pela pessoa tambem
    assert m.confirm(b["id"])["natureza"] == "declarada"
    c = m.correct(a["id"], "Toca violao desde os 14 anos", author="usuario")
    assert m.get(c["id"])["topico"] == "musica" and m.get(a["id"])["status"] == "substituida"


def test_reconhecimento_ve_o_quadro_do_que_ja_sabe(camp):
    uid = camp.usuarios.current_id()
    camp.memory.add("Gosta de astronomia", "usuario", user_id=uid, topico="interesses")
    conv = camp.db.create_conversation(modo="reconhecimento")
    camp.participantes.add(conv["id"], "morgana")
    camp.continuar(conv["id"], _collect()[1])
    sysp = [r for r in FakeOllama.requests if "## Persona ativa" in r["messages"][0]["content"]][-1]["messages"][0]["content"]
    assert "continua aberta ate a pessoa encerrar" in sysp and "interesses (1)" in sysp


def test_lembrar_registra_natureza_e_topico_pela_ferramenta(camp):
    tb = camp.toolbox(camp.db.create_conversation()["id"])
    tb.persona = "morgana"
    out = tb.call("lembrar", {"informacao": "Prefere cafe sem acucar", "natureza": "inferida", "topico": "gostos"})
    mid = int(out.split("[m")[1].split("]")[0])
    m = camp.memory.get(mid)
    assert m["natureza"] == "inferida" and m["topico"] == "gostos" and m["author"] == "agente:morgana"


def test_api_sobre_voce(camp):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app
    cl = TestClient(create_app(camp))
    uid = camp.usuarios.current_id()
    camp.memory.add("Mora perto do mar", "usuario", user_id=uid, author="agente:todd", topico="lugar")
    camp.memory.add("Retomar o assunto do projeto de jardim", "pendencia", user_id=uid, author="agente:morgana")
    camp.memory.add("Gosta de ser provocada com perguntas dificeis", "relacao", persona="morgana",
                    user_id=uid, about=f"usuario:{uid}", author="agente:morgana", natureza="inferida")
    s = cl.get("/api/sobre").json()
    assert s["perfil"]["id"] == uid and s["memorias"][0]["origem"] == "Todd" and s["memorias"][0]["topico"] == "lugar"
    assert s["pendencias"][0]["texto"].startswith("Retomar") and s["relacoes"][0]["agente"] == "Morgana"
    assert s["relacoes"][0]["natureza"] == "inferida" and not s["relacoes"][0]["confirmada"]
    s = cl.put("/api/sobre", json={"tratamento": "Lu"}).json()
    assert s["perfil"]["tratamento"] == "Lu" and camp.usuarios.tratamento(uid) == "Lu"
    mid = s["memorias"][0]["id"]
    assert cl.delete(f"/api/memorias/{mid}").json()["ok"] and not cl.get("/api/sobre").json()["memorias"]
