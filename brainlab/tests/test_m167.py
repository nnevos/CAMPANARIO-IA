"""M16.7 — mecanismos adaptados de projetos de referencia (ARCHITECTURE_REVIEW §29, docs/PESQUISA_M167_REFERENCIAS.md).

- mapa do documento INTEIRO sem amostragem (ReadAgent: a memoria de essencia cobre todas as paginas);
- evidencia literal em cada item da ficha, localizada no proprio trecho (RAGFlow: claims com `evidence.quote`);
- as fichas entram na mesma busca que os trechos (RAPTOR 'collapsed tree', LlamaIndex DocumentSummaryIndex).

Deterministicos/simulados (o "modelo" do estudo e roteirizado). Provam o mecanismo, nao a qualidade do gpt-oss.
"""
from __future__ import annotations

import json
import re

from test_m166 import _estudado, _texto_de, ficheiro

from campanario_nucleo.conhecimento.estudo import PROMPT, Estudo
from campanario_nucleo.conhecimento.store import KnowledgeStore
from campanario_nucleo.tools import Toolbox


def _plano(path, n=300):
    """Documento com muitas secoes no MESMO nivel (como o TXT real de 439 secoes que motivou a correcao)."""
    path.write_text("\n\n".join(f"# Regra {k:03d} Assunto {k}\n\n" + (f"Conteudo proprio da regra {k}. " * 20)
                                for k in range(n)), encoding="utf-8")


def test_mapa_cobre_todas_as_secoes_sem_amostragem(tmp_path):
    arq = tmp_path / "regras.md"
    _plano(arq)
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    doc = st.add_file(arq)["doc_id"]
    out = Toolbox(st, None, tmp_path / "arq")._t_listar_documentos(documento_id=doc)
    assert "documento INTEIRO" in out and "grupos consecutivos por linha" in out
    assert all(f"Regra {k:03d}" in out for k in range(300))           # 3.2.6: so 1 a cada 4 aparecia
    assert len([ln for ln in out.splitlines() if ln.startswith("- ")]) <= 80
    assert len(out) < 16000


def test_mapa_escolhe_o_nivel_dos_titulos_que_separa_o_documento(tmp_path):
    """Caminhos de secao com o mesmo topo (PDF/Docling: 'Livro > Capitulo N > ...'): agrupar pelo topo dava 1 linha."""
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    tb = Toolbox(st, None, tmp_path / "arq")
    secs, seq = [], 0
    for c in range(1, 9):
        for k in range(12):
            secs.append({"section": f"Livro > Capitulo {c} > {c}.{k} Item", "first_chunk": f"d1:c{seq}", "chunks": 2,
                         "page": None})
            seq += 2
    out = tb._mapa({"name": "livro.pdf"}, secs, [(0, 3, "Abertura. Resto"), (50, 52, "Meio do livro")], "Estudo: 2.")
    linhas = [ln for ln in out.splitlines() if ln.startswith("- ")]
    assert "agrupado pelo nivel 2" in out and len(linhas) == 8
    assert all(f"Livro > Capitulo {c} " in linhas[c - 1] for c in range(1, 9))
    assert "| assunto: Abertura" in linhas[0] and "| assunto: Meio do livro" in linhas[2]


def test_mapa_junta_os_assuntos_de_todas_as_partes_estudadas(tmp_path):
    st, _est, doc, _ = _estudado(tmp_path, extras=40)             # 3 capitulos x 41 secoes: linhas agrupadas
    out = Toolbox(st, None, tmp_path / "arq")._t_listar_documentos(documento_id=doc)
    assert "grupos consecutivos por linha" in out
    com_assunto = [ln for ln in out.splitlines() if ln.startswith("- ") and "| assunto:" in ln]
    sem = [ln for ln in out.splitlines() if ln.startswith("- ") and "| assunto:" not in ln]
    assert com_assunto and not sem                                  # 3.2.6: so a linha cuja 1a secao abria unidade


def _com_evidencia(messages):
    """Ficha roteirizada com evidencia: uma copiada do trecho, uma inventada, uma copiada de OUTRO trecho da unidade."""
    nota = json.loads(ficheiro(messages))
    texto = messages[-1]["content"]
    ids = re.findall(r"^\[(d\d+:c\d+)\]", texto, flags=re.M)
    for c in nota["conceitos"]:
        if c["papel"] == "definido":
            c["evidencia"] = "valor de uso e a utilidade de uma coisa"                     # literal
        elif c["papel"] == "desenvolvido":
            c["evidencia"] = "o valor de uso e a base material da troca"               # literal (pontuacao ignorada)
    for a in nota["afirmacoes"]:
        if "abolicao" in a["texto"]:
            a["evidencia"] = "o autor defende a abolicao imediata dos mercados"         # nao esta no texto
    if len(ids) > 1 and "Definicao: valor de uso" in texto:                   # id errado, frase de outro trecho
        nota["afirmacoes"].append({"tipo": "dado", "texto": "valor de uso e a utilidade de uma coisa para quem a usa",
                                   "evidencia": "valor de uso e a utilidade de uma coisa para quem a usa",
                                   "trechos": [ids[-1]]})
    return json.dumps(nota)


