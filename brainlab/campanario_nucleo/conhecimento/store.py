"""Base de conhecimento local (SQLite + FTS5) com tabelas estruturadas e embeddings opcionais.

- Trechos (chunks) com id estavel `d{doc}:c{n}`, pagina e secao -> citacao verificavel.
- Tabelas com id `t{n}` salvas em CSV -> o agente carrega como DataFrame.
- Busca: BM25 (FTS5, sem acentos, prefixos p/ flexao) + embeddings (Ollama) fundidos por RRF.
  A busca e um recurso de RECUPERACAO; quem decide o que procurar, reformular e concluir e o agente.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .ingest import ImportCancelled, ParsedDocument, parse_file, promote_header
from .ingest import _split_markdown as _split_markdown_text

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, path TEXT, sha256 TEXT UNIQUE,
  engine TEXT, pages INTEGER);
CREATE TABLE IF NOT EXISTS chunks(id TEXT PRIMARY KEY, doc_id INTEGER, seq INTEGER, page INTEGER,
  section TEXT, kind TEXT, table_id TEXT, text TEXT);
CREATE INDEX IF NOT EXISTS chunks_doc_seq ON chunks(doc_id, seq);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, section, chunk_id UNINDEXED,
  tokenize="unicode61 remove_diacritics 2");
CREATE TABLE IF NOT EXISTS tables_(id TEXT PRIMARY KEY, doc_id INTEGER, page INTEGER, section TEXT,
  title TEXT, csv_path TEXT, n_rows INTEGER, columns TEXT, chunk_id TEXT);
CREATE TABLE IF NOT EXISTS chunk_secoes(chunk_id TEXT, doc_id INTEGER, seq INTEGER, ord INTEGER, page INTEGER,
  section TEXT);
CREATE INDEX IF NOT EXISTS chunk_secoes_doc ON chunk_secoes(doc_id, seq);
CREATE TABLE IF NOT EXISTS embeddings(chunk_id TEXT PRIMARY KEY, model TEXT, vec TEXT);
CREATE TABLE IF NOT EXISTS imports(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, path TEXT, status TEXT,
  stage TEXT, progress REAL, detail TEXT, started REAL, finished REAL, error TEXT, doc_id INTEGER, result TEXT,
  job TEXT);
"""
IMPORT_ACTIVE = ("queued", "processing")

# Palavras funcionais: so para nao poluir o BM25. Nao e classificacao de intencao.
_STOP = set("""a o e as os um uma uns umas de do da dos das em no na nos nas por para pra com sem que
qual quais quem como onde quando quanto quantos quantas se ao aos ou mais menos muito pouco sobre
entre ate isso isto esse essa este esta the of and to in is what which how""".split())

