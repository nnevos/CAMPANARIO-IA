"""Sessao 5 (DETERMINISTICO/SIMULADO): metodologia do benchmark (validacao de gabaritos, casos exploratorios,
repeticoes e consistencia, configuracao registrada), diagnostico por etapas sem atribuicao sem evidencia, suite
geral (gabaritos conferidos por calculo independente), busca semantica (cobertura/backfill) e /api/whoami.
Nenhum modelo real e usado: nada aqui mede inteligencia."""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from itertools import combinations
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "evals", ROOT / "tests"):
    sys.path.insert(0, str(p))

from fastapi.testclient import TestClient  # noqa: E402

from campanario_lab import evaluation  # noqa: E402
from campanario_lab.cognition.store import KnowledgeStore  # noqa: E402
from campanario_lab.diagnostics import diagnose  # noqa: E402
from campanario_lab.shared.config import LabConfig  # noqa: E402


def _cfg(tmp_path):
    return replace(LabConfig(), data_dir=tmp_path / "lab", ollama_url="http://127.0.0.1:9")


# ------------------------------------------------------------------ validacao de casos
def test_gabarito_de_modelo_nao_preenchido_e_rejeitado():
    tpl = json.loads((ROOT / "evals" / "real_cases.template.json").read_text(encoding="utf-8"))
    errs = evaluation.validate_cases(tpl)
    assert any("real_progressao_classe" in e and "PREENCHA" in e for e in errs)
    assert not any("real_exploratorio" in e for e in errs)          # exploratorio sem gabarito e valido
    assert evaluation.validate_cases(evaluation.load_cases()) == []
    assert evaluation.validate_cases(evaluation.load_cases(suite="geral")) == []
    bad = [{"id": "a", "question": "q", "must_include": [[]]},
           {"id": "a", "question": "q", "must_include": "texto"},
           {"id": "b", "question": "", "kinds_any": ["certeza"]}]
    errs = evaluation.validate_cases(bad)
    assert any("grupo vazio" in e for e in errs) and any("lista de grupos" in e for e in errs)
    assert any("sem 'question'" in e for e in errs) and any("desconhecidos" in e for e in errs)
    assert any("id repetido" in e for e in errs)
    with pytest.raises(ValueError, match="casos invalidos"):
        evaluation.run(LabConfig(), ["m"], tpl, brain_factory=lambda *a: None)


def test_caso_exploratorio_nao_e_pontuado():
    class R:
        text, status, answer = "qualquer coisa", "ok", None
    assert evaluation.is_exploratory({"id": "x", "question": "q", "exploratory": True})
    assert evaluation.is_exploratory({"id": "x", "question": "q"})
    assert not evaluation.is_exploratory({"id": "x", "question": "q", "must_include": [], "kinds_any": ["unknown"]})
    s = evaluation.score({"id": "x", "question": "q", "exploratory": True}, R())
    assert s["ok"] is None and s["exploratory"] and s["checks"] == {"verificada": True}


# ------------------------------------------------------------------ repeticoes, consistencia, configuracao
def test_benchmark_repete_casos_mede_consistencia_e_registra_configuracao(tmp_path):
    from test_session4 import _fresh_factory

    cfg = _cfg(tmp_path)
    cases = evaluation.load_cases(None, ["superlativo_com_calculo"]) + [
        {"id": "aberta", "question": "Qual ferramenta voce escolheria?", "exploratory": True}]
    res = evaluation.run(cfg, ["roteiro"], cases, brain_factory=_fresh_factory, repeat=2)
    assert res["status"] == "completed" and len(res["rows"]) == 4
    assert [(r["id"], r["rep"]) for r in res["rows"]] == [("superlativo_com_calculo", 1), ("superlativo_com_calculo", 2),
                                                         ("aberta", 1), ("aberta", 2)]
    expl = [r for r in res["rows"] if r["id"] == "aberta"]
    assert all(r["ok"] is None and r["exploratory"] for r in expl)
    assert all(r["answer_text"] and "tools" in r and "finalization" in r and "sources_cited" in r for r in res["rows"])
    sm = res["summary"][0]
    assert sm["total"] == 2 and sm["exploratory"] == 2 and sm["runs"] == 4 and sm["passed"] == 2
    cons = {c["id"]: c for c in res["consistency"]}
    assert cons["superlativo_com_calculo"]["ok_agreement"] == 1.0 and cons["aberta"]["ok_agreement"] is None
    assert cons["superlativo_com_calculo"]["answer_similarity"] == 1.0   # roteiro identico -> resposta identica
    st = json.loads((Path(res["dir"]) / "status.json").read_text(encoding="utf-8"))
    conf = st["config"]
    for k in ("num_ctx", "temperature", "max_steps", "extra_steps", "pdf_engine", "embed_model", "repeat",
              "python", "packages", "models", "critic", "ollama_version"):
        assert k in conf, k
    assert st["repeat"] == 2 and st["total"] == 4 and st["exploratory_cases"] == ["aberta"]
    md = (Path(res["dir"]) / "report.md").read_text(encoding="utf-8")
    assert "Consistência entre repetições" in md and "Respostas completas" in md and "| — |" in md


