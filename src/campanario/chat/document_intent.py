"""Detect user-specified document questions across turns, never from agent guesses."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3

from campanario.chat.local_library import DocumentLookupFailure, LibraryQuote, LocalFactSheet, _fold, _normal
from campanario.chat.models import MessageRole

_REFERENCE = re.compile(
    r'\b(?:database|biblioteca|(?:no|na|o|a|esse|essa|aquele|aquela|consulte|consultar|'
    r'procure|busque|segundo|veja|enviado|enviei)\s+(?:documento|arquivo|pdf|livro))\b', re.I)
_DOCUMENT_COMMAND = re.compile(
    r'^\s*(?:(?:morgana|todd|campanario)[,:]?\s*)?(?:compare|comparar|analise|analisar|resuma|resumir|consulte|procure|verifique|verificar)\b', re.I)
_QUESTION_WORD = re.compile(r'\b(?:qual|quais|quem|onde|como|quanto|quantos|quantas|quando|o\s+que)\b', re.I)
# R3.16: pedidos sem interrogação ("diga", "liste", "me mostre") também são perguntas.
_REQUEST = re.compile(r'\b(?:diga|liste|listar|mostre|mostrar|cite|citar|explique|fale|descreva|compare|resuma|'
                      r'me\s+(?:fale|diga|mostre|explique)|existe|existem|tem\s+algum)\b', re.I)
# Encerra o foco documental: o usuário mudou de fonte/assunto de forma explícita.
_RESET = re.compile(
    r'\b(?:esquec[ae]|ignore|desconsidere)\s+(?:o\s+|a\s+|esse\s+|essa\s+)?(?:documento|arquivo|pdf|livro|biblioteca)\b|'
    r'\b(?:pare\s+de|nao)\s+(?:use|usar|consult[ae]|consultar)\s+(?:o\s+|a\s+)?(?:documento|arquivo|pdf|livro|biblioteca)\b|'
    r'\b(?:mudando\s+de\s+assunto|outro\s+assunto|novo\s+assunto|sem\s+(?:o\s+)?(?:documento|arquivo))\b|'
    r'\bpesquis[ae]\s+(?:na|no)\s+(?:web|internet|google)\b', re.I)
FOCUS_WINDOW = 12  # mensagens do usuário em que o foco documental permanece
_HINT = re.compile(r'\b(?:documento|arquivo|pdf|livro|sistema|jogo|rpg|manual|regras)\s+'
                   r'(?:(?:relacionad[oa]\s+)?(?:a|ao|à|de|do|da|sobre)|chamado|intitulado)\s+(.{3,85})', re.I)
_HINT_CUT = (r'\b(?:com essas|com essas informacoes|que eu enviei|que enviei|'
             r'com as informacoes|tem essas informacoes|que tem|na biblioteca|no database|'
             r'com\s+(?:a|o)\s+(?:planilha|csv|xlsx|excel)|'
             r'e\s+(?:calcule|analise|compare|me\s+\w+|qual|quais|quem|quanto|quantos|diga|liste|mostre)|'
             r'(?:qual|quais|quem|quanto|quantos|quantas|quando|onde|como|o\s+que)|'
             r'me\s+(?:diga|fale|mostre|explique|responda)|diga|fale|mostre|cite|liste)\b')


@dataclass(frozen=True, slots=True)
class DocumentRequest:
    question: str
    hint: str = ''


def _hint(text: str) -> str:
    match = _HINT.search(text)
    if not match:
        return ''
    name = re.split(_HINT_CUT, _fold(match.group(1)), maxsplit=1, flags=re.I)[0]
    # Recupera a grafia original (com acentos) preservando o comprimento do recorte.
    original = match.group(1)[:len(name)]
    return original.strip(' \n\r!?.,:;"\'')[:85]


def document_request(current: str, messages: list) -> DocumentRequest | None:
    """Foco documental explícito entre turnos (R3.16).

    Regras: (1) o foco nasce de uma referência do USUÁRIO a documento/arquivo/
    biblioteca; nunca de fala de agente; (2) persiste por FOCUS_WINDOW mensagens
    do usuário; (3) termina com reset explícito ("esqueça o arquivo", "mudando de
    assunto", pesquisa na web); (4) uma nova dica de documento na mensagem atual
    substitui a anterior; (5) pergunta não precisa de '?'.
    """
    previous = [m.content for m in messages if m.role == MessageRole.USER][-FOCUS_WINDOW:]
    folded_now = _fold(current)
    current_ref = bool(_REFERENCE.search(folded_now))
    if _RESET.search(folded_now) and not current_ref:
        return None
    focus_messages: list[str] = []
    for message in reversed(previous):
        folded = _fold(message)
        if _RESET.search(folded):
            break
        focus_messages.append(message)
    recent_refs = [s for s in focus_messages if _REFERENCE.search(_fold(s))]
    if not current_ref and not recent_refs:
        return None
    prior_question = next((s for s in focus_messages if '?' in s), '')
    is_request = ('?' in current or _QUESTION_WORD.search(folded_now) or _REQUEST.search(folded_now)
                  or (current_ref and _DOCUMENT_COMMAND.search(folded_now)))
    hint = _hint(current)
    if not hint:
        for message in focus_messages:  # mais recente primeiro
            hint = _hint(message)
            if hint:
                break
    if not is_request and not current_ref and hint:
        # Mensagem que cita o tema do foco ("regras de Ordem Paranormal, criaturas de Morte").
        is_request = set(re.findall(r'\w+', _fold(hint))) <= set(re.findall(r'\w+', folded_now))
    if is_request:
        question = current
    elif current_ref and prior_question:
        question = prior_question
    else:
        return None
    return DocumentRequest(question[:500], hint)


def implicit_document_request(database: Path | None, current: str) -> DocumentRequest | None:
    """Pergunta sobre "o sistema/livro/jogo/regras de X" quando a biblioteca TEM um documento de X.

    Sem esta regra, uma pergunta como "no sistema de Ordem Paranormal, qual a criatura de Morte
    mais forte?" feita sem dizer "arquivo" ia direto ao modelo, que respondia de memória. Só
    vale quando o tema casa com o nome ou o texto de um documento importado; caso contrário a
    conversa segue normal (ex.: "no jogo de xadrez..." sem documento de xadrez).
    """
    if database is None or not Path(database).is_file():
        return None
    hint = _hint(current)
    if not hint:
        return None
    try:
        from campanario.utilities.document_search import plan_query, resolve_documents
        con = sqlite3.connect(Path(database).resolve().as_uri() + '?mode=ro', uri=True, timeout=1.0)
        con.row_factory = sqlite3.Row
        try:
            selection = resolve_documents(con, plan_query(current, hint))
        finally:
            con.close()
    except (sqlite3.Error, OSError, ValueError):
        return None
    if selection.mode in {'name', 'content'}:
        return DocumentRequest(current[:500], hint)
    return None


def search_document(database: Path, request: DocumentRequest):
    """Leitura SQLite real, só-leitura. Sempre devolve algo explicável.

    Retorna LocalFactSheet quando há evidência (ou comparação ordenada) e
    DocumentLookupFailure quando o usuário pediu o documento e nada pôde ser
    sustentado, com o motivo (biblioteca vazia / não indexado / termos ausentes).
    """
    from campanario.chat.local_library import DocumentLookupFailure
    from campanario.utilities.document_search import comparison_answer
    if not Path(database).is_file():
        return DocumentLookupFailure(request.question, request.question, 'no_documents',
                                     'Não encontrei a biblioteca de documentos; nenhum arquivo está disponível para consulta.')
    from campanario.utilities.document_v8 import retrieve

    class Reader:
        def connect(self):
            connection = sqlite3.connect(Path(database).resolve().as_uri() + '?mode=ro',
                                         uri=True, timeout=1.0)
            connection.row_factory = sqlite3.Row
            connection.execute('PRAGMA query_only=ON')
            return connection

    try:
        result = retrieve(Reader(), request.question, document_hint=request.hint, limit=8)
    except (sqlite3.Error, OSError, ValueError, TypeError) as exc:
        return DocumentLookupFailure(request.question, request.question, 'error',
                                     'Não consegui ler a biblioteca de documentos agora '
                                     f'({type(exc).__name__}); não posso confirmar o conteúdo do arquivo.',
                                     failure=type(exc).__name__)
    status = result['status']
    comparison = result.get('comparison')
    inv = None
    if result['plan'].get('superlative') and status not in {'no_documents', 'not_indexed'}:
        # R3.23: pergunta comparativa/superlativa = ANÁLISE (tabelas → critério → cálculo → conclusão),
        # não busca de frase pronta. Só recusa depois de tentar estratégias alternativas.
        from campanario.utilities.investigation import investigate
        connection = Reader().connect()
        try:
            inv = investigate(connection, request.question, request.hint)
            sha = {}
            for row in inv['evidence_rows']:
                found = connection.execute('SELECT sha256 FROM documents WHERE id=?', (row.document_id,)).fetchone()
                sha[row.document_id] = found['sha256'] if found else ''
        except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
            inv, sha = None, {}
            result['analysis_error'] = type(exc).__name__
        finally:
            connection.close()
        if inv is not None and inv['status'] == 'concluded':
            if inv['evidence_rows']:
                row = inv['evidence_rows'][0]
                best = LibraryQuote(document_id=row.document_id, name=row.document, sha256=sha.get(row.document_id, ''),
                                    page=row.page, excerpt=(row.group + '\n' if row.group else '') + ' | '.join(row.cells),
                                    score=1.0, section=row.group or row.section or None, method='table_analysis',
                                    evidence_id=row.evidence_id)
            elif result['evidence']:
                hit = result['evidence'][0]
                best = LibraryQuote(document_id=hit['document_id'], name=hit['document'], sha256=hit['sha256'],
                                    page=hit['page'], excerpt=hit['excerpt'], score=hit['score'], section=hit['section'],
                                    method=hit['extraction_method'], evidence_id=hit['evidence_id'])
            else:
                best = None
            if best is not None:
                return LocalFactSheet(subject=request.question, query=request.question, quote=best, status='grounded',
                                      candidates=(best.name,), read_count=max(1, len(inv['attempts'])), answer=inv['text'])
    explicit = bool(result['evidence']) and result['evidence'][0].get('states_superlative')
    if inv is not None and inv['status'] in {'failed', 'ambiguous'} and not explicit:
        return DocumentLookupFailure(request.question, request.question, 'no_comparison', inv['text'],
                                     read_count=result['searched_documents'])
    if comparison is not None and comparison['status'] != 'ranked' and not explicit:
        # Pergunta superlativa: nunca responder com o primeiro trecho lexical, a menos que
        # o próprio trecho afirme o superlativo ("a mais forte ... é X").
        return DocumentLookupFailure(request.question, request.question, 'no_comparison',
                                     comparison_answer(comparison), read_count=result['searched_documents'])
    if status == 'no_documents':
        return DocumentLookupFailure(request.question, request.question, 'no_documents',
                                     'Não encontrei documentos importados na biblioteca; envie o arquivo e confirme a indexação antes de perguntar.')
    if status == 'not_indexed':
        names = ', '.join(result['documents'][:3])
        return DocumentLookupFailure(request.question, request.question, 'not_indexed',
                                     f'O arquivo ({names}) está salvo, mas sem texto extraído/indexado, '
                                     'então não consigo consultá-lo. Use Reindexar na Biblioteca '
                                     '(PDF digitalizado precisa de OCR local).')
    evidence = result['evidence']
    _folded_q = _fold(re.sub(r'^\s*(?:(?:ent[aã]o|agora|ok|certo|e)[,\s]+)+', '', request.question, flags=re.I))
    asks_fact = bool(re.match(r'(?:o\s+que|qual|quais|quem|quando|onde|quanto|quantos|quantas|como|'
                              r'por\s+que|me\s+(?:diga|fale|explique))\b', _folded_q)) or '?' in request.question
    if evidence and result.get('missing_terms') and asks_fact:
        # Um termo da pergunta não existe em NENHUM trecho dos documentos lidos: o assunto
        # provavelmente não está na fonte; não responder com a tabela/trecho de outro assunto.
        names = ', '.join(result['documents'][:3]) or 'a biblioteca'
        refs = '; '.join(f"{h['document']}" + (f", p. {h['page']}" if h.get('page') else '')
                         + (f", seção {h['section']}" if h.get('section') else '') for h in evidence[:3])
        return DocumentLookupFailure(
            request.question, request.question, 'not_found',
            f'Não encontrei na biblioteca local o termo «{", ".join(result["missing_terms"])}» (li {names}); ele não aparece em nenhum trecho. '
            f'Há trechos sobre os outros termos ({refs}), porém não respondem a isso com segurança; '
            'não vou completar com conhecimento externo.', read_count=result['searched_documents'])
    if not evidence:
        names = ', '.join(result['documents'][:3]) or 'a biblioteca'
        return DocumentLookupFailure(request.question, request.question, 'not_found',
                                     f'Não encontrei na biblioteca local trecho que responda a essa pergunta (li {names}). '
                                     'Não vou completar com conhecimento externo.',
                                     read_count=result['searched_documents'])

    def quote(hit):
        return LibraryQuote(document_id=hit['document_id'], name=hit['document'],
                            sha256=hit['sha256'], page=hit['page'],
                            excerpt=hit['excerpt'], score=hit['score'],
                            section=hit['section'], method=hit['extraction_method'],
                            evidence_id=hit['evidence_id'])

    best = quote(evidence[0])
    if comparison is None and not result['plan'].get('superlative'):
        from campanario.utilities.investigation import lookup
        connection = Reader().connect()
        try:
            hit = lookup(connection, request.question, request.hint)
        except (sqlite3.Error, ValueError, TypeError, KeyError):
            hit = None
        finally:
            connection.close()
        if hit is not None and hit.evidence_rows:
            row = hit.evidence_rows[0]
            best = LibraryQuote(document_id=row.document_id, name=row.document, sha256=evidence[0]['sha256'],
                                page=row.page, excerpt=(row.group + '\n' if row.group else '') + ' | '.join(row.cells),
                                score=1.0, section=row.group or row.section or None, method='table_lookup',
                                evidence_id=row.evidence_id)
            return LocalFactSheet(subject=request.question, query=request.question, quote=best, status='grounded',
                                  candidates=(best.name,), read_count=len(evidence), answer=hit.text)
    if comparison is None:
        from campanario.utilities.document_search import focus_table_row, plan_query, table_row_answer
        focus = focus_table_row(evidence[0]['excerpt'], plan_query(request.question, request.hint),
                                (evidence[0].get('section') or ''))
        if focus is not None:
            where = evidence[0]['document'] + (f', página {evidence[0]["page"]}' if evidence[0].get('page') else '') + (
                f', seção {evidence[0]["section"]}' if evidence[0].get('section') else '')
            return LocalFactSheet(subject=request.question, query=request.question, quote=best,
                                  status='grounded', candidates=(best.name,), read_count=len(evidence),
                                  answer=table_row_answer(focus, where))
    if comparison is not None and comparison['status'] == 'ranked':
        return LocalFactSheet(subject=request.question, query=request.question, quote=best,
                              status='grounded', candidates=(best.name,),
                              read_count=len(evidence), answer=comparison_answer(comparison))
    from campanario.chat.evidence_gate import is_explicit_fact_question
    _q = re.sub(r'^\s*(?:(?:ent[aã]o|agora|ok|certo|tipo|bom|mas|e|ai|aí)[,\s]+)+', '', request.question,
                flags=re.I)
    if not result.get('topic_only') and is_explicit_fact_question(_q):
        # Similaridade lexical não é resposta: o atributo pedido (ex.: "senha") precisa estar
        # literalmente no trecho. Mesmo gate já usado pela busca local (nome↔"se chama", etc.).
        from campanario.chat.evidence_gate import assess_explicit_answer
        sufficient = [h for h in evidence if assess_explicit_answer(
            _q, _q, h['excerpt'], h['document']).sufficient]
        if not sufficient:
            names = ', '.join(result['documents'][:3]) or 'a biblioteca'
            return DocumentLookupFailure(
                request.question, request.question, 'not_found',
                f'Não encontrei na biblioteca local trecho que responda a essa pergunta (li {names}); '
                'há trechos sobre o assunto, mas nenhum traz o dado pedido. '
                'Não vou completar com conhecimento externo.', read_count=result['searched_documents'])
        evidence = sufficient
        best = quote(evidence[0])
    # Do not pick a winner when sources disagree at comparable rank.
    others = [quote(hit) for hit in evidence[1:]
              if hit['document_id'] != evidence[0]['document_id']
              and hit['score'] >= evidence[0]['score'] - 0.6
              and _normal(hit['excerpt']) != _normal(evidence[0]['excerpt'])]
    return LocalFactSheet(subject=request.question, query=request.question,
                          quote=best, status='ambiguous' if others else 'grounded',
                          conflicts=tuple(others[:2]),
                          candidates=tuple([best.name] + [s.name for s in others[:2]]),
                          read_count=len(evidence))