def _estudado_ev(tmp_path, extras=2):
    from test_m166 import _livro
    arq = tmp_path / "livro.md"
    _livro(arq, extras)
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    doc = st.add_file(arq)["doc_id"]
    est = Estudo(st)
    est.estudar(doc, _com_evidencia, _texto_de(st))
    return st, est, doc


def test_evidencia_literal_e_localizada_no_trecho_e_a_inventada_fica_a_conferir(tmp_path):
    assert "copie do trecho, palavra\n  por palavra" in PROMPT
    st, est, doc = _estudado_ev(tmp_path)
    notas = [json.loads(r["nota"]) for r in st.db.execute("SELECT nota FROM estudo_unidades WHERE status='ok'")]
    itens = [x for n in notas for lst in ("conceitos", "afirmacoes") for x in n[lst]]
    definido = next(x for x in itens if x.get("papel") == "definido")
    assert definido["conferido"] and definido["evidencia"].startswith("valor de uso e a utilidade")
    falsa = next(x for x in itens if "abolicao" in x.get("texto", ""))
    assert not falsa["conferido"] and "evidencia" not in falsa                   # citacao inventada nao e guardada
    fichas, _ = est.fichas(doc, "Capitulo 1")
    assert "«valor de uso e a utilidade de uma coisa»" in fichas


def test_evidencia_achada_em_outro_trecho_da_parte_corrige_o_id(tmp_path):
    st, _est, _doc = _estudado_ev(tmp_path)
    corrigidos = []
    for (nota,) in st.db.execute("SELECT nota FROM estudo_unidades WHERE status='ok'"):
        for a in json.loads(nota)["afirmacoes"]:
            if a.get("tipo") == "dado" and a.get("evidencia"):
                corrigidos.append(a)
    assert corrigidos, "a parte da definicao precisa ter mais de um trecho para este teste"
    for a in corrigidos:                                            # o id aponta para o trecho que contem a frase
        assert "valor de uso e a utilidade de uma coisa" in st.chunk(a["trechos"][0]).text


def test_busca_de_trechos_traz_as_fichas_que_casam_e_so_conferidos_contam_como_vistos(tmp_path):
    st, est, doc, _ = _estudado(tmp_path)
    tb = Toolbox(st, None, tmp_path / "arq")
    out = tb._t_buscar_documentos("valor de uso troca", documento_id=doc)
    assert "Do estudo do documento" in out and "nao substituem o trecho" in out
    bloco = out.split("Do estudo do documento")[1]
    assert "Capitulo" in bloco and "[d1:c" in bloco
    tb2 = Toolbox(st, None, tmp_path / "arq")
    tb2._t_buscar_documentos("abolicao imediata dos mercados financeiros", documento_id=doc)
    falsa = [r for r in est.buscar("abolicao imediata dos mercados financeiros", doc, k=5) if "abolicao" in r["texto"]]
    assert falsa and all(r["vistos"] == [] for r in falsa)          # item 'a conferir' nao libera citacao
    assert "(a conferir)" in falsa[0]["texto"]


def test_conceito_sem_nome_exato_mostra_registros_proximos(tmp_path):
    st, _est, doc, _ = _estudado(tmp_path)
    out = Toolbox(st, None, tmp_path / "arq")._t_listar_documentos(documento_id=doc, conceito="valores de troca")
    assert "nao registra o conceito" in out and "Do estudo do documento" in out


def test_fichas_antigas_entram_na_busca_sem_novo_estudo_e_saem_ao_desatualizar(tmp_path):
    st, est, doc, _ = _estudado(tmp_path)
    st.db.execute("DELETE FROM estudo_busca")                       # como numa base da 3.2.6
    st.db.commit()
    assert est.buscar("valor de uso", doc) == []
    est2 = Estudo(st)                                               # reabrir: reindexa sem chamar o modelo
    assert est2.buscar("valor de uso", doc)
    est2.desatualizar(doc)
    assert est2.buscar("valor de uso", doc) == []
    assert st.db.execute("SELECT COUNT(*) FROM estudo_unidades WHERE status='desatualizado'").fetchone()[0] > 0
