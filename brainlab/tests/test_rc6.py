"""rc6 (Fase 0 de encerramento da Cognicao): rotinas e "continuar" passam pelo V4 (P1 da auditoria). Testes
deterministicos/simulados (Roteiro): provam o caminho, nao a qualidade do modelo."""
from __future__ import annotations

import pytest

from campanario_nucleo.service import Campanario

from test_m17_v4 import Roteiro, _comp, _conv


@pytest.fixture()
def v4(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rot = Roteiro()
    c = Campanario(tmp_path / "dados", backend_factory=lambda s: rot)
    c.update_settings({"embed_model": "off", "pdf_engine": "pdfplumber", "motor": "v4", "auto_titles": False,
                       "reflexao": False, "memoria_automatica": False})
    c.rotinas.candidatas_conversa = lambda: []

    def proibido(*a, **k):
        raise AssertionError("pipeline v3 chamado com o motor v4")
    monkeypatch.setattr(c, "_turno", proibido)
    monkeypatch.setattr(c, "rodada", proibido)
    yield c, rot
    c.close()


def _laco(rot):
    return [c for c in rot.chamadas if c["formato"] is None]


def _rotina(camp):
    return camp.rotinas.criar({"nome": "Resumo", "gatilhos": [{"tipo": "manual"}],
                               "acoes": [{"tipo": "data_hora"}, {"tipo": "mensagem", "texto": "Seja breve."}]})


def test_rotina_e_apresentada_por_uma_fala_v4(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana", "todd")
    r = _rotina(camp)
    rot.respostas = ["Hoje e quinta."]
    out = camp.rotinas.executar(r["id"], conv_id=cid)
    assert out["status"] == "ok" and out["agentes"] == ["morgana"]
    msg = camp.db.messages(cid)[-1]
    assert msg["author"] == "agente:morgana" and msg["meta"]["motor"] == "v4"
    assert msg["meta"]["rotina"]["nome"] == "Resumo"
    assert [s["name"] for s in msg["meta"]["steps"]][:2] == ["rotina:data_hora", "rotina:mensagem"]
    sistema = _laco(rot)[-1]["messages"][0]["content"]
    assert 'Rotina "Resumo" executada agora pelo sistema' in sistema and "Seja breve." in sistema
    assert "os que uma ferramenta trouxer nesta resposta" not in sistema          # os dados vieram da rotina
    assert len(_laco(rot)) == 1                                       # uma fala, sem coordenacao


def test_rotina_respeita_o_responsavel_e_registra_o_turno(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana", "todd")
    r = camp.rotinas.criar({"nome": "Todd", "gatilhos": [{"tipo": "manual"}], "agentes": ["todd"],
                            "acoes": [{"tipo": "data_hora"}]})
    rot.respostas = ["Feito."]
    out = camp.rotinas.executar(r["id"], conv_id=cid)
    assert out["agentes"] == ["todd"] and camp.db.messages(cid)[-1]["author"] == "agente:todd"
    n = camp.db.db.execute("SELECT COUNT(*) FROM v4_turnos WHERE conv_id=?", (cid,)).fetchone()[0]
    assert n == 1


def test_rotina_sem_conversa_cria_uma_e_apresenta_no_v4(v4):
    camp, rot = v4
    r = _rotina(camp)
    rot.respostas = ["Bom dia."]
    out = camp.rotinas.executar(r["id"])
    msg = camp.db.messages(out["conv_id"])[-1]
    assert msg["role"] == "assistant" and msg["meta"]["motor"] == "v4" and out["status"] == "ok"


def test_continuar_passa_a_vez_a_outro_integrante_no_v4(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana", "todd")
    rot.estruturadas = [_comp(["conversa"], pergunta="o que voces acham de cafe?"),
                        _comp(["conversa"], pergunta="o que voces acham de cafe?")]
    rot.respostas = ["Gosto de cafe.", "Eu prefiro cha."]
    camp.send(cid, "o que voces acham de cafe?", lambda *a: None)
    assert camp.db.messages(cid)[-1]["author"] == "agente:morgana"
    eventos = []
    out = camp.continuar(cid, lambda k, d: eventos.append((k, d)))
    ult = camp.db.messages(cid)[-1]
    assert ult["author"] == "agente:todd" and ult["meta"]["motor"] == "v4" and out["falas"][0]["agente"] == "todd"
    assert ult["meta"]["v4"]["habitantes"]["motivo"].startswith("continuar")
    assert [d for k, d in eventos if k == "round_end"]
    ultima_msg = _laco(rot)[-1]["messages"][-1]["content"]
    assert "a fala acima e de Morgana, outro agente" in ultima_msg   # a nota de vez vale no continuar


def test_continuar_com_um_so_integrante_nao_gera_fala(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana")
    rot.estruturadas = [_comp(["conversa"], pergunta="oi")]
    rot.respostas = ["Oi!"]
    camp.send(cid, "oi", lambda *a: None)
    n = len(camp.db.messages(cid))
    eventos = []
    out = camp.continuar(cid, lambda k, d: eventos.append((k, d)))
    assert out == {"falas": []} and len(camp.db.messages(cid)) == n
    assert ("round_end", {"falas": [], "motivo": "continuar", "coordenacao": 0}) in eventos


def test_rotina_interrompida_nao_apresenta(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana")
    r = _rotina(camp)
    orig = camp.rotinas._acao

    def acao_e_para(a, rr, conv):
        out = orig(a, rr, conv)
        camp.rotinas.parar(rr["id"])
        return out
    camp.rotinas._acao = acao_e_para
    out = camp.rotinas.executar(r["id"], conv_id=cid)
    assert out["status"] == "interrompida" and not [m for m in camp.db.messages(cid) if m["role"] == "assistant"]


def test_motor_v3_continua_como_reversao(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rot = Roteiro()
    c = Campanario(tmp_path / "dados", backend_factory=lambda s: rot)
    c.update_settings({"embed_model": "off", "motor": "v3", "auto_titles": False, "reflexao": False,
                       "memoria_automatica": False})
    chamado = []
    monkeypatch.setattr(c, "_turno", lambda *a, **k: chamado.append("v3") or {"id": 0})
    monkeypatch.setattr(c, "motor_v4", None, raising=False) if False else None
    cid = _conv(c, "morgana")
    r = _rotina(c)
    c.rotinas.executar(r["id"], conv_id=cid)
    assert chamado == ["v3"]
    c.close()


def test_documento_da_compreensao_e_preferencia_nao_filtro(v4, tmp_path):
    camp, rot = v4
    a = tmp_path / "protocolo.md"
    a.write_text("# Protocolo\n\nQuadros de leitura sao confirmados em ate 2 segundos pelo concentrador.\n", encoding="utf-8")
    b = tmp_path / "manual.md"
    b.write_text("# Manual\n\nSem energia por mais de 72 horas o display mostra E09 e os programas sao refeitos.\n",
                 encoding="utf-8")
    da = camp.import_file(a, a.name)["doc_id"]
    camp.import_file(b, b.name)
    c = _comp(["documento"], pergunta="o que aparece no display depois de 72 horas sem energia?")
    from campanario_nucleo.v4.compreensao import Compreensao
    comp = Compreensao(pergunta_autonoma="o que aparece no display depois de 72 horas sem energia?",
                       estrategias=["documento"], documentos=[da], valida=True)
    ev, _ = camp.motor_v4.evidencia(comp, camp.toolbox(0))
    assert any("E09" in h.text for h in ev.hits)          # o documento apontado (errado) nao esconde o certo
    assert c                                              # (o roteiro nao e usado: a busca e deterministica)


def test_resposta_cortada_pela_janela_e_marcada(tmp_path):
    from campanario_nucleo.agent import run_turn
    from campanario_nucleo.llm import Reply

    class Corta:
        def chat(self, messages, tools=None, on_delta=None, cancel=None, formato=None):
            r = Reply(content="Os documentos mostram que houve sabotagem e revelam a identidade do especialista: aprend")
            r.done_reason = "length"
            return r

        def assistant_message(self, reply):
            return {"role": "assistant", "content": reply.content}

    class Caixa:
        seen, texto_trecho = set(), None
    res = run_turn(Corta(), [{"role": "system", "content": "s"}, {"role": "user", "content": "e ai?"}], Caixa(), [],
                   lambda *a: None, None, 4, 16384, None)
    assert res.status == "cortada" and res.answer.endswith("aprend")


def test_erro_xml_de_chamada_do_qwen_e_formato_e_tem_nova_tentativa():
    from campanario_nucleo.llm import ServerFormatError, _error
    assert isinstance(_error(500, "XML syntax error on line 30: unexpected EOF"), ServerFormatError)
    assert not isinstance(_error(500, "model runner has unexpectedly stopped"), ServerFormatError)


def test_rotina_usa_estrategia_propria_no_especialista(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana")
    rot.respostas = ["Boa noite."]
    camp.rotinas.executar(_rotina(camp)["id"], conv_id=cid)
    msg = camp.db.messages(cid)[-1]
    assert msg["meta"]["v4"]["rota"] == "especialista"
    assert "## Apresentacao de rotina" in _laco(rot)[-1]["messages"][0]["content"]
