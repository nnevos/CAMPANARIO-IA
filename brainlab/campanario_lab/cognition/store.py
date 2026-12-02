"""Base de conhecimento local (SQLite + FTS5) com tabelas estruturadas e embeddings opcionais.

- Trechos (chunks) com id estavel `d{doc}:c{n}`, pagina e secao -> citacao verificavel.
- Tabelas com id `t{n}` salvas em CSV -> o agente carrega como DataFrame.
- Busca: BM25 (FTS5, sem acentos, prefixos p/ flexao) + embeddings (Ollama) fundidos por RRF.
  A busca e um recurso de RECUPERACAO; quem decide o que procurar, reformular e concluir e o agente.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .ingest import ParsedDocument, parse_file

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, path TEXT, sha256 TEXT UNIQUE,
  engine TEXT, pages INTEGER);
CREATE TABLE IF NOT EXISTS chunks(id TEXT PRIMARY KEY, doc_id INTEGER, seq INTEGER, page INTEGER,
  section TEXT, kind TEXT, table_id TEXT, text TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, section, chunk_id UNINDEXED,
  tokenize="unicode61 remove_diacritics 2");
CREATE TABLE IF NOT EXISTS tables_(id TEXT PRIMARY KEY, doc_id INTEGER, page INTEGER, section TEXT,
  title TEXT, csv_path TEXT, n_rows INTEGER, columns TEXT, chunk_id TEXT);
CREATE TABLE IF NOT EXISTS embeddings(chunk_id TEXT PRIMARY KEY, model TEXT, vec TEXT);
"""

# Palavras funcionais: so para nao poluir o BM25. Nao e classificacao de intencao.
_STOP = set("""a o e as os um uma uns umas de do da dos das em no na nos nas por para pra com sem que
qual quais quem como onde quando quanto quantos quantas se ao aos ou mais menos muito pouco sobre
entre ate isso isto esse essa este esta the of and to in is what which how""".split())

CHUNK_CHARS = 1200


def fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))


def _terms(q: str) -> list[str]:
    toks = re.findall(r"[0-9a-z]+", fold(q))
    return [t for t in toks if t not in _STOP and (len(t) > 1 or t.isdigit())]


@dataclass
class Hit:
    chunk_id: str
    doc: str
    page: int | None
    section: str | None
    kind: str
    table_id: str | None
    text: str
    score: float


