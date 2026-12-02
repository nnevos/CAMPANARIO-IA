"""Tabelas de progressão por classe (fixture SINTÉTICA, rotulada) — caso 'Ocultista em 20% de NEX'.

Os valores abaixo são inventados para o teste. O livro REAL de Ordem Paranormal não foi
exercitado e segue pendente de homologação.
"""
from __future__ import annotations

import pytest

from campanario.chat.document_intent import DocumentRequest, search_document
from campanario.chat.local_library import DocumentLookupFailure, LocalFactSheet
from campanario.utilities.service import UtilityService

ROWS = {'Combatente': [('5%', 'Ataque Simulado Beta'), ('20%', 'Golpe Sintético Gama'), ('35%', 'Fúria Fictícia Delta')],
        'Ocultista': [('5%', 'Marca Simulada Alfa'), ('20%', 'Talento Sintético Épsilon'), ('35%', 'Ritual Fictício Zeta')]}
QUESTIONS = ('O que o Ocultista ganha em 20% de NEX?', 'o ocultista ganha o que com 20 por cento de nex',
             'ocultista 20% nex', 'qual habilidade o ocultista recebe com nex 20%')


def md():
    out = '# FIXTURE SINTÉTICA — Regras de Teste\n\n'
    for c, rows in ROWS.items():
        out += f'## {c}\n\n| NEX | Habilidade |\n| --- | --- |\n' + ''.join(f'| {a} | {b} |\n' for a, b in rows) + '\n'
    return out


def build(tmp_path, fmt):
    util = UtilityService(tmp_path / 'u')
    if fmt == 'md':
        path = util.roots[0] / 'regras.md'; path.write_text(md(), encoding='utf8')
    elif fmt == 'docx':
        docx = pytest.importorskip('docx')
        d = docx.Document(); d.add_heading('FIXTURE SINTÉTICA — Regras de Teste', 1)
        for c, rows in ROWS.items():
            d.add_heading(c, 2); t = d.add_table(rows=1, cols=2)
            t.rows[0].cells[0].text, t.rows[0].cells[1].text = 'NEX', 'Habilidade'
            for a, b in rows:
                r = t.add_row().cells; r[0].text, r[1].text = a, b
        path = util.roots[0] / 'regras.docx'; d.save(path)
    else:
        canvas = pytest.importorskip('reportlab.pdfgen.canvas')
        path = util.roots[0] / 'regras.pdf'; c = canvas.Canvas(str(path)); y = 780
        for cl, rows in ROWS.items():
            c.setFont('Helvetica-Bold', 14); c.drawString(50, y, cl); y -= 22; c.setFont('Helvetica', 11)
            c.drawString(50, y, 'NEX'); c.drawString(150, y, 'Habilidade'); y -= 16
            for a, b in rows:
                c.drawString(50, y, a); c.drawString(150, y, b); y -= 16
            y -= 20
        c.save()
    assert util.run('library.import', {'path': str(path), 'confirm': True})['status'] == 'success'
    return util


@pytest.mark.parametrize('fmt', ['md', 'docx', 'pdf'])
def test_linha_da_tabela_da_classe_certa(tmp_path, fmt):
    util = build(tmp_path, fmt)
    for q in QUESTIONS:
        r = search_document(util.db, DocumentRequest(q, ''))
        assert isinstance(r, LocalFactSheet), (fmt, q, r)
        assert 'Talento Sintético Épsilon' in r.verified_answer, (fmt, q, r.verified_answer)
        assert 'Golpe Sintético Gama' not in r.verified_answer and 'Marca Simulada Alfa' not in r.verified_answer
    c = search_document(util.db, DocumentRequest('quais habilidades do combatente em 20% de NEX', ''))
    assert 'Golpe Sintético Gama' in c.verified_answer and 'Épsilon' not in c.verified_answer


@pytest.mark.parametrize('fmt', ['md', 'docx', 'pdf'])
def test_classe_inexistente_nao_recebe_a_tabela_de_outra(tmp_path, fmt):
    util = build(tmp_path, fmt)
    r = search_document(util.db, DocumentRequest('O que o Investigador ganha em 20% de NEX?', ''))
    assert isinstance(r, DocumentLookupFailure) and 'investigador' in r.message.lower()
    assert 'Golpe' not in r.message and 'Talento' not in r.message  # nenhum valor de outra classe


def test_valor_inexistente_na_tabela_nao_inventa(tmp_path):
    util = build(tmp_path, 'md')
    r = search_document(util.db, DocumentRequest('O que o Ocultista ganha em 99% de NEX?', ''))
    assert isinstance(r, DocumentLookupFailure)
