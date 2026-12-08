"""M16.10 — correcoes da auditoria das conversas reais da M16.9 (testes deterministicos/simulados).

Nenhum destes testes prova inteligencia: verificam a estrutura extraida (hierarquia, ordem e referencias do sumario),
a vez de falar no grupo e o registro de proveniencia entregue ao modelo. A validacao semantica e com o modelo real
(brainlab\\M169_BATERIA.bat) e fica pendente ate rodar no PC de referencia.
"""
from __future__ import annotations

import json

from test_nucleo import FakeOllama, _collect, camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.conhecimento.ingest import Block, parse_file
from campanario_nucleo.conhecimento.store import KnowledgeStore, _juntar_blocos
from campanario_nucleo.service import registro_de_fontes
from campanario_nucleo.tools import Toolbox


def _md_fundo(path):
    """Cinco niveis de titulo: a raiz tem de continuar no caminho das secoes mais fundas."""
    corpo = "Texto de corpo com frases suficientes para formar um trecho de verdade sobre o assunto. " * 5
    path.write_text("\n\n".join([
        "# Manual", corpo, "## Parte A", corpo, "### Capitulo 1", corpo, "#### Secao 1.1", corpo,
        "##### Item 1.1.1", corpo, "## Parte B", corpo]), encoding="utf-8")


def test_f1_caminho_de_titulos_guarda_a_raiz_em_documento_fundo(tmp_path):
    arq = tmp_path / "manual.md"
    _md_fundo(arq)
    secs = [b.section for b in parse_file(arq).blocks]
    assert "Manual > Parte A > Capitulo 1 > Secao 1.1 > Item 1.1.1" in secs   # antes: "Capitulo 1 > Secao 1.1 > ..."
    assert "Manual > Parte B" in secs                                        # depois do fundo, volta ao nivel certo
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    doc = st.add_file(arq)["doc_id"]
    assert all(o["section"].startswith("Manual") for o in st.outline(doc))  # nenhuma parte vira topo do documento


def test_f2_alvo_de_link_do_rst_nao_vira_texto_nem_entrada_do_sumario(tmp_path):
    arq = tmp_path / "estilo.rst"
    arq.write_text(".. _codingstyle:\n\nGuia de estilo\n==============\n\n" + "Use tabs de oito colunas. " * 20
                   + "\n\nChaves\n------\n\n" + "A chave abre na mesma linha. " * 20 + "\n", encoding="utf-8")
    blocos = parse_file(arq).blocks
    assert not any(".. _codingstyle:" in b.text for b in blocos)
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    doc = st.add_file(arq)["doc_id"]
    assert [o["section"] for o in st.outline(doc)] == ["Guia de estilo", "Guia de estilo > Chaves"]


def test_f3_titulo_solto_juntado_fica_antes_da_secao_dona_no_sumario(tmp_path):
    """Antes: no regimento, 'CAPITULO I' aparecia antes do titulo geral do documento que o precede."""
    corpo = "Art. 1 O condominio se rege por este regimento e pela convencao registrada em cartorio. " * 4
    blocos = [Block("text", "REGIMENTO INTERNO", 1, "REGIMENTO INTERNO"),
              Block("text", "CAPITULO I\n" + corpo, 1, "CAPITULO I")]
    juntos = _juntar_blocos(blocos)
    assert len(juntos) == 1 and juntos[0].section == "CAPITULO I" and juntos[0].antes == ["REGIMENTO INTERNO"]
    arq = tmp_path / "regimento.txt"
    arq.write_text("REGIMENTO INTERNO\n\nCAPITULO I\n\n" + corpo + "\n\nCAPITULO II\n\n" + corpo + "\n",
                   encoding="utf-8")
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    doc = st.add_file(arq)["doc_id"]
    assert [o["section"] for o in st.outline(doc)] == ["REGIMENTO INTERNO", "CAPITULO I", "CAPITULO II"]


