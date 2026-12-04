"""M16.6 — estudo de documento: leitura do documento inteiro, fichas conferidas, retencao entre conversas e reinicio,
relacao entre partes e invalidacao ao reprocessar.

Deterministicos/simulados: o "modelo" do estudo e uma funcao roteirizada que ficha o texto que recebe (copia frases
marcadas do proprio texto). Eles provam o MECANISMO (o que e lido, guardado, conferido, recuperado e invalidado), nao
a qualidade das fichas do gpt-oss, que so o PC de referencia mede (viability/m166_estudo.py; ARCHITECTURE_REVIEW §28).
"""
from __future__ import annotations

import json
import re

from test_nucleo import FakeOllama, _collect, camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.conhecimento.estudo import PROMPT, Estudo
from campanario_nucleo.conhecimento.store import KnowledgeStore
from campanario_nucleo.service import Campanario
from campanario_nucleo.tools import Toolbox

CAPS = [
    ("Capitulo 1 A coisa util", "Definicao: valor de uso e a utilidade de uma coisa para quem a usa. "
     "O valor de uso se realiza apenas no consumo da coisa."),
    ("Capitulo 2 A troca", "Desenvolvimento: o valor de troca aparece como proporcao entre valores de uso. "
     "Como visto no capitulo 1, o valor de uso e a base material da troca."),
    ("Capitulo 3 Conclusao", "Conclusao: o valor de uso continua necessario, mas a troca passa a dominar a producao."),
]


def _livro(path, secoes_extras=0):
    partes = ["# Sumario\n\nCapitulo 1 A coisa util\n\nCapitulo 2 A troca\n\nCapitulo 3 Conclusao"]
    for titulo, frase in CAPS:
        partes.append(f"# {titulo}\n\n" + (frase + " ") + ("Texto de apoio sobre o assunto do capitulo. " * 30))
        for k in range(secoes_extras):
            partes.append(f"## {titulo.split()[1]}.{k} Subsecao\n\n" + ("Mais desenvolvimento do capitulo. " * 12))
    path.write_text("\n\n".join(partes), encoding="utf-8")


def ficheiro(messages):
    """'Modelo' roteirizado: ficha o que esta no texto recebido (frases marcadas com Definicao/Desenvolvimento/
    Conclusao), com os ids reais; acrescenta um item com id de fora da parte e um item que o trecho nao sustenta."""
    texto = messages[-1]["content"]
    blocos = re.split(r"^\[(d\d+:c\d+)\][^\n]*\n", texto, flags=re.M)
    conceitos, afirmacoes = [], []
    for cid, corpo in zip(blocos[1::2], blocos[2::2]):
        if "Definicao: valor de uso" in corpo:
            conceitos.append({"termo": "valor de uso", "papel": "definido", "explicacao": "utilidade de uma coisa para "
                              "quem a usa, realizada no consumo", "trechos": [cid]})
        if "Desenvolvimento:" in corpo:
            conceitos.append({"termo": "valor de uso", "papel": "desenvolvido", "explicacao": "base material da troca; "
                              "o valor de troca e proporcao entre valores de uso", "trechos": [cid]})
        if "Conclusao:" in corpo:
            conceitos.append({"termo": "Valor de uso", "papel": "mencionado", "explicacao": "continua necessario",
                              "trechos": [cid]})
            afirmacoes.append({"tipo": "conclusao", "texto": "a troca passa a dominar a producao", "trechos": [cid]})
    if conceitos:
        afirmacoes.append({"tipo": "tese", "texto": "o autor defende a abolicao imediata dos mercados financeiros "
                           "globais", "trechos": conceitos[0]["trechos"]})                    # nao esta no trecho
        afirmacoes.append({"tipo": "dado", "texto": "valor de uso", "trechos": ["d999:c1"]})  # id de fora da parte
    assunto = "Sumario do livro (so titulos)" if "Capitulo 1 A coisa util\n\nCapitulo 2" in texto else \
        "Parte sobre " + (conceitos[0]["termo"] if conceitos else "apoio")
    return json.dumps({"assunto": assunto, "conceitos": conceitos, "afirmacoes": afirmacoes, "relacoes": [],
                       "remissoes": ["capitulo 1"] if "Como visto no capitulo 1" in texto else []})


def _texto_de(st):
    def f(cid):
        h = st.chunk(cid)
        return None if h is None else f"{h.doc}\n{h.section or ''}\n{h.text}"
    return f


