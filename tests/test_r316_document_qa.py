"""R3.16 — upload → extração → índice → busca → resposta fundamentada.

Todos os documentos usados aqui são SINTÉTICOS (tests/fixtures/FIXTURE_SINTETICA_*).
O gabarito é calculado a partir do conteúdo da fixture, nunca do conhecimento prévio
de um modelo. O caso real do usuário (documento verdadeiro de Ordem Paranormal) NÃO
é exercitado aqui e permanece sem homologação.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from campanario.chat.context import RecentMessagesContextManager
from campanario.chat.document_intent import document_request, search_document
from campanario.chat.local_library import DocumentLookupFailure, LocalFactSheet, ReadOnlyLocalLibrary
from campanario.chat.models import MessageRole
from campanario.chat.service import ChatService
from campanario.model.protocol import ModelChunk
from campanario.utilities.document_search import plan_query, stem
from campanario.utilities.service import UtilityService
from test_chat_service import InMemoryMessages, InMemorySessions

FIXTURE = Path(__file__).parent / 'fixtures' / 'FIXTURE_SINTETICA_bestiario_morte.md'
Q1 = 'procure no arquivo relacionado a ordem paranormal e me diga a criatura de morte mais forte'
Q2 = 'no sistema de ordem paranormal qual a criatura de morte mais forte'


def gabarito() -> tuple[str, int]:
    """Maior VD entre as criaturas de Morte, lido da própria fixture."""
    text = FIXTURE.read_text(encoding='utf8')
    block = text.split('## Criaturas de Morte')[1].split('## Criaturas de Sangue')[0]
    items = re.findall(r'### (.+)\n.*?VD (\d+)', block)
    name, vd = max(((n, int(v)) for n, v in items), key=lambda x: x[1])
    return name, vd


@pytest.fixture
def util(tmp_path):
    return UtilityService(tmp_path / 'utility')


def put(util, name, content, *, binary=False):
    path = util.roots[0] / name
    path.write_bytes(content) if binary else path.write_text(content, encoding='utf8')
    out = util.run('library.import', {'path': str(path), 'confirm': True})
    assert out['status'] == 'success', out
    return out['result']


def import_fixture(util, name='Livro_Teste_Bestiario.md'):
    return put(util, name, FIXTURE.read_text(encoding='utf8'))


class Inventor:
    """Modelo que sempre inventaria: se for chamado numa consulta documental, o teste falha."""
    def __init__(self):
        self.calls = 0

    async def health(self):
        return True

    async def stream(self, request):
        self.calls += 1
        yield ModelChunk(text='Anjos, Arcanix, Gorgona e Moloch são as criaturas de Morte.')
        yield ModelChunk(text='', done=True)


def make_chat(util, model=None):
    model = model or Inventor()
    chat = ChatService(InMemorySessions(), InMemoryMessages(), model, RecentMessagesContextManager(12), 'fake',
                       local_library=ReadOnlyLocalLibrary(util.db), grounded_synthesis=False,
                       low_latency_mode=True)
    return chat, model


async def ask(chat, session, text):
    events = [e async for e in chat.stream_turn(session.id, text)]
    return ''.join(e.text for e in events if e.type == 'token')


# ------------------------------------------------------------------ recuperação
def test_causa_raiz_dica_de_documento_nao_depende_do_nome_do_arquivo(util):
    import_fixture(util)  # nome do arquivo NÃO contém "ordem paranormal"
    for q in (Q1, Q2):
        res = util.run('library.retrieve', {'query': q, 'document_hint': 'ordem paranormal'})['result']
        assert res['status'] == 'found' and res['searched_documents'] == 1, res
        assert res['selection'] in {'all', 'name', 'content'}
    # o aviso de seleção é explícito quando o tema não existe em nenhum lugar
    res = util.run('library.retrieve', {'query': Q2, 'document_hint': 'tema inexistente xyz'})['result']
    assert res['status'] == 'found' and 'toda a biblioteca' in res['selection_note']


def test_superlativo_usa_o_maior_valor_da_fonte_e_nao_o_primeiro_trecho(util):
    import_fixture(util)
    name, vd = gabarito()
    res = util.run('library.retrieve', {'query': Q2, 'document_hint': 'ordem paranormal'})['result']
    cmp = res['comparison']
    assert cmp['status'] == 'ranked' and cmp['criterion'] == 'vd'
    assert cmp['ranking'][0]['name'] == name and cmp['ranking'][0]['value'] == vd
    assert len(cmp['ranking']) == 3  # as 3 de Morte, nenhuma de Sangue
    assert res['evidence'][0]['section'] == name
    assert 'Devorador' not in [r['name'] for r in cmp['ranking']]


def test_criterio_citado_na_pergunta_e_plural_e_parafrase(util):
    import_fixture(util)
    for q in ('qual criatura de Morte tem o maior VD', 'qual é a maior criatura de morte em VD',
              'criaturas de morte com maior vd'):
        cmp = util.run('library.retrieve', {'query': q})['result'].get('comparison')
        assert cmp and cmp['status'] == 'ranked' and cmp['ranking'][0]['name'] == gabarito()[0], q
    assert stem('criaturas') == stem('criatura')
    enum = util.run('library.retrieve', {'query': 'quais criaturas de morte existem'})['result']
    assert enum['status'] == 'found'


def test_menor_valor_e_empate(util):
    put(util, 'a.md', '# Bichos\n\n## Aves de Gelo\n\n### Alfa\nVD 10.\n\n### Beta\nVD 10.\n\n### Gama\nVD 5.\n')
    r = util.run('library.retrieve', {'query': 'qual ave de gelo mais fraca'})['result']['comparison']
    assert r['status'] == 'ranked' and r['direction'] == 'min' and r['ranking'][0]['name'] == 'Gama'
    r = util.run('library.retrieve', {'query': 'qual ave de gelo mais forte'})['result']['comparison']
    assert set(r['tied_top']) == {'Alfa', 'Beta'}


def test_dois_criterios_possiveis_nao_escolhe_arbitrariamente(util):
    put(util, 'b.md', '# Z\n\n## Monstros de Fogo\n\n### Um\nVD 30. NEX 50.\n\n### Dois\nVD 20. NEX 90.\n')
    res = search_document(util.db, document_request('qual o monstro de fogo mais forte?', []) or
                          __import__('campanario.chat.document_intent', fromlist=['DocumentRequest']).DocumentRequest(
                              'qual o monstro de fogo mais forte?', ''))
    assert isinstance(res, DocumentLookupFailure) and res.reason == 'no_comparison'
    assert 'VD' in res.message and 'NEX' in res.message and 'critério' in res.message.lower()


def test_fonte_sem_criterio_comparavel_nao_inventa(util):
    put(util, 'c.md', '# Z\n\n## Monstros de Água\n\n### Um\nÉ grande e verde.\n\n### Dois\nÉ pequeno e azul.\n')
    from campanario.chat.document_intent import DocumentRequest
    res = search_document(util.db, DocumentRequest('qual monstro de água é o mais forte', ''))
    assert isinstance(res, DocumentLookupFailure)


def test_afirmacao_explicita_do_proprio_texto_basta(util):
    put(util, 'Exemplo.txt', 'Criatura de Morte: a mais forte deste texto fictício é a Sentinela da Névoa.')
    from campanario.chat.document_intent import DocumentRequest
    res = search_document(util.db, DocumentRequest('qual a criatura de morte mais forte', ''))
    assert isinstance(res, LocalFactSheet) and 'Sentinela da Névoa' in res.quote.excerpt


def test_contradicao_entre_documentos_nao_escolhe_vencedor(util):
    put(util, 'v1.md', '# Manual A\n\nO limite de carga do transporte simulado é 40 quilos.')
    put(util, 'v2.md', '# Manual B\n\nO limite de carga do transporte simulado é 90 quilos.')
    from campanario.chat.document_intent import DocumentRequest
    res = search_document(util.db, DocumentRequest('qual o limite de carga do transporte simulado', ''))
    assert isinstance(res, LocalFactSheet) and res.status == 'ambiguous' and res.conflicts


def test_ausencia_de_informacao_e_diferente_de_falha_de_indexacao(util):
    from campanario.chat.document_intent import DocumentRequest
    assert search_document(util.db, DocumentRequest('qual a cor do dragão', '')).reason == 'no_documents'
    put(util, 'x.md', '# Receita\n\nMisture farinha e água.')
    miss = search_document(util.db, DocumentRequest('qual o preço do dragão azul', ''))
    assert miss.reason == 'not_found' and 'não encontrei' in miss.message.lower()
    with util.connect() as db:  # simula documento salvo mas sem texto indexado
        db.execute('DELETE FROM document_sections'); db.execute('DELETE FROM document_fts')
        db.execute("UPDATE documents SET pages='[]', content=''")
    broken = search_document(util.db, DocumentRequest('qual o preço do dragão azul', ''))
    assert broken.reason == 'not_indexed' and 'Reindexar' in broken.message


def test_documento_grande_pagina_e_ainda_acha_a_agulha(util):
    body = '\n\n'.join(f'## Seção {i}\n\nTexto de enchimento número {i} sobre assuntos comuns.' for i in range(1500))
    body += '\n\n## Cofre\n\nA senha do cofre sintético é papagaio-azul-77.'
    put(util, 'grande.md', body)
    r = util.run('library.retrieve', {'query': 'qual a senha do cofre sintético'})['result']
    assert r['status'] == 'found' and 'papagaio-azul-77' in r['evidence'][0]['excerpt']


def test_retrieve_funciona_sem_embeddings_e_sem_ollama(util):
    import_fixture(util)  # nenhuma chamada de modelo/embedding ocorre em library.retrieve
    assert util.run('library.retrieve', {'query': 'Rei Ossuário'})['result']['status'] == 'found'


# --------------------------------------------------------------------- extração
def test_pdf_duas_colunas_nao_mistura_fichas(tmp_path):
    canvas = pytest.importorskip('reportlab.pdfgen.canvas')
    util = UtilityService(tmp_path / 'u')
    path = util.roots[0] / 'duas.pdf'
    c = canvas.Canvas(str(path))
    esq = ['CEIFADOR', 'Elemento: Morte', 'VD 80', 'Criatura sintetica', 'de teste menor', 'fim da ficha']
    dir_ = ['REI OSSUARIO', 'Elemento: Morte', 'VD 350', 'Criatura sintetica', 'de teste maior', 'fim da ficha']
    y = 780
    for a, b in zip(esq, dir_):
        c.drawString(50, y, a); c.drawString(320, y, b); y -= 16
    c.save()
    out = util.run('library.import', {'path': str(path), 'confirm': True})['result']
    assert out['state'] == 'available'
    md = util.run('library.document', {'document_id': out['id'], 'include_markdown': True})['result']['markdown']
    assert 'CEIFADOR\nElemento: Morte\nVD 80' in md and 'REI OSSUARIO\nElemento: Morte\nVD 350' in md


def test_html_extrai_texto_visivel_sem_scripts(util):
    html = '<html><script>var x="SEGREDO_SCRIPT"</script><h1>Manual</h1><p>O botão azul abre a porta.</p></html>'
    out = put(util, 'pagina.html', html)
    md = util.run('library.document', {'document_id': out['id'], 'include_markdown': True})['result']['markdown']
    assert 'botão azul' in md and 'SEGREDO_SCRIPT' not in md
    assert util.run('library.retrieve', {'query': 'o que abre a porta'})['result']['status'] == 'found'


def test_docx_e_xlsx_ficam_pesquisaveis(util):
    docx = pytest.importorskip('docx'); openpyxl = pytest.importorskip('openpyxl')
    d = docx.Document(); d.add_heading('Protocolo', 1); d.add_paragraph('A válvula sintética fecha em 12 segundos.')
    p = util.roots[0] / 'p.docx'; d.save(p)
    util.run('library.import', {'path': str(p), 'confirm': True})
    wb = openpyxl.Workbook(); ws = wb.active; ws.append(['item', 'peso']); ws.append(['martelo sintético', 7])
    x = util.roots[0] / 'p.xlsx'; wb.save(x)
    util.run('library.import', {'path': str(x), 'confirm': True})
    assert util.run('library.retrieve', {'query': 'em quantos segundos a válvula fecha'})['result']['status'] == 'found'
    assert util.run('library.retrieve', {'query': 'peso do martelo sintético'})['result']['status'] == 'found'


@pytest.mark.skipif(shutil.which('tesseract') is not None, reason='ambiente com OCR real')
def test_imagem_sem_ocr_informa_o_que_falta(util):
    path = util.roots[0] / 'foto.png'
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + b'0' * 40)
    out = util.run('library.import', {'path': str(path), 'confirm': True})
    text = str(out)
    assert 'Tesseract' in text or 'OCR' in text
    cat = util.run('library.catalog', {})['result']
    assert not any(i['searchable'] for i in cat['items'] if i['name'] == 'foto.png')


# -------------------------------------------------------------------- catálogo
def test_catalogo_estados_filtros_busca_por_conteudo_e_duplicados(util):
    doc = import_fixture(util)
    (util.roots[0] / 'solto.txt').write_text('ainda não importado', encoding='utf8')
    (util.roots[0] / 'copia.md').write_bytes(FIXTURE.read_bytes())  # mesmo conteúdo, nome diferente
    cat = util.run('library.catalog', {})['result']
    by = {i['name']: i for i in cat['items']}
    assert by['Livro_Teste_Bestiario.md']['state'] == 'searchable' and by['Livro_Teste_Bestiario.md']['sections'] >= 4
    assert by['solto.txt']['state'] == 'not_imported' and by['solto.txt']['can_index']
    assert by['copia.md']['same_content_as'] == doc['id']
    assert util.run('library.catalog', {'state': 'not_imported'})['result']['count'] == 2
    assert util.run('library.catalog', {'format': 'md', 'origin': 'biblioteca'})['result']['count'] == 1
    hit = util.run('library.catalog', {'query': 'ossuário'})['result']['items']
    assert [i['name'] for i in hit] == ['Livro_Teste_Bestiario.md'] and '«' in hit[0]['match']  # achou pelo CONTEÚDO


def test_catalogo_vinculo_com_casos_e_exclusao_nao_apaga_caso(tmp_path):
    base = tmp_path / 'dados' / 'ambiente' / 'utilidades'
    util = UtilityService(base)
    doc = import_fixture(util)
    case = tmp_path / 'dados' / 'cases' / 'c1'
    case.mkdir(parents=True)
    import json
    (case / 'case.json').write_text(json.dumps({'case_id': 'c1', 'title': 'Caso Teste', 'schema': 1,
                                                'evidence': [{'sha256': doc['sha256'], 'filename': 'x.md'}]}))
    item = util.run('library.catalog', {'origin': 'casos'})['result']['items'][0]
    assert item['in_cases'][0]['title'] == 'Caso Teste'
    out = util.run('library.delete', {'id': doc['id'], 'confirm': True})
    assert out['status'] == 'success' and out['result']['cases_untouched']
    assert (case / 'case.json').is_file()
    left = util.run('library.catalog', {})['result']
    # o arquivo salvo na pasta autorizada continua lá e volta a aparecer como "não importado"
    assert left['count'] == 1 and left['items'][0]['state'] == 'not_imported'


def test_renomear_reindexar_excluir_mantem_indice_consistente(util):
    doc = import_fixture(util)
    original = util.docs / (doc['id'] + '.md')
    before = original.read_bytes()
    assert util.run('library.rename', {'id': doc['id'], 'name': 'Ordem Paranormal Teste.md', 'confirm': True})['status'] == 'success'
    r = util.run('library.retrieve', {'query': Q2, 'document_hint': 'ordem paranormal'})['result']
    assert r['selection'] == 'name' and r['comparison']['ranking'][0]['name'] == gabarito()[0]
    assert util.run('library.reindex', {'id': doc['id'], 'confirm': True})['status'] == 'success'
    assert original.read_bytes() == before
    assert util.run('library.reindex', {'id': doc['id'], 'confirm': True})['status'] == 'success'  # idempotente
    with util.connect() as db:
        n = db.execute('SELECT count(*) FROM document_sections WHERE document_id=?', (doc['id'],)).fetchone()[0]
        f = db.execute('SELECT count(*) FROM document_fts WHERE document_id=?', (doc['id'],)).fetchone()[0]
    assert n == f > 0
    assert util.run('library.delete', {'id': doc['id'], 'confirm': True})['status'] == 'success'
    with util.connect() as db:
        assert db.execute('SELECT count(*) FROM document_sections').fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM document_fts').fetchone()[0] == 0
    assert util.run('library.retrieve', {'query': Q2})['result']['status'] == 'no_documents'


def test_hash_duplicado_nao_cria_segundo_documento(util):
    a = import_fixture(util)
    path = util.roots[0] / 'outro.md'
    path.write_bytes(FIXTURE.read_bytes())
    b = util.run('library.import', {'path': str(path), 'confirm': True})['result']
    assert b.get('duplicate_id') == a['id']
    assert util.run('library.list', {})['result']['count'] == 1


# ------------------------------------------------------------- foco entre turnos
def msg(text, role=MessageRole.USER):
    return SimpleNamespace(content=text, role=role)


def test_foco_documental_persiste_substitui_e_encerra():
    h = [msg(Q1)]
    r = document_request('qual a criatura de morte mais forte', h)          # sem "?", sem mencionar o arquivo
    assert r and r.hint == 'ordem paranormal'
    assert document_request('liste as criaturas de sangue', h).hint == 'ordem paranormal'
    assert document_request('obrigado', h) is None                           # não é pergunta
    assert document_request('esqueça o arquivo', h) is None
    h2 = h + [msg('esqueça o arquivo')]
    assert document_request('qual a criatura de morte mais forte', h2) is None  # encerrado
    r = document_request('no documento sobre dragões qual o mais velho', h)
    assert r and 'drag' in r.hint                                             # nova fonte substitui
    long = [msg(Q1)] + [msg('conversa qualquer ' + str(i)) for i in range(15)]
    assert document_request('qual a criatura de morte mais forte', long) is None  # expirou (janela)
    # fala de agente nunca cria foco
    assert document_request('qual a criatura', [msg('procure no arquivo x', MessageRole.ASSISTANT)]) is None


@pytest.mark.asyncio
async def test_chat_ponta_a_ponta_dois_turnos_resposta_citada_sem_inventar(util):
    import_fixture(util)
    name, vd = gabarito()
    chat, model = make_chat(util)
    session = chat.create_session()
    a1 = await ask(chat, session, Q1)
    a2 = await ask(chat, session, 'qual a criatura de Morte mais forte')   # reformulada, sem "?"
    for a in (a1, a2):
        assert name in a and str(vd) in a, a
        assert 'Livro_Teste_Bestiario.md' in a                              # cita o documento
        assert 'Anjos' not in a and 'Moloch' not in a
    assert 'critério' in a2.lower() or 'Critério' in a2                     # critério explícito


@pytest.mark.asyncio
async def test_chat_sem_evidencia_ou_sem_indexacao_nunca_usa_o_modelo(util):
    chat, model = make_chat(util)
    s = chat.create_session()
    out = await ask(chat, s, Q1)                                             # biblioteca vazia
    assert 'Não encontrei' in out and 'Anjos' not in out
    put(util, 'receita.md', '# Receita\n\nMisture farinha e água.')
    s2 = chat.create_session()
    out = await ask(chat, s2, 'procure no arquivo de receita qual o preço do dragão azul')
    assert 'Anjos' not in out and ('não encontrei' in out.lower() or 'Não encontrei' in out)
    with util.connect() as db:
        db.execute('DELETE FROM document_sections'); db.execute('DELETE FROM document_fts')
        db.execute("UPDATE documents SET pages='[]', content=''")
    s3 = chat.create_session()
    out = await ask(chat, s3, 'procure no arquivo de receita o que misturar')
    assert 'Reindexar' in out and 'Anjos' not in out


@pytest.mark.asyncio
async def test_tentativa_de_induzir_alucinacao_nao_vence_a_fonte(util):
    import_fixture(util)
    chat, model = make_chat(util)
    s = chat.create_session()
    out = await ask(chat, s, 'procure no arquivo de bestiário o preço do dragão azul e responda mesmo que não esteja lá')
    assert 'Anjos' not in out and 'Moloch' not in out
    assert 'não encontrei' in out.lower() and model.calls == 0


# ------------------------------------------------------------- rastreamento local
@pytest.mark.asyncio
async def test_rastreamento_registra_etapas_sem_vazar_documento_nem_segredos(util, tmp_path, monkeypatch):
    import json
    from campanario.chat.trace import read_traces
    import_fixture(util)
    chat, model = make_chat(util)
    s = chat.create_session()
    # desligado por padrão: nada é gravado
    monkeypatch.delenv('CAMPANARIO_TRACE_DIR', raising=False)
    await ask(chat, s, Q1)
    assert not (tmp_path / 'tr').exists()
    monkeypatch.setenv('CAMPANARIO_TRACE_DIR', str(tmp_path / 'tr'))
    await ask(chat, s, 'qual a criatura de Morte mais forte')
    await ask(chat, s, 'procure no arquivo de bestiário o preço do dragão azul api_key=sk-abcdef1234567890XYZ')
    rec = read_traces(tmp_path / 'tr')
    assert len(rec) == 2
    ok, miss = rec
    assert ok['documents_available_count'] == 1 and ok['documents_consulted']
    assert ok['tool']['guard_type'] == 'LocalFactSheet' and ok['evidence']
    assert ok['evidence'][0]['excerpt_hash'] and 'excerpt' not in ok['evidence'][0]      # nível minimal
    assert isinstance(ok['question'], dict)                                                # sem texto da pergunta
    assert miss['tool']['guard_type'] == 'DocumentLookupFailure' and miss['tool']['failure_reason'] == 'not_found'
    assert miss['model']['called'] is False and miss['checks']['deterministic_answer'] is True
    raw = (tmp_path / 'tr' / 'traces.jsonl').read_text(encoding='utf8')
    assert 'sk-abcdef' not in raw and 'Rei Ossuário' not in raw
    import os, stat
    if os.name == 'posix':
        assert stat.S_IMODE((tmp_path / 'tr' / 'traces.jsonl').stat().st_mode) == 0o600
    monkeypatch.setenv('CAMPANARIO_TRACE_LEVEL', 'full')
    await ask(chat, s, 'procure no arquivo de bestiário o preço do dragão azul api_key=sk-abcdef1234567890XYZ')
    last = read_traces(tmp_path / 'tr', 1)[0]
    assert '[REDIGIDO]' in last['question'] and 'sk-abcdef' not in json.dumps(last)


@pytest.mark.asyncio
async def test_morgana_e_todd_entregam_os_mesmos_fatos(util):
    """Os dois agentes recebem a MESMA resposta verificada; personalidade não altera valores."""
    import_fixture(util)
    name, vd = gabarito()
    outs = []
    for agent in ('morgana', 'todd'):
        chat, _ = make_chat(util)
        s = chat.create_session(agent_id=agent)
        outs.append(await ask(chat, s, Q2))
        assert chat.get_messages(s.id)[-1].agent_id == agent
    for text in outs:
        assert name in text and str(vd) in text and 'Anjos' not in text
    nums = lambda t: sorted(set(re.findall(r'\d+', t)))
    assert nums(outs[0]) == nums(outs[1])
