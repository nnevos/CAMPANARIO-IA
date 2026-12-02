"""Interface web (DETERMINISTICO: motor com modelo roteirizado, sem LLM real)."""
from __future__ import annotations

import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
sys.path.insert(0, str(ROOT / "tests"))

from fastapi.testclient import TestClient  # noqa: E402

from campanario_lab.shared.config import LabConfig  # noqa: E402


def test_fluxo_web_completo(tmp_path):
    import make_fixtures
    from test_cognition import SCRIPT

    from campanario_lab.cognition.brain import CognitionBrain
    from campanario_lab.engines.smolagents_engine import SmolagentsEngine
    from campanario_lab.shared.llm import ScriptedModel
    from campanario_lab.web.app import create_app

    cfg = replace(LabConfig(), data_dir=tmp_path / "lab", ollama_url="http://127.0.0.1:9")
    holder = {}

    def factory(model, critic):
        return CognitionBrain(holder["store"], SmolagentsEngine(ScriptedModel(list(SCRIPT))), cfg, max_steps=6)

    app = create_app(cfg, brain_factory=factory)
    c = TestClient(app)
    from campanario_lab.cli import open_store
    holder["store"] = open_store(cfg)

    assert "Brain Lab" in c.get("/").text
    assert c.get("/api/models").json()["installed"] == []          # sem Ollama: lista vazia, sem erro
    make_fixtures.main(str(tmp_path / "fx"))
    for f in ["manual_expedicao.pdf", "vendas_2025.xlsx"]:
        r = c.post("/api/docs", files={"file": (f, (tmp_path / "fx" / f).read_bytes())})
        assert r.status_code == 200 and r.json()["status"] == "indexado", r.text
    assert c.post("/api/docs", files={"file": ("x.exe", b"MZ")}).status_code == 400
    docs = c.get("/api/docs").json()
    assert len(docs["documents"]) == 2 and len(docs["tables"]) == 3
    tid = docs["tables"][1]["id"]
    assert c.get(f"/api/tables/{tid}").json()["columns"][0] == "Ferramenta"

    job = c.post("/api/ask", json={"question": "qual a ferramenta mais forte?"}).json()["job"]
    for _ in range(100):
        j = c.get(f"/api/jobs/{job}").json()
        if j["done"]:
            break
        time.sleep(0.1)
    assert j["error"] is None and j["result"]["status"] == "ok", j
    kinds = {e["kind"] for e in j["events"]}
    assert {"step", "tool", "check", "final"} <= kinds
    assert j["result"]["evidence"] and "Besta pesada" in j["result"]["text"]

    runs = c.get("/api/runs").json()
    assert runs and c.get(f"/api/runs/{runs[0]['name']}").status_code == 200
    z = c.get("/api/diagnostics.zip")
    assert z.status_code == 200 and z.content[:2] == b"PK"
    xlsx = next(d["id"] for d in docs["documents"] if d["name"] == "vendas_2025.xlsx")
    assert c.delete(f"/api/docs/{xlsx}").status_code == 200
    assert len(c.get("/api/docs").json()["documents"]) == 1
