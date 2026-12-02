"""R3.16 — visão consolidada e somente-leitura dos arquivos do Campanário.

Uma lista, vínculos explícitos:

* ``biblioteca``  — documento importado (tem texto extraído/índice; pode estar com erro);
* ``utilidades``  — arquivo salvo na pasta autorizada, ainda NÃO importado;
* ``casos``       — o mesmo conteúdo (SHA-256) aparece como evidência de um Caso.

Nada é migrado, apagado ou duplicado. Casos continuam no cofre próprio; aqui só
se lê o ``case.json`` para informar o vínculo.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from campanario.utilities.document_search import fold, stem, stems

_STATE_LABEL = {
    'searchable': 'Pesquisável',
    'partial_text': 'Parcial (parte do texto)',
    'no_text': 'Sem texto extraído',
    'error': 'Erro na leitura',
    'legacy': 'Legado (pesquisável por páginas)',
    'not_imported': 'Salvo, não importado',
}


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _case_links(case_root: Path | None) -> dict[str, list[dict[str, str]]]:
    """sha256 -> casos que guardam esse conteúdo (leitura direta do ledger)."""
    links: dict[str, list[dict[str, str]]] = {}
    if case_root is None or not Path(case_root).is_dir():
        return links
    for ledger in sorted(Path(case_root).glob('*/case.json'))[:500]:
        if ledger.is_symlink():
            continue
        try:
            data = json.loads(ledger.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        for ev in data.get('evidence', []) or []:
            sha = str(ev.get('sha256') or '')
            if sha:
                links.setdefault(sha, []).append({'case_id': str(data.get('case_id', '')),
                                                  'title': str(data.get('title', ''))[:120]})
    return links


def _classify(state: str | None, sections: int, chars: int) -> str:
    if state is None:
        return 'legacy' if chars else 'no_text'
    if sections == 0:
        return 'error' if state == 'error' else 'no_text'
    if state == 'error':
        return 'error'
    return 'searchable' if state == 'available' else 'partial_text'


def _content_hits(db: sqlite3.Connection, query: str) -> dict[str, str]:
    """document_id -> pequeno trecho, pesquisando no CONTEÚDO (não só no nome)."""
    terms = [t for t in stems(query) if len(t) >= 3]
    hits: dict[str, str] = {}
    if not terms:
        return hits
    try:
        match = ' AND '.join('"' + t.replace('"', '') + '"*' for t in terms[:8])
        for row in db.execute('SELECT document_id, snippet(document_fts, 1, "«", "»", " … ", 14) '
                              'FROM document_fts WHERE document_fts MATCH ? LIMIT 3000', (match,)):
            hits.setdefault(row[0], row[1])
        return hits
    except sqlite3.OperationalError:
        pass
    needle = fold(query)
    for row in db.execute('SELECT id, content FROM documents'):
        text = fold(row['content'] or '')
        at = text.find(needle)
        if at >= 0:
            hits[row['id']] = (row['content'] or '')[max(0, at - 60):at + len(needle) + 80]
    return hits


def build_catalog(util: Any, args: dict[str, Any], *, case_root: Path | None = None) -> dict[str, Any]:
    from campanario.utilities.document_v8 import SUPPORTED
    query = str(args.get('query') or '').strip()[:200]
    fmt = str(args.get('format') or '').strip().lower().lstrip('.')
    state_filter = str(args.get('state') or '').strip()
    origin_filter = str(args.get('origin') or '').strip()
    since = str(args.get('since') or '')[:40]
    until = str(args.get('until') or '')[:40]
    offset = min(1_000_000, max(0, int(args.get('offset', 0) or 0)))
    limit = max(1, min(200, int(args.get('limit', 100) or 100)))
    links = _case_links(case_root)
    items: list[dict[str, Any]] = []
    with util.connect() as db:
        details = {r['document_id']: r for r in db.execute('SELECT * FROM document_details')}
        try:
            counts = {r[0]: r[1] for r in db.execute(
                'SELECT document_id,count(*) FROM document_sections GROUP BY document_id')}
        except sqlite3.OperationalError:
            counts = {}
        rows = db.execute('SELECT id,name,category,sha256,source,created,length(content) AS chars '
                          'FROM documents ORDER BY created DESC').fetchall()
        hits = _content_hits(db, query) if query else {}
    name_counts: dict[str, int] = {}
    for r in rows:
        name_counts[fold(r['name'])] = name_counts.get(fold(r['name']), 0) + 1
    imported_sources = set()
    imported_sizes: dict[int, str] = {}
    for r in rows:
        det = details.get(r['id'])
        sections = counts.get(r['id'], 0)
        kind = _classify(det['state'] if det else None, sections, int(r['chars'] or 0))
        original = util.docs / (r['id'] + Path(r['name']).suffix.lower())
        size = det['byte_size'] if det else (original.stat().st_size if original.is_file() else None)
        imported_sources.add(str(r['source']))
        if size:
            imported_sizes[int(size)] = r['id']
        errors = json.loads(det['errors']) if det and det['errors'] else []
        items.append({
            'id': r['id'], 'kind': 'documento', 'name': r['name'], 'format': Path(r['name']).suffix.lower().lstrip('.'),
            'bytes': size, 'created': r['created'], 'sha256': r['sha256'], 'category': r['category'],
            'origin': 'biblioteca', 'state': kind, 'state_label': _STATE_LABEL[kind],
            'stage': det['stage'] if det else 'legado', 'sections': sections, 'errors': errors[:5],
            'searchable': kind in {'searchable', 'partial_text', 'legacy'}, 'original_present': original.is_file(),
            'source_path': str(r['source']), 'in_cases': links.get(r['sha256'], []),
            'duplicate_name': name_counts[fold(r['name'])] > 1, 'same_content_as': None,
            'can_reindex': original.is_file(), 'can_index': False,
            'match': hits.get(r['id'], ''),
        })
    # Arquivos salvos na pasta autorizada e ainda não importados.
    root = util.roots[0]
    seen = 0
    for path in sorted(root.rglob('*')):
        if seen >= 5000:
            break
        if not path.is_file() or path.is_symlink():
            continue
        seen += 1
        if str(path) in imported_sources:
            continue
        stat = path.stat()
        same = None
        if stat.st_size in imported_sizes:  # só calcula hash quando o tamanho coincide
            digest = _sha(path)
            for it in items:
                if it['sha256'] == digest:
                    same = it['id']
                    break
        supported = path.suffix.lower() in SUPPORTED
        items.append({
            'id': 'file:' + str(path.relative_to(root)), 'kind': 'arquivo', 'name': path.name,
            'format': path.suffix.lower().lstrip('.'), 'bytes': stat.st_size,
            'created': __import__('datetime').datetime.fromtimestamp(stat.st_mtime, __import__('datetime').timezone.utc).isoformat(),
            'sha256': None, 'category': '', 'origin': 'utilidades', 'state': 'not_imported',
            'state_label': _STATE_LABEL['not_imported'] if supported else 'Formato não indexável',
            'stage': 'salvo', 'sections': 0, 'errors': [], 'searchable': False, 'original_present': True,
            'source_path': str(path), 'in_cases': [], 'duplicate_name': False,
            'same_content_as': same, 'can_reindex': False, 'can_index': supported,
            'match': '',
        })
    # Filtros.
    def keep(it: dict[str, Any]) -> bool:
        if fmt and it['format'] != fmt:
            return False
        if state_filter and it['state'] != state_filter:
            return False
        if origin_filter:
            if origin_filter == 'casos':
                if not it['in_cases']:
                    return False
            elif it['origin'] != origin_filter:
                return False
        if since and str(it['created']) < since:
            return False
        if until and str(it['created']) > until + '\uffff':
            return False
        if query and fold(query) not in fold(it['name']) and not it['match']:
            return False
        return True

    filtered = [it for it in items if keep(it)]
    summary: dict[str, int] = {}
    for it in items:
        summary[it['state']] = summary.get(it['state'], 0) + 1
    page = filtered[offset:offset + limit]
    return {'items': page, 'count': len(filtered), 'total': len(items), 'offset': offset, 'page_size': limit,
            'has_more': offset + len(page) < len(filtered), 'summary': summary,
            'cases_checked': case_root is not None and Path(case_root).is_dir(),
            'note': 'Documento "Pesquisável" = texto extraído e indexado. "Salvo, não importado" = só existe no disco.'}