def test_f4_secao_que_comeca_no_fim_de_um_trecho_informa_onde_esta_o_corpo(tmp_path):
    """Antes: '6 Investimentos' apontava so para o trecho anterior, quase todo da secao 5."""
    longo = "Texto da secao cinco com detalhes de operacao e manutencao da rede de distribuicao. " * 8
    corpo6 = "Os investimentos previstos somam valores por municipio e por tipo de obra no periodo. " * 14
    arq = tmp_path / "relatorio.md"
    arq.write_text(f"# 5 Operacao\n\n{longo}\n\n# 6 Investimentos\n\nResumo curto.\n\n## 6.1 Obras\n\n{corpo6}\n",
                   encoding="utf-8")
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    doc = st.add_file(arq)["doc_id"]
    sec6 = next(o for o in st.outline(doc) if o["section"] == "6 Investimentos")
    assert "6 Investimentos" in st.chunk(sec6["first_chunk"]).text        # onde o titulo esta de verdade
    assert sec6["body_chunk"] == f"d{doc}:c2" and "investimentos previstos" in st.chunk("d1:c2").text
    sumario = Toolbox(st, None, tmp_path / "arq")._t_listar_documentos(documento_id=doc, secao="Investimentos")
    assert f"continua em d{doc}:c2" in sumario
    assert not any(len(r["text"]) < 40 for r in st.db.execute("SELECT text FROM chunks"))   # titulo sozinho nao vira trecho


def test_f3_secao_juntada_fica_so_no_pedaco_que_contem_o_titulo(tmp_path):
    """Bloco longo dividido em pedacos: a secao juntada ia para TODOS os pedacos; agora so para o que tem o titulo."""
    from campanario_nucleo.conhecimento.store import _secoes_do_pedaco
    b = Block("text", "x", 1, "A", absorvidas=["A > B"], antes=["Topo"])
    pedacos = ["Topo\ninicio de A", "meio de A", "fim de A\nB\ncorpo de B"]
    assert _secoes_do_pedaco(b, pedacos[0], pedacos) == [(-1, "Topo")]
    assert _secoes_do_pedaco(b, pedacos[1], pedacos) == []
    assert _secoes_do_pedaco(b, pedacos[2], pedacos) == [(1, "A > B")]


def test_mensagem_nova_da_pessoa_sempre_tem_resposta_mesmo_com_coordenacao_nula(camp):
    """Visto no uso real (M16.9): 'A assembleia tinha quorum?' ficou sem resposta; a coordenacao devolveu ninguem."""
    conv = camp.db.create_conversation()
    for s in ("morgana", "todd"):
        camp.participantes.add(conv["id"], s)
    FakeOllama.coord = [json.dumps({"proximo": None})]
    fim = camp.send(conv["id"], "A assembleia tinha quorum?", _collect()[1])
    assert [f["agente"] for f in fim["falas"]] == ["morgana"]       # responde por padrao (maior iniciativa)
    assert camp.db.messages(conv["id"])[-1]["role"] == "assistant"


def test_banco_novo_grava_a_iniciativa_dos_agentes_de_exemplo(camp):
    """Antes: o UPDATE da iniciativa rodava com a tabela vazia e os dois exemplos ficavam em 50 (empate)."""
    ini = {p["slug"]: p["iniciativa"] for p in camp.personas.list()}
    assert ini["morgana"] > 50 > ini["todd"]
    from campanario_nucleo.coletivo import iniciativa_txt
    assert iniciativa_txt(ini["todd"]) == "reservado"


def test_registro_marca_citacao_que_a_resposta_nao_releu():
    """Resposta sem consulta citando ids lidos em turnos anteriores: antes nao levava registro nenhum."""
    reg = registro_de_fontes({"steps": [], "citations": ["d1:c11"], "unverified": []})
    assert "nenhuma ferramenta" in reg and "sem reler nesta resposta" in reg and "d1:c11" in reg
    lido = {"steps": [{"type": "tool", "name": "ler_documento", "args": {"trecho_id": "d1:c4"},
                       "output": "[d1:c4] texto"}], "citations": ["d1:c4", "d1:c9"], "unverified": []}
    reg = registro_de_fontes(lido)
    assert "sem reler nesta resposta" in reg and "d1:c9" in reg and "d1:c4," not in reg.split("sem reler")[1]
    assert registro_de_fontes({"steps": [], "citations": [], "unverified": []}) == ""   # conversa sem documento: nada


