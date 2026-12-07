"""M16.9 — testes DETERMINISTICOS das correcoes estruturais medidas na bateria m169 (nao provam compreensao; a prova
e a bateria com modelo real: viability/m169_bateria.py --conversas)."""
from __future__ import annotations

from pathlib import Path

from campanario_nucleo.agent import _fit
from campanario_nucleo.conhecimento.ingest import parse_file, titulos_marcados
from campanario_nucleo.service import Campanario, fontes_da_parte_resumida

RST = """=====================
Guia de Estilo
=====================

Introducao curta do guia.

1) Indentacao
-------------

Use tabs de 8.

.. code-block:: python

   # comentario de exemplo nao e titulo
   x = 1

1.1) Excecoes
^^^^^^^^^^^^^

Alinhamento de continuacao.

2) Nomes
--------

Nomes descritivos.
"""


def _secoes(p: Path) -> list[str]:
    return list(dict.fromkeys(b.section for b in parse_file(p, prefer_docling=False).blocks))


def test_rst_titulos_sublinhados_por_ordem_de_aparicao(tmp_path):
    p = tmp_path / "guia.rst"
    p.write_text(RST, encoding="utf-8")
    secs = _secoes(p)
    assert "Guia de Estilo > 1) Indentacao > 1.1) Excecoes" in secs
    assert "Guia de Estilo > 2) Nomes" in secs
    assert not any("comentario" in (s or "") for s in secs)


def test_txt_com_sintaxe_rst_e_reconhecido(tmp_path):
    p = tmp_path / "guia.txt"
    p.write_text(RST, encoding="utf-8")
    assert "Guia de Estilo > 2) Nomes" in _secoes(p)


def test_markdown_setext_e_comentario_em_codigo(tmp_path):
    p = tmp_path / "doc.md"
    p.write_text("Manual\n======\n\nIntro.\n\nInstalacao\n----------\n\n```bash\n# instala dependencias\npip install x\n```\n\n"
                 "## Uso\n\nRode o programa.\n", encoding="utf-8")
    secs = _secoes(p)
    assert "Manual > Instalacao" in secs and "Manual > Uso" in secs
    assert not any("instala dependencias" in (s or "") for s in secs)


def test_include_de_c_nao_desliga_titulos_do_texto_puro(tmp_path):
    p = tmp_path / "notas.txt"
    p.write_text("REGRAS GERAIS\n\nExemplo:\n#include <stdio.h>\n\nOUTRA PARTE\n\nTexto da outra parte.\n",
                 encoding="utf-8")
    assert "OUTRA PARTE" in _secoes(p)


def test_titulos_marcados_ignora_lista_e_tabela():
    linhas = ["- item", "---", "", "| a | b |", "|---|---|"]
    assert titulos_marcados(linhas, "markdown") == {}


def _pdf_relatorio(destino: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle
    corpo = ParagraphStyle("c", fontName="Helvetica", fontSize=10, leading=14)
    h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=14, leading=18)
    h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=10, leading=14)   # subtitulo do tamanho do corpo

    def moldura(c, d):
        c.setFont("Helvetica", 8)
        c.drawString(60, A4[1] - 30, "Relatorio Corrido de Teste")
        c.drawString(60, 25, f"Pagina {d.page}")
    tabela = Table([["Coluna A", "Coluna B"], ["10", "20"], ["30", "40"]])   # com grade: o pdfplumber acha tabelas pelas linhas
    tabela.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, (0, 0, 0))]))
    texto = "Paragrafo de corpo com conteudo suficiente para ocupar a linha inteira do documento de teste. " * 3
    hist = [Paragraph("1 Primeira parte", h1), Paragraph(texto, corpo), Paragraph("1.1 Detalhe em negrito", h2),
            Paragraph(texto, corpo), tabela,
            Paragraph("2 Segunda parte", h1), Paragraph(texto, corpo), PageBreak(),
            Paragraph("3 Terceira parte", h1), Paragraph(texto, corpo), PageBreak(), Paragraph(texto, corpo)]
    SimpleDocTemplate(str(destino), pagesize=A4).build(hist, onFirstPage=moldura, onLaterPages=moldura)


def test_pdf_tabela_na_ordem_titulo_negrito_e_sem_moldura(tmp_path):
    p = tmp_path / "rel.pdf"
    _pdf_relatorio(p)
    doc = parse_file(p, prefer_docling=False)
    ordem = [(b.kind, (b.section or "").split(" > ")[-1]) for b in doc.blocks]
    assert ("text", "1.1 Detalhe em negrito") in ordem                        # negrito do tamanho do corpo
    k = ordem.index(("table", "1.1 Detalhe em negrito"))                       # tabela na secao em que aparece
    assert ordem[k + 1][1] == "2 Segunda parte"                                # e antes da secao seguinte
    tudo = "\n".join(b.text for b in doc.blocks)
    assert "Relatorio Corrido de Teste" not in tudo and "Pagina 2" not in tudo
    assert doc.stats.get("moldura_removida")


