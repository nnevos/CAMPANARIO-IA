"""Sessao 10b: o produto oficial (campanario.main) com o nucleo cognitivo e a interface Dark Matter unificada.

Testes DETERMINISTICOS (sem modelo): rotas, interface local sem CDN, reversao e importacao do historico anterior.
"""
from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from campanario.main import app

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "src" / "campanario" / "web" / "app"


def test_raiz_serve_a_interface_unificada_e_classico_foi_removido() -> None:
    client = TestClient(app)
    html = client.get("/").text
    assert "/app/js/main.js" in html and "/app/ds/tokens.css" in html
    assert 'data-nav="library"' in html and 'data-nav="settings"' in html
    # 4.0.0-rc4: a interface anterior e o pipeline legado foram removidos (decisao da pessoa, 10/12)
    assert client.get("/classico").status_code == 404
    for asset in ("/app/js/main.js", "/app/js/views.js", "/app/js/chat.js", "/app/ds/components.css", "/favicon.ico"):
        assert client.get(asset).status_code == 200, asset


def test_interface_nao_carrega_nada_da_internet() -> None:
    external = re.compile(r"""(src|href)\s*=\s*["']https?://|@import\s+url\(\s*["']?https?://|fonts\.googleapis""")
    files = [*APP_DIR.rglob("*.html"), *APP_DIR.rglob("*.css"), *APP_DIR.rglob("*.js"),
             ROOT / "src" / "campanario" / "web" / "ferramentas.html"]
    offenders = [str(p) for p in files if external.search(p.read_text(encoding="utf-8"))]
    assert offenders == []
    fonts = list((APP_DIR / "ds" / "fonts").glob("*.woff2"))
    assert len(fonts) >= 7 and list((APP_DIR / "ds" / "fonts").glob("LICENSE*"))


def test_produto_informa_nucleo_e_ferramentas_embutidas() -> None:
    client = TestClient(app)
    info = client.get("/api/produto").json()
    assert info["nucleo"]["ok"] is True and info["nucleo"]["versao"]
    import json  # M17: a versao do produto e a de VERSAO.json (3.x ate a M16; 4.x desde a V4), nao um numero fixo
    instalada = json.loads((ROOT / "VERSAO.json").read_text(encoding="utf-8"))["version"]
    assert info["produto"]["version"] == instalada and info["interface_classica"] == "/classico"
    assert set(info["voz"]) == {"stt", "tts"}
    # rotas do nucleo montadas no produto
    assert client.get("/api/config").status_code == 200
    assert client.get("/api/conversas").status_code == 200
    # central de utilidades: aba propria nao pode ser embutida; versao embutida so no proprio app
    assert "frame-ancestors 'none'" in client.get("/ferramentas").headers["content-security-policy"]
    emb = client.get("/ferramentas/embutido?embed=1")
    assert emb.status_code == 200 and "frame-ancestors 'self'" in emb.headers["content-security-policy"]


def _legacy_db(path: Path) -> None:
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE chat_sessions(id TEXT PRIMARY KEY, title TEXT, status TEXT, created_at TEXT, updated_at TEXT,
                                   primary_agent_id TEXT);
        CREATE TABLE messages(id TEXT PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, created_at TEXT, model TEXT,
                              status TEXT, agent_id TEXT, client_id TEXT, device_id TEXT);
        CREATE TABLE experience_memories(id TEXT PRIMARY KEY, kind TEXT, subject TEXT, key TEXT, value TEXT,
                              confidence REAL, source TEXT, status TEXT, evidence TEXT, created_at TEXT, updated_at TEXT,
                              last_confirmed_at TEXT, recall_count INTEGER);
        INSERT INTO chat_sessions VALUES('s1','Plano de ronda','active','2026-10-02 14:00:00','2026-10-02 14:10:00','morgana');
        INSERT INTO chat_sessions VALUES('s2','Nova conversa','active','2026-10-03 09:00:00','2026-10-03 09:05:00','todd');
        INSERT INTO chat_sessions VALUES('s3','Vazia','active','2026-10-04 09:00:00','2026-10-04 09:00:00','todd');
        INSERT INTO messages VALUES('m1','s1','user','Quais pontos checar?','2026-10-02 14:00:00',NULL,'completed',NULL,NULL,NULL);
        INSERT INTO messages VALUES('m2','s1','assistant','Portões e iluminação.','2026-10-02 14:00:30','qwen3:8b','completed','morgana',NULL,NULL);
        INSERT INTO messages VALUES('m3','s2','user','Oi','2026-10-03 09:00:00',NULL,'completed',NULL,NULL,NULL);
        INSERT INTO experience_memories VALUES('e1','preference','user','cidade','Moro em Curitiba',0.9,'user','active','',
                              '2026-10-02','2026-10-02','2026-10-02',0);
        INSERT INTO experience_memories VALUES('e2','preference','user','cidade','Moro em Recife',0.9,'user','superseded','',
                              '2026-10-01','2026-10-01','2026-10-01',0);
    """)
    db.commit()
    db.close()


def test_importacao_do_historico_anterior_preserva_o_banco_e_nao_duplica(tmp_path) -> None:
    sys.path.insert(0, str(ROOT / "brainlab"))
    from campanario_nucleo.service import Campanario

    from campanario.nucleo_integracao import import_legacy, legacy_summary

    old = tmp_path / "campanario.db"
    _legacy_db(old)
    before = old.read_bytes()
    camp = Campanario(tmp_path / "nucleo")
    try:
        s = legacy_summary(camp, old)
        assert s["available"] and s["conversations"] == 2 and s["memories"] == 1   # conversa vazia e memoria antiga fora
        r = import_legacy(camp, old)
        assert (r["conversations"], r["messages"], r["memories"]) == (2, 3, 1)
        convs = {c["title"]: c for c in camp.db.conversations()}
        assert convs["Plano de ronda"]["origin"] == "legado" and convs["Plano de ronda"]["title_source"] == "usuario"
        prov = [c for c in convs.values() if c["title_source"] == "provisorio"]
        assert len(prov) == 1                                                   # "Nova conversa" ganha titulo depois
        msgs = camp.db.messages(convs["Plano de ronda"]["id"])
        assert [m["role"] for m in msgs] == ["user", "assistant"]
        assert msgs[1]["meta"]["importado"] == "campanario-anterior" and msgs[1]["meta"]["agente"] == "morgana"
        assert [m["text"] for m in camp.db.memories()] == ["cidade: Moro em Curitiba"]
        again = import_legacy(camp, old)
        assert (again["conversations"], again["memories"]) == (0, 0)
        assert legacy_summary(camp, old)["pending_conversations"] == 0
        assert old.read_bytes() == before                                       # banco anterior intacto (reversivel)
    finally:
        camp.close()