CHUNK_CHARS = 1200
TRECHOS_VERSAO = 5     # M16.10: caminho de titulos inteiro (F1), secoes juntadas na posicao real (F3/F4); M16.9: secoes minusculas juntadas continuam no sumario (chunk_secoes); M16.8: secao de Markdown/HTML/DOCX vira caminho de titulos (antes: so o ultimo); M16.4: titulo sozinho e secoes minusculas nao viram trecho; secao anterior no indice
BLOCO_MINIMO = 300     # M16.4: bloco de texto menor que isso junta-se ao anterior mesmo com outra secao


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
        self._local = threading.local()   # uma conexao por thread: leituras e escritas concorrentes seguras
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(_SCHEMA)
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(documents)")}
        # migracoes: warnings/stats (Brain Lab, sessao 4); procedencia (Campanario, sessao 10):
        # kind = arquivo | web | nota; source_url; retrieved_at (epoch); meta (JSON: autor, site, publicado, fontes...)
        for col in ("warnings", "stats", "kind", "source_url", "retrieved_at", "meta"):
            if col not in cols:
                self.db.execute(f"ALTER TABLE documents ADD COLUMN {col} TEXT")
        self.db.commit()
        self.embedder, self.embed_model = embedder, embed_model

    @property
    def db(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self.db_path), timeout=30)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout=30000")
            self._local.conn = conn
        return conn

    # ------------------------------------------------------------------ registro de importacoes
    def create_import(self, name: str, path: str) -> int:
        cur = self.db.execute("INSERT INTO imports(name,path,status,stage,progress,started) VALUES(?,?,?,?,?,?)",
                              (name, path, "queued", "na fila", 0.0, time.time()))
        self.db.commit()
        return cur.lastrowid

    def update_import(self, import_id: int, **fields) -> None:
        if "result" in fields and not isinstance(fields["result"], str):
            fields["result"] = json.dumps(fields["result"], ensure_ascii=False, default=str)
        keys = ", ".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE imports SET {keys} WHERE id=?", (*fields.values(), import_id))
        self.db.commit()

    def imports(self, limit: int = 30) -> list[dict]:
        rows = self.db.execute("SELECT * FROM imports ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["result"] = json.loads(d["result"]) if d.get("result") else None
            d["elapsed"] = round((d["finished"] or time.time()) - (d["started"] or time.time()), 1)
            out.append(d)
        return out

    def active_imports(self) -> list[dict]:
        return [i for i in self.imports(100) if i["status"] in IMPORT_ACTIVE]

    def mark_interrupted_imports(self) -> int:
        n = self.db.execute("UPDATE imports SET status='interrupted', stage='interrompida', finished=?, "
                            "error='o servidor foi encerrado durante a importacao; importe novamente' "
                            "WHERE status IN ('queued','processing')", (time.time(),)).rowcount
        self.db.commit()
        return n

    # ------------------------------------------------------------------ ingestao
    def add_file(self, path: str | Path, prefer_docling: bool = True, progress=None, cancel=None) -> dict:
        """progress(etapa, fracao, detalhe) e cancel (threading.Event) sao opcionais."""
        path = Path(path)
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        row = self.db.execute("SELECT id FROM documents WHERE sha256=?", (sha,)).fetchone()
        if row:
            return {"doc_id": row["id"], "status": "ja_indexado"}
        parsed = parse_file(path, prefer_docling=prefer_docling, progress=progress, cancel=cancel)
        if cancel is not None and cancel.is_set():
            raise ImportCancelled()
        return self.add_parsed(parsed, sha, progress=progress, cancel=cancel)

    def add_parsed(self, parsed: ParsedDocument, sha: str | None = None, progress=None, cancel=None) -> dict:
        """Grava o documento numa unica transacao: ou fica disponivel completo, ou nao fica."""
        sha = sha or hashlib.sha256(json.dumps([b.text for b in parsed.blocks]).encode()).hexdigest()
        pages = parsed.stats.get("pages") or max([b.page or 0 for b in parsed.blocks] or [0]) or None
        if progress:
            progress("indexando", None, f"{len(parsed.blocks)} blocos")
        written: list[Path] = []
        try:
            result, new_chunks = self._insert(parsed, sha, pages, written)
            self.db.commit()
        except BaseException:
            self.db.rollback()
            for f in written:
                f.unlink(missing_ok=True)
            raise
        if self.embedder and new_chunks:
            if progress:
                progress("embeddings", None, f"{result['chunks']} trechos")
            try:
                self._embed(new_chunks, progress, cancel)
            except Exception as exc:  # o documento ja esta disponivel pela busca lexical
                result["warnings"] = list(result.get("warnings") or []) + [
                    f"embeddings nao gerados ({type(exc).__name__}: {exc}); busca so lexical para este documento"]
        return result

    def _insert(self, parsed: ParsedDocument, sha: str, pages, written: list[Path]) -> tuple[dict, list]:
        parsed.stats["trechos"] = TRECHOS_VERSAO       # documentos com versao menor melhoram com reprocess
        cur = self.db.execute("INSERT INTO documents(name,path,sha256,engine,pages,warnings,stats) "
                              "VALUES(?,?,?,?,?,?,?)",
                              (parsed.name, parsed.path, sha, parsed.engine, pages,
                               json.dumps(parsed.warnings, ensure_ascii=False), json.dumps(parsed.stats)))
        doc_id = cur.lastrowid
        seq = n_tables = 0
        new_chunks: list[tuple[str, str]] = []
        anterior, atual = "", None     # M16.4: secao anterior distinta (contexto de posicao no indice)
        for b in _juntar_blocos(parsed.blocks):
            if b.section != atual:
                anterior, atual = (atual or anterior), b.section
            sec_indice = " ".join(x for x in (b.section or "", anterior if " > " not in (b.section or "") else "") if x)
            table_id = None
            if b.kind == "table" and b.table is not None:
                n = self.db.execute("SELECT COALESCE(MAX(CAST(SUBSTR(id,2) AS INTEGER)),0) FROM tables_"
                                    ).fetchone()[0] + 1
                table_id = f"t{n}"
                csv_path = self.tables_dir / f"{table_id}.csv"
                b.table.to_csv(csv_path, index=False)
                written.append(csv_path)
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
                                (piece, sec_indice, cid))
                new_chunks.append((cid, piece))
                for ordem, sec in _secoes_do_pedaco(b, piece, pieces):
                    self.db.execute("INSERT INTO chunk_secoes VALUES(?,?,?,?,?,?)",
                                    (cid, doc_id, seq, ordem, b.page, sec))
                if table_id:
                    self.db.execute("INSERT INTO tables_ VALUES(?,?,?,?,?,?,?,?,?)",
                                    (table_id, doc_id, b.page, b.section, b.title,
                                     str(csv_path), len(b.table), json.dumps(list(map(str, b.table.columns))),
                                     cid))
        return {"doc_id": doc_id, "status": "indexado", "engine": parsed.engine, "chunks": seq,
                "tables": n_tables, "pages": pages, "warnings": parsed.warnings, "stats": parsed.stats}, new_chunks

    def _embed(self, chunks: list[tuple[str, str]], progress=None, cancel=None) -> None:
        for i in range(0, len(chunks), 32):
            if cancel is not None and cancel.is_set():
                break   # documento ja disponivel pela busca lexical; embeddings parciais sao aceitaveis
            if progress:
                progress("embeddings", i / len(chunks), f"{i}/{len(chunks)} trechos")
            batch = chunks[i:i + 32]
            vecs = self.embedder([t for _, t in batch])
            self.db.executemany("INSERT OR REPLACE INTO embeddings VALUES(?,?,?)",
                                [(cid, self.embed_model, json.dumps(v)) for (cid, _), v in zip(batch, vecs)])
            self.db.commit()     # por lote: interrupcao preserva o que ja foi calculado
        if progress and chunks:
            progress("embeddings", 1.0, f"{len(chunks)} trechos")

    def reprocess(self, doc_id: int, prefer_docling: bool = True, progress=None, cancel=None) -> dict:
        """Refaz a extracao de um arquivo a partir do original guardado (M16.3: o hash igual fazia a reimportacao
        devolver "ja indexado", e documentos antigos nunca recebiam uma extracao corrigida). O novo entra antes de o
        antigo sair: se a extracao falhar, nada se perde. Os ids de trecho mudam (o documento ganha novo id)."""
        row = self.db.execute("SELECT id, name, path, sha256, COALESCE(kind,'arquivo') kind FROM documents WHERE id=?",
                              (doc_id,)).fetchone()
        if not row:
            raise KeyError(doc_id)
        if row["kind"] != "arquivo":
            raise ValueError("so arquivos importados podem ser reprocessados (paginas e notas nao tem original)")
        path = Path(row["path"] or "")
        if not path.is_file():
            raise FileNotFoundError(f"o arquivo original nao esta mais em {path}; importe-o de novo")
        parsed = parse_file(path, prefer_docling=prefer_docling, progress=progress, cancel=cancel)
        if cancel is not None and cancel.is_set():
            raise ImportCancelled()
        parsed.name = row["name"]
        res = self.add_parsed(parsed, f"{row['sha256']}:reprocessando:{time.time()}", progress=progress, cancel=cancel)
        self.delete_document(doc_id)
        self.db.execute("UPDATE documents SET sha256=? WHERE id=?", (row["sha256"], res["doc_id"]))
        self.db.commit()
        return {**res, "anterior": doc_id, "status": "reprocessado"}

    def delete_document(self, doc_id: int) -> bool:
        ids = [r[0] for r in self.db.execute("SELECT id FROM chunks WHERE doc_id=?", (doc_id,))]
        for t in self.db.execute("SELECT csv_path FROM tables_ WHERE doc_id=?", (doc_id,)).fetchall():
            Path(t[0]).unlink(missing_ok=True)
        self.db.executemany("DELETE FROM chunks_fts WHERE chunk_id=?", [(i,) for i in ids])
        self.db.executemany("DELETE FROM embeddings WHERE chunk_id=?", [(i,) for i in ids])
        for tbl in ("chunks", "tables_", "chunk_secoes"):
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
    def documents(self, kind: str | None = None) -> list[dict]:
        rows = self.db.execute("""SELECT d.id,d.name,d.engine,d.pages,
            (SELECT COUNT(*) FROM chunks c WHERE c.doc_id=d.id) n_chunks,
            (SELECT COUNT(*) FROM tables_ t WHERE t.doc_id=d.id) n_tables, d.warnings, d.stats,
            COALESCE(d.kind, 'arquivo') kind, d.source_url, d.retrieved_at, d.meta
            FROM documents d""" + (" WHERE COALESCE(d.kind, 'arquivo')=?" if kind else ""),
                               ((kind,) if kind else ())).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["warnings"] = json.loads(d["warnings"]) if d.get("warnings") else []
            d["stats"] = json.loads(d["stats"]) if d.get("stats") else {}
            d["meta"] = json.loads(d["meta"]) if d.get("meta") else {}
            d["retrieved_at"] = float(d["retrieved_at"]) if d.get("retrieved_at") else None
            d["status"] = "disponivel"
            out.append(d)
        return out

    def document(self, doc_id: int) -> dict | None:
        return next((d for d in self.documents() if d["id"] == doc_id), None)

    def set_provenance(self, doc_id: int, kind: str, source_url: str | None = None,
                       retrieved_at: float | None = None, meta: dict | None = None) -> None:
        self.db.execute("UPDATE documents SET kind=?, source_url=?, retrieved_at=?, meta=? WHERE id=?",
                        (kind, source_url, retrieved_at, json.dumps(meta or {}, ensure_ascii=False), doc_id))
        self.db.commit()

    METADADOS = ("versao", "data", "autoridade", "autor", "substituido_por")

    def set_metadados(self, doc_id: int, **valores) -> dict:
        """M17-E2: versao, data, autoridade, autor e substituicao, informados pela PESSOA (o sistema nao inventa
        hierarquia de autoridade). Mescla no JSON `meta` (procedencia) sem apagar o resto; valor vazio remove."""
        d = self.document(doc_id)
        if not d:
            raise KeyError(doc_id)
        meta = dict(d.get("meta") or {})
        for k, v in valores.items():
            if k not in self.METADADOS:
                raise ValueError(f"metadado desconhecido: {k}")
            v = " ".join(str(v or "").split())[:200]
            if v:
                meta[k] = v
            else:
                meta.pop(k, None)
        self.db.execute("UPDATE documents SET meta=? WHERE id=?", (json.dumps(meta, ensure_ascii=False), doc_id))
        self.db.commit()
        return meta

    def find(self, kind: str, source_url: str | None = None, name: str | None = None) -> dict | None:
        """Localiza um item da base pela origem (paginas: URL) ou pelo titulo (notas). Usado para nao duplicar."""
        for d in self.documents(kind):
            if source_url and d.get("source_url") == source_url:
                return d
            if name and fold(d["name"]).strip() == fold(name).strip():
                return d
        return None

    def full_text(self, doc_id: int) -> str:
        return "\n\n".join(r[0] for r in self.db.execute(
            "SELECT text FROM chunks WHERE doc_id=? ORDER BY seq", (doc_id,)))

    def add_text(self, name: str, text: str, kind: str, source_url: str | None = None,
                 retrieved_at: float | None = None, meta: dict | None = None) -> dict:
        """Grava texto (Markdown) com procedencia. Mesmo conteudo -> nada muda; mesma origem com conteudo novo ->
        substitui (versao mais recente), sem duplicar."""
        sha = hashlib.sha256((kind + "\n" + text).encode("utf-8")).hexdigest()
        same = self.db.execute("SELECT id FROM documents WHERE sha256=?", (sha,)).fetchone()
        if same:
            return {"doc_id": same["id"], "status": "ja_existia"}
        prev = self.find(kind, source_url=source_url) if source_url else self.find(kind, name=name)
        parsed = ParsedDocument(name, source_url or "", kind, _split_markdown_text(text))
        res = self.add_parsed(parsed, sha)
        self.set_provenance(res["doc_id"], kind, source_url, retrieved_at or time.time(), meta)
        if prev:
            self.delete_document(prev["id"])
            res["status"] = "atualizado"
            res["replaced"] = prev["id"]
        return res

    def tables(self, doc_id: int | None = None) -> list[dict]:
        q = "SELECT t.*, d.name doc FROM tables_ t JOIN documents d ON d.id=t.doc_id"
        rows = self.db.execute(q + (" WHERE t.doc_id=?" if doc_id else ""),
                               ((doc_id,) if doc_id else ())).fetchall()
        out = []
        for r in rows:
            d = {**dict(r), "columns": json.loads(r["columns"])}
            if d["columns"] and all(str(c).isdigit() for c in d["columns"]):   # base antiga: cabecalho perdido
                try:
                    df = self.load_table(d["id"])
                    d["columns"], d["n_rows"] = list(df.columns), len(df)
                except (KeyError, OSError, ValueError):
                    pass
            out.append(d)
        return out

    def load_table(self, table_id: str) -> pd.DataFrame:
        row = self.db.execute("SELECT csv_path FROM tables_ WHERE id=?", (table_id,)).fetchone()
        if not row:
            raise KeyError(f"tabela inexistente: {table_id}")
        return promote_header(pd.read_csv(row["csv_path"], dtype=str, keep_default_na=False))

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

    def page(self, doc_id: int, page: int, limit_unpaged: int = 20) -> list[Hit]:
        rows = self.db.execute("""SELECT c.*, d.name doc FROM chunks c JOIN documents d ON d.id=c.doc_id
            WHERE c.doc_id=? AND c.page=? ORDER BY c.seq""", (doc_id, page)).fetchall()
        if not rows:   # DOCX/MD/XLSX nao tem paginas: "pagina 1" = inicio do documento (antes devolvia [])
            has_pages = self.db.execute("SELECT 1 FROM chunks WHERE doc_id=? AND page IS NOT NULL LIMIT 1",
                                        (doc_id,)).fetchone()
            if not has_pages and page in (None, 0, 1):
                rows = self.db.execute("""SELECT c.*, d.name doc FROM chunks c JOIN documents d ON d.id=c.doc_id
                    WHERE c.doc_id=? ORDER BY c.seq LIMIT ?""", (doc_id, limit_unpaged)).fetchall()
        return [_hit(r, 0.0) for r in rows]

    def has_pages(self, doc_id: int) -> bool:
        return bool(self.db.execute("SELECT 1 FROM chunks WHERE doc_id=? AND page IS NOT NULL LIMIT 1",
                                    (doc_id,)).fetchone())

    def search(self, query: str, k: int = 8, doc_id: int | None = None, modo: str = "hibrido") -> list[Hit]:
        """modo: hibrido (BM25 + significado, RRF), literal (frase exata: citacoes, falas, nomes compostos) ou
        conceito (so significado; sem embeddings, cai para o lexical). A escolha e do modelo, conforme a pergunta."""
        if modo == "literal":
            return self._literal(query, k, doc_id)
        if modo == "conceito" and self.embedder:
            sem = self._semantic(query, k, doc_id)
            if sem:
                return sem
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

    def _literal(self, query: str, k: int, doc_id: int | None) -> list[Hit]:
        """Frase exata (sem acento/caixa): FTS5 por frase e confirmacao por substring no texto dobrado."""
        alvo = " ".join(re.findall(r"\w+", fold(query)))
        if not alvo:
            return []
        sql = """SELECT c.*, d.name doc, bm25(chunks_fts, 1.0, 0.5) s FROM chunks_fts f
                 JOIN chunks c ON c.id=f.chunk_id JOIN documents d ON d.id=c.doc_id
                 WHERE chunks_fts MATCH ?""" + (" AND c.doc_id=?" if doc_id else "") + " ORDER BY s LIMIT ?"
        try:
            rows = self.db.execute(sql, (f'"{alvo}"', doc_id, k * 4) if doc_id else (f'"{alvo}"', k * 4)).fetchall()
        except sqlite3.OperationalError:
            rows = []
        out = [_hit(r, 1.0) for r in rows if alvo in " ".join(re.findall(r"\w+", fold(r["text"])))]
        if not out:                                    # tokenizacao diferente: varredura por substring
            q = "SELECT c.*, d.name doc FROM chunks c JOIN documents d ON d.id=c.doc_id" + \
                (" WHERE c.doc_id=?" if doc_id else "")
            for r in self.db.execute(q, (doc_id,) if doc_id else ()):
                if alvo in " ".join(re.findall(r"\w+", fold(r["text"]))):
                    out.append(_hit(r, 1.0))
                    if len(out) >= k:
                        break
        return out[:k]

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

    def _matrix(self):
        """Matriz de embeddings normalizada em memoria (recarregada quando a quantidade muda)."""
        import numpy as np

        n = self.db.execute("SELECT COUNT(*) FROM embeddings WHERE model=?", (self.embed_model,)).fetchone()[0]
        cache = getattr(self, "_emb_cache", None)
        if cache is None or cache[0] != n:
            rows = self.db.execute("SELECT e.chunk_id, c.doc_id, e.vec FROM embeddings e JOIN chunks c "
                                   "ON c.id=e.chunk_id WHERE e.model=?", (self.embed_model,)).fetchall()
            if not rows:
                return None
            m = np.array([json.loads(r["vec"]) for r in rows], dtype="float32")
            m /= np.linalg.norm(m, axis=1, keepdims=True) + 1e-9
            cache = (n, [r["chunk_id"] for r in rows], np.array([r["doc_id"] for r in rows]), m)
            self._emb_cache = cache
        return cache

    def _semantic(self, query: str, k: int, doc_id: int | None) -> list[Hit]:
        import numpy as np

        cache = self._matrix()
        if cache is None:
            return []
        _, ids, docs, m = cache
        try:
            qv = np.array(self.embedder([query])[0], dtype="float32")
        except Exception:  # modelo de embedding indisponivel: segue so com BM25
            return []
        sims = m @ (qv / (np.linalg.norm(qv) + 1e-9))
        if doc_id:
            sims = np.where(docs == doc_id, sims, -2.0)
        out = []
        for i in np.argsort(-sims)[:k]:
            if sims[i] <= -1.5:
                break
            h = self.chunk(ids[i])
            if h:
                h.score = round(float(sims[i]), 4)
                out.append(h)
        return out

    def embedding_coverage(self) -> dict:
        total = self.db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        done = self.db.execute("SELECT COUNT(*) FROM embeddings WHERE model=?", (self.embed_model,)).fetchone()[0] \
            if self.embed_model else 0
        return {"model": self.embed_model or None, "chunks": total, "embedded": done,
                "enabled": bool(self.embedder)}

    def embed_missing(self, progress=None, cancel=None) -> int:
        """Gera embeddings para trechos que ainda nao tem (ex.: documentos importados antes de ativar)."""
        if not self.embedder:
            raise RuntimeError("nenhum modelo de embedding configurado")
        rows = self.db.execute("SELECT id, text FROM chunks WHERE id NOT IN (SELECT chunk_id FROM embeddings "
                               "WHERE model=?)", (self.embed_model,)).fetchall()
        self._embed([(r["id"], r["text"]) for r in rows], progress, cancel)
        return len(rows)

    def outline(self, doc_id: int | None = None, query: str | None = None, limit: int = 80) -> list[dict]:
        """Secoes/titulos na ordem do documento, com pagina inicial: navegacao por capitulos."""
        # M16.9: secoes minusculas juntadas a um trecho vizinho (chunk_secoes) continuam no sumario e no filtro
        # `secao`, apontando para o trecho em que estao; antes, FAQ e boletins curtos mostravam so o primeiro titulo.
        # M16.10 (F3/F4): `ord` e a posicao da secao juntada em relacao a dona do trecho (negativa = antes dela); a
        # secao que comeca no fim de um trecho e continua nos seguintes aponta para onde o titulo esta (first_chunk) e
        # informa onde o corpo dela comeca (body_chunk), para o agente nao ler so o fim da secao anterior.
        rows = self.db.execute("SELECT doc_id, section, MIN(page) page, MIN(seq) seq, MIN(seq * 1000 + ord) o, "
                               "MIN(CASE WHEN ord = 0 THEN seq END) dono, "
                               "COUNT(*) n FROM (SELECT doc_id, section, page, seq, 0 ord FROM chunks UNION ALL "
                               "SELECT doc_id, section, page, seq, ord FROM chunk_secoes) "
                               "WHERE section IS NOT NULL AND section != ''" + (" AND doc_id=?" if doc_id else "")
                               + " GROUP BY doc_id, section ORDER BY doc_id, o",
                               ((doc_id,) if doc_id else ())).fetchall()
        aparicoes: dict[int, list] = {}            # (seq, secao) de donas e juntadas: onde cada secao aparece
        for r in self.db.execute("SELECT doc_id, seq, section FROM chunks WHERE section IS NOT NULL UNION ALL "
                                 "SELECT doc_id, seq, section FROM chunk_secoes" + (" WHERE doc_id=?" if doc_id else ""),
                                 ((doc_id,) if doc_id else ())):
            aparicoes.setdefault(r["doc_id"], []).append((r["seq"], r["section"]))

        def continua(r) -> int | None:
            """Se no trecho do titulo nao ha conteudo da secao alem dele (nem de subsecao, nem e a secao dona), o
            primeiro trecho seguinte em que ela ou uma subsecao aparece."""
            alvo, seq = r["section"], r["seq"]
            if r["dono"] == seq or any(sq == seq and sec.startswith(alvo + " > ")
                                       for sq, sec in aparicoes.get(r["doc_id"], [])):
                return None
            cands = [sq for sq, sec in aparicoes.get(r["doc_id"], []) if sq > seq
                     and (sec == alvo or sec.startswith(alvo + " > "))]
            return min(cands) if cands else None

        out = []
        for r in rows:
            o = {"doc_id": r["doc_id"], "section": r["section"], "page": r["page"], "chunks": r["n"],
                 "first_chunk": f"d{r['doc_id']}:c{r['seq']}"}
            c = continua(r)
            if c is not None:                                # o trecho do titulo e quase todo de outra secao
                o["body_chunk"] = f"d{r['doc_id']}:c{c}"
            out.append(o)
        # trechos sem secao (ex.: PDF extraido sem Docling): agrupados por pagina, rotulados pela 1a linha
        loose = self.db.execute("SELECT doc_id, page, MIN(seq) seq, COUNT(*) n FROM chunks WHERE (section IS NULL "
                                "OR section = '')" + (" AND doc_id=?" if doc_id else "")
                                + " GROUP BY doc_id, page ORDER BY doc_id, seq", ((doc_id,) if doc_id else ())).fetchall()
        for r in loose:
            first = self.db.execute("SELECT text FROM chunks WHERE doc_id=? AND seq=?", (r["doc_id"], r["seq"])).fetchone()
            label = (first["text"].strip().splitlines() or [""])[0][:80] if first else ""
            out.append({"doc_id": r["doc_id"], "section": f"(p.{r['page']}) {label}" if r["page"] else label,
                        "page": r["page"], "chunks": r["n"], "first_chunk": f"d{r['doc_id']}:c{r['seq']}",
                        "_loose": True})
        out.sort(key=lambda o: (o["doc_id"], int(o["first_chunk"].split(":c")[1])))
        if query:
            # sessao 6: antes so o TITULO da secao era comparado ("defesa" nao achava "Capitulo 4 - Equipamentos",
            # que contem a "Tabela 4.1 - Ferramentas de defesa"). Agora: titulo, titulos de tabela e texto.
            terms = _terms(query)
            if not terms:
                return out[:limit]
            hits: dict[tuple, int] = {}
            labels = {(o["doc_id"], o["page"]): o["section"] for o in out if o.get("_loose")}
            q = "SELECT doc_id, section, page, text FROM chunks" + (" WHERE doc_id=?" if doc_id else "")
            for r in self.db.execute(q, ((doc_id,) if doc_id else ())):
                t = fold(r["text"])
                n = sum(1 for term in terms if term in t)
                if n:
                    key = (r["doc_id"], r["section"] or labels.get((r["doc_id"], r["page"])))
                    hits[key] = hits.get(key, 0) + n
            for tb in self.db.execute("SELECT doc_id, section, title FROM tables_" + (" WHERE doc_id=?" if doc_id
                                                                                     else ""),
                                      ((doc_id,) if doc_id else ())):
                if tb["section"] and any(term in fold(tb["title"] or "") for term in terms):
                    key = (tb["doc_id"], tb["section"])
                    hits[key] = hits.get(key, 0) + 5
            ranked = []
            for o in out:
                title_hit = sum(1 for term in terms if term in fold(o["section"]))
                body = hits.get((o["doc_id"], o["section"]), 0)
                if title_hit or body:
                    o2 = {k: v for k, v in o.items() if k != "_loose"}
                    ranked.append((title_hit * 10 + body, {**o2, "match": "titulo" if title_hit else "conteudo"}))
            ranked.sort(key=lambda x: -x[0])
            return [o for _, o in ranked[:limit]]
        return [{k: v for k, v in o.items() if k != "_loose"} for o in out[:limit]]


