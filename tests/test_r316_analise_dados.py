"""Análises de dados reais: os números vêm de execução determinística, conferidos aqui por cálculo independente."""
from __future__ import annotations

import csv
import io

import pytest

pytest.importorskip('pandas')
from campanario.chat.data_intent import is_data_request, run_data_question
from campanario.utilities.service import UtilityService

VENDAS = [('Alfa', 'jan', 100, 'Sul'), ('Beta', 'jan', 250, 'Norte'), ('Alfa', 'fev', 140, 'Sul'),
          ('Beta', 'fev', 200, 'Norte'), ('Gama', 'jan', 50, 'Sul'), ('Gama', 'jan', 50, 'Sul')]


@pytest.fixture
def util(tmp_path):
    u = UtilityService(tmp_path / 'u')
    buf = io.StringIO(); w = csv.writer(buf); w.writerow(['produto', 'mes', 'valor', 'regiao']); w.writerows(VENDAS)
    (u.roots[0] / 'vendas.csv').write_text(buf.getvalue(), encoding='utf-8')
    assert u.run('library.import', {'path': str(u.roots[0] / 'vendas.csv'), 'confirm': True})['status'] == 'success'
    return u


def ask(util, q):
    return run_data_question(util.db, q)


def test_soma_media_maior_menor_conferidos_por_calculo_independente(util):
    vals = [v[2] for v in VENDAS]
    r = ask(util, 'calcule a soma de valor na planilha vendas.csv')
    assert r.status == 'grounded' and str(sum(vals)) in r.verified_answer
    r = ask(util, 'qual a média de valor na planilha vendas.csv')
    assert r.status == 'grounded' and f'{sum(vals) / len(vals):g}' in r.verified_answer
    assert f'{max(vals):g}' in ask(util, 'qual o maior valor na planilha vendas.csv').verified_answer
    assert f'{min(vals):g}' in ask(util, 'qual o menor valor na planilha vendas.csv').verified_answer


def test_contagem_total_e_por_grupo(util):
    assert str(len(VENDAS)) in ask(util, 'quantas linhas tem a planilha vendas.csv').verified_answer
    r = ask(util, 'quantas linhas por produto na planilha vendas.csv')
    assert 'Alfa: 2' in r.verified_answer and 'Gama: 2' in r.verified_answer


def test_top_n_percentual_e_duplicados(util):
    r = ask(util, 'quais os 2 maiores valor na planilha vendas.csv')
    assert r.status == 'grounded' and '250' in r.verified_answer and '200' in r.verified_answer
    r = ask(util, 'percentual de valor por produto na planilha vendas.csv')
    total = sum(v[2] for v in VENDAS)
    beta = sum(v[2] for v in VENDAS if v[0] == 'Beta')
    assert f'{beta / total * 100:.2f}%' in r.verified_answer
    r = ask(util, 'há linhas duplicadas na planilha vendas.csv')
    assert '2 linha(s) repetida(s) em 1 grupo' in r.verified_answer


def test_cruzamento_entre_duas_planilhas(util):
    (util.roots[0] / 'estoque.csv').write_text('produto,qtd\nAlfa,3\nBeta,4\nDelta,9\n', encoding='utf-8')
    util.run('library.import', {'path': str(util.roots[0] / 'estoque.csv'), 'confirm': True})
    r = ask(util, 'cruze vendas.csv com estoque.csv pela coluna produto')
    assert r.status == 'grounded' and '2 chave(s) em comum' in r.verified_answer
    assert 'delta' in r.verified_answer and 'gama' in r.verified_answer  # chaves normalizadas (sem caixa)


def test_pedido_nao_reconhecido_pede_esclarecimento_em_vez_de_responder_outra_coisa(util):
    r = ask(util, 'analise a planilha vendas.csv e me diga o sentido da vida')
    assert r.status == 'insufficient' and 'não identifiquei qual cálculo' in r.verified_answer
    assert 'média=' not in r.verified_answer  # não cai em "describe" genérico


def test_duas_colunas_numericas_exige_escolha(util):
    (util.roots[0] / 'dois.csv').write_text('item,preco,qtd\na,10,2\nb,20,3\n', encoding='utf-8')
    util.run('library.import', {'path': str(util.roots[0] / 'dois.csv'), 'confirm': True})
    r = ask(util, 'qual a soma na planilha dois.csv')
    assert r.status == 'insufficient' and ('preco' in r.verified_answer and 'qtd' in r.verified_answer)
    assert ask(util, 'qual a soma de qtd na planilha dois.csv').status == 'grounded'


def test_deteccao_de_pedido_de_dados_nao_captura_pergunta_documental():
    assert is_data_request('qual a média de valor na planilha vendas.csv')
    assert not is_data_request('qual a criatura de morte mais forte no livro')


def test_detector_de_acao_descrita_sem_execucao():
    from campanario.chat.action_claims import unverified_claims
    txt = 'Pronto! Calculei a soma da planilha e salvei o resultado.'
    assert len(unverified_claims(txt, tool_executed=False)) >= 2
    assert unverified_claims(txt, tool_executed=True) == []
    assert unverified_claims('Posso calcular isso se você enviar a planilha.', tool_executed=False) == []
