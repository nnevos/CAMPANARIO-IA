"""R3.23 — análise de tabelas e listas de qualquer documento (sem regras de um jogo/domínio).

Pergunta como "qual a X mais forte/cara/rápida?" raramente tem frase pronta na fonte. Aqui o
Campanário: (1) extrai TABELAS dos trechos (Markdown, DOCX, XLSX, texto alinhado de PDF) e junta
tabelas continuadas; (2) tipa os valores (número, moeda, %, dados NdM, crítico 19/x3, escala
ordinal curto<médio<longo); (3) escolhe critérios pela pergunta (coluna citada ou adjetivo →
grupo genérico de colunas); (4) CALCULA métricas e ranqueia; (5) conclui dizendo critério,
premissas, fontes e limites. Cálculo é código; nenhum número vem do modelo.

Separação explícita no texto final: FATO DA FONTE (linhas citadas) / CÁLCULO (métricas) /
PREMISSA (o que foi assumido) / LIMITE (o que não foi considerado).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from campanario.utilities.document_search import fold, stem, stems

_DICE = re.compile(r'^\s*(\d{0,2})\s*[dD]\s*(\d{1,3})\s*(?:([+-])\s*(\d{1,3}))?\s*$')
_CRIT = re.compile(r'^\s*(?:(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?)?\s*(?:/?\s*[x×]\s*(\d{1,2}))?\s*$')
_NUM = re.compile(r'^[^\d\-+]*([-+]?\d[\d.,]*)\s*(?:%|[a-zA-Zµ²³/ ]{0,8})?$')
_EMPTY = {'', '-', '—', '–', 'n/a', 'na', 'nenhum', 'nenhuma', 'x'}
_ORDINALS = [('curto', 'medio', 'longo', 'extremo'), ('pequeno', 'medio', 'grande', 'enorme'),
             ('baixo', 'medio', 'alto'), ('fraco', 'medio', 'forte'), ('leve', 'medio', 'pesado'),
             ('lento', 'medio', 'rapido'), ('comum', 'incomum', 'raro', 'epico', 'lendario')]

# Grupos GENÉRICOS de cabeçalhos por ideia (não por domínio).
_THEMES = {
    'forca': ('dano', 'damage', 'dmg', 'ataque', 'atk', 'poder', 'forca', 'power', 'vd', 'nd', 'cr', 'nivel',
              'level', 'potencia', 'golpe', 'letalidade'),
    'preco': ('preco', 'custo', 'valor', 'price', 'cost', 'prazo_custo'),
    'velocidade': ('velocidade', 'speed', 'deslocamento', 'mov', 'movimento', 'rapidez'),
    'peso': ('peso', 'weight', 'espaco', 'carga', 'massa'),
    'defesa': ('defesa', 'armadura', 'rd', 'resistencia', 'pv', 'vida', 'hp', 'protecao', 'blindagem'),
    'alcance': ('alcance', 'range', 'distancia'),
    'tamanho': ('tamanho', 'size', 'area'),
}
_ADJ_THEME = {  # adjetivo -> (tema, direção)
    'forte': ('forca', 'max'), 'fortes': ('forca', 'max'), 'poderoso': ('forca', 'max'), 'poderosa': ('forca', 'max'),
    'potente': ('forca', 'max'), 'letal': ('forca', 'max'), 'perigoso': ('forca', 'max'), 'perigosa': ('forca', 'max'),
    'devastador': ('forca', 'max'), 'fraco': ('forca', 'min'), 'fraca': ('forca', 'min'),
    'caro': ('preco', 'max'), 'cara': ('preco', 'max'), 'barato': ('preco', 'min'), 'barata': ('preco', 'min'),
    'rapido': ('velocidade', 'max'), 'rapida': ('velocidade', 'max'), 'lento': ('velocidade', 'min'),
    'lenta': ('velocidade', 'min'), 'pesado': ('peso', 'max'), 'pesada': ('peso', 'max'),
    'leve': ('peso', 'min'), 'resistente': ('defesa', 'max'), 'duro': ('defesa', 'max'), 'dura': ('defesa', 'max'),
    'longo': ('alcance', 'max'), 'longa': ('alcance', 'max'), 'curto': ('alcance', 'min'), 'curta': ('alcance', 'min'),
    'grande': ('tamanho', 'max'), 'pequeno': ('tamanho', 'min'), 'pequena': ('tamanho', 'min'),
}


# ------------------------------------------------------------------ valores
def _to_float(raw: str) -> float | None:
    s = raw.strip()
    if not s or not re.search(r'\d', s):
        return None
    if ',' in s and '.' in s:
        s = s.replace('.', '').replace(',', '.') if s.rfind(',') > s.rfind('.') else s.replace(',', '')
    elif ',' in s:
        s = s.replace(',', '.') if re.search(r',\d{1,2}$', s) else s.replace(',', '')
    elif re.search(r'\.\d{3}(?:\.\d{3})*$', s) and s.count('.') >= 1 and not re.search(r'\.\d{1,2}$', s):
        s = s.replace('.', '')
    try:
        return float(s)
    except ValueError:
        return None


@dataclass
class Cell:
    kind: str                       # dice | crit | num | ordinal | text | none
    raw: str
    mean: float | None = None
    low: float | None = None
    high: float | None = None
    value: float | None = None
    threshold: int | None = None
    mult: int | None = None


def parse_cell(raw: str, *, crit_hint: bool = False) -> Cell:
    text = (raw or '').strip().strip('*_` ')
    if fold(text) in _EMPTY:
        return Cell('none', raw)
    m = _DICE.match(text)
    if m:
        n = int(m.group(1) or 1)
        faces = int(m.group(2))
        bonus = int(m.group(4) or 0) * (-1 if m.group(3) == '-' else 1)
        return Cell('dice', raw, mean=n * (faces + 1) / 2 + bonus, low=n + bonus, high=n * faces + bonus)
    if crit_hint or re.search(r'[x×]\s*\d', text):
        c = _CRIT.match(text)
        if c and (c.group(1) or c.group(3)):
            return Cell('crit', raw, threshold=int(c.group(1)) if c.group(1) else 20,
                        mult=int(c.group(3)) if c.group(3) else 2)
    n = _NUM.match(text)
    if n:
        v = _to_float(n.group(1))
        if v is not None:
            return Cell('num', raw, value=v)
    return Cell('text', raw)


def _ordinal_scale(values: list[str]) -> tuple[str, ...] | None:
    folded = {fold(v) for v in values if fold(v) not in _EMPTY}
    for scale in _ORDINALS:
        if folded and folded <= set(scale) and len(folded) >= 2:
            return scale
    return None


# ------------------------------------------------------------------- tabelas
@dataclass
class Row:
    name: str
    cells: list[str]
    group: str
    page: Any
    section: str
    evidence_id: str
    document: str
    document_id: str


@dataclass
class Table:
    header: list[str]
    rows: list[Row] = field(default_factory=list)
    titles: set[str] = field(default_factory=set)
    trails: set[str] = field(default_factory=set)


def _cells(line: str) -> list[str]:
    raw = line.strip()
    if '|' in raw:
        return [c.strip() for c in raw.strip('|').split('|')]
    return [c.strip() for c in re.split(r'\s{2,}|\t', raw) if c.strip()]


def _is_sep(line: str) -> bool:
    s = line.strip()
    return bool(s) and set(s) <= set('|-:— ') and '-' in s


def _title_like(line: str) -> bool:
    raw = line.strip().strip('#').strip()
    return bool(raw) and len(raw) <= 60 and len(raw.split()) <= 7 and not any(ch.isdigit() for ch in raw) \
        and len(_cells(raw)) == 1 and '|' not in raw and not raw.endswith(('.', ':', ';', ','))


def parse_tables(blocks: list[dict[str, Any]], doc_name: str, doc_id: str) -> list[tuple[list[str], list[Row], str, str]]:
    """Devolve [(header, rows, título, trilha)] por tabela física encontrada nos trechos."""
    found = []
    for b in blocks:
        lines = str(b['body']).splitlines()
        i = 0
        last_title = str(b.get('heading') or '')
        while i < len(lines):
            line = lines[i]
            if _title_like(line) and i + 1 < len(lines) and len(_cells(lines[i + 1])) >= 2:
                last_title = line.strip().strip('#').strip()
            if len(_cells(line)) >= 2 and not _is_sep(line):
                run = [line]
                sep_seen = False
                j = i + 1
                while j < len(lines) and (len(_cells(lines[j])) >= 2 or _is_sep(lines[j])):
                    if _is_sep(lines[j]):
                        sep_seen = True
                    else:
                        run.append(lines[j])
                    j += 1
                if len(run) >= 2:
                    first = _cells(run[0])
                    digit_free = not any(re.search(r'\d', c) for c in first)
                    if sep_seen or digit_free:
                        header, data = first, run[1:]
                    else:
                        header, data = [f'col{k + 1}' for k in range(len(first))], run
                    rows = []
                    for r in data:
                        cs = _cells(r)
                        if len(cs) == len(header) and cs[0]:
                            rows.append(Row(cs[0], cs, last_title, b.get('page'), str(b.get('heading') or ''),
                                            str(b['evidence_id']), doc_name, doc_id))
                    if rows:
                        found.append((header, rows, last_title, str(b.get('trail') or b.get('heading') or '')))
                i = j
                continue
            i += 1
    return found


def merge_tables(parsed: list[tuple[list[str], list[Row], str, str]]) -> list[Table]:
    merged: dict[tuple, Table] = {}
    for header, rows, title, trail in parsed:
        key = tuple(fold(h) for h in header)
        t = merged.setdefault(key, Table(header=header))
        t.rows.extend(rows)
        t.titles.add(title)
        t.trails.add(trail)
    return list(merged.values())


# ------------------------------------------------------------ colunas/métricas
@dataclass
class Metric:
    key: str            # identificador único
    label: str          # texto para o usuário
    column: str
    unit_note: str
    values: dict[int, float]   # índice da linha -> valor
    assumption: str = ''
    theme: str = ''


def _column_metrics(table: Table, col: int, rows: list[Row]) -> list[Metric]:
    header = table.header[col]
    raw = [r.cells[col] for r in rows]
    crit_hint = 'crit' in fold(header)
    cells = [parse_cell(v, crit_hint=crit_hint) for v in raw]
    kinds = [c.kind for c in cells if c.kind != 'none']
    if not kinds:
        return []
    top = max(set(kinds), key=kinds.count)
    if kinds.count(top) < max(2, int(0.6 * len(kinds))):
        return []
    theme = next((t for t, words in _THEMES.items() if any(w == stem(x) or w == x
                                                            for x in stems(header, drop_stop=False)
                                                            for w in words)), '')
    if top == 'dice':
        return [Metric(f'{col}:mean', f'{header} (média dos dados)', header, 'valor esperado de cada rolagem',
                       {i: c.mean for i, c in enumerate(cells) if c.kind == 'dice'}, theme=theme),
                Metric(f'{col}:max', f'{header} (máximo possível)', header, 'maior resultado possível',
                       {i: c.high for i, c in enumerate(cells) if c.kind == 'dice'}, theme=theme)]
    if top == 'crit':
        vals = {}
        for i, c in enumerate(cells):
            if c.kind == 'crit':
                p = (21 - c.threshold) / 20
                vals[i] = 1 + p * (c.mult - 1)
        return [Metric(f'{col}:critfactor', f'{header} (fator de crítico)', header,
                       'multiplicador médio por ataque = 1 + chance × (mult − 1)', vals, theme='critico',
                       assumption='o crítico foi lido como "margem/multiplicador" de um teste de 20 faces '
                                  '(19 = 19–20; xN = multiplicador); se o sistema usa outra regra, o fator muda')]
    if top == 'num':
        return [Metric(f'{col}:num', header, header, '', {i: c.value for i, c in enumerate(cells) if c.kind == 'num'},
                       theme=theme)]
    if top == 'text':
        scale = _ordinal_scale(raw)
        if scale:
            return [Metric(f'{col}:ord', f'{header} (escala {"<".join(scale)})', header, 'ordem da escala',
                           {i: float(scale.index(fold(v))) for i, v in enumerate(raw) if fold(v) in scale},
                           assumption=f'"{header}" foi ordenado pela escala {" < ".join(scale)}', theme=theme)]
    return []


@dataclass
class Analysis:
    status: str                     # concluded | ambiguous | failed
    text: str
    evidence_rows: list[Row] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)


def _fmt(v: float) -> str:
    return f'{v:.2f}'.rstrip('0').rstrip('.').replace('.', ',') if v != int(v) else str(int(v))


def _where(r: Row) -> str:
    return r.document + (f', página {r.page}' if r.page else '') + (f', seção {r.group or r.section}' if (r.group or r.section) else '')


def analyze_superlative(tables: list[Table], category: list[str], adjectives: list[str], direction: str,
                        named_columns: list[str]) -> Analysis:
    """Escolhe tabela(s), critério, calcula e conclui. Nunca finge que a fonte "declarou" o vencedor."""
    cat_all = set(category)
    best = None
    for t in tables:
        header_stems = [set(stems(h, drop_stop=False)) for h in t.header]
        title_meta = {s for x in (t.titles | t.trails) for s in stems(x, drop_stop=False)}
        first_col = header_stems[0] if header_stems else set()
        other_cols = set().union(*header_stems[1:]) if len(header_stems) > 1 else set()
        # termo que só aparece em coluna de valor (ex.: "dano") é CRITÉRIO, não categoria
        named_here = [c for c in cat_all if c in other_cols and c not in title_meta and c not in first_col]
        cat = cat_all - set(named_here)
        meta = first_col | title_meta | other_cols
        if cat and not (cat & meta):
            continue
        rows = []
        for r in t.rows:
            blob = {s for x in [r.group, r.section, *r.cells] for s in stems(x, drop_stop=False)} | first_col | title_meta
            if cat <= blob:
                rows.append(r)
        if rows and (best is None or len(rows) > len(best[1])):
            best = (t, rows, named_here)
    if best is None:
        return Analysis('failed', '', data={'reason': 'no_table_for_category', 'tables': len(tables)})
    table, rows, named_auto = best
    named_columns = list(named_columns) + named_auto
    metrics: list[Metric] = []
    for col in range(1, len(table.header)):
        metrics += _column_metrics(table, col, rows)
    if not metrics:
        return Analysis('failed', '', data={'reason': 'no_comparable_column', 'header': table.header,
                                            'entities': len(rows)})
    # critérios: coluna citada > tema do adjetivo > ambíguo
    mentioned = [m for m in metrics if any(s in set(stems(m.column, drop_stop=False)) for n in named_columns
                                           for s in stems(n, drop_stop=False))]
    themes = [(_ADJ_THEME[a][0], _ADJ_THEME[a][1]) for a in adjectives if a in _ADJ_THEME]
    chosen = mentioned
    direction_used = direction or 'max'
    if not chosen and themes:
        theme, d = themes[0]
        direction_used = d if not direction else direction
        chosen = [m for m in metrics if m.theme == theme]
        if theme == 'forca':
            chosen += [m for m in metrics if m.theme == 'critico']
    if not chosen and themes:
        # A pergunta pede um conceito (preço, peso, velocidade...) que a tabela NÃO tem: dizer isso,
        # em vez de responder outra coisa (ex.: ranquear por dano quando perguntaram o mais barato).
        return Analysis('ambiguous', '', evidence_rows=rows[:1], data={
            'reason': 'theme_column_missing', 'theme': themes[0][0], 'entities': len(rows), 'header': table.header,
            'columns': sorted({m.column for m in metrics})})
    if not chosen:
        forca = [m for m in metrics if m.theme in {'forca', 'critico'}]
        if any(m.theme == 'forca' for m in forca):
            chosen = forca
            direction_used = direction or 'max'
            note = ('a pergunta não disse qual critério usar; interpretei como força/dano (colunas de poder, dano, '
                    'nível ou equivalentes). Se você quis outro (custo, alcance, peso...), diga qual')
            if note not in [m.assumption for m in chosen]:
                chosen = [Metric(m.key, m.label, m.column, m.unit_note, m.values,
                                 assumption=m.assumption, theme=m.theme) for m in chosen]
                default_note = note
    if not chosen:
        return Analysis('ambiguous', '', evidence_rows=rows[:1], data={
            'reason': 'criterion_unknown', 'entities': len(rows), 'header': table.header,
            'columns': sorted({m.column for m in metrics})})
    primary_label, assumptions = '', []
    if 'default_note' in locals():
        assumptions.append(default_note)
    ranking_by: dict[str, list[tuple[int, float]]] = {}
    for m in chosen:
        ranking_by[m.key] = sorted(m.values.items(), key=lambda kv: kv[1], reverse=(direction_used == 'max'))
        if m.assumption and m.assumption not in assumptions:
            assumptions.append(m.assumption)
    mean = next((m for m in chosen if m.key.endswith(':mean')), None)
    crit = next((m for m in chosen if m.key.endswith(':critfactor')), None)
    if mean and crit:
        composite = {i: mean.values[i] * crit.values[i] for i in mean.values if i in crit.values}
        primary = Metric('composite', f'{mean.column} médio × fator de crítico (por ataque)', f'{mean.column}+{crit.column}',
                         'valor esperado por ataque, incluindo crítico', composite,
                         assumption='combinei dano médio e crítico num único valor esperado por ataque; '
                                    'não inclui bônus de acerto, alcance, custo, espaço nem habilidades especiais')
        chosen = [primary, *chosen]
        ranking_by['composite'] = sorted(composite.items(), key=lambda kv: kv[1], reverse=(direction_used == 'max'))
        if primary.assumption not in assumptions:
            assumptions.append(primary.assumption)
    else:
        primary = chosen[0]
    order = ranking_by[primary.key]
    top_val = order[0][1]
    tied = [rows[i].name for i, v in order if v == top_val]
    winner = rows[order[0][0]]
    word = 'maior' if direction_used == 'max' else 'menor'
    lines = [f'Conclusão (análise calculada por mim a partir da tabela; a fonte não declara um vencedor): '
             f'pelo critério «{primary.label}», o {word} valor é de **{" / ".join(tied)}** ({_fmt(top_val)}).']
    lines += ['', f'Fato da fonte — linha do primeiro colocado [{_where(winner)}]: ' + ' | '.join(winner.cells)]
    lines += ['', f'Ranking pelo critério principal ({len(order)} de {len(rows)} itens com valor comparável):']
    for pos, (i, v) in enumerate(order[:6], 1):
        r = rows[i]
        lines.append(f'{pos}. {r.name}: {_fmt(v)}  ({" | ".join(r.cells[1:])})')
    others = []
    for m in chosen:
        if m.key == primary.key:
            continue
        o = ranking_by[m.key]
        if o:
            ov = o[0][1]
            names = ', '.join(rows[i].name for i, v in o if v == ov)
            others.append(f'{m.label}: {names} ({_fmt(ov)})')
    if others:
        lines += ['', 'Outros critérios considerados (líder em cada um): ' + '; '.join(others) + '.']
        leaders = {tuple(sorted(rows[i].name for i, v in ranking_by[k] if v == ranking_by[k][0][1])) for k in ranking_by}
        lines.append('Os critérios apontam o mesmo líder.' if len(leaders) == 1 else
                     'Os critérios apontam líderes diferentes: a conclusão depende do critério escolhido.')
    if assumptions:
        lines += ['', 'Premissas: ' + ' | '.join(assumptions)]
    excluded = len(rows) - len(order)
    lines += ['', f'Limites: comparei {len(rows)} itens da(s) tabela(s) {", ".join(sorted(t for t in table.titles if t))} '
                  f'(colunas: {", ".join(table.header)}).'
                  + (f' {excluded} item(ns) sem valor comparável ficaram de fora.' if excluded else '')
                  + ' Colunas não usadas no cálculo (ex.: custo, espaço, propriedades) podem mudar a escolha; '
                    'diga o critério que importa e eu refaço.']
    return Analysis('concluded', '\n'.join(lines), evidence_rows=[winner], data={
        'criterion': primary.label, 'direction': direction_used, 'winner': tied, 'entities': len(rows),
        'ranked': len(order), 'columns': table.header, 'assumptions': assumptions,
        'consensus': len(leaders) == 1 if others else True})


def lookup_cell(tables: list[Table], question: str) -> Analysis | None:
    """"Qual o dano da Espada Longa?": linha pelo nome (1ª coluna) + coluna pelo cabeçalho."""
    q = set(stems(question, drop_stop=True))
    hits = []
    for t in tables:
        for r in t.rows:
            ns = set(stems(r.name, drop_stop=False))
            # nome de entidade precisa ter letras: chave numérica ("20%") é caso de linha por valor
            if ns and ns <= q and re.search(r'[A-Za-zÀ-ÿ]', r.name):
                for col in range(1, len(t.header)):
                    if set(stems(t.header[col], drop_stop=False)) & q:
                        hits.append((r, t.header[col], r.cells[col]))
    if not hits:
        return None
    uniq = {(r.name, h, v) for r, h, v in hits}
    if len(uniq) > 3 or len({(r.name, tuple(r.cells)) for r, _, _ in hits}) > 1:
        return None  # mais de uma linha candidata (nomes repetidos): não escolher no escuro
    r = hits[0][0]
    parts = '; '.join(f'{h}: {v}' for _, h, v in hits if _ is r)
    return Analysis('concluded', f'Na tabela «{r.group}» [{_where(r)}], {r.name} — {parts}.', evidence_rows=[r],
                    data={'lookup': True})