def _hit(r: sqlite3.Row, score: float) -> Hit:
    return Hit(r["id"], r["doc"], r["page"], r["section"], r["kind"], r["table_id"], r["text"], score)


def _juntar_blocos(blocks: list) -> list:
    """Blocos de texto consecutivos da mesma pagina e secao viram um trecho de ate CHUNK_CHARS.
    M16.3: o Docling entrega um item por paragrafo (e o titulo sozinho); cada um virava um trecho de poucas dezenas de
    caracteres, e a busca devolvia 6 fragmentos sem o contexto vizinho (o titulo da regra num trecho, a regra no
    outro). Tabelas, mudanca de pagina ou de secao continuam separando trechos (a citacao segue apontando a pagina)."""
    from dataclasses import replace

    out: list = []
    for b in blocks:
        prev = out[-1] if out else None
        if b.kind == "text" and prev is not None and _so_titulo(prev):
            # M16.4: bloco que e so o titulo (o corpo veio no bloco seguinte, de subsecao ou da pagina seguinte)
            # virava um trecho de uma palavra ("ATRIBUTOS"), que o BM25 poe no topo por ser curto e que nao informa
            # nada. O titulo passa a abrir o trecho do corpo; secao e pagina sao as do corpo.
            # M16.10 (F3): o titulo solto vem ANTES da secao dona no documento; antes ia para o fim da lista e o
            # sumario mostrava "CAPITULO I" antes do titulo geral que o precede.
            antes = list(prev.antes)
            for sec in [prev.section] + list(prev.absorvidas) + list(b.antes):
                antes = _absorve(antes, sec, b.section)
            out[-1] = replace(b, text=prev.text + "\n" + b.text, antes=antes, absorvidas=list(b.absorvidas))
            continue
        cabe = prev is not None and len(prev.text) + len(b.text) + 1 <= CHUNK_CHARS
        if (b.kind == "text" and prev is not None and prev.kind == "text" and prev.page == b.page and cabe
                and (prev.section == b.section or len(b.text) < BLOCO_MINIMO)):
            # M16.4: secoes minusculas vizinhas (quadros de atributos, fichas, glossarios: "ATRIBUTOS / AGI 1 FOR 3")
            # viravam trechos de uma linha que venciam qualquer busca de uma palavra. Juntas, formam um trecho com o
            # contexto; a secao do trecho e a do primeiro bloco e os titulos seguintes ficam no texto.
            absorvidas = list(prev.absorvidas)
            for sec in list(b.antes) + [b.section] + list(b.absorvidas):   # na ordem do documento
                absorvidas = _absorve(absorvidas, sec, prev.section)
            out[-1] = replace(prev, text=prev.text + "\n" + b.text, absorvidas=absorvidas)
        else:
            out.append(b)
    return out


