"""R3.16 — recuperação documental por conteúdo (lexical, determinística, local).

Corrige as causas-raiz medidas na R3.15:

* a dica de documento ("ordem paranormal") só podia casar com o NOME do arquivo
  e, sem casar, a busca lia zero documentos e dizia "não encontrado";
* flexão (criaturas/criatura) e palavras de comando ("procure", "relacionado",
  "mais") entravam na cobertura e descartavam o trecho correto;
* uma pergunta superlativa devolvia o primeiro trecho lexical, não o maior valor;
* falha de indexação e ausência de informação eram indistinguíveis.

Nada aqui chama modelo, rede ou escreve no banco. Trechos são literais; o
ranking mostra o critério numérico efetivamente encontrado na fonte.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from typing import Any

_WORD = re.compile(r"[\wÀ-ÿ]+", re.UNICODE)
_NUMBER = re.compile(r'\b\d+(?:[.,]\d+)?\b')

# Palavras gramaticais e de comando: não identificam o conteúdo procurado.
_STOP = frozenset('''a o as os um uma uns umas de da do dos das e em no na nos nas ao aos para por pelo pela
com sem que quem qual quais quando onde como porque sobre seu sua seus suas voce voces me fale fala diga diz
eu ele ela foi era sera tem tenho existe existem ha ser estar esta acontece nao teve ou se ja tambem
procure procurar busque buscar consulte consultar veja ver encontre encontrar pesquise pesquisar mostre mostrar
liste listar cite citar informe informar responda responder analise analisar resuma resumir
arquivo arquivos documento documentos biblioteca pdf livro livros enviei enviou enviado anexo anexei
relacionado relacionada relacionados relacionadas referente sistema regras manual jogo rpg
mais menos muito pouco existe existem possui possuem favor pode poderia preciso quero gostaria
ganha ganham recebe recebem obtem obtem consegue usa usar faz funciona significa database informacoes informacao trecho trechos pagina
          ganhar receber cento porcento percentual
          entao agora depois ainda tipo bom certo ok entendi assim porem mas apenas somente so entre'''.split())

# Adjetivos de comparação: definem o critério de ordenação, não a categoria.
_ADJ_MAX = frozenset('forte fortes poderoso poderosa poderosos poderosas perigoso perigosa grande grandes alto alta '
                     'caro cara dificil letal resistente rapido rapida melhor maior superior potente potentes perigosa '
                     'devastador pesado pesada duro dura longo longa'.split())
_ADJ_MIN = frozenset('fraco fraca fracos fracas pequeno pequena baixo baixa barato barata facil lento lenta '
                     'pior menor inferior leve curto curta lenta'.split())
# Rótulos numéricos que costumam medir "força/nível/desafio" numa fonte. É uma
# lista de rótulos genéricos, nunca de respostas; o valor sempre vem do texto.
STRENGTH_LABELS = frozenset({'vd', 'nd', 'cr', 'nex', 'nivel', 'nv', 'poder', 'desafio', 'ameaca', 'level'})
_NOT_LABELS = frozenset({'pagina', 'pag', 'p', 'de', 'do', 'da', 'em', 'ate', 'a', 'e', 'o', 'com', 'cada', 'por',
                         'vez', 'vezes', 'ano', 'anos', 'dia', 'dias', 'item', 'tabela', 'capitulo', 'secao'})
_LABEL_VALUE = re.compile(r'(?<![\wÀ-ÿ])([A-Za-zÀ-ÿ]{2,14})\s*[:=]?\s*(\d{1,6}(?:[.,]\d+)?)\s*%?(?![\wÀ-ÿ])')


def fold(value: str) -> str:
    return ''.join(ch for ch in unicodedata.normalize('NFKD', str(value).casefold())
                   if not unicodedata.combining(ch))


def stem(word: str) -> str:
    """Flexão plural/gênero mínima e transparente (NÃO são sinônimos)."""
    w = fold(word)
    if len(w) > 5 and w.endswith('oes'):
        return w[:-3] + 'ao'
    if len(w) > 5 and w.endswith('aes'):
        return w[:-3] + 'ao'
    if len(w) > 4 and w.endswith('ais'):
        return w[:-3] + 'al'
    if len(w) > 5 and w.endswith('res'):
        return w[:-2]
    if len(w) > 3 and w.endswith('s') and not w.endswith('ss'):
        return w[:-1]
    return w


def stems(text: str, *, drop_stop: bool = True) -> list[str]:
    out = []
    for raw in _WORD.findall(fold(text)):
        if drop_stop and (raw in _STOP or len(raw) < 2):
            continue
        out.append(stem(raw))
    return out


@dataclass
class QueryPlan:
    query: str
    content: list[str]                 # termos de conteúdo (stems), sem comandos
    hint: list[str]                    # termos que selecionam documento
    numbers: set[str]
    superlative: str = ''              # '' | 'max' | 'min'
    adjectives: list[str] = field(default_factory=list)
    attribute_label: str = ''          # rótulo citado pela pergunta (ex.: vd)
    enumeration: bool = False
    command: bool = False             # compare/analise/resuma o documento X (leitura, não pergunta factual)


_COMMAND = re.compile(r'^\s*(?:(?:morgana|todd|campanario)[,:]?\s*)?(?:compare|comparar|analise|analisar|resuma|resumir|consulte|consultar|verifique|verificar)\b')
_ENUM = re.compile(r'\b(?:quais|liste|listar|lista|todas?|todos?|enumere)\b', re.I)


def plan_query(query: str, hint: str = '') -> QueryPlan:
    folded = fold(query)
    words = _WORD.findall(folded)
    hint_stems = set(stems(hint))
    sup = ''
    adjs: list[str] = []
    for i, w in enumerate(words):
        if w in _ADJ_MAX or w in _ADJ_MIN:
            prev = words[i - 1] if i else ''
            comparative = prev in {'mais', 'menos'} or w in {'maior', 'menor', 'melhor', 'pior', 'superior', 'inferior'}
            if comparative:
                is_min = (w in _ADJ_MIN) != (prev == 'menos')
                if w in {'maior', 'melhor', 'superior'}:
                    is_min = prev == 'menos'
                sup = 'min' if is_min else 'max'
                adjs.append(w)
    content = []
    label = ''
    compared = set(adjs)
    for raw in words:
        if raw in _STOP or len(raw) < 2 or raw in compared or raw.isdigit():
            continue
        s = stem(raw)
        if s in hint_stems:
            continue
        if raw in STRENGTH_LABELS or (raw.isalpha() and len(raw) <= 3 and raw.upper() in re.findall(r'\b[A-ZÀ-Ý]{2,3}\b', query)):
            label = label or raw
        content.append(s)
    content = list(dict.fromkeys(content))
    if not content and hint_stems:
        content = sorted(hint_stems)  # a consulta É o tema do documento (ex.: passo focado do roteador)
    return QueryPlan(query=query, content=content,
                     hint=sorted(hint_stems), numbers=set(_NUMBER.findall(query)),
                     superlative=sup, adjectives=adjs, attribute_label=label,
                     enumeration=bool(_ENUM.search(folded)), command=bool(_COMMAND.search(folded)))


# ---------------------------------------------------------------- documentos
@dataclass
class DocInfo:
    id: str
    name: str
    sha256: str
    state: str
    sections: int
    chars: int


def list_docs(db: sqlite3.Connection) -> list[DocInfo]:
    rows = db.execute('SELECT d.id,d.name,d.sha256,length(d.content) AS chars, x.state AS state '
                      'FROM documents d LEFT JOIN document_details x ON d.id=x.document_id '
                      'ORDER BY d.created DESC LIMIT 2000').fetchall()
    counts: dict[str, int] = {}
    try:
        counts = {r[0]: r[1] for r in db.execute(
            'SELECT document_id,count(*) FROM document_sections GROUP BY document_id')}
    except sqlite3.OperationalError:
        pass
    return [DocInfo(r['id'], r['name'], r['sha256'], r['state'] or 'legacy',
                    counts.get(r['id'], 0), int(r['chars'] or 0)) for r in rows]


def _load_blocks(db: sqlite3.Connection, doc: DocInfo, limit: int = 20000) -> list[dict[str, Any]]:
    try:
        rows = db.execute('SELECT rowid AS _rowid, * FROM document_sections WHERE document_id=? ORDER BY ordinal LIMIT ?',
                          (doc.id, limit)).fetchall()
    except sqlite3.OperationalError:
        rows = []
    if rows:
        return [dict(r) for r in rows]
    # Documentos antigos (sem seções): usa as páginas legadas, sem migração.
    row = db.execute('SELECT pages FROM documents WHERE id=?', (doc.id,)).fetchone()
    blocks = []
    try:
        for i, p in enumerate(json.loads(row['pages'] if row else '[]')):
            text = str(p.get('text', '')).strip()
            if text:
                blocks.append({'document_id': doc.id, 'ordinal': i, 'page': p.get('page'), 'heading': '',
                               'body': text[:2400], 'method': 'legacy',
                               'evidence_id': f'library:{doc.id}:page:{i}'})
    except (ValueError, TypeError, AttributeError):
        pass
    return blocks


@dataclass
class Selection:
    docs: list[DocInfo]
    mode: str          # explicit_id | name | content | all | none
    note: str = ''


def resolve_documents(db: sqlite3.Connection, plan: QueryPlan, *, document_id: str = '') -> Selection:
    docs = list_docs(db)
    if not docs:
        return Selection([], 'none', 'A biblioteca não tem documentos importados.')
    if document_id:
        chosen = [d for d in docs if d.id == document_id]
        return Selection(chosen, 'explicit_id' if chosen else 'none',
                         '' if chosen else 'O documento selecionado não existe mais.')
    if not plan.hint:
        return Selection(docs, 'all')
    hint = set(plan.hint)
    by_name = [d for d in docs if hint <= set(stems(d.name.replace('_', ' ').replace('.', ' '), drop_stop=False))]
    if by_name:
        return Selection(by_name, 'name')
    # Conteúdo: o tema citado pelo usuário aparece em seções de quais documentos?
    by_content = []
    for d in docs:
        if d.sections == 0 and d.chars == 0:
            continue
        for b in _load_blocks(db, d):
            if hint <= set(stems(str(b['heading']) + ' ' + str(b['body']), drop_stop=False)):
                by_content.append(d)
                break
    if by_content:
        return Selection(by_content, 'content')
    # Nunca descartar a biblioteca em silêncio: busca em tudo e avisa.
    return Selection(docs, 'all', 'Nenhum documento tem esse tema no nome nem no texto; busquei em toda a biblioteca.')


# ------------------------------------------------------------------- ranking
def _bm25(blocks: list[dict[str, Any]], terms: list[str]) -> list[tuple[float, set[str], dict[str, Any]]]:
    toks = [stems(str(b.get('trail') or b['heading']) + ' ' + str(b['body']), drop_stop=False) for b in blocks]
    n = max(1, len(blocks))
    avg = sum(len(t) for t in toks) / n or 1.0
    df = {t: sum(1 for tk in toks if t in set(tk)) for t in terms}
    out = []
    for b, tk in zip(blocks, toks):
        counts: dict[str, int] = {}
        for t in tk:
            if t in df:
                counts[t] = counts.get(t, 0) + 1
        score = 0.0
        for t, f in counts.items():
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            score += idf * (f * 2.2) / (f + 1.2 * (0.25 + 0.75 * len(tk) / avg))
        out.append((score, set(counts), b))
    return out


def _quote(doc: DocInfo, b: dict[str, Any], *, score: float, matched: set[str], total: int,
           neighbors: dict[int, dict[str, Any]], method: str) -> dict[str, Any]:
    ordinal = int(b.get('ordinal', 0))
    prev, nxt = neighbors.get(ordinal - 1), neighbors.get(ordinal + 1)
    return {'evidence_id': b['evidence_id'], 'document_id': doc.id, 'document': doc.name,
            'sha256': doc.sha256, 'page': b.get('page'), 'section': b.get('heading') or None,
            'excerpt': str(b['body'])[:1600], 'method': method, 'extraction_method': b.get('method'),
            'score': round(score, 4),
            'score_detail': {'matched_terms': sorted(matched), 'coverage': round(len(matched) / max(1, total), 3)},
            'context_before': (str(prev['body'])[-400:] if prev else ''),
            'context_after': (str(nxt['body'])[:400] if nxt else '')}


def _fts_prefilter(db: sqlite3.Connection, terms: list[str]) -> set[int] | None:
    """Pré-seleção por FTS5 com prefixo do radical (criatur* casa criatura/criaturas).

    Só acelera: o ranking final é sempre o BM25 sobre os trechos. Sem FTS5 devolve None.
    """
    try:
        query = ' OR '.join('"' + t.replace('"', '') + '"*' for t in terms[:18] if len(t) >= 3)
        if not query:
            return None
        return {r[0] for r in db.execute(
            'SELECT rowid FROM document_fts WHERE document_fts MATCH ? LIMIT 50000', (query,))}
    except sqlite3.OperationalError:
        return None


def retrieve_v2(db: sqlite3.Connection, query: str, *, document_id: str = '', document_hint: str = '',
                limit: int = 6) -> dict[str, Any]:
    query = query.strip()[:500]
    if not query:
        raise ValueError('Consulta vazia')
    limit = max(1, min(20, int(limit)))
    plan = plan_query(query, document_hint)
    sel = resolve_documents(db, plan, document_id=document_id)
    detail = [{'id': d.id, 'name': d.name, 'state': d.state, 'sections': d.sections} for d in sel.docs[:30]]
    base = {'query': query, 'searched_documents': len(sel.docs), 'documents': [d.name for d in sel.docs[:30]],
            'documents_detail': detail, 'selection': sel.mode, 'selection_note': sel.note,
            'plan': {'terms': plan.content, 'hint': plan.hint, 'superlative': plan.superlative,
                     'enumeration': plan.enumeration, 'command': plan.command},
            'note': 'Trechos literais; pertinência e veracidade externa não são garantidas.'}
    if not sel.docs:
        return {**base, 'evidence': [], 'status': 'no_documents',
                'diagnosis': sel.note or 'Nenhum documento disponível para consulta.'}
    per_doc: list[tuple[DocInfo, list[dict[str, Any]]]] = []
    for d in sel.docs:
        per_doc.append((d, _load_blocks(db, d)))
    readable = [(d, b) for d, b in per_doc if b]
    if not readable:
        return {**base, 'evidence': [], 'status': 'not_indexed',
                'diagnosis': 'Os documentos escolhidos estão salvos, mas sem texto extraído/indexado '
                             '(use Reindexar; PDF digitalizado precisa de OCR local).'}
    terms = list(plan.content)
    if sel.mode == 'content':
        # A "dica" casou com o TEXTO (não com o nome do arquivo): ela também é conteúdo da pergunta
        # (ex.: "arquivo de referência do Projeto Faro"), então participa do ranking.
        terms += [h for h in plan.hint if h not in terms]
    if not terms:
        return {**base, 'evidence': [], 'status': 'not_found',
                'diagnosis': 'A pergunta não contém termos de conteúdo para buscar.'}
    candidates: list[dict[str, Any]] = []
    method = 'bm25_stem_sections'
    fts_rows = None if plan.superlative else _fts_prefilter(db, terms)
    if fts_rows is not None:
        method = 'fts5+bm25_stem_sections'
    for d, blocks in readable:
        neighbors = {int(b.get('ordinal', i)): b for i, b in enumerate(blocks)}
        if fts_rows:
            narrowed = [b for b in blocks if b.get('_rowid') is None or b['_rowid'] in fts_rows]
            blocks = narrowed or blocks
        need = max(1, math.ceil(len(terms) * 0.5)) if len(terms) > 1 else 1
        for score, matched, b in _bm25(blocks, terms):
            if len(matched) < need:
                continue
            text = str(b['body'])
            if plan.numbers and not plan.numbers <= set(_NUMBER.findall(text)):
                continue
            boost = 0.6 * len(matched) / len(terms)
            candidates.append(_quote(d, b, score=score + boost, matched=matched, total=len(terms),
                                     neighbors=neighbors, method=method))
    known: set[str] = set()
    for _d, _blocks in readable:
        for _b in _blocks:
            known.update(stems(str(_b.get('trail') or _b['heading']) + ' ' + str(_b['body']), drop_stop=False))
    # Só bloqueia por termo ausente quando ele parece uma entidade (>= 6 letras, não conversacional).
    missing_terms = [t for t in terms if t not in known and len(t) >= 6] if len(terms) >= 2 else []
    topic_only = False
    if not candidates and plan.command and plan.hint:
        # Comando de leitura ("compare o documento de protocolo ..."): o tema do documento basta.
        topic_terms = list(plan.hint)
        for d, blocks in readable:
            neighbors = {int(b.get('ordinal', i)): b for i, b in enumerate(blocks)}
            for score, matched, b in _bm25(blocks, topic_terms):
                if matched:
                    candidates.append(_quote(d, b, score=score, matched=matched, total=len(topic_terms),
                                             neighbors=neighbors, method='topic_sections'))
        topic_only = bool(candidates)
    candidates.sort(key=lambda x: (-x['score'], x['document'], str(x['page']), x['evidence_id']))
    comparison = None
    if plan.superlative:
        comparison = compare_items(readable, plan)
        if comparison['status'] == 'ranked':
            winners = {i['evidence_id'] for i in comparison['ranking'][:1]}
            first = [c for c in candidates if c['evidence_id'] in winners]
            candidates = first + [c for c in candidates if c['evidence_id'] not in winners]
    if plan.superlative:
        adjs = [fold(a) for a in plan.adjectives]
        for c in candidates:
            low = fold(c['excerpt'])
            c['states_superlative'] = any(re.search(r'\bmais\s+' + re.escape(a) + r'\b|\b' + re.escape(a) + r'\b', low)
                                          for a in adjs)
    status = 'found' if candidates else 'not_found'
    result = {**base, 'evidence': candidates[:limit], 'status': status, 'topic_only': topic_only,
              'missing_terms': [] if plan.command else missing_terms}
    if plan.superlative:
        result['comparison'] = comparison
    if status == 'not_found':
        result['diagnosis'] = ('Os documentos foram lidos (' + ', '.join(f'{d.name}: {len(b)} trechos' for d, b in readable[:5])
                               + '), mas nenhum trecho contém os termos da pergunta.')
    return result


# ------------------------------------------------------- superlativos/itens
def _item_name(block: dict[str, Any]) -> str:
    heading = str(block.get('heading') or '').split(' > ')[-1].strip()
    if heading:
        return heading
    first = str(block['body']).strip().splitlines()[0] if str(block['body']).strip() else ''
    return first[:60]


def _to_number(raw: str) -> float:
    return float(raw.replace('.', '').replace(',', '.')) if re.search(r'\d\.\d{3}\b', raw) else float(raw.replace(',', '.'))


def compare_items(readable: list[tuple[DocInfo, list[dict[str, Any]]]], plan: QueryPlan) -> dict[str, Any]:
    """Enumera os itens da categoria, extrai o atributo numérico comum e ordena.

    O critério de "mais forte" nunca é inventado: vem de um rótulo numérico que a
    própria fonte repete em vários itens (ou o rótulo citado na pergunta). Se há
    vários critérios plausíveis ou nenhum, devolve 'ambiguous'/'no_criterion'.
    """
    cat = set(plan.content)
    items = []
    for doc, blocks in readable:
        for b in blocks:
            blob = set(stems(str(b.get('trail') or b.get('heading') or '') + ' ' + str(b['body']), drop_stop=False))
            if not cat or not cat <= blob:
                continue
            labels: dict[str, float] = {}
            for m in _LABEL_VALUE.finditer(str(b['body'])):
                lab = fold(m.group(1))
                if lab in _NOT_LABELS or lab in labels:
                    continue
                try:
                    labels[lab] = _to_number(m.group(2))
                except ValueError:
                    continue
            if labels:
                items.append({'name': _item_name(b), 'labels': labels, 'doc': doc, 'block': b})
    base = {'category_terms': sorted(cat), 'items_found': len(items), 'direction': plan.superlative}
    if len(items) < 2:
        return {**base, 'status': 'insufficient_items',
                'reason': f'Encontrei {len(items)} item(ns) da categoria com valor numérico comparável; '
                          'são necessários ao menos 2 para ordenar.'}
    freq: dict[str, int] = {}
    for it in items:
        for lab in it['labels']:
            freq[lab] = freq.get(lab, 0) + 1
    common = sorted(l for l, n in freq.items() if n >= max(2, math.ceil(len(items) * 0.6)))
    if plan.attribute_label and plan.attribute_label in common:
        chosen, how = [plan.attribute_label], 'citado_na_pergunta'
    else:
        strength = [l for l in common if l in STRENGTH_LABELS]
        if len(strength) == 1:
            chosen, how = strength, 'rotulo_de_forca_unico_na_fonte'
        elif len(strength) > 1:
            return {**base, 'status': 'ambiguous', 'criteria': strength,
                    'reason': 'A fonte traz mais de um critério possível (' + ', '.join(l.upper() for l in strength)
                              + '); "mais forte" não define qual usar. Diga o critério.'}
        elif common:
            return {**base, 'status': 'ambiguous', 'criteria': common,
                    'reason': 'A fonte não indica qual número mede "força". Atributos numéricos comuns: '
                              + ', '.join(l.upper() for l in common) + '. Diga o critério desejado.'}
        else:
            return {**base, 'status': 'no_criterion',
                    'reason': 'Os itens não compartilham um atributo numérico comparável na fonte.'}
    label = chosen[0]
    usable = [it for it in items if label in it['labels']]
    usable.sort(key=lambda it: it['labels'][label], reverse=(plan.superlative == 'max'))
    top = usable[0]['labels'][label]
    tied = [it['name'] for it in usable if it['labels'][label] == top]
    ranking = [{'name': it['name'], 'value': it['labels'][label], 'document': it['doc'].name,
                'page': it['block'].get('page'), 'section': it['block'].get('heading') or None,
                'evidence_id': it['block']['evidence_id'], 'excerpt': str(it['block']['body'])[:600]}
               for it in usable]
    return {**base, 'status': 'ranked', 'criterion': label, 'criterion_source': how,
            'ranking': ranking, 'tied_top': tied if len(tied) > 1 else [],
            'items_missing_criterion': [it['name'] for it in items if label not in it['labels']][:10]}


def comparison_answer(cmp: dict[str, Any]) -> str:
    """Texto determinístico (sem modelo) para a comparação."""
    if cmp['status'] != 'ranked':
        return cmp.get('reason', 'Não foi possível comparar os itens com segurança.')
    word = 'maior' if cmp['direction'] == 'max' else 'menor'
    crit = cmp['criterion'].upper()
    r = cmp['ranking']
    where = lambda x: x['document'] + (f', página {x["page"]}' if x.get('page') else '') + (
        f', seção {x["section"]}' if x.get('section') else '')
    if cmp['tied_top']:
        head = f'Há empate no {word} {crit}: ' + ', '.join(cmp['tied_top']) + f' ({r[0]["value"]:g}).'
    else:
        head = f'Pelo critério {crit}, o {word} valor é de {r[0]["name"]} ({r[0]["value"]:g}) [{where(r[0])}].'
    lines = [head, '', f'Comparei {len(r)} itens da categoria encontrados no documento:']
    lines += [f'- {x["name"]}: {x["value"]:g} [{where(x)}]' for x in r[:12]]
    lines += ['', f'Critério: {crit} — {"citado na pergunta" if cmp["criterion_source"] == "citado_na_pergunta" else "único rótulo numérico de força/nível repetido nos itens da fonte"}. '
              'O texto não define "mais forte"; se você quis outro critério, diga qual. '
              'Itens que a extração não reconheceu podem ter ficado de fora.']
    if cmp.get('items_missing_criterion'):
        lines.append('Sem esse valor na fonte: ' + ', '.join(cmp['items_missing_criterion']) + '.')
    return '\n'.join(lines)


# ----------------------------------------------------------- linhas de tabela
_CELL_SPLIT = re.compile(r'\s{2,}|\t')


def _cells(line: str) -> list[str]:
    raw = line.strip()
    if '|' in raw:
        return [c.strip() for c in raw.strip('|').split('|')]
    return [c.strip() for c in _CELL_SPLIT.split(raw) if c.strip()]


def _is_title(line: str) -> bool:
    raw = line.strip().strip('#').strip()
    return bool(raw) and len(raw) <= 40 and len(raw.split()) <= 4 and not any(ch.isdigit() for ch in raw) \
        and len(_cells(raw)) == 1 and '|' not in raw and not raw.endswith(('.', ':', ';', ','))


def focus_table_row(excerpt: str, plan: QueryPlan, section_title: str = '') -> dict[str, Any] | None:
    """Localiza, de forma determinística, a(s) linha(s) de tabela pedida(s) por número.

    Só responde quando o "dono" da linha (título da tabela imediatamente acima, ou o
    título da seção) casa com um termo de conteúdo da pergunta: a linha 20% da tabela do
    Combatente NUNCA responde pergunta sobre o Ocultista. Sem dono compatível, devolve None.
    """
    if not plan.numbers:
        return None
    lines = [l for l in excerpt.splitlines() if l.strip()]
    wanted = set(plan.content) | set(plan.hint)
    owner, header, rows = section_title, None, []
    for line in lines:
        if set(line.strip()) <= set('|-: '):
            continue
        cells = _cells(line)
        if _is_title(line):
            owner, header = line.strip().strip('#').strip(), None
            continue
        if len(cells) >= 2:
            if header is None and not any(ch.isdigit() for ch in line):
                header = cells
                continue
            nums = set(_NUMBER.findall(cells[0]))
            if plan.numbers <= nums or plan.numbers <= set(_NUMBER.findall(line)):
                rows.append((owner, header, cells))
    if not rows:
        return None
    matching = [r for r in rows if r[0] and set(stems(r[0], drop_stop=False)) & wanted]
    if not matching:
        return None
    owners = {m[0] for m in matching}
    if len(owners) > 1:
        return {'status': 'ambiguous', 'owners': sorted(owners)}
    o, h, c = matching[0]
    pairs = [(h[i] if h and len(h) == len(c) else f'col{i + 1}', c[i]) for i in range(len(c))]
    return {'status': 'row', 'owner': o, 'pairs': pairs,
            'rows': [m[2] for m in matching]}


def table_row_answer(focus: dict[str, Any], where: str) -> str:
    if focus['status'] != 'row':
        return ('O documento tem linhas para esse valor em mais de uma tabela (' + ', '.join(focus['owners'])
                + '); diga qual delas.')
    cells = '; '.join(f'{k}: {v}' for k, v in focus['pairs'])
    return f'Na tabela «{focus["owner"]}» ({where}), a linha pedida diz — {cells}.'