class KnowledgeStore:
    def __init__(self, db_path: Path, embedder: Callable[[list[str]], list[list[float]]] | None = None,
                 embed_model: str = ""):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.tables_dir = self.db_path.parent / "tables"
        self.tables_dir.mkdir(exist_ok=True)
        self.db = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(_SCHEMA)
        self.embedder, self.embed_model = embedder, embed_model

    # ------------------------------------------------------------------ ingestao
    def add_file(self, path: str | Path, prefer_docling: bool = True) -> dict:
        path = Path(path)
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        row = self.db.execute("SELECT id FROM documents WHERE sha256=?", (sha,)).fetchone()
        if row:
            return {"doc_id": row["id"], "status": "ja_indexado"}
        return self.add_parsed(parse_file(path, prefer_docling=prefer_docling), sha)

    def add_parsed(self, parsed: ParsedDocument, sha: str | None = None) -> dict:
        sha = sha or hashlib.sha256(json.dumps([b.text for b in parsed.blocks]).encode()).hexdigest()
        pages = max([b.page or 0 for b in parsed.blocks] or [0]) or None
        cur = self.db.execute("INSERT INTO documents(name,path,sha256,engine,pages) VALUES(?,?,?,?,?)",
                              (parsed.name, parsed.path, sha, parsed.engine, pages))
        doc_id = cur.lastrowid
        seq = n_tables = 0
        new_chunks: list[tuple[str, str]] = []
        for b in parsed.blocks:
            table_id = None
            if b.kind == "table" and b.table is not None:
                n = self.db.execute("SELECT COALESCE(MAX(CAST(SUBSTR(id,2) AS INTEGER)),0) FROM tables_"
                                    ).fetchone()[0] + 1
                table_id = f"t{n}"
                csv_path = self.tables_dir / f"{table_id}.csv"
                b.table.to_csv(csv_path, index=False)
                pieces = [((f"Tabela {table_id}: {b.title}\n" if b.title else f"Tabela {table_id}\n")
                           + b.text)]
                n_tables += 1
            else:
                pieces = _split_text(b.text)
            for piece in pieces:
                seq += 1
                cid = f"d{doc_id}:c{seq}"
                self.db.execute("INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?)",
                                (cid, doc_id, seq, b.page, b.section, b.kind, table_id, piece))
                self.db.execute("INSERT INTO chunks_fts(text,section,chunk_id) VALUES(?,?,?)",
                                (piece, b.section or "", cid))
                new_chunks.append((cid, piece))
                if table_id:
                    self.db.execute("INSERT INTO tables_ VALUES(?,?,?,?,?,?,?,?,?)",
                                    (table_id, doc_id, b.page, b.section, b.title,
                                     str(csv_path), len(b.table), json.dumps(list(map(str, b.table.columns))),
                                     cid))
        self.db.commit()
        if self.embedder and new_chunks:
            self._embed(new_chunks)
        return {"doc_id": doc_id, "status": "indexado", "engine": parsed.engine,
                "chunks": seq, "tables": n_tables}

    def _embed(self, chunks: list[tuple[str, str]]) -> None:
        for i in range(0, len(chunks), 32):
            batch = chunks[i:i + 32]
            vecs = self.embedder([t for _, t in batch])
            self.db.executemany("INSERT OR REPLACE INTO embeddings VALUES(?,?,?)",
                                [(cid, self.embed_model, json.dumps(v)) for (cid, _), v in zip(batch, vecs)])
        self.db.commit()

    def delete_document(self, doc_id: int) -> bool:
        ids = [r[0] for r in self.db.execute("SELECT id FROM chunks WHERE doc_id=?", (doc_id,))]
        for t in self.db.execute("SELECT csv_path FROM tables_ WHERE doc_id=?", (doc_id,)).fetchall():
            Path(t[0]).unlink(missing_ok=True)
        self.db.executemany("DELETE FROM chunks_fts WHERE chunk_id=?", [(i,) for i in ids])
        self.db.executemany("DELETE FROM embeddings WHERE chunk_id=?", [(i,) for i in ids])
        for tbl in ("chunks", "tables_"):
            self.db.execute(f"DELETE FROM {tbl} WHERE doc_id=?", (doc_id,))
        n = self.db.execute("DELETE FROM documents WHERE id=?", (doc_id,)).rowcount
        self.db.commit()
        return n > 0

    def contains(self, term: str) -> list[str]:
        """Ids de trechos/tabelas cujo texto contem o termo (sem acento/caixa). Uso: diagnostico de extracao."""
        t = fold(term)
        hits = [r["id"] for r in self.db.execute("SELECT id, text FROM chunks") if t in fold(r["text"])]
        for r in self.db.execute("SELECT id, csv_path FROM tables_"):
            try:
                if t in fold(Path(r["csv_path"]).read_text(encoding="utf-8")):
                    hits.append(r["id"])
            except OSError:
                pass
        return hits

    # ------------------------------------------------------------------ consulta
    def documents(self) -> list[dict]:
        rows = self.db.execute("""SELECT d.id,d.name,d.engine,d.pages,
            (SELECT COUNT(*) FROM chunks c WHERE c.doc_id=d.id) n_chunks,
            (SELECT COUNT(*) FROM tables_ t WHERE t.doc_id=d.id) n_tables FROM documents d""").fetchall()
        return [dict(r) for r in rows]

    def tables(self, doc_id: int | None = None) -> list[dict]:
        q = "SELECT t.*, d.name doc FROM tables_ t JOIN documents d ON d.id=t.doc_id"
        rows = self.db.execute(q + (" WHERE t.doc_id=?" if doc_id else ""),
                               ((doc_id,) if doc_id else ())).fetchall()
        return [{**dict(r), "columns": json.loads(r["columns"])} for r in rows]

    def load_table(self, table_id: str) -> pd.DataFrame:
        row = self.db.execute("SELECT csv_path FROM tables_ WHERE id=?", (table_id,)).fetchone()
        if not row:
            raise KeyError(f"tabela inexistente: {table_id}")
        return pd.read_csv(row["csv_path"], dtype=str, keep_default_na=False)

    def chunk(self, chunk_id: str) -> Hit | None:
        r = self.db.execute("""SELECT c.*, d.name doc FROM chunks c JOIN documents d ON d.id=c.doc_id
                               WHERE c.id=?""", (chunk_id,)).fetchone()
        return _hit(r, 0.0) if r else None

    def neighbors(self, chunk_id: str, before: int = 1, after: int = 1) -> list[Hit]:
        c = self.chunk(chunk_id)
        if not c:
            return []
        doc_id, seq = chunk_id[1:].split(":c")
        rows = self.db.execute("""SELECT c.*, d.name doc FROM chunks c JOIN documents d ON d.id=c.doc_id
            WHERE c.doc_id=? AND c.seq BETWEEN ? AND ? ORDER BY c.seq""",
                               (int(doc_id), int(seq) - before, int(seq) + after)).fetchall()
        return [_hit(r, 0.0) for r in rows]

    def page(self, doc_id: int, page: int) -> list[Hit]:
        rows = self.db.execute("""SELECT c.*, d.name doc FROM chunks c JOIN documents d ON d.id=c.doc_id
            WHERE c.doc_id=? AND c.page=? ORDER BY c.seq""", (doc_id, page)).fetchall()
        return [_hit(r, 0.0) for r in rows]

    def search(self, query: str, k: int = 8, doc_id: int | None = None) -> list[Hit]:
        lexical = self._bm25(query, k * 3, doc_id)
        semantic = self._semantic(query, k * 3, doc_id) if self.embedder else []
        if not semantic:
            return lexical[:k]
        fused: dict[str, tuple[float, Hit]] = {}
        for ranked in (lexical, semantic):  # Reciprocal Rank Fusion
            for rank, h in enumerate(ranked):
                s = fused.get(h.chunk_id, (0.0, h))[0] + 1.0 / (60 + rank)
                fused[h.chunk_id] = (s, h)
        out = sorted(fused.values(), key=lambda x: -x[0])[:k]
        for s, h in out:
            h.score = round(s, 5)
        return [h for _, h in out]

    def _bm25(self, query: str, k: int, doc_id: int | None) -> list[Hit]:
        terms = _terms(query)
        if not terms:
            return []
        # termo exato OU prefixo (flexao: "ocultistas" ~ "ocultist*")
        parts = [f'"{t}"' + (f' OR {t[:max(4, len(t) - 2)]}*' if len(t) >= 6 else "") for t in terms]
        match = " OR ".join(f"({p})" for p in parts)
        sql = """SELECT c.*, d.name doc, bm25(chunks_fts, 1.0, 0.5) s FROM chunks_fts f
                 JOIN chunks c ON c.id=f.chunk_id JOIN documents d ON d.id=c.doc_id
                 WHERE chunks_fts MATCH ?""" + (" AND c.doc_id=?" if doc_id else "") + \
              " ORDER BY s LIMIT ?"
        args = (match, doc_id, k) if doc_id else (match, k)
        return [_hit(r, round(-r["s"], 4)) for r in self.db.execute(sql, args).fetchall()]

    def _semantic(self, query: str, k: int, doc_id: int | None) -> list[Hit]:
        rows = self.db.execute("""SELECT c.*, d.name doc, e.vec FROM embeddings e JOIN chunks c ON c.id=e.chunk_id
            JOIN documents d ON d.id=c.doc_id""" + (" WHERE c.doc_id=?" if doc_id else ""),
                               ((doc_id,) if doc_id else ())).fetchall()
        if not rows:
            return []
        qv = self.embedder([query])[0]
        qn = math.sqrt(sum(x * x for x in qv)) or 1.0
        scored = []
        for r in rows:
            v = json.loads(r["vec"])
            vn = math.sqrt(sum(x * x for x in v)) or 1.0
            scored.append((sum(a * b for a, b in zip(qv, v)) / (qn * vn), r))
        scored.sort(key=lambda x: -x[0])
        return [_hit(r, round(s, 4)) for s, r in scored[:k]]


def _hit(r: sqlite3.Row, score: float) -> Hit:
    return Hit(r["id"], r["doc"], r["page"], r["section"], r["kind"], r["table_id"], r["text"], score)


def _split_text(text: str) -> list[str]:
    if len(text) <= CHUNK_CHARS:
        return [text]
    paras, out, cur = re.split(r"\n\s*\n|\n", text), [], ""
    for p in paras:
        if len(cur) + len(p) + 1 > CHUNK_CHARS and cur:
            out.append(cur.strip())
            cur = cur[-200:]  # sobreposicao pequena preserva contexto entre trechos
        cur += "\n" + p
    if cur.strip():
        out.append(cur.strip())
    return out