def _secoes_do_pedaco(b, piece: str, pieces: list[str]) -> list[tuple[int, str]]:
    """M16.10 (F3/F4): secoes juntadas que ESTE pedaco contem, com a posicao relativa a secao dona (negativa = antes
    dela). Antes, toda secao juntada era gravada em todos os pedacos de um bloco longo e sempre depois da dona; o
    sumario a ordenava errado e podia aponta-la para um pedaco onde ela nao esta. O pedaco certo e o que contem o
    proprio titulo (texto que a extracao escreveu), senao o primeiro (antes) ou o ultimo (depois)."""
    out: list[tuple[int, str]] = []
    if not b.antes and not b.absorvidas:
        return out
    k = pieces.index(piece) if piece in pieces else 0

    def onde(sec: str, padrao: int) -> int:
        titulo = sec.split(" > ")[-1].strip()
        achou = [i for i, p in enumerate(pieces) if titulo and titulo in p]
        return achou[0] if achou else padrao

    for i, sec in enumerate(b.antes):
        if onde(sec, 0) == k:
            out.append((i - len(b.antes), sec))
    for i, sec in enumerate(b.absorvidas, 1):
        if onde(sec, len(pieces) - 1) == k:
            out.append((i, sec))
    return out


def _absorve(lista: list, sec: str | None, dona: str | None) -> list:
    """Secoes juntadas a um trecho, alem da dele (sem repetir a dona). M16.10: o titulo que e prefixo do caminho da
    dona (capitulo seguido direto da primeira secao) tambem entra: antes ele sumia do sumario como entrada propria
    (o manual de 7 capitulos aparecia com 14 secoes e nenhum capitulo; "Parte IV" so existia dentro de outro caminho).
    A posicao real (antes da dona) vem de `antes`."""
    if sec and sec != dona and sec not in lista:
        return lista + [sec]
    return list(lista)