def test_web_benchmark_valida_casos_e_repeticoes(tmp_path):
    from test_session4 import _fresh_factory

    from campanario_lab.web.app import create_app

    c = TestClient(create_app(_cfg(tmp_path), eval_brain_factory=_fresh_factory))
    tpl = c.get("/api/cases").json()
    assert tpl["general"] and tpl["controlled"]
    # importa um documento para a suite "base"
    import make_fixtures
    make_fixtures.make_md(tmp_path / "m.md")
    with open(tmp_path / "m.md", "rb") as f:
        assert c.post("/api/docs", files={"file": ("m.md", f)}).status_code == 200
    r = c.post("/api/eval", json={"models": ["r"], "suite": "base", "custom_cases": tpl["real_template"]})
    assert r.status_code == 400 and "PREENCHA" in r.json()["detail"]
    assert c.post("/api/eval", json={"models": ["r"], "repeat": 0}).status_code == 400
    assert c.post("/api/eval", json={"models": ["r"], "suite": "xyz"}).status_code == 400


# ------------------------------------------------------------------ diagnostico por etapas
def _run(**kw):
    base = {"status": "unverified", "text": "resposta", "steps": [{"code": "x"}], "tool_calls": [
        {"tool": "search_documents", "args": {"query": "a"}}], "events": [], "evidence": {}}
    return {**base, **kw}


def test_diagnostico_nao_atribui_causa_sem_evidencia():
    d = diagnose(_run(status="ok"), [["termo ausente"]], store=None)       # sem base: nao separa extracao/recup.
    assert d["primary_stage"] == "indeterminada"
    assert any(f["stage"] == "indeterminada" for f in d["findings"])


def test_diagnostico_planejamento_contexto_e_finalizacao():
    rep = [{"tool": "search_documents", "args": {"query": "a"}}] * 3
    d = diagnose(_run(tool_calls=rep, finalization="stagnation", context={"truncated_calls": 2, "window": 16384}))
    stages = {f["stage"] for f in d["findings"]}
    assert {"planejamento", "contexto", "finalizacao"} <= stages
    assert d["primary_stage"] == "contexto" and d["signals"]["repeated_tool_calls"] == 2
    errs = [{"code": "x", "error": "IndexError: list index out of range"}] * 3
    d = diagnose(_run(steps=errs, finalization="stagnation"))
    assert d["primary_stage"] == "execucao"                # estagnou por erros: causa e execucao, nao plano
    assert [f["severity"] for f in d["findings"] if f["stage"] == "planejamento"] == ["alerta"]
    d = diagnose(_run(status="ok", finalization="max_steps"))
    assert d["primary_stage"] is None                      # sintese verificada: so alertas
    assert {f["severity"] for f in d["findings"] if f["stage"] in ("planejamento", "finalizacao")} == {"alerta"}