def test_abrir_tabela_tipa_numeros_e_mostra_as_categorias_da_tabela_inteira(tmp_path):
    """Visto no uso real (M16.9): a soma incluiu uma NF 'cancelada' que so aparecia numa linha; somas falhavam com
    numeros como texto."""
    import pandas as pd
    from campanario_nucleo.tools import _perfil_categorias, _tipar_numeros
    linhas = [{"Mes": f"2025-{m:02d}", "Nota": f"NF {4300 + m}", "Codigo": f"00{m % 10}", "Valor": f"{1000 + m}.50",
               "Situacao": "paga"} for m in range(1, 13)]
    linhas.append({"Mes": "2025-08", "Nota": "NF 4374", "Codigo": "007", "Valor": "1008.50",
                   "Situacao": "cancelada (duplicidade)"})
    df, numericas = _tipar_numeros(pd.DataFrame(linhas))
    assert numericas == ["Valor"] and df["Valor"].sum() == sum(1000 + m + 0.5 for m in range(1, 13)) + 1008.5
    assert df["Codigo"].iloc[0] == "001"                         # zero a esquerda: continua texto
    perfil = _perfil_categorias(df)
    assert "Situacao: paga (12); cancelada (duplicidade) (1)" in perfil
    assert "- Nota:" not in perfil                               # coluna de identificadores (todos distintos): fora


def test_executar_codigo_orienta_a_carregar_tabela_por_abrir_tabela(tmp_path):
    """Visto no uso real pos-M16.10 (indep3 T8, planilha T6/T7/T13/T14): o modelo tentou pd.read_csv('arquivo.csv'),
    nao achou o arquivo no sandbox e pediu os dados a pessoa em vez de abrir a tabela."""
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    specs = {s["function"]["name"]: s["function"]["description"]
             for s in Toolbox(st, None, tmp_path / "arq").schemas(has_documents=True)}
    assert "abrir_tabela" in specs["executar_codigo"] and "nao ficam no sandbox" in specs["executar_codigo"]


def test_bateria_registra_a_vez_dada_pela_coordenacao():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "viability"))
    from m163_conhecimento import _resumo_fala
    r = _resumo_fala({"author": "agente:todd", "content": "x", "meta": {"vez": "perguntar — qual detalhe"}})
    assert r["vez"] == "perguntar — qual detalhe"


def test_coordenacao_lista_por_iniciativa_e_diz_quem_responde_por_padrao():
    """Visto no uso real pos-M16.10: com Morgana 60 e Todd 35, Todd ainda abriu 39 de 56 turnos em grupo. A decisao
    continua do modelo; a instrucao e a ordem da lista dizem quem responde por padrao."""
    from campanario_nucleo.coletivo import COORD, Coordenador
    assert "responde primeiro quem tem mais iniciativa" in COORD and '"reservado" nao abre a resposta' in COORD
    visto = {}

    def chat(msgs):
        visto["pedido"] = msgs[1]["content"]
        return '{"proximo": "morgana"}'
    c = Coordenador.__new__(Coordenador)
    c.chat, c.chamadas = chat, 0
    ativos = [{"agente": "todd", "nome": "Todd", "resumo": "", "iniciativa": 35},
              {"agente": "morgana", "nome": "Morgana", "resumo": "", "iniciativa": 60}]
    assert c.proximo(ativos, ["Pessoa: oi"], [], None, 3, "Pessoa")["proximo"] == "morgana"
    assert visto["pedido"].index("- morgana:") < visto["pedido"].index("- todd:")
