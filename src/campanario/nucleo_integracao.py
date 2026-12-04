"""Integracao do produto Campanario com o nucleo cognitivo (`campanario_nucleo`, sessao 9).

O aplicativo original (este pacote) continua sendo o produto: interface, ferramentas locais, mapa, voz,
dispositivos. A inteligencia da conversa passa a ser o nucleo: um laco unico com ferramentas nativas, documentos,
conhecimento e memoria. Este modulo:

- localiza o nucleo (pasta `brainlab/` do repositorio) sem torna-lo obrigatorio para o restante do aplicativo;
- cria o servico do nucleo de forma preguicosa (so no primeiro uso), na pasta de dados ja usada pelo usuario;
- importa, sob pedido do usuario, as conversas e memorias do Campanario anterior, lendo o banco antigo em modo
  somente leitura (nada e apagado nem alterado no banco antigo: a reversao continua possivel).
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import sqlite3
import sys
import threading
from pathlib import Path

from campanario.app.paths import project_root

log = logging.getLogger(__name__)


def brainlab_dir() -> Path:
    return project_root() / "brainlab"


def core_data_dir() -> Path:
    """Pasta de dados do nucleo. Padrao: `brainlab/campanario_dados` (onde as sessoes 9-10 ja gravaram)."""
    env = os.environ.get("CAMPANARIO_NUCLEO_DADOS", "").strip()
    return Path(env).expanduser().resolve() if env else brainlab_dir() / "campanario_dados"


def ensure_core_importable() -> None:
    d = brainlab_dir()
    if d.is_dir() and str(d) not in sys.path:
        sys.path.append(str(d))


class LazyCore:
    """Cria o servico do nucleo no primeiro acesso (importar o aplicativo nao abre bancos nem processos)."""

    def __init__(self, factory=None):
        self._factory = factory
        self._camp = None
        self._lock = threading.Lock()
        self.error: str = ""

    @property
    def loaded(self) -> bool:
        return self._camp is not None

    def get(self):
        if self._camp is None:
            with self._lock:
                if self._camp is None:
                    try:
                        if self._factory:
                            self._camp = self._factory()
                        else:
                            ensure_core_importable()
                            from campanario_nucleo.service import Campanario

                            self._camp = Campanario(core_data_dir())
                        self.error = ""
                    except Exception as exc:  # noqa: BLE001 - o restante do aplicativo continua funcionando
                        self.error = f"{type(exc).__name__}: {exc}"
                        raise
        return self._camp

    def __getattr__(self, name):            # usado pelas rotas do nucleo como se fosse o proprio servico
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self.get(), name)

    def close(self) -> None:
        if self._camp is not None:
            self._camp.close()


core = LazyCore()


def core_router():
    """Rotas /api do nucleo, ou None se o nucleo nao estiver disponivel nesta instalacao."""
    try:
        ensure_core_importable()
        from campanario_nucleo.web import create_router
    except Exception as exc:  # noqa: BLE001
        core.error = f"nucleo indisponivel: {type(exc).__name__}: {exc}"
        log.warning("Nucleo do Campanario indisponivel: %s", exc)
        return None
    return create_router(core)


def core_version() -> str:
    try:
        ensure_core_importable()
        from campanario_nucleo import __version__

        return __version__
    except Exception:  # noqa: BLE001
        return ""


# ---------------------------------------------------------------- dados do Campanario anterior
def legacy_db_path() -> Path | None:
    try:
        from campanario.config import get_settings

        p = Path(get_settings().database_path)
    except Exception:  # noqa: BLE001
        return None
    return p if p.exists() else None


def _ro(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def _ts(value) -> float:
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    try:
        d = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.timestamp()


def _imports_table(camp) -> None:
    camp.db.db.execute("CREATE TABLE IF NOT EXISTS legacy_imports(kind TEXT, source_id TEXT, target_id INTEGER, "
                       "imported REAL, PRIMARY KEY(kind, source_id))")
    camp.db.db.commit()


def _tables(conn) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def legacy_summary(camp, path: Path | None = None) -> dict:
    """Quanto existe no banco anterior e quanto ainda nao foi trazido para o Campanario atual."""
    path = path or legacy_db_path()
    if not path:
        return {"available": False, "path": "", "conversations": 0, "memories": 0, "pending_conversations": 0,
                "pending_memories": 0}
    _imports_table(camp)
    done = {(r[0], r[1]) for r in camp.db.db.execute("SELECT kind, source_id FROM legacy_imports")}
    convs = mems = pc = pm = 0
    try:
        with _ro(path) as conn:
            t = _tables(conn)
            if "chat_sessions" in t and "messages" in t:
                for r in conn.execute("SELECT s.id FROM chat_sessions s WHERE EXISTS(SELECT 1 FROM messages m "
                                      "WHERE m.session_id=s.id AND TRIM(m.content)<>'')"):
                    convs += 1
                    pc += ("conversa", r["id"]) not in done
            if "experience_memories" in t:
                for r in conn.execute("SELECT id FROM experience_memories WHERE status='active'"):
                    mems += 1
                    pm += ("memoria", r["id"]) not in done
    except sqlite3.Error as exc:
        return {"available": False, "path": str(path), "error": str(exc), "conversations": 0, "memories": 0,
                "pending_conversations": 0, "pending_memories": 0}
    return {"available": True, "path": str(path), "conversations": convs, "memories": mems,
            "pending_conversations": pc, "pending_memories": pm}


def import_legacy(camp, path: Path | None = None) -> dict:
    """Copia conversas e memorias ativas do banco anterior (somente leitura). Pode ser repetida: nao duplica."""
    path = path or legacy_db_path()
    if not path:
        raise FileNotFoundError("banco do Campanario anterior nao encontrado")
    _imports_table(camp)
    done = {(r[0], r[1]) for r in camp.db.db.execute("SELECT kind, source_id FROM legacy_imports")}
    n_conv = n_msg = n_mem = 0
    now = dt.datetime.now().timestamp()
    with _ro(path) as conn:
        t = _tables(conn)
        if "chat_sessions" in t and "messages" in t:
            sessions = conn.execute("SELECT id, title, created_at, updated_at FROM chat_sessions "
                                    "ORDER BY created_at").fetchall()
            for s in sessions:
                if ("conversa", s["id"]) in done:
                    continue
                msgs = conn.execute("SELECT role, content, created_at, agent_id, model FROM messages "
                                    "WHERE session_id=? AND TRIM(content)<>'' ORDER BY created_at, rowid",
                                    (s["id"],)).fetchall()
                if not msgs:
                    continue
                title = (s["title"] or "").strip()
                manual = bool(title) and title.lower() not in ("nova conversa", "conversa", "new chat")
                conv = camp.db.create_conversation(title if manual else "Conversa anterior", origin="legado",
                                                   created=_ts(s["created_at"]) or now,
                                                   title_source="usuario" if manual else "provisorio")
                for m in msgs:
                    role = "user" if m["role"] == "user" else "assistant"
                    meta = {"importado": "campanario-anterior"}
                    if m["agent_id"] and role == "assistant":
                        meta["agente"] = m["agent_id"]
                    if m["model"]:
                        meta["model"] = m["model"]
                    camp.db.add_message(conv["id"], role, m["content"], meta, created=_ts(m["created_at"]) or now)
                    n_msg += 1
                camp.db.db.execute("UPDATE conversations SET updated=? WHERE id=?",
                                   (_ts(s["updated_at"]) or _ts(msgs[-1]["created_at"]) or now, conv["id"]))
                camp.db.db.execute("INSERT OR REPLACE INTO legacy_imports VALUES(?,?,?,?)",
                                   ("conversa", s["id"], conv["id"], now))
                camp.db.db.commit()
                n_conv += 1
                if not manual:
                    camp.queue_title(conv["id"])
        if "experience_memories" in t:
            for r in conn.execute("SELECT id, key, value FROM experience_memories WHERE status='active' "
                                  "ORDER BY created_at"):
                if ("memoria", r["id"]) in done:
                    continue
                value = (r["value"] or "").strip()
                if not value:
                    continue
                key = (r["key"] or "").strip()
                text = value if not key or key.lower() in value.lower() else f"{key}: {value}"
                mid = camp.db.add_memory(text, author="importado")
                camp.db.db.execute("INSERT OR REPLACE INTO legacy_imports VALUES(?,?,?,?)", ("memoria", r["id"], mid, now))
                camp.db.db.commit()
                n_mem += 1
    return {"conversations": n_conv, "messages": n_msg, "memories": n_mem, "source": str(path)}