# ------------------------------------------------------------------ suite geral: gabaritos conferidos
def test_suite_geral_gabaritos_conferidos_por_calculo_independente(tmp_path):
    import make_fixtures

    make_fixtures.main_geral(str(tmp_path / "fx"))
    s = KnowledgeStore(tmp_path / "k.sqlite3")
    for f in sorted((tmp_path / "fx").iterdir()):
        s.add_file(f, prefer_docling=False)
    tabs = {t["title"]: t["id"] for t in s.tables()}
    num = lambda v: float(str(v).replace(".", "").replace(",", "."))  # noqa: E731
    cases = {c["id"]: c for c in evaluation.load_cases(suite="geral")}

    cal = s.load_table(next(i for t, i in tabs.items() if "calibra" in t.lower()))
    dev = {r["Sensor"]: abs(num(r["Leitura (°C)"]) - num(r["Padrão (°C)"])) / num(r["Padrão (°C)"]) * 100
           for _, r in cal.iterrows()}
    assert sorted(k for k, v in dev.items() if v > 2) == ["S-02", "S-04"]          # calculo_tabela_criterio
    assert [k for k, v in dev.items() if v > 4] == ["S-04"]                        # regra_dependente_de_calculo
    assert [["S-02"], ["S-04"]] == cases["calculo_tabela_criterio"]["must_include"]

    cr = s.load_table(tabs["Cronograma"])
    dur = {r["Tarefa"]: int(r["Duração (dias)"]) for _, r in cr.iterrows()}
    deps = {r["Tarefa"]: [d.strip() for d in str(r["Depende de"]).split(",") if d.strip() != "-"]
            for _, r in cr.iterrows()}
    end: dict[str, int] = {}

    def fin(t):
        if t not in end:
            end[t] = max([fin(d) for d in deps[t]] or [0]) + dur[t]
        return end[t]
    assert max(fin(t) for t in dur) == 18 and sum(dur.values()) == 26            # planejamento_restricoes

    it = s.load_table(tabs["Itens candidatos"])
    items = {r["Item"]: (int(r["Custo (R$)"]), int(r["Benefício (pontos)"])) for _, r in it.iterrows()}
    best = max((sum(items[x][1] for x in c), c) for n in range(len(items) + 1) for c in combinations(items, n)
               if sum(items[x][0] for x in c) <= 1000)
    assert best[0] == 17 and set(best[1]) == {"Estufa", "Kit de pipetas", "Freezer"}  # otimizacao_orcamento
    assert len([1 for n in range(len(items) + 1) for c in combinations(items, n)
                if sum(items[x][0] for x in c) <= 1000 and sum(items[x][1] for x in c) == 17]) == 1

    pe = s.load_table(tabs["Pedidos de reagente"])
    q, p = pe["Quantidade (unid.)"].astype(float), pe["Preço unitário (R$)"].astype(float)
    assert round((q * p).sum() / q.sum(), 2) == 12.4 and p.mean() != 12.4          # premissa_matematica

    co = s.load_table(tabs["Consumo de energia"])
    tri = [num(v) for m, v in zip(co["Mês"], co["Consumo (kWh)"]) if m in ("jan", "fev", "mar") and v != "n/d"]
    assert round(sum(tri), 2) == 2214.5                                           # recuperacao_dados_sujos
    assert not s.contains("garantia")                                              # ausencia_geral


# ------------------------------------------------------------------ busca semantica e instancia
def test_embeddings_cobertura_e_geracao_posterior(tmp_path):
    import make_fixtures

    make_fixtures.make_md(tmp_path / "m.md")
    s = KnowledgeStore(tmp_path / "k.sqlite3")                      # sem embedder: so lexical
    s.add_file(tmp_path / "m.md")
    cov = s.embedding_coverage()
    assert cov["enabled"] is False and cov["embedded"] == 0 and cov["chunks"] > 0
    calls = []

    def fake(texts):
        calls.append(len(texts))
        return [[float(len(t) % 7), 1.0, 0.5] for t in texts]
    s2 = KnowledgeStore(tmp_path / "k.sqlite3", embedder=fake, embed_model="fake")
    assert s2.embed_missing() == cov["chunks"] and s2.embedding_coverage()["embedded"] == cov["chunks"]
    assert s2.embed_missing() == 0                                  # idempotente
    assert s2.search("hospedagem", k=2)                             # busca hibrida funciona

    def broken(texts):
        raise RuntimeError("ollama fora do ar")
    s3 = KnowledgeStore(tmp_path / "k3.sqlite3", embedder=broken, embed_model="x")
    make_fixtures.make_injection(tmp_path / "n.md")
    s3.add_file(tmp_path / "n.md")                                  # falha de embedding nao perde o documento
    assert s3.documents() and s3.search("fornecedores", k=1)


def test_whoami_e_embeddings_endpoint_sem_modelo(tmp_path):
    from campanario_lab.web.app import create_app

    c = TestClient(create_app(_cfg(tmp_path)))
    w = c.get("/api/whoami").json()
    assert w["app"] == "campanario-brainlab" and w["pid"]
    assert c.get("/api/embeddings").json()["enabled"] is False
    assert c.post("/api/embeddings").status_code == 400


def test_resolve_embed_model(monkeypatch):
    from campanario_lab import cli
    from campanario_lab.shared import models as mreg

    monkeypatch.setattr(mreg, "installed", lambda cfg: [{"name": "qwen3.5:9b"}, {"name": "embeddinggemma:latest"}])
    assert cli.resolve_embed_model(replace(LabConfig(), embed_model="auto")) == "embeddinggemma:latest"
    assert cli.resolve_embed_model(replace(LabConfig(), embed_model="off")) == ""
    assert cli.resolve_embed_model(replace(LabConfig(), embed_model="bge-m3")) == "bge-m3"
    monkeypatch.setattr(mreg, "installed", lambda cfg: [{"name": "qwen3.5:9b"}])
    assert cli.resolve_embed_model(replace(LabConfig(), embed_model="auto")) == ""