def _so_titulo(b) -> bool:
    """O bloco de texto contem apenas titulo(s) da propria secao (nenhuma frase de corpo)."""
    if b.kind != "text" or not b.section:
        return False
    linhas = [ln.strip().strip("#").strip() for ln in b.text.splitlines() if ln.strip().strip("#").strip()]
    partes = {p.strip().casefold() for p in str(b.section).split(">")}
    return bool(linhas) and len(b.text) <= 300 and all(ln.casefold() in partes for ln in linhas)


def _split_text(text: str) -> list[str]:
    if len(text) <= CHUNK_CHARS:
        return [text]
    paras, out, cur = re.split(r"\n\s*\n|\n", text), [], ""
    for p in paras:
        # M16.10: o que acumulou ate aqui so vira trecho se tiver corpo (>= BLOCO_MINIMO); antes um titulo seguido de
        # paragrafo longo virava um trecho so com o titulo ("## 6.1 Obras"), o que a M16.4 ja evitava entre blocos.
        if len(cur) + len(p) + 1 > CHUNK_CHARS and len(cur.strip()) >= BLOCO_MINIMO:
            out.append(cur.strip())
            # sobreposicao pequena preserva contexto entre trechos; comeca numa palavra inteira (M16.4: antes
            # comecava no meio da palavra, "rar na Ordem...")
            cauda = cur[-200:]
            cur = cauda[cauda.find(" ") + 1:] if " " in cauda[:60] else cauda
        cur += "\n" + p
    if cur.strip():
        out.append(cur.strip())
    return out
