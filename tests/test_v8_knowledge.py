"""V8 integration tests: real fixture files are ingested; no canned model answers."""


from __future__ import annotations


import hashlib


import json


import sqlite3


from pathlib import Path


import pytest


from campanario.model.protocol import ModelChunk


from campanario.utilities.service import UtilityService


@pytest.fixture
def util(tmp_path):
    return UtilityService(tmp_path / 'utility')


def import_text(util, name, content):
    path = util.roots[0] / name
    path.write_text(content, encoding='utf8')
    result = util.run('library.import', {'path': str(path), 'confirm': True})
    assert result['status'] == 'success', result
    return result['result']


def test_markdown_copy_metadata_sections_retrieval_and_restart(util):
    content = '# Regras de Exemplo\n\n## Ocultista em 20% de NEX\n\nO Ocultista recebe a Marca Simulada Alfa.\n'
    doc = import_text(util, 'Ordem Paranormal - Exemplo.md', content)
    assert doc['state'] == 'available'
    uid = doc['id']
    info = util.run('library.document', {'document_id': uid, 'include_markdown': True})['result']
    assert info['markdown'] == content
    assert info['sha256'] == hashlib.sha256(content.encode()).hexdigest()
    assert info['version'].startswith('8.')
    assert (util.docs / (uid + '.md')).read_text() == content
    result = util.run('library.retrieve', {'query': 'O que Ocultista ganha em 20% de NEX?',
                                           'document_hint': 'Ordem Paranormal'})['result']
    assert result['status'] == 'found' and result['evidence']
    assert 'Marca Simulada Alfa' in result['evidence'][0]['excerpt']
    assert result['evidence'][0]['section'] == 'Ocultista em 20% de NEX'
    assert result['evidence'][0]['evidence_id'].startswith('library:')
    again = UtilityService(util.base)
    assert again.run('library.document', {'document_id': uid})['result']['state'] == 'available'
    assert again.run('library.retrieve', {'query': 'Ocultista 20% NEX'})['result']['evidence']
    assert again.run('library.import', {'path': str(util.roots[0]/'Ordem Paranormal - Exemplo.md'),
                                        'confirm': True})['result']['duplicate_id'] == uid


def test_source_miss_and_missing_document_never_claims_lookup(util):
    import_text(util, 'outro.txt', 'Um manual sem qualquer progressão do personagem.')
    result = util.run('library.retrieve', {
        'query': 'O que Ocultista ganha em 20% de NEX?', 'document_hint': 'Ordem Paranormal',
    })['result']
    assert result['status'] == 'not_found' and not result['evidence']
    miss = util.run('library.document', {'document_id': 'missing'})
    assert miss['status'] == 'failed'


def test_document_compare_no_auto_resolution(util):
    a = import_text(util, 'um.md', '# Procedimento\n\nO selo é azul.\n')
    b = import_text(util, 'dois.md', '# Procedimento\n\nO selo é vermelho.\n')
    diff = util.run('library.compare', {'document_a': a['id'], 'document_b': b['id']})['result']
    assert not diff['identical_content'] and '-O selo é azul.' in diff['diff']
    assert '+O selo é vermelho.' in diff['diff']


def test_csv_xlsx_and_json_deterministic_analysis(util):
    pandas = pytest.importorskip('pandas')
    openpyxl = pytest.importorskip('openpyxl')
    csv_doc = import_text(util, 'vendas.csv',
                          'mes,produto,valor\n2026-01,Livro,10\n2026-02,Livro,20\n2026-02,Jogo,35\n')
    res = util.run('data.inspect', {'document_id': csv_doc['id']})
    assert res['status'] == 'success' and res['result']['rows'] == 3
    group = util.run('data.analyze', {'document_id': csv_doc['id'], 'operation': 'group',
                                     'group_by': 'produto', 'column': 'valor'})['result']
    assert group['result'][0]['valor'] == 35
    trend = util.run('data.analyze', {'document_id': csv_doc['id'], 'operation': 'trend',
                                     'period_column': 'mes', 'column': 'valor'})['result']
    assert trend['result'][1]['valor'] == 55
    assert trend['result'][1]['change_absolute'] == 45
    xls = util.roots[0] / 'vendas.xlsx'
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'Vendas'
    ws.append(['produto', 'valor']); ws.append(['Livro', 5]); ws.append(['Jogo', 7]); wb.save(xls)
    imported = util.run('library.import', {'path': str(xls), 'confirm': True})
    assert imported['status'] == 'success'
    assert util.run('data.inspect', {'document_id': imported['result']['id']})['result']['rows'] == 2
    jd = import_text(util, 'estoque.json', '[{"produto":"Caderno","valor":6}]')
    assert util.run('data.inspect', {'document_id': jd['id']})['result']['rows'] == 1
    failed = util.run('data.analyze', {'document_id': csv_doc['id'], 'operation': 'unsafe_python',
                                      'code': 'import os; os.remove("something")'})
    assert failed['status'] == 'failed'
    assert not util.run('data.inspect', {'document_id': 'not-a-document'})['status'] == 'success'


