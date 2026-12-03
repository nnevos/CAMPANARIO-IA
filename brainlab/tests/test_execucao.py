"""Execucao (sessao 11): graficos e planilhas gerados no sandbox, documentos .docx/.pdf a partir de Markdown.
Testes DETERMINISTICOS (codigo fixo, sem modelo): provam o caminho sandbox -> arquivo entregue e as protecoes."""
from __future__ import annotations

import base64
import io

import pytest

from campanario_nucleo.db import Database
from campanario_nucleo.documentos_saida import parse
from campanario_nucleo.tools import Toolbox, ToolError

pytest.importorskip("matplotlib")


@pytest.fixture()
def tb(tmp_path):
    t = Toolbox(store=None, db=Database(tmp_path / "x.sqlite3"), files_dir=tmp_path / "arquivos")
    yield t
    t.close()


def test_grafico_e_planilha_saem_do_sandbox(tb):
    out = tb.call("executar_codigo", {"codigo": (
        "import matplotlib.pyplot as plt\nimport pandas as pd\n"
        "df = pd.DataFrame({'mes': ['jan', 'fev', 'mar'], 'vendas': [10, 14, 9]})\n"
        "fig, ax = plt.subplots()\nax.bar(df['mes'], df['vendas'])\nax.set_title('Vendas')\n"
        "print(salvar_grafico('vendas.png'))\n"
        "print(salvar_planilha('vendas.xlsx', {'Resumo': df, 'Linhas': [{'a': 1}, {'a': 2}]}))\n")})
    assert "vendas.png" in out and "vendas.xlsx" in out
    png = (tb.files_dir / "vendas.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 2000
    from openpyxl import load_workbook

    wb = load_workbook(tb.files_dir / "vendas.xlsx")
    assert wb.sheetnames == ["Resumo", "Linhas"] and wb["Resumo"]["B3"].value == 14
    assert {f["name"] for f in tb.files} == {"vendas.png", "vendas.xlsx"}


def test_sandbox_nao_grava_em_caminhos(tb):
    out = tb.call("executar_codigo", {"codigo": (
        "import matplotlib.pyplot as plt\nplt.plot([1, 2])\ntry:\n    plt.savefig('/tmp/fora.png')\n"
        "    print('GRAVOU')\nexcept Exception as e:\n    print('bloqueado:', e)\n")})
    assert "bloqueado" in out and "GRAVOU" not in out
    with pytest.raises(ToolError):                      # extensao fora da lista nunca e gravada
        tb._save_binary("x.exe", base64.b64encode(b"MZ").decode())
    assert not (tb.files_dir / "x.exe").exists() and not (tb.files_dir / "x.bin").exists()
    tb._save_binary("../../fora.png", base64.b64encode(b"\x89PNG").decode())
    assert (tb.files_dir / "fora.png").exists()          # nome sem caminho: fica na pasta da conversa


def test_documentos_docx_e_pdf(tb):
    tb.call("executar_codigo", {"codigo": "import matplotlib.pyplot as plt\nplt.plot([3, 1, 2])\n"
                                          "salvar_grafico('linha.png')\n"})
    md = ("# Relatório de vendas\n\nResumo com **destaque** e *ênfase*.\n\n## Números\n\n"
          "| Mês | Vendas |\n|---|---:|\n| jan | 10 |\n| fev | 14 |\n\n- primeiro\n- segundo\n\n"
          "1. passo um\n2. passo dois\n\n![Evolução](linha.png)\n\n![](nao_existe.png)\n")
    out = tb.call("salvar_documento", {"nome": "relatorio.docx", "conteudo": md})
    assert "relatorio.docx" in out and "nao_existe.png" in out
    from docx import Document

    d = Document(tb.files_dir / "relatorio.docx")
    assert d.paragraphs[0].text == "Relatório de vendas" and d.paragraphs[0].style.name == "Title"
    assert d.tables[0].cell(2, 1).text == "14" and len(d.inline_shapes) == 1
    assert any(r.bold and r.text == "destaque" for p in d.paragraphs for r in p.runs)
    pytest.importorskip("reportlab")
    tb.call("salvar_documento", {"nome": "relatorio.pdf", "conteudo": md})
    from pypdf import PdfReader

    text = PdfReader(tb.files_dir / "relatorio.pdf").pages[0].extract_text()
    assert "Relatório de vendas" in text and "passo dois" in text
    # o proprio codigo do sandbox tambem pode montar o documento
    tb.call("executar_codigo", {"codigo": "print(salvar_documento('nota.pdf', '# Nota\\n\\nTexto.'))"})
    assert (tb.files_dir / "nota.pdf").read_bytes()[:4] == b"%PDF"


def test_markdown_estrutura():
    b = parse("# T\n\ntexto\ncontinua\n\n```\ncodigo\n```\n| a | b |\n|---|---|\n| 1 | 2 |\n---\n")
    assert b == [("h", 1, "T"), ("p", "texto continua"), ("code", "codigo"), ("table", [["a", "b"], ["1", "2"]]),
                 ("hr",)]
