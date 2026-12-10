"""4.0.0-rc4: atualidade/internet, verificador com as origens do sistema, continuidade de quem responde e memoria
individual rotulada. Testes simulados (Roteiro) e deterministicos: nada aqui mede qualidade do modelo."""
from __future__ import annotations

import pytest

from campanario_nucleo.service import Campanario
from campanario_nucleo.v4 import verificacao
from campanario_nucleo.v4.habitantes import selecionar
from campanario_nucleo.v4.motor import FERRAMENTAS, ferramentas_para

from test_m17_v4 import Roteiro, _comp, _conv


@pytest.fixture()
def v4(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rot = Roteiro()
    c = Campanario(tmp_path / "dados", backend_factory=lambda s: rot)
    c.update_settings({"embed_model": "off", "pdf_engine": "pdfplumber", "motor": "v4", "auto_titles": False,
                       "reflexao": False, "memoria_automatica": False})
    c.rotinas.candidatas_conversa = lambda: []
    yield c, rot
    c.close()


def _laco(rot):
    return [c for c in rot.chamadas if c["formato"] is None]


def _doc(camp, tmp_path):
    p = tmp_path / "rpg.md"
    p.write_text("# Pericias\n\nAtualidades: conhecimento de noticias e acontecimentos de hoje e da politica.\n",
                 encoding="utf-8")
    camp.import_file(p, p.name)


def test_atualidade_nao_busca_na_biblioteca_e_diz_que_a_internet_esta_desligada(v4, tmp_path):
    camp, rot = v4
    _doc(camp, tmp_path)
    cid = _conv(camp, "morgana")
    rot.estruturadas = [_comp(["atualidade"], consultas=["noticias politicas hoje"],
                              pergunta="Quais sao as noticias politicas de hoje?")]
    rot.respostas = ["A internet esta desligada nesta conversa."]
    camp.send(cid, "busque as noticias politicas de hoje", lambda *a: None)
    ch = _laco(rot)[-1]
    sistema = ch["messages"][0]["content"]
    assert "evidencia recuperada pelo sistema" not in ch["messages"][-1]["content"]   # sem RAG de romance/RPG
    assert "Internet: desligada nesta conversa" in sistema and "desligada (a pessoa liga pelo botao" in sistema
    nomes = {t["function"]["name"] for t in ch["tools"] or []}
    assert not nomes & {"pesquisar_web", "buscar_noticias", "buscar_documentos"}


def test_atualidade_com_internet_oferece_noticias_e_pesquisa(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    rot.estruturadas = [_comp(["atualidade"], pergunta="Quais sao as noticias de hoje?")]
    rot.respostas = ["ok"]
    camp.send(cid, "quais sao as noticias de hoje?", lambda *a: None)
    ch = _laco(rot)[-1]
    nomes = {t["function"]["name"] for t in ch["tools"] or []}
    assert {"buscar_noticias", "pesquisar_web", "ler_pagina"} <= nomes
    assert "Internet nesta conversa: ligada" in ch["messages"][0]["content"]


def test_ferramentas_de_atualidade_sem_biblioteca():
    schemas = [{"function": {"name": n}} for n in ("buscar_noticias", "buscar_documentos", "pesquisar_web")]
    assert [s["function"]["name"] for s in ferramentas_para(["atualidade"], schemas)] == ["buscar_noticias",
                                                                                           "pesquisar_web"]
    assert "buscar_documentos" not in FERRAMENTAS["atualidade"]


def test_data_do_sistema_nao_e_numero_sem_origem(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana")
    hoje = __import__("time").strftime("%d/%m/%Y")
    rot.estruturadas = [_comp(["conversa"], pergunta="que dia e hoje?")]
    rot.respostas = [f"Hoje e {hoje}."]
    camp.send(cid, "que dia e hoje?", lambda *a: None)
    ultima = camp.db.messages(cid)[-1]
    v4meta = (ultima.get("meta") or {}).get("v4") or {}
    tipos = [p["tipo"] for p in (v4meta.get("verificacao") or {}).get("problemas", [])]
    assert "numero_sem_origem" not in tipos
    assert len(_laco(rot)) == 1                                   # nenhuma volta de correcao


def test_numero_em_conversa_nao_forca_correcao_mas_em_consulta_sim():
    v = {"problemas": [{"tipo": "numero_sem_origem", "numeros": ["1945"]}]}
    assert verificacao.corrigiveis(v, consultou=False) == []
    assert verificacao.corrigiveis(v, consultou=True) == v["problemas"]


def test_correcao_pede_resposta_sem_nota_de_correcao():
    m = verificacao.mensagem_de_correcao([{"tipo": "numero_sem_origem", "numeros": ["12"]}])
    assert "sem notas de correcao" in m and "diga que nao foram encontrados" not in m


ATIVOS = [{"agente": "morgana", "nome": "Morgana", "iniciativa": 50}, {"agente": "todd", "nome": "Todd",
                                                                       "iniciativa": 70}]


@pytest.mark.parametrize("destinatarios,anterior,esperado", [
    ([], "todd", ["todd"]),             # pergunta seguinte sem chamado: continua quem estava conversando
    ([], None, ["morgana"]),            # inicio da conversa: respondente padrao
    (["morgana"], "todd", ["morgana"]),  # chamado explicito vence a continuidade
    ([], "saiu", ["morgana"]),          # quem respondeu nao esta mais ativo
])
def test_continuidade_de_quem_responde(destinatarios, anterior, esperado):
    sel = selecionar("e por que?", ATIVOS, para=None, destinatarios=destinatarios, debate=False, padrao="morgana",
                     anterior=anterior)
    assert sel.falantes == esperado


def test_motor_passa_quem_respondeu_antes(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana", "todd")
    rot.estruturadas = [_comp(["conversa"], destinatarios=["todd"], pergunta="oi todd"),
                        _comp(["conversa"], pergunta="e voce, por que nao acessa a internet?")]
    rot.respostas = ["Oi.", "Porque a internet esta desligada."]
    camp.send(cid, "oi todd", lambda *a: None)
    camp.send(cid, "por que nao consegue acessar a internet?", lambda *a: None)
    autores = [m["author"] for m in camp.db.messages(cid) if m["role"] == "assistant"]
    assert autores == ["agente:todd", "agente:todd"]


def test_memoria_individual_rotulada_como_do_agente(v4):
    camp, _rot = v4
    camp.memory.add("Prefiro personagens de combate com Agilidade alta.", kind="persona", persona="todd",
                    author="reflexao:todd")
    from campanario_nucleo.memoria import Escopo
    bloco, _ = camp.memory.context_block("perfil", escopo=Escopo(None, "todd"))
    assert "Memoria sua" in bloco and "nao sao fatos sobre a pessoa" in bloco


def test_compreensao_tem_estrategia_de_atualidade_e_destinatario_nao_e_assunto():
    from campanario_nucleo.prompts import prompt
    from campanario_nucleo.v4.compreensao import ESTRATEGIAS, SCHEMA
    assert "atualidade" in ESTRATEGIAS and "atualidade" in SCHEMA["properties"]["estrategias"]["items"]["enum"]
    txt = prompt("compreensao")
    assert "atualidade =" in txt and "falam DELE" in txt


def test_prompt_v4_lista_os_integrantes_reais(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana", "todd")
    rot.estruturadas = [_comp(["conversa"], pergunta="quem e o Todd?")]
    rot.respostas = ["E o outro agente daqui."]
    camp.send(cid, "quem é todd?", lambda *a: None)
    sistema = _laco(rot)[-1]["messages"][0]["content"]
    assert "## Integrantes desta conversa" in sistema and "Todd" in sistema


def test_sondagem_de_conversa_conta_as_palavras_da_pessoa(v4, tmp_path):
    camp, rot = v4
    _doc(camp, tmp_path)
    cid = _conv(camp, "morgana")
    # a reescrita traz termos do documento; a pessoa so disse "boa noite"
    rot.estruturadas = [_comp(["conversa"], pergunta="Boa noite! Como estao as noticias, a politica e os "
                                                     "acontecimentos de hoje nas pericias de atualidades?")]
    rot.respostas = ["Boa noite!"]
    camp.send(cid, "boa noite", lambda *a: None)
    ch = _laco(rot)[-1]
    assert "evidencia recuperada pelo sistema" not in ch["messages"][-1]["content"]