def test_resumo_da_conversa_leva_os_trechos_consultados(tmp_path):
    msgs = [{"id": 1, "role": "user", "meta": {}},
            {"id": 2, "role": "assistant", "meta": {"steps": [
                {"type": "tool", "name": "buscar_documentos", "output": "<<x>>\n[d3:c7] Sec\ntexto\n[d3:c9] Sec\ntexto"}]}},
            {"id": 9, "role": "assistant", "meta": {"steps": [
                {"type": "tool", "name": "buscar_documentos", "output": "[d3:c50] depois do resumo"}]}}]
    txt = fontes_da_parte_resumida(msgs, 5, {3: "manual.pdf"})
    assert "manual.pdf (documento_id=3): d3:c7, d3:c9" in txt and "c50" not in txt

    camp = Campanario(tmp_path / "dados")
    try:
        conv = camp.db.create_conversation()
        camp.participantes.add(conv["id"], "morgana")
        mid = camp.db.add_message(conv["id"], "user", "pergunta")
        aid = camp.db.add_message(conv["id"], "assistant", "resposta [d3:c7]", meta={"steps": msgs[1]["meta"]["steps"]})
        camp.db.set_summary(conv["id"], "- a pessoa perguntou; o agente respondeu", aid)
        tb = camp.toolbox(conv["id"])
        tb.agente_turno = "morgana"
        assert "d3:c7, d3:c9" in camp.system_prompt(camp.db.conversation(conv["id"]), tb)
        assert mid < aid
    finally:
        camp.close()


def test_fit_encurta_mas_guarda_os_ids():
    grande = "\n".join(f"[d1:c{i}] Secao\n" + "texto " * 120 for i in range(1, 6))
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"},
            {"role": "tool", "content": grande}, {"role": "tool", "content": grande},
            {"role": "assistant", "content": "a"}, {"role": "user", "content": "b"}]
    _fit(msgs, 2, 2000)
    assert "encurtado" in msgs[2]["content"] and "d1:c5" in msgs[2]["content"]


def test_html_pre_vai_cercado_e_comentario_nao_vira_secao(tmp_path):
    p = tmp_path / "pagina.html"
    p.write_text("<html><body><h1>Manual</h1><p>Intro.</p><pre># comentario de codigo\nx = 1</pre>"
                 "<h2>Uso</h2><p>Rode o programa.</p></body></html>", encoding="utf-8")
    secs = _secoes(p)
    assert "Manual > Uso" in secs
    assert not any("comentario" in (s or "") for s in secs)


def test_secoes_minusculas_juntadas_continuam_no_sumario_e_no_filtro(tmp_path):
    from campanario_nucleo.conhecimento.store import KnowledgeStore
    from campanario_nucleo.tools import Toolbox
    p = tmp_path / "faq.md"
    p.write_text("Perguntas frequentes\n====================\n\nVersao antiga.\n\nAdmissao\n--------\n\n"
                 "### Quanto custa entrar?\n\nMil reais.\n\n### Preciso ter terra propria?\n\nNao.\n\n"
                 "Entregas\n--------\n\n### Ate quando entrego?\n\nAte o dia 5.\n", encoding="utf-8")
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    try:
        did = st.add_file(p, prefer_docling=False)["doc_id"]
        n_trechos = st.db.execute("SELECT COUNT(*) FROM chunks WHERE doc_id=?", (did,)).fetchone()[0]
        assert n_trechos == 1                                   # a busca continua com um trecho so (M16.4)
        tb = Toolbox(st, None, tmp_path / "arquivos")
        mapa = tb.call("listar_documentos", {"documento_id": did})
        for t in ("Admissao", "Preciso ter terra propria?", "Entregas > Ate quando entrego?"):
            assert t in mapa
        assert "terra propria" in tb.call("listar_documentos", {"documento_id": did, "secao": "terra"})
        st.delete_document(did)
        assert st.db.execute("SELECT COUNT(*) FROM chunk_secoes").fetchone()[0] == 0
    finally:
        st.db.close()


def test_tabela_longa_avisa_onde_esta_a_tabela_inteira():
    import pandas as pd
    from campanario_nucleo.conhecimento.ingest import df_to_markdown
    md = df_to_markdown(pd.DataFrame({"a": [str(i) for i in range(75)]}))
    assert "15 de 75 linhas omitidas" in md and "abrir_tabela" in md
