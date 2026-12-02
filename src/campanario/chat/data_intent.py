"""Offline read-and-calculate natural-language requests, independent of LLMs.

Only a narrow, explicit set of intents can be automated. Unsupported analytical
questions ask for structured column selection rather than making up numbers.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3

from campanario.chat.local_library import _fold


@dataclass(frozen=True, slots=True)
class DataAnalysisResult:
    subject: str
    status: str
    verified_answer: str
    source_name: str = ''
    source_id: str = ''
    digest: str = ''
    operation: str = ''
    evidence_excerpt: str = ''
    searches: int = 1
    read_count: int = 0
    requires_abstention: bool = False


def is_data_request(question: str) -> bool:
    text = _fold(question)
    command = bool(re.search(r'\b(?:analise|analisar|calcule|calcular|compare|comparar|'
                             r'crescimento|estatisticas|agrupamento|tendencias|tendencia|faturamento|soma|total|media|maior|menor|'
                             r'quantos|quantas|contar|contagem|duplicad\w*|percentual|participacao|ranking|cruz\w+|top)\b', text))
    context = bool(re.search(r'\b(?:planilha|planilhas|csv|xlsx|excel|vendas|dados|'
                             r'receitas|tabela|tabelas|produtos|faturamento|linhas|colunas|registros)\b', text))
    return command and context


def _pick(labels: list[str], candidates: tuple[str, ...]) -> str:
    choices = [name for name in labels if _fold(name).replace(' ', '_') in candidates]
    return choices[0] if len(choices) == 1 else ''


_OPS = (
    ('growth', r'\b(?:crescimento|cresceram|cresceu)\b'),
    ('cross', r'\b(?:cruz\w+|confront\w+|comparar?\s+(?:as\s+)?chaves|presentes?\s+(?:em|nas?)\s+ambas)\b'),
    ('duplicates', r'\b(?:duplicad\w+|repetid\w+|duplicat\w+)\b'),
    ('share', r'\b(?:percentual|porcentagem|participacao|proporcao|%\s*do\s*total|representa\w*)\b'),
    ('top', r'\b(?:top\s*\d+|\d+\s+(?:maiores|menores)|ranking|os\s+\d+\s+(?:maiores|menores|melhores|piores))\b'),
    ('mean', r'\b(?:media|medio|media\s+de)\b'),
    ('max', r'\b(?:maior|maximo|mais\s+alto|mais\s+caro|pico)\b'),
    ('min', r'\b(?:menor|minimo|mais\s+baixo|mais\s+barato)\b'),
    ('missing', r'\b(?:ausentes|faltantes|incompletos|vazios|nulos)\b'),
    ('sum', r'\b(?:soma|somar|somatorio|total|faturamento\s+total|receita\s+total)\b'),
    ('count', r'\b(?:quantos|quantas|contagem|contar|quantidade\s+de\s+(?:linhas|registros))\b'),
    ('describe', r'\b(?:descreva|descrever|estatisticas|resumo\s+da\s+planilha|resuma\s+a\s+planilha)\b'),
)


def _mentioned(question_folded: str, labels: list[str]) -> list[str]:
    hits = []
    for name in labels:
        token = _fold(name).replace('_', ' ').strip()
        if token and re.search(r'(?<![a-z0-9])' + re.escape(token) + r'(?![a-z0-9])', question_folded):
            hits.append(name)
    return hits


def plan_operation(question: str, cols: list[str], numeric: list[str]):
    """Pergunta -> (operação, parâmetros) ou uma mensagem pedindo o que falta.

    Regras: a coluna só é usada se a pergunta a cita (ou se existe uma única numérica);
    nunca cai em 'describe' quando o pedido era outro cálculo.
    """
    q = _fold(question)
    operation = next((name for name, pattern in _OPS if re.search(pattern, q)), '')
    if not operation:
        return ('não identifiquei qual cálculo você quer. Posso: somar, contar, média, maior/menor, top N, '
                'percentual por grupo, duplicados, ausentes, crescimento, cruzar planilhas. '
                'Colunas: ' + ', '.join(cols))
    mentioned = _mentioned(q, cols)
    num_m = [c for c in mentioned if c in numeric]
    cat_m = [c for c in mentioned if c not in numeric]
    value = num_m[0] if len(num_m) == 1 else (
        _pick(numeric, ('vendas', 'valor', 'receita', 'faturamento', 'total', 'quantidade', 'sales', 'revenue'))
        or (numeric[0] if len(numeric) == 1 else ''))
    if len(num_m) > 1 and operation in {'sum', 'mean', 'max', 'min', 'top', 'share'}:
        return ('o pedido cita mais de uma coluna numérica (' + ', '.join(num_m) + '); diga qual usar')
    need_value = {'sum', 'mean', 'max', 'min', 'top', 'share', 'growth'}
    if operation in need_value and not value:
        return ('não consegui identificar a coluna numérica sem ambiguidade. Colunas numéricas: '
                + (', '.join(numeric) or 'nenhuma') + '; cite uma no pedido')
    group = None
    m = re.search(r'\bpor\s+([a-z0-9_ ]{2,40}?)(?:\b(?:em|no|na|de|do|da|e|para)\b|[?.!,]|$)', q)
    if m:
        group = next((c for c in cols if _fold(c).replace('_', ' ') == m.group(1).strip()), None)
    group = group or (cat_m[0] if cat_m else None)
    if operation == 'growth':
        month = _pick(cols, ('mes', 'data', 'periodo', 'competencia', 'month', 'date'))
        product = group or _pick(cols, ('produto', 'produtos', 'product', 'item', 'categoria'))
        if not product or not month:
            return 'não foi possível identificar sem ambiguidade produto e período. Colunas: ' + ', '.join(cols)
        return 'growth', {'operation': 'growth', 'group_by': product, 'period_column': month,
                          'column': value, 'periods': 6}
    if operation == 'share':
        if not group:
            return 'informe o agrupamento (ex.: "percentual de vendas por produto"). Colunas: ' + ', '.join(cols)
        return 'share', {'operation': 'share', 'group_by': group, 'column': value}
    if operation == 'count':
        return 'count', ({'operation': 'count', 'group_by': group} if group else {'operation': 'count'})
    if operation == 'duplicates':
        return 'duplicates', ({'operation': 'duplicates', 'columns': cat_m + num_m} if mentioned
                              else {'operation': 'duplicates'})
    if operation == 'top':
        n = re.search(r'(?:top\s*|os\s+)(\d{1,2})|(\d{1,2})\s+(?:maiores|menores)', q)
        count = int(next(g for g in n.groups() if g)) if n else 5
        return 'top', {'operation': 'top', 'column': value, 'n': count,
                       'ascending': bool(re.search(r'menores|piores|mais\s+baixos', q))}
    if operation == 'cross':
        key = next((c for c in cols if len(mentioned) == 1 and c == mentioned[0]), '')
        if not key:
            return 'cite a coluna-chave em comum entre as planilhas. Colunas: ' + ', '.join(cols)
        return 'cross', {'operation': 'cross', 'key': key, '_cross_other': True}
    if operation in {'mean', 'max', 'min', 'sum'}:
        return operation, {'operation': operation, 'column': value}
    return operation, {'operation': operation}


def render_outcome(operation: str, params: dict, outcome: dict, name: str) -> list[str]:
    col = params.get('column')
    if operation == 'growth':
        start, end = outcome['comparison']['first'], outcome['comparison']['last']
        lines = [f'Análise calculada no arquivo {name} entre {start} e {end} '
                 f'(meses distintos presentes: {len(outcome["periods"])}).']
        for row in outcome['result'][:8]:
            pct = ('percentual indefinido (início igual a zero)' if row['change_percent'] is None
                   else f'{row["change_percent"]:.2f}%')
            lines.append(f'{row["product"]}: {row["first_value"]:g} → {row["last_value"]:g}; '
                         f'crescimento {pct}; variação absoluta {row["change_absolute"]:g}.')
        if outcome['excluded_missing_endpoint']:
            lines.append('Não comparáveis por ausência em uma das pontas: ' +
                         ', '.join(outcome['excluded_missing_endpoint'][:10]) + '.')
        lines.append('Método: soma por produto/mês; percentual = (último - primeiro) / primeiro × 100, quando primeiro ≠ 0.')
    elif operation == 'sum':
        lines = [f'Soma calculada no arquivo {name}, coluna {col}: {outcome["result"][0]["sum"]} '
                 f'(linhas analisadas: {outcome["rows_analyzed"]}).',
                 'Unidade monetária não confirmada pela planilha; valor numérico bruto.']
    elif operation == 'count':
        if outcome.get('group_by'):
            lines = [f'Contagem de linhas por {outcome["group_by"]} em {name} ({outcome["rows_analyzed"]} linhas):']
            lines += [f'{r[outcome["group_by"]]}: {r["count"]}' for r in outcome['result'][:15]]
        else:
            lines = [f'A planilha {name} tem {outcome["result"][0]["count"]} linha(s) de dados.']
    elif operation in {'mean', 'min', 'max'}:
        label = {'mean': 'Média', 'min': 'Menor valor', 'max': 'Maior valor'}[operation]
        lines = [f'{label} da coluna {col} em {name}: {outcome["result"][0][operation]:g} '
                 f'(linhas usadas: {outcome["rows_used"]}; ausentes excluídas: {outcome["rows_missing_excluded"]}).']
        if operation != 'mean':
            for ex in outcome['examples'][:3]:
                lines.append('Linha: ' + '; '.join(f'{k}={v}' for k, v in ex.items()))
            if outcome['rows_at_extreme'] > 3:
                lines.append(f'{outcome["rows_at_extreme"]} linhas têm esse valor.')
    elif operation == 'top':
        lines = [f'{outcome["n"]} {"menores" if params.get("ascending") else "maiores"} valores de {col} em {name}:']
        for i, r in enumerate(outcome['result'], 1):
            lines.append(f'{i}. ' + '; '.join(f'{k}={v}' for k, v in r.items()))
        if outcome['rows_missing_excluded']:
            lines.append(f'{outcome["rows_missing_excluded"]} linha(s) sem valor foram excluídas.')
    elif operation == 'duplicates':
        lines = [f'Duplicidade em {name}' + (f' (colunas: {", ".join(outcome["subset"])})' if outcome['subset'] else ' (linha inteira)')
                 + f': {outcome["duplicate_rows"]} linha(s) repetida(s) em {outcome["duplicate_groups"]} grupo(s).']
        for r in outcome['result'][:5]:
            lines.append('Exemplo: ' + '; '.join(f'{k}={v}' for k, v in r.items()))
    elif operation == 'share':
        lines = [f'Participação de {col} por {outcome["group_by"]} em {name} (total {outcome["total"]:g}):']
        lines += [f'{r[outcome["group_by"]]}: {r[col]:g} ({r["percent"]:.2f}%)' for r in outcome['result'][:12]]
    elif operation == 'cross':
        lines = [f'Cruzamento por «{outcome["key"]}» entre {outcome["source"]["filename"]} ({outcome["left_rows"]} linhas) e '
                 f'{outcome["other_source"]["filename"]} ({outcome["right_rows"]} linhas): '
                 f'{outcome["matched_keys"]} chave(s) em comum; só na primeira: {outcome["only_left_keys"]}; '
                 f'só na segunda: {outcome["only_right_keys"]}.']
        r = outcome['result'][0]
        if r['only_left']:
            lines.append('Exemplos só na primeira: ' + ', '.join(r['only_left'][:8]))
        if r['only_right']:
            lines.append('Exemplos só na segunda: ' + ', '.join(r['only_right'][:8]))
    elif operation == 'missing':
        lines = ['Valores ausentes calculados no arquivo ' + name + ':']
        lines.extend(f'{r["column"]}: {r["missing"]}' for r in outcome['result'][:15])
    else:
        lines = ['Estatísticas calculadas no arquivo ' + name + ':']
        for row in outcome['result'][:8]:
            lines.append(f'{row["column"]}: média={row.get("mean")}, mín={row.get("min")}, '
                         f'máx={row.get("max")}, contagem={row.get("count")}')
    return lines


def run_data_question(database: Path, question: str) -> DataAnalysisResult:
    """Only actual imported originals. Never upload a file or evaluate code."""
    from campanario.utilities.data_v8 import inspect, analyze
    from campanario.utilities.document_v8 import DATA_TYPES
    if not Path(database).is_file():
        return DataAnalysisResult(question, 'insufficient', 'A biblioteca local não está disponível.')

    class Reader:
        docs = Path(database).parent / 'documentos'
        def connect(self):
            db = sqlite3.connect(Path(database).resolve().as_uri() + '?mode=ro',
                                 uri=True, timeout=2.0)
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA query_only=ON')
            return db

    reader = Reader()
    try:
        with reader.connect() as db:
            files = [dict(row) for row in db.execute(
                'SELECT id,name,sha256 FROM documents ORDER BY created DESC LIMIT 300')
                if Path(row['name']).suffix.lower() in DATA_TYPES]
    except (sqlite3.Error, OSError):
        return DataAnalysisResult(question, 'insufficient',
                                  'Não consegui consultar o catálogo de planilhas.')
    if not files:
        return DataAnalysisResult(question, 'insufficient',
                                  'Não há planilhas CSV, XLSX ou JSON importadas para analisar.')
    terms = _fold(question)
    exact_named = [f for f in files if _fold(f['name']) in terms]
    named = exact_named or [f for f in files if _fold(Path(f['name']).stem) in terms]
    if len(named) == 2 and re.search(dict(_OPS)['cross'], terms):
        source = min(named, key=lambda f: terms.find(_fold(Path(f['name']).stem)))  # a 1ª citada
    elif len(named) == 1:
        source = named[0]
    elif len(files) == 1:
        source = files[0]
    else:
        names = ', '.join(f['name'] for f in files[:8])
        return DataAnalysisResult(question, 'insufficient',
                                  'Encontrei múltiplas planilhas: ' + names +
                                  '. Indique o nome do arquivo para evitar escolher a fonte errada.')
    uid = source['id']
    try:
        schema = inspect(reader, {'document_id': uid})
        cols = [item['name'] for item in schema['schema']]
        numeric = [item['name'] for item in schema['schema']
                   if item['type'].startswith(('int', 'float'))]
        planned = plan_operation(question, cols, numeric)
        if isinstance(planned, str):
            return DataAnalysisResult(question, 'insufficient',
                                      f'Planilha {source["name"]}: {planned}')
        operation, params = planned
        params = {'document_id': uid, **params}
        if params.pop('_cross_other', None):
            other = [f for f in files if f['id'] != uid and _fold(f['name']) in terms]
            if len(other) != 1:
                return DataAnalysisResult(question, 'insufficient',
                    'Para cruzar duas planilhas, cite o nome das duas no pedido e a coluna-chave em comum.')
            params['other_document_id'] = other[0]['id']
        outcome = analyze(reader, params)
    except (ImportError, ValueError, OSError, sqlite3.Error) as exc:
        return DataAnalysisResult(question, 'insufficient',
                                  f'Não consegui calcular a análise de {source["name"]}: '
                                  f'{type(exc).__name__}: {str(exc)[:170]}')
    if outcome['status'] != 'computed':
        return DataAnalysisResult(question, 'insufficient',
                                  f'A planilha {source["name"]} não contém dados suficientes '
                                  'para a operação solicitada' +
                                  (f' ({outcome["limitation"]}).' if outcome.get('limitation') else '.'))
    lines = render_outcome(operation, params, outcome, source['name'])
    lines.append('Fonte: ' + source['name'] + ' (original importado; SHA-256: ' +
                 source['sha256'][:16] + '…).')
    answer = '\n'.join(lines)
    return DataAnalysisResult(question, 'grounded', answer, source['name'], uid,
                              source['sha256'], operation, answer, read_count=1)