def _estudado(tmp_path, extras=0):
    arq = tmp_path / "livro.md"
    _livro(arq, extras)
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    doc = st.add_file(arq)["doc_id"]
    est = Estudo(st)
    chamadas = []

    def chat(msgs):
        chamadas.append(msgs)
        return ficheiro(msgs)
    est.estudar(doc, chat, _texto_de(st))
    return st, est, doc, chamadas


def test_estudo_percorre_o_documento_inteiro_e_e_retomavel(tmp_path):
    """Teste 1 (mecanismo): toda a extensao do documento e lida, parte a parte, com a parte anterior como contexto."""
    st, est, doc, chamadas = _estudado(tmp_path)
    unidades = est.unidades(doc)
    seqs = [s for (s,) in st.db.execute("SELECT seq FROM chunks WHERE doc_id=? ORDER BY seq", (doc,))]
    cobertos = {s for u in unidades for s in range(u["seq_ini"], u["seq_fim"] + 1)}
    assert set(seqs) == cobertos and len(chamadas) == len(unidades) >= 4
    assert all(u["tam"] <= 6000 or u["seq_ini"] == u["seq_fim"] for u in unidades)
    assert "Assunto da parte anterior:" in chamadas[1][-1]["content"]
    e = est.estado(doc)
    assert e["completo"] and e["estudadas"] == len(unidades)
    est.estudar(doc, lambda m: chamadas.append(m) or ficheiro(m), _texto_de(st))    # de novo: nada a refazer
    assert len(chamadas) == len(unidades)


def test_ficha_so_guarda_o_que_o_trecho_sustenta(tmp_path):
    """Inferencia ou item sem trecho da parte nao vira conhecimento documental."""
    st, est, doc, _ = _estudado(tmp_path)
    e = est.estado(doc)
    assert e["descartados"] >= 3                       # ids de fora da parte (d999:c1) foram descartados
    fichas, vistos = est.fichas(doc, "Capitulo 1")
    assert "abolicao imediata dos mercados" in fichas and "(a conferir)" in fichas
    linha_falsa = next(linha for linha in fichas.splitlines() if "abolicao" in linha)
    linha_def = next(linha for linha in fichas.splitlines() if "conceito valor de uso (definido)" in linha)
    assert "(a conferir)" in linha_falsa and "(a conferir)" not in linha_def
    assert vistos and all(re.fullmatch(r"d\d+:c\d+", i) for i in vistos)
    assert "d999:c1" not in fichas


def test_conceito_relaciona_partes_na_ordem_do_documento(tmp_path):
    """Teste 3 (mecanismo): definido no cap. 1, desenvolvido no cap. 2, mencionado na conclusao, com os trechos."""
    st, est, doc, _ = _estudado(tmp_path)
    tb = Toolbox(st, None, tmp_path / "arquivos")
    out = tb._t_listar_documentos(documento_id=doc, conceito="valor de uso")
    linhas = [x for x in out.splitlines() if x.startswith("- ")]
    assert [x.split(" em ")[0] for x in linhas] == ["- definido", "- desenvolvido", "- mencionado"]
    assert "Capitulo 1" in linhas[0] and "Capitulo 2" in linhas[1] and "Capitulo 3" in linhas[2]
    assert all(re.search(r"\[d\d+:c\d+\]", x) for x in linhas)
    assert "nao substitui a fonte" in out
    assert tb.seen                                      # trechos de itens conferidos podem ser citados


def test_ausencia_no_estudo_nao_e_declarada_ausencia_no_documento(tmp_path):
    """Teste 6 (mecanismo): o indice nao registra o conceito -> manda conferir na busca, nao afirma ausencia."""
    st, est, doc, _ = _estudado(tmp_path)
    out = Toolbox(st, None, tmp_path / "arquivos")._t_listar_documentos(documento_id=doc, conceito="taxa de lucro")
    assert "nao registra o conceito" in out and "confira com buscar_documentos" in out


def test_sumario_cobre_o_documento_inteiro_e_mostra_os_assuntos(tmp_path):
    """Antes: o sumario mostrava as 60 primeiras secoes (num livro, prefacios); o fim do livro nao aparecia."""
    st, est, doc, _ = _estudado(tmp_path, extras=25)            # 3 capitulos x 26 secoes = mais de 60
    tb = Toolbox(st, None, tmp_path / "arquivos")
    out = tb._t_listar_documentos(documento_id=doc)
    assert "visao do documento inteiro" in out and "Capitulo 3 Conclusao" in out
    assert "| assunto: Parte sobre valor de uso" in out and "Estudo:" in out
    fichas = tb._t_listar_documentos(documento_id=doc, secao="Capitulo 2")
    assert fichas.startswith("(fichamento do estudo") and "remete a: capitulo 1" in fichas


