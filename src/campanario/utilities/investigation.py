"""R3.23 — investigação com tentativas (planejar → buscar → analisar → reformular → concluir/explicar).

Substitui o "uma busca e, se não achou, recusa". Para perguntas comparativas/superlativas a
investigação tenta, em ordem e dentro de limites fixos (no máximo 6 tentativas, só leitura):

  1. tabelas dos documentos selecionados;
  2. tabelas de TODA a biblioteca (se a seleção por tema estava restringindo);
  3. mesma pergunta com termos de categoria relaxados, um por vez (registrando qual foi relaxado);
  4. itens em seções (rótulo numérico por item), a comparação da R3.16.

Se nada funcionar, a explicação diz o que foi lido, que tabelas/colunas existem, o que faltou e
como seguir; nunca a mensagem genérica de "evidência insuficiente".
"""
from __future__ import annotations

import sqlite3
from typing import Any

from campanario.utilities.document_search import (QueryPlan, compare_items, comparison_answer, plan_query,
                                                  resolve_documents, _load_blocks)
from campanario.utilities.table_analysis import (Table, analyze_superlative, lookup_cell, merge_tables,
                                                 parse_tables)

MAX_ATTEMPTS = 6


def collect_tables(db: sqlite3.Connection, docs: list) -> list[Table]:
    parsed = []
    for d in docs[:60]:
        blocks = _load_blocks(db, d)
        parsed += parse_tables(blocks, d.name, d.id)
    return merge_tables(parsed)


def _describe_tables(tables: list[Table]) -> str:
    if not tables:
        return 'nenhuma tabela reconhecível'
    return '; '.join(f'«{"/".join(sorted(t for t in tb.titles if t)) or "sem título"}» '
                     f'({len(tb.rows)} linhas; colunas: {", ".join(tb.header)})' for tb in tables[:5])


def investigate(db: sqlite3.Connection, question: str, hint: str = '', *, document_id: str = '') -> dict[str, Any]:
    plan: QueryPlan = plan_query(question, hint)
    sel = resolve_documents(db, plan, document_id=document_id)
    attempts: list[dict[str, Any]] = []
    if not sel.docs:
        return {'status': 'failed', 'text': 'A biblioteca não tem documentos para analisar.', 'attempts': attempts,
                'evidence_rows': []}
    from campanario.utilities.document_search import list_docs
    tables_sel = collect_tables(db, sel.docs)
    all_docs = list_docs(db)
    category_full = list(plan.content)

    def run(tables: list[Table], category: list[str], label: str) -> Any:
        res = analyze_superlative(tables, category, plan.adjectives, plan.superlative, [])
        attempts.append({'strategy': label, 'category': category, 'tables': len(tables), 'result': res.status,
                         'reason': res.data.get('reason')})
        return res

    res = run(tables_sel, category_full, 'tabelas nos documentos selecionados')
    tables_all = tables_sel
    if res.status == 'failed' and len(all_docs) > len(sel.docs):
        tables_all = collect_tables(db, all_docs)
        res = run(tables_all, category_full, 'tabelas em toda a biblioteca')
    if res.status == 'failed' and len(category_full) > 1:
        for drop in reversed(category_full):
            if len(attempts) >= MAX_ATTEMPTS - 1:
                break
            relaxed = [c for c in category_full if c != drop]
            res = run(tables_all, relaxed, f'categoria sem «{drop}»')
            if res.status != 'failed':
                res.text = (res.text + f'\n\nObservação: não achei itens que combinassem com «{drop}»; '
                            f'analisei a categoria mais ampla.') if res.text else res.text
                break
    if res.status == 'concluded':
        return {'status': 'concluded', 'text': res.text, 'evidence_rows': res.evidence_rows, 'attempts': attempts,
                'data': res.data}
    if res.status == 'ambiguous':
        cols = ', '.join(res.data.get('columns', []))
        if res.data.get('reason') == 'theme_column_missing':
            names = {'preco': 'preço/custo', 'peso': 'peso/espaço', 'velocidade': 'velocidade', 'defesa': 'defesa/resistência',
                     'alcance': 'alcance', 'tamanho': 'tamanho', 'forca': 'força/dano'}
            return {'status': 'ambiguous', 'evidence_rows': res.evidence_rows, 'attempts': attempts, 'data': res.data,
                    'text': (f'Achei a tabela ({res.data.get("entities")} itens; colunas: '
                             f'{", ".join(res.data.get("header", []))}), mas ela não tem uma coluna de '
                             f'{names.get(res.data.get("theme"), "esse critério")}, então não posso ranquear por isso '
                             f'sem inventar. Colunas comparáveis: {cols}. Se esse dado está em outra tabela ou página, '
                             'diga qual (ou envie o trecho) e eu cruzo as tabelas.')}
        return {'status': 'ambiguous', 'evidence_rows': res.evidence_rows, 'attempts': attempts, 'data': res.data,
                'text': (f'Encontrei {res.data.get("entities")} itens comparáveis (tabela com colunas: '
                         f'{", ".join(res.data.get("header", []))}), mas a pergunta não indica qual critério usar '
                         f'e a tabela não tem uma coluna óbvia de "força". Colunas numéricas disponíveis: {cols}. '
                         'Diga o critério (ex.: maior valor de uma dessas colunas) e eu calculo e comparo.')}
    # Estratégia 4: itens em seções com rótulo numérico.
    readable = [(d, _load_blocks(db, d)) for d in sel.docs]
    readable = [(d, b) for d, b in readable if b]
    cmp = compare_items(readable, plan) if readable else {'status': 'insufficient_items'}
    attempts.append({'strategy': 'itens em seções com rótulo numérico', 'result': cmp['status']})
    if cmp['status'] == 'ranked':
        return {'status': 'concluded', 'text': comparison_answer(cmp), 'attempts': attempts, 'evidence_rows': [],
                'section_comparison': cmp}
    if cmp['status'] == 'ambiguous':
        return {'status': 'ambiguous', 'text': comparison_answer(cmp), 'attempts': attempts, 'evidence_rows': []}
    read = ', '.join(d.name for d in sel.docs[:4])
    tried = '; '.join(f'{a["strategy"]} → {a["result"]}' for a in attempts)
    return {'status': 'failed', 'evidence_rows': [], 'attempts': attempts,
            'text': (f'Analisei {read} e não consegui montar uma comparação. Tentei: {tried}. '
                     f'O que existe nos documentos: {_describe_tables(tables_all)}. '
                     f'Termos de categoria procurados: {", ".join(category_full) or "nenhum"}. '
                     'Provável falta: uma tabela/lista dessa categoria com valores comparáveis (se o conteúdo está em '
                     'imagem/PDF digitalizado, é preciso OCR) ou o nome exato da categoria como aparece no livro. '
                     'Se você me disser o nome da tabela ou da coluna, eu refaço a análise.')}


def lookup(db: sqlite3.Connection, question: str, hint: str = '') -> Any:
    plan = plan_query(question, hint)
    sel = resolve_documents(db, plan)
    if not sel.docs:
        return None
    return lookup_cell(collect_tables(db, sel.docs), question)
