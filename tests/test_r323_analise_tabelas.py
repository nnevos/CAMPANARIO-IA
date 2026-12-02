"""R3.23 — perguntas que exigem ANÁLISE (comparar, calcular, concluir), não frase pronta.

Fixtures sintéticas e de domínios diferentes (armas, carros, frutas): o motor não conhece nenhum jogo.
Os gabaritos são calculados no próprio teste por fórmula independente.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from campanario.brains import BrainExecutor, BrainRegistry, CapabilityRouter
from campanario.chat.context import RecentMessagesContextManager
from campanario.chat.document_intent import DocumentRequest, search_document
from campanario.chat.local_library import DocumentLookupFailure, LocalFactSheet, ReadOnlyLocalLibrary
from campanario.chat.service import ChatService
from campanario.utilities.service import UtilityService
from test_chat_service import InMemoryMessages, InMemorySessions
from test_r316_document_qa import Inventor, ask
from test_v9_brains import store  # noqa: F401  (fixture)

ARMAS = Path(__file__).parent / 'fixtures' / 'FIXTURE_SINTETICA_armas.md'


def gabarito_armas():
    """Dano médio × fator de crítico, calculado do texto da fixture com fórmula independente."""
    rows = re.findall(r'\|\s*([^|\n]+?)\s*\|\s*(\d*)d(\d+)\s*\|\s*([^|\n]+?)\s*\|', ARMAS.read_text(encoding='utf8'))
    best = None
    for name, n, faces, crit in rows:
        mean = int(n or 1) * (int(faces) + 1) / 2
        t = int(re.match(r'(\d+)', crit).group(1)) if re.match(r'\d', crit) else 20
        m = int(re.search(r'x(\d+)', crit).group(1)) if 'x' in crit else 2
        value = mean * (1 + (21 - t) / 20 * (m - 1))
        if best is None or value > best[1]:
            best = (name, value)
    return best


@pytest.fixture
def util(tmp_path):
    return UtilityService(tmp_path / 'u')


def put(util, name, text):
    p = util.roots[0] / name
    p.write_text(text, encoding='utf8')
    assert util.run('library.import', {'path': str(p), 'confirm': True})['status'] == 'success'


def q(util, text, hint=''):
    return search_document(util.db, DocumentRequest(text, hint))


def test_arma_mais_forte_conclui_com_calculo_e_premissas(util):
    put(util, 'Livro_Regras_X.md', ARMAS.read_text(encoding='utf8'))
    name, value = gabarito_armas()
    r = q(util, 'Qual a arma mais forte?')
    assert isinstance(r, LocalFactSheet)
    ans = r.verified_answer
    assert name in ans and f'{value:.2f}'.rstrip('0').rstrip('.').replace('.', ',') in ans
    assert 'a fonte não declara um vencedor' in ans            # não finge citação literal
    assert 'Premissas' in ans and 'Limites' in ans              # separa fato × cálculo × premissa × limite
    assert 'Fato da fonte' in ans and 'Livro_Regras_X.md' in ans
    assert ans.count('\n1. ') == 1 and '\n2. ' in ans            # ranking mostrado


def test_criterio_explicito_e_escala_ordinal(util):
    put(util, 'l.md', ARMAS.read_text(encoding='utf8'))
    assert 'Balista Portátil' in q(util, 'qual arma tem o maior alcance').verified_answer
    mx = q(util, 'qual arma tem o maior dano').verified_answer
    assert 'Balista Portátil' in mx and '24' in mx


def test_conceito_inexistente_na_tabela_e_dito_sem_inventar(util):
    put(util, 'l.md', ARMAS.read_text(encoding='utf8'))
    r = q(util, 'qual a arma mais barata')
    assert isinstance(r, DocumentLookupFailure)
    assert 'não tem uma coluna de preço' in r.message and 'Dano' in r.message
    assert 'Faca de Pedra' not in r.message                       # não respondeu "outra coisa"


def test_consulta_de_celula_por_nome_e_coluna(util):
    put(util, 'l.md', ARMAS.read_text(encoding='utf8'))
    r = q(util, 'qual o dano da Espada Longa?')
    assert 'Espada Longa — Dano: 1d8' in r.verified_answer and 'Machado' not in r.verified_answer


def test_outros_dominios_sem_conhecimento_de_jogo(util):
    put(util, 'carros.md', '# Catálogo\n\n## Carros\n\n| Modelo | Preço | Potência |\n| --- | --- | --- |\n'
        '| Alfa | R$ 80.000 | 120 |\n| Beta | R$ 150.500,50 | 210 |\n| Gama | R$ 95.000 | 150 |\n')
    assert 'Beta' in q(util, 'qual o carro mais caro?').verified_answer
    assert 'Alfa' in q(util, 'qual o carro mais barato?').verified_answer
    assert 'Beta' in q(util, 'qual o carro mais potente?').verified_answer
    miss = q(util, 'qual o carro mais rápido?')
    assert isinstance(miss, DocumentLookupFailure) and 'velocidade' in miss.message
    put(util, 'frutas.md', '# Frutas\n\n| Fruta | Vitamina C (mg) | Preço |\n| --- | --- | --- |\n'
        '| Laranja | 53 | 4,5 |\n| Acerola | 1677 | 12 |\n| Maçã | 5 | 3 |\n')
    top = q(util, 'qual a fruta mais cara', 'frutas').verified_answer
    assert 'Acerola' in top and '12' in top


def test_tabela_continuada_em_duas_secoes_e_unificada(util):
    put(util, 'c.md', '# Itens\n\n## Parte 1\n\n| Item | Poder |\n| --- | --- |\n| A | 3 |\n| B | 9 |\n\n'
        '## Parte 2\n\n| Item | Poder |\n| --- | --- |\n| C | 14 |\n| D | 2 |\n')
    ans = q(util, 'qual o item mais forte').verified_answer
    assert 'C' in ans.split('\n')[0] and '4 de 4' in ans or '4 itens' in ans


def test_pdf_e_docx_com_tabela(tmp_path):
    canvas = pytest.importorskip('reportlab.pdfgen.canvas')
    docx = pytest.importorskip('docx')
    name, _ = gabarito_armas()
    rows = [('Faca de Pedra', '1d4', '19'), ('Maça Pesada', '2d6', 'x2'), ('Balista Portátil', '3d8', '19/x3')]
    u1 = UtilityService(tmp_path / 'a')
    p = u1.roots[0] / 'armas.pdf'
    c = canvas.Canvas(str(p)); y = 780
    c.setFont('Helvetica-Bold', 14); c.drawString(50, y, 'Armas'); y -= 22; c.setFont('Helvetica', 11)
    c.drawString(50, y, 'Arma'); c.drawString(200, y, 'Dano'); c.drawString(300, y, 'Critico'); y -= 16
    for a, b, d in rows:
        c.drawString(50, y, a); c.drawString(200, y, b); c.drawString(300, y, d); y -= 16
    c.save()
    u1.run('library.import', {'path': str(p), 'confirm': True})
    assert name in q(u1, 'qual a arma mais forte').verified_answer
    u2 = UtilityService(tmp_path / 'b')
    d = docx.Document(); d.add_heading('Armas', 2); t = d.add_table(rows=1, cols=3)
    for i, h in enumerate(('Arma', 'Dano', 'Crítico')):
        t.rows[0].cells[i].text = h
    for a, b, cr in rows:
        cells = t.add_row().cells
        cells[0].text, cells[1].text, cells[2].text = a, b, cr
    pd_ = u2.roots[0] / 'armas.docx'; d.save(pd_)
    u2.run('library.import', {'path': str(pd_), 'confirm': True})
    assert name in q(u2, 'qual a arma mais forte').verified_answer


def test_sem_tabela_a_explicacao_diz_o_que_foi_tentado_nao_mensagem_generica(util):
    put(util, 'prosa.md', '# Crônica\n\nO ferreiro falou sobre espadas, machados e arcos durante o inverno.')
    r = q(util, 'qual a arma mais forte')
    assert isinstance(r, DocumentLookupFailure)
    assert 'Tentei' in r.message and 'nenhuma tabela reconhecível' in r.message
    assert 'Se você me disser' in r.message                        # diz como seguir
    assert 'Não encontrei evidências suficientes na fonte solicitada' not in r.message


@pytest.mark.asyncio
async def test_chat_direto_e_com_cerebros_entregam_a_analise_sem_chamar_modelo(util, store):
    put(util, 'Livro_Regras_X.md', ARMAS.read_text(encoding='utf8'))
    name, _ = gabarito_armas()
    for modern in (False, True):
        model = Inventor()
        chat = ChatService(InMemorySessions(), InMemoryMessages(), model, RecentMessagesContextManager(10), 'local',
                           local_library=ReadOnlyLocalLibrary(util.db), grounded_synthesis=False)
        if modern:
            chat.configure_brains(BrainExecutor(BrainRegistry.local(util.db)), CapabilityRouter(), store)
        s = chat.create_session()
        out = await ask(chat, s, 'Qual a arma mais forte no Livro de Regras X?')
        assert name in out and 'Premissas' in out and 'Anjos' not in out, (modern, out[:300])
        assert model.calls == 0
        assert 'Não encontrei evidências suficientes na fonte solicitada' not in out


@pytest.mark.asyncio
async def test_falha_pelo_caminho_com_cerebros_explica_e_nao_usa_mensagem_generica(util, store):
    put(util, 'prosa.md', '# Crônica\n\nO ferreiro falou sobre espadas, machados e arcos durante o inverno.')
    model = Inventor()
    chat = ChatService(InMemorySessions(), InMemoryMessages(), model, RecentMessagesContextManager(10), 'local',
                       local_library=ReadOnlyLocalLibrary(util.db), grounded_synthesis=False)
    chat.configure_brains(BrainExecutor(BrainRegistry.local(util.db)), CapabilityRouter(), store)
    s = chat.create_session()
    out = await ask(chat, s, 'Qual a arma mais forte no documento de prosa?')
    assert 'Tentei' in out and 'Não encontrei evidências suficientes na fonte solicitada' not in out, out[:300]
    assert model.calls == 0
