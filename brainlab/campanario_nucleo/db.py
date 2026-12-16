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
CREATE TABLE IF NOT EXISTS conv_media(id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id INTEGER, kind TEXT, name TEXT,
  path TEXT, created REAL);
CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, created REAL);
CREATE TABLE IF NOT EXISTS web_cache(url TEXT PRIMARY KEY, final_url TEXT, title TEXT, text TEXT, meta TEXT,
  fetched_at REAL);
"""
CACHE_SECONDS = 2 * 3600          # sessao 15: era 3 dias (fazia 'hoje' valer ate 3 dias); a copia mostra a data


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._local = threading.local()
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(_SCHEMA)
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(conversations)")}
        if "web" not in cols:                                   # sessao 10: internet por conversa
            self.db.execute("ALTER TABLE conversations ADD COLUMN web INTEGER")
        if "title_source" not in cols:                          # reintegracao: titulo automatico/usuario
            self.db.execute("ALTER TABLE conversations ADD COLUMN title_source TEXT DEFAULT 'provisorio'")
            self.db.execute("UPDATE conversations SET title_source='provisorio'")
        if "archived" not in cols:                              # reintegracao: arquivar conversas
            self.db.execute("ALTER TABLE conversations ADD COLUMN archived INTEGER DEFAULT 0")
        if "origin" not in cols:                                # reintegracao: conversa importada do legado
            self.db.execute("ALTER TABLE conversations ADD COLUMN origin TEXT DEFAULT ''")
        if "modo" not in cols:                                  # sessao 14: '' ou 'reconhecimento'
            self.db.execute("ALTER TABLE conversations ADD COLUMN modo TEXT DEFAULT ''")
        if "title_check" not in cols:                           # rc8: mensagens da pessoa na ultima revisao do titulo
            self.db.execute("ALTER TABLE conversations ADD COLUMN title_check INTEGER")
        if "title_pendente" not in cols:                        # rc8: troca de titulo proposta, a confirmar
            self.db.execute("ALTER TABLE conversations ADD COLUMN title_pendente TEXT")
        self.db.commit()
        from .memoria import migrate                            # sessao 11: memoria com tipos e busca (FTS5)
        migrate(self.db)
        from .personas import migrate as migrate_personas       # sessao 11: personas opcionais
        migrate_personas(self.db)
        from .usuarios import migrate as migrate_usuarios       # sessao 12: perfis, autoria e escopos
        migrate_usuarios(self.db)
        from .coletivo import migrate as migrate_coletivo       # sessao 12: participantes por conversa
        migrate_coletivo(self.db)

    @property
    def db(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self.path), timeout=30)
            conn.row_factory = sqlite3.Row
            self._local.conn = conn
        return conn

    # ---------------------------------------------------------------- conversas
    def create_conversation(self, title: str = "Nova conversa", origin: str = "", created: float | None = None,
                            title_source: str = "provisorio", user_id: int | None = -1, anonima: bool = False,
                            modo: str = "") -> dict:
        """user_id=-1 (padrao) = perfil atual escolhido na interface; anonima=True = sem perfil."""
        now = time.time()
        if anonima:
            user_id = None
        elif user_id == -1:
            r = self.db.execute("SELECT value FROM app_meta WHERE key='usuario_atual'").fetchone()
            user_id = int(r[0]) if r and str(r[0]).isdigit() else None
            anonima = user_id is None
        cur = self.db.execute("INSERT INTO conversations(title, created, updated, title_source, origin, user_id, anonima, "
                              "modo) VALUES(?,?,?,?,?,?,?,?)", (title, created or now, created or now, title_source,
                                                                origin, user_id, 1 if anonima else 0, modo or ""))
        self.db.commit()
        return self.conversation(cur.lastrowid)

    def conversation(self, conv_id: int) -> dict | None:
        r = self.db.execute("SELECT * FROM conversations WHERE id=?", (conv_id,)).fetchone()
        return dict(r) if r else None

    def conversations(self, query: str = "", archived: bool | None = False, limit: int = 0,
                      offset: int = 0, user: int | str | None = "*") -> list[dict]:
        """Historico em ordem cronologica (mais recente primeiro). `query` procura no titulo e no conteudo;
        o resultado traz um trecho da mensagem encontrada. archived=None lista todas."""
        where, args = [], []
        if archived is not None:
            where.append("COALESCE(c.archived,0)=?")
            args.append(1 if archived else 0)
        if user != "*":                          # sessao 12: cada perfil ve as proprias conversas
            if user:
                where.append("c.user_id=?")
                args.append(int(user))
            else:
                where.append("COALESCE(c.anonima,0)=1")
        q = " ".join((query or "").split())
        if q:
            like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            where.append("(c.title LIKE ? ESCAPE '\\' OR EXISTS(SELECT 1 FROM messages m WHERE m.conv_id=c.id "
                         "AND m.content LIKE ? ESCAPE '\\'))")
            args += [like, like]
        sql = ("SELECT c.id, c.title, c.created, c.updated, c.web, c.title_source, COALESCE(c.archived,0) AS archived, "
               "COALESCE(c.origin,'') AS origin, c.user_id, COALESCE(c.anonima,0) AS anonima, COALESCE(c.persona,'') AS persona "
               "FROM conversations c")
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY c.updated DESC"
        if limit:
            sql += f" LIMIT {int(limit)} OFFSET {int(offset)}"
        rows = [dict(r) for r in self.db.execute(sql, args)]
        if q:
            low = q.lower()
            for r in rows:
                if low in (r["title"] or "").lower():
                    continue
                m = self.db.execute("SELECT content FROM messages WHERE conv_id=? AND content LIKE ? ESCAPE '\\' "
                                    "ORDER BY id LIMIT 1", (r["id"], like)).fetchone()
                if m:
                    text = " ".join(m[0].split())
                    i = text.lower().find(low)
                    a = max(0, i - 50)
                    r["snippet"] = ("..." if a else "") + text[a:i + len(q) + 70] + "..."
        return rows

    def count_conversations(self, archived: bool = False, user: int | str | None = "*") -> int:
        sql, args = "SELECT COUNT(*) FROM conversations WHERE COALESCE(archived,0)=?", [1 if archived else 0]
        if user != "*":
            sql += " AND user_id=?" if user else " AND COALESCE(anonima,0)=1"
            args += [int(user)] if user else []
        return self.db.execute(sql, args).fetchone()[0]

    def set_archived(self, conv_id: int, archived: bool) -> None:
        self.db.execute("UPDATE conversations SET archived=? WHERE id=?", (1 if archived else 0, conv_id))
        self.db.commit()

    def set_persona(self, conv_id: int, slug: str) -> None:
        """Conversa com um agente so (ou nenhum): substitui os participantes."""
        self.db.execute("UPDATE conversations SET persona=? WHERE id=?", (slug or "", conv_id))
        self.db.execute("DELETE FROM conv_participantes WHERE conv_id=?", (conv_id,))
        if slug:
            self.db.execute("INSERT INTO conv_participantes(conv_id, agente, entrou) VALUES(?,?,?)",
                            (conv_id, slug, time.time()))
        self.db.commit()

    def set_web(self, conv_id: int, on: bool) -> None:
        self.db.execute("UPDATE conversations SET web=? WHERE id=?", (1 if on else 0, conv_id))
        self.db.commit()

    def set_title_check(self, conv_id: int, n: int, pendente: str | None = None) -> None:
        self.db.execute("UPDATE conversations SET title_check=?, title_pendente=? WHERE id=?", (n, pendente, conv_id))
        self.db.commit()

    def rename(self, conv_id: int, title: str, source: str = "usuario") -> None:
        """source: usuario (nunca e trocado automaticamente) | provisorio (primeira frase) | auto (gerado)."""
        self.db.execute("UPDATE conversations SET title=?, title_source=? WHERE id=?",
                        (title.strip()[:120] or "Conversa", source, conv_id))
        self.db.commit()

    def touch(self, conv_id: int) -> None:
        self.db.execute("UPDATE conversations SET updated=? WHERE id=?", (time.time(), conv_id))
        self.db.commit()

    def set_summary(self, conv_id: int, summary: str, upto: int) -> None:
        self.db.execute("UPDATE conversations SET summary=?, summary_upto=? WHERE id=?", (summary, upto, conv_id))
        self.db.commit()

    def delete_conversation(self, conv_id: int) -> None:
        for t in ("messages", "conv_docs", "conv_media"):
            self.db.execute(f"DELETE FROM {t} WHERE conv_id=?", (conv_id,))
        self.db.execute("DELETE FROM conversations WHERE id=?", (conv_id,))
        self.db.commit()

    # ---------------------------------------------------------------- mensagens
    def add_message(self, conv_id: int, role: str, content: str, meta: dict | None = None,
                    created: float | None = None, author: str = "") -> int:
        ts = created or time.time()
        if not author:
            if role == "user":
                c = self.conversation(conv_id) or {}
                author = f"usuario:{c['user_id']}" if c.get("user_id") else "anonimo"
            else:
                slug = ((meta or {}).get("persona") or {}).get("slug")
                author = f"agente:{slug}" if slug else "campanario"
        cur = self.db.execute("INSERT INTO messages(conv_id, role, content, meta, created, author) VALUES(?,?,?,?,?,?)",
                              (conv_id, role, content, json.dumps(meta or {}, ensure_ascii=False), ts, author))
        self.db.execute("UPDATE conversations SET updated=MAX(COALESCE(updated,0),?) WHERE id=?", (ts, conv_id))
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

    def add_media(self, conv_id: int, kind: str, name: str, path: str) -> dict:
        cur = self.db.execute("INSERT INTO conv_media(conv_id, kind, name, path, created) VALUES(?,?,?,?,?)",
                              (conv_id, kind, name, path, time.time()))
        self.db.commit()
        return self.media_item(cur.lastrowid)

    def media(self, conv_id: int) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM conv_media WHERE conv_id=? ORDER BY id", (conv_id,))]

    def media_item(self, media_id: int) -> dict | None:
        r = self.db.execute("SELECT * FROM conv_media WHERE id=?", (media_id,)).fetchone()
        return dict(r) if r else None

    def remove_media(self, media_id: int) -> None:
        self.db.execute("DELETE FROM conv_media WHERE id=?", (media_id,))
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
    def add_memory(self, text: str, kind: str = "usuario", user_id: int | None = None, author: str = "") -> int:
        now = time.time()
        if user_id is None and kind in ("usuario", "episodio"):
            r = self.db.execute("SELECT id FROM usuarios WHERE criador=1 ORDER BY id LIMIT 1").fetchone()
            user_id = r[0] if r else None
        cur = self.db.execute("INSERT INTO memories(text, created, updated, kind, user_id, author) VALUES(?,?,?,?,?,?)",
                              (" ".join(text.split())[:1000], now, now, kind, user_id, author or "usuario"))
        self.db.commit()
        return cur.lastrowid

    def memories(self) -> list[dict]:
        """Memorias ativas (as substituidas ficam so no historico)."""
        rows = self.db.execute("SELECT * FROM memories WHERE status='ativa' ORDER BY id")
        return [{k: r[k] for k in r.keys() if k != "vec"} for r in rows]

    def delete_memory(self, mem_id: int) -> None:
        from .memoria import Memoria
        Memoria(self).delete(mem_id)
