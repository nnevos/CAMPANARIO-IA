"""Persistencia das conversas, memorias e anexos (SQLite local)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, created REAL,
  updated REAL, summary TEXT DEFAULT '', summary_upto INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id INTEGER, role TEXT, content TEXT,
  meta TEXT, created REAL);
CREATE INDEX IF NOT EXISTS messages_conv ON messages(conv_id, id);
CREATE TABLE IF NOT EXISTS conv_docs(conv_id INTEGER, doc_id INTEGER, PRIMARY KEY(conv_id, doc_id));
CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, created REAL);
CREATE TABLE IF NOT EXISTS web_cache(url TEXT PRIMARY KEY, final_url TEXT, title TEXT, text TEXT, meta TEXT,
  fetched_at REAL);
"""
CACHE_SECONDS = 3 * 24 * 3600      # pagina lida ha menos de 3 dias e reaproveitada (menos acessos, funciona offline)


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._local = threading.local()
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(_SCHEMA)
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(conversations)")}
        if "web" not in cols:                                   # sessao 10: internet por conversa
            self.db.execute("ALTER TABLE conversations ADD COLUMN web INTEGER")
        self.db.commit()

    @property
    def db(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self.path), timeout=30)
            conn.row_factory = sqlite3.Row
            self._local.conn = conn
        return conn

    # ---------------------------------------------------------------- conversas
    def create_conversation(self, title: str = "Nova conversa") -> dict:
        now = time.time()
        cur = self.db.execute("INSERT INTO conversations(title, created, updated) VALUES(?,?,?)", (title, now, now))
        self.db.commit()
        return self.conversation(cur.lastrowid)

    def conversation(self, conv_id: int) -> dict | None:
        r = self.db.execute("SELECT * FROM conversations WHERE id=?", (conv_id,)).fetchone()
        return dict(r) if r else None

    def conversations(self) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT id, title, created, updated, web FROM conversations ORDER BY updated DESC")]

    def set_web(self, conv_id: int, on: bool) -> None:
        self.db.execute("UPDATE conversations SET web=? WHERE id=?", (1 if on else 0, conv_id))
        self.db.commit()

    def rename(self, conv_id: int, title: str) -> None:
        self.db.execute("UPDATE conversations SET title=? WHERE id=?", (title.strip()[:120] or "Conversa", conv_id))
        self.db.commit()

    def touch(self, conv_id: int) -> None:
        self.db.execute("UPDATE conversations SET updated=? WHERE id=?", (time.time(), conv_id))
        self.db.commit()

    def set_summary(self, conv_id: int, summary: str, upto: int) -> None:
        self.db.execute("UPDATE conversations SET summary=?, summary_upto=? WHERE id=?", (summary, upto, conv_id))
        self.db.commit()

    def delete_conversation(self, conv_id: int) -> None:
        for t in ("messages", "conv_docs"):
            self.db.execute(f"DELETE FROM {t} WHERE conv_id=?", (conv_id,))
        self.db.execute("DELETE FROM conversations WHERE id=?", (conv_id,))
        self.db.commit()

    # ---------------------------------------------------------------- mensagens
    def add_message(self, conv_id: int, role: str, content: str, meta: dict | None = None) -> int:
        cur = self.db.execute("INSERT INTO messages(conv_id, role, content, meta, created) VALUES(?,?,?,?,?)",
                              (conv_id, role, content, json.dumps(meta or {}, ensure_ascii=False), time.time()))
        self.db.execute("UPDATE conversations SET updated=? WHERE id=?", (time.time(), conv_id))
        self.db.commit()
        return cur.lastrowid

    def messages(self, conv_id: int, after_id: int = 0) -> list[dict]:
        out = []
        for r in self.db.execute("SELECT * FROM messages WHERE conv_id=? AND id>? ORDER BY id", (conv_id, after_id)):
            d = dict(r)
            d["meta"] = json.loads(d["meta"] or "{}")
            out.append(d)
        return out

    def delete_messages_from(self, conv_id: int, message_id: int) -> None:
        self.db.execute("DELETE FROM messages WHERE conv_id=? AND id>=?", (conv_id, message_id))
        c = self.conversation(conv_id)
        if c and c["summary_upto"] >= message_id:
            self.db.execute("UPDATE conversations SET summary='', summary_upto=0 WHERE id=?", (conv_id,))
        self.db.commit()

    # ---------------------------------------------------------------- anexos
    def attach(self, conv_id: int, doc_id: int) -> None:
        self.db.execute("INSERT OR IGNORE INTO conv_docs VALUES(?,?)", (conv_id, doc_id))
        self.db.commit()

    def detach(self, conv_id: int, doc_id: int) -> None:
        self.db.execute("DELETE FROM conv_docs WHERE conv_id=? AND doc_id=?", (conv_id, doc_id))
        self.db.commit()

    def attached(self, conv_id: int) -> list[int]:
        return [r[0] for r in self.db.execute("SELECT doc_id FROM conv_docs WHERE conv_id=?", (conv_id,))]

    def forget_document(self, doc_id: int) -> None:
        self.db.execute("DELETE FROM conv_docs WHERE doc_id=?", (doc_id,))
        self.db.commit()

    # ---------------------------------------------------------------- cache de paginas
    def cached_page(self, url: str, max_age: float = CACHE_SECONDS) -> dict | None:
        r = self.db.execute("SELECT * FROM web_cache WHERE url=?", (url,)).fetchone()
        if not r or (max_age is not None and time.time() - r["fetched_at"] > max_age):
            return None
        d = dict(r)
        d["meta"] = json.loads(d["meta"] or "{}")
        return d

    def cache_page(self, url: str, final_url: str, title: str, text: str, meta: dict, fetched_at: float) -> None:
        self.db.execute("INSERT OR REPLACE INTO web_cache VALUES(?,?,?,?,?,?)",
                        (url, final_url, title, text, json.dumps(meta, ensure_ascii=False), fetched_at))
        self.db.commit()

    # ---------------------------------------------------------------- memorias
    def add_memory(self, text: str) -> int:
        cur = self.db.execute("INSERT INTO memories(text, created) VALUES(?,?)", (text.strip()[:1000], time.time()))
        self.db.commit()
        return cur.lastrowid

    def memories(self) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM memories ORDER BY id")]

    def delete_memory(self, mem_id: int) -> None:
        self.db.execute("DELETE FROM memories WHERE id=?", (mem_id,))
        self.db.commit()
