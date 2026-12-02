"""R3.16 — rastreamento local de cada pergunta, da pergunta à resposta final.

Desligado por padrão. Ative com ``CAMPANARIO_TRACE_DIR=<pasta>`` (ideal: dentro de
CAMPANARIO-DATABASE). ``CAMPANARIO_TRACE_LEVEL``: ``minimal`` (padrão: identificadores,
estados, hashes e tamanhos; sem texto de documentos) ou ``full`` (inclui pergunta, resposta
e trechos truncados). Segredos são redigidos; o arquivo é criado com permissão 0600 e
rotaciona ao passar de 5 MiB. Nunca grava credenciais nem o documento inteiro.

Responde: em qual etapa a informação foi perdida, alterada ou inventada?
  documentos disponíveis → consultados → ferramenta/cérebro → evidências (ids, página,
  seção) → modelo chamado ou não → verificações → resposta final.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

_LOCK = threading.Lock()
_MAX_BYTES = 5 * 1024 * 1024
_SECRET = re.compile(r'(?i)(bearer\s+[a-z0-9._\-]{12,}|sk-[a-z0-9]{16,}|api[_-]?key["\'\s:=]+[^\s"\']{8,}|'
                     r'password["\'\s:=]+[^\s"\']{4,}|token["\'\s:=]+[a-z0-9._\-]{12,})')


def _redact(text: str, limit: int) -> str:
    return _SECRET.sub('[REDIGIDO]', str(text))[:limit]


def _hash(text: str) -> str:
    return hashlib.sha256(str(text).encode('utf-8')).hexdigest()[:16]


def trace_settings() -> tuple[Path | None, str]:
    raw = os.environ.get('CAMPANARIO_TRACE_DIR', '').strip()
    level = os.environ.get('CAMPANARIO_TRACE_LEVEL', 'minimal').strip().lower()
    return (Path(raw) if raw else None), ('full' if level == 'full' else 'minimal')


def _available_documents(db: Path | None) -> list[dict[str, Any]]:
    if not db or not Path(db).is_file():
        return []
    try:
        con = sqlite3.connect(Path(db).resolve().as_uri() + '?mode=ro', uri=True, timeout=1.0)
        con.row_factory = sqlite3.Row
        try:
            rows = con.execute('SELECT d.id,d.name,x.state FROM documents d '
                               'LEFT JOIN document_details x ON x.document_id=d.id LIMIT 200').fetchall()
            return [{'id': r['id'], 'name': r['name'], 'state': r['state'] or 'legacy'} for r in rows]
        finally:
            con.close()
    except sqlite3.Error:
        return []


def build_record(*, correlation_id: Any, session_id: Any, agent: str, question: str, guard: Any,
                 canonical: Any, fact_sheet: Any, answer: str, model: str, library_db: Path | None,
                 model_streamed: bool | None, level: str) -> dict[str, Any]:
    full = level == 'full'
    docs = _available_documents(library_db)
    evidence: list[dict[str, Any]] = []
    quotes = []
    if guard is not None:
        for q in ((getattr(guard, 'quote', None),) + tuple(getattr(guard, 'conflicts', ()) or ())):
            if q is not None:
                quotes.append(q)
    for q in quotes:
        item = {'evidence_id': getattr(q, 'evidence_id', ''), 'document_id': getattr(q, 'document_id', ''),
                'document': getattr(q, 'name', ''), 'page': getattr(q, 'page', None),
                'section': (getattr(q, 'section', None) if full else _hash(getattr(q, 'section', None) or '')), 'sha256': getattr(q, 'sha256', ''),
                'excerpt_chars': len(getattr(q, 'excerpt', '')), 'excerpt_hash': _hash(getattr(q, 'excerpt', ''))}
        if full:
            item['excerpt'] = _redact(getattr(q, 'excerpt', ''), 400)
        evidence.append(item)
    return {
        'ts': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'level': level,
        'request_id': str(correlation_id), 'session_id': str(session_id), 'agent': agent,
        'question': _redact(question, 500) if full else {'chars': len(question), 'hash': _hash(question)},
        'documents_available': [{'id': d['id'], 'name': d['name'] if full else _hash(d['name']), 'state': d['state']}
                                for d in docs[:50]],
        'documents_available_count': len(docs),
        'documents_consulted': sorted({e['document_id'] for e in evidence}),
        'tool': {'guard_type': type(guard).__name__ if guard is not None else None,
                 'guard_status': getattr(guard, 'status', None), 'failure_reason': getattr(guard, 'reason', None),
                 'brains': list(getattr(canonical, 'brain_ids', ()) or ()) if canonical is not None else []},
        'evidence': evidence,
        'model': {'name': model, 'called': ('unknown' if model_streamed is None else bool(model_streamed)),
                  'note': 'parâmetros de geração são os do provedor configurado; não são gravados aqui'},
        'checks': {'canonical_status': getattr(getattr(canonical, 'status', None), 'value', None),
                   'fact_sheet_status': getattr(fact_sheet, 'status', None),
                   'deterministic_answer': model_streamed is False},
        'unverified_action_claims': __import__('campanario.chat.action_claims', fromlist=['x']).unverified_claims(
            answer, tool_executed=guard is not None or canonical is not None),
        'final_answer': _redact(answer, 1500) if full else {'chars': len(answer), 'hash': _hash(answer)},
    }


def write_record(directory: Path, record: dict[str, Any]) -> Path:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / 'traces.jsonl'
    with _LOCK:
        if target.is_file() and target.stat().st_size > _MAX_BYTES:
            target.replace(directory / f'traces-{int(time.time())}.jsonl')
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(',', ':')) + '\n')
    return target


def record_turn(**kwargs: Any) -> Path | None:
    """No-op quando o rastreamento está desligado. Nunca levanta erro para o chat."""
    directory, level = trace_settings()
    if directory is None:
        return None
    try:
        return write_record(directory, build_record(level=level, **kwargs))
    except Exception:  # noqa: BLE001 - diagnóstico jamais pode quebrar a resposta
        return None


def read_traces(directory: Path, last: int = 20) -> list[dict[str, Any]]:
    target = Path(directory) / 'traces.jsonl'
    if not target.is_file():
        return []
    lines = target.read_text(encoding='utf-8').splitlines()[-last:]
    return [json.loads(line) for line in lines if line.strip()]