def test_docx_and_pdf_provenance(util):
    docx = pytest.importorskip('docx')
    d = docx.Document()
    d.add_heading('Regras de Personagem', 1)
    d.add_paragraph('O item da planilha de exemplo é bronze.')
    d.add_table(rows=2, cols=2)
    p = util.roots[0] / 'regras.docx'; d.save(p)
    r = util.run('library.import', {'path': str(p), 'confirm': True})
    assert r['status'] == 'success'
    info = util.run('library.document', {'document_id': r['result']['id'],
                                         'include_markdown': True})['result']
    assert '# Regras de Personagem' in info['markdown'] and 'bronze' in info['markdown']
    reportlab = pytest.importorskip('reportlab.pdfgen.canvas')
    pdf = util.roots[0] / 'impresso.pdf'
    canvas = reportlab.Canvas(str(pdf))
    canvas.drawString(40, 700, 'O Ocultista em 20% de NEX recebe Selo Ficticio Bronze.')
    canvas.showPage(); canvas.save()
    result = util.run('library.import', {'path': str(pdf), 'confirm': True})
    assert result['status'] == 'success'
    reply = util.run('library.retrieve', {'query': 'Ocultista em 20% de NEX?'})['result']
    assert any(hit['page'] == 1 and 'Selo Ficticio Bronze' in hit['excerpt']
               for hit in reply['evidence'])


def test_scanned_pdf_is_identified_without_invented_text(util):
    pypdf = pytest.importorskip('pypdf')
    pdf = util.roots[0] / 'digitalizado.pdf'
    writer = pypdf.PdfWriter(); writer.add_blank_page(width=400, height=300)
    with pdf.open('wb') as f: writer.write(f)
    result = util.run('library.import', {'path': str(pdf), 'confirm': True, 'ocr': False})
    assert result['status'] == 'success'
    assert result['result']['state'] == 'partial'
    assert not result['result']['indexed_sections']
    assert (util.docs / (result['result']['id'] + '.pdf')).is_file()


class NeverTrustModel:
    def __init__(self): self.calls = 0
    async def health(self): return True
    async def stream(self, request):
        self.calls += 1
        yield ModelChunk(text='RESPOSTA_INVENTADA')
        yield ModelChunk(text='', done=True)


def test_growth_does_not_invent_zero_for_missing_month(util):
    imported = import_text(util, 'pontos.csv',
        'mes,produto,valor\n2026-01,Livro,3\n2026-02,Jogo,7\n2026-02,Livro,10\n')
    outcome = util.run('data.analyze', {
        'document_id': imported['id'], 'operation': 'growth',
        'group_by': 'produto', 'period_column': 'mes', 'column': 'valor',
    })['result']
    assert outcome['excluded_missing_endpoint'] == ['Jogo']
    assert all(r['product'] != 'Jogo' for r in outcome['result'])


def test_local_document_fts_index_is_persistent_if_supported(util):
    imported = import_text(util, 'exemplo.txt',
                           'O índice catalogado contém a evidência kappa no volume 9.')
    with util.connect() as db:
        try:
            size = db.execute('SELECT count(*) FROM document_fts').fetchone()[0]
        except sqlite3.OperationalError:
            pytest.skip('SQLite compiled without FTS5')
        assert size >= 1
    reopened = UtilityService(util.base)
    hits = reopened.run('library.retrieve', {'query': 'índice evidência kappa'})['result']['evidence']
    assert hits and hits[0]['document_id'] == imported['id']
    assert hits[0]['method'].startswith('fts5+')  # R3.16: FTS5 pré-seleciona, BM25 ordena