def test_reprocessar_desatualiza_as_fichas_sem_apagar(camp, tmp_path):
    """Teste 9: depois do reprocessamento os ids mudam; as fichas antigas ficam como historico e nao sao usadas."""
    arq = tmp_path / "livro.md"
    _livro(arq)
    doc = camp.import_file(arq, "livro.md")["doc_id"]
    camp._estudo_chat = ficheiro
    camp.estudar_documento(doc)
    camp.estudos[doc]["thread"].join(20)
    assert camp.estado_estudo(doc)["completo"]
    novo = camp.reprocess_document(doc)["doc_id"]
    e = camp.estado_estudo(novo)
    assert e["estudadas"] == 0 and e["desatualizadas"] >= e["unidades"]
    assert camp.store.db.execute("SELECT COUNT(*) FROM estudo_unidades WHERE doc_id=?", (doc,)).fetchone()[0] > 0
    assert "ainda nao foi estudado" in camp.toolbox(camp.db.create_conversation()["id"])._t_listar_documentos(
        documento_id=novo, conceito="valor de uso")


def test_conhecimento_estudado_sobrevive_ao_reinicio_e_serve_outra_conversa(camp, tmp_path):
    """Testes 2 e 8 (mecanismo): estudado uma vez, o fichamento serve outra conversa e outro processo, sem novas
    chamadas ao modelo, com os ids dos trechos originais."""
    arq = tmp_path / "livro.md"
    _livro(arq)
    doc = camp.import_file(arq, "livro.md")["doc_id"]
    camp._estudo_chat = ficheiro
    camp.estudar_documento(doc)
    camp.estudos[doc]["thread"].join(20)
    raiz = camp.root
    camp.close()
    outro = Campanario(raiz)                         # "reinicio": nova instancia sobre os mesmos dados
    try:
        n0 = len(FakeOllama.requests)
        tb = outro.toolbox(outro.db.create_conversation()["id"])
        out = tb._t_listar_documentos(documento_id=doc, conceito="valor de uso")
        assert "definido em Capitulo 1" in out and len(FakeOllama.requests) == n0
        assert "estudado: " in tb._t_listar_documentos()
        esquema = {t["function"]["name"]: t for t in tb.schemas(has_documents=True, web=False)}
        assert "estudar_documento" in esquema
        assert set(esquema["listar_documentos"]["function"]["parameters"]["properties"]) == {"documento_id", "secao",
                                                                                              "conceito"}
        assert "completo" in tb._t_estudar_documento(doc, "estado")
    finally:
        outro.close()


def test_instrucoes_do_fichamento_sao_gerais_e_separam_texto_de_conhecimento_previo():
    assert "Nada do seu conhecimento sobre o assunto" in PROMPT
    assert "Titulo, sumario, indice" in PROMPT and "Relacao so quando o texto a estabelece" in PROMPT
    from campanario_nucleo.service import SYSTEM
    assert "Documento estudado tem fichas por parte" in SYSTEM


def test_rotas_do_estudo_e_estado_na_lista_de_documentos(camp, tmp_path):
    from fastapi.testclient import TestClient
    from campanario_nucleo.web import API_VERSION, create_app
    assert API_VERSION >= 17
    arq = tmp_path / "livro.md"
    _livro(arq)
    doc = camp.import_file(arq, "livro.md")["doc_id"]
    camp._estudo_chat = ficheiro
    cl = TestClient(create_app(camp))
    assert cl.get(f"/api/documentos/{doc}/estudo").json()["estudadas"] == 0
    assert cl.post(f"/api/documentos/{doc}/estudo").status_code == 200
    camp.estudos[doc]["thread"].join(20)
    assert cl.get(f"/api/documentos/{doc}/estudo").json()["completo"]
    item = next(d for d in cl.get("/api/documentos").json()["documents"] if d["id"] == doc)
    assert item["estudo"]["fichadas"] > 0 and item["estudo"]["em_andamento"] is False
    assert cl.get("/api/documentos/9999/estudo").status_code == 404
