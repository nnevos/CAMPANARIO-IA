"""Sessao 2 (testes DETERMINISTICOS, sem LLM): sandbox, escopo de fontes, verificacao revisada, desacoplamento."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))

from campanario_lab.cognition.answer import AnswerCheckError, assess, gate  # noqa: E402
from campanario_lab.cognition.store import KnowledgeStore  # noqa: E402
from campanario_lab.cognition.tools import _see, build_tools  # noqa: E402
from campanario_lab.core.evidence import EvidenceLedger  # noqa: E402
from campanario_lab.sandbox.executor import SandboxError, SubprocessExecutor  # noqa: E402


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    import make_fixtures

    fx = tmp_path_factory.mktemp("fx")
    make_fixtures.main(str(fx))
    s = KnowledgeStore(tmp_path_factory.mktemp("db") / "k.sqlite3")
    for f in sorted(fx.iterdir()):
        s.add_file(f, prefer_docling=False)
    return s


# ------------------------------------------------------------------ sandbox
@pytest.fixture(scope="module")
def sbx():
    ex = SubprocessExecutor(["pandas", "re", "math"], timeout_seconds=4)
    ex.send_tools({"soma": lambda a, b: a + b})
    ex.send_variables({"x": 41})
    yield ex
    ex.cleanup()


def test_sandbox_rpc_e_estado(sbx):
    assert sbx("print(soma(x, 1))").logs.strip() == "42"
    sbx("y = 7")
    assert sbx("print(y)").logs.strip() == "7"


@pytest.mark.parametrize("code", [
    "import pandas as pd\npd.read_csv('/etc/hostname')",
    "import pandas as pd\npd.DataFrame({'a':[1]}).to_csv('pwn.csv')",
    "import pandas as pd\npd.read_json('http://127.0.0.1:9/x')",
    "import os",
    "import numpy",
    "open('x.txt', 'w')",
    "import subprocess",
    "(1).__class__.__subclasses__()",
])
def test_sandbox_bloqueia_arquivos_rede_e_escapes(sbx, code, tmp_path):
    with pytest.raises(Exception):
        sbx(code)
    assert not Path("pwn.csv").exists()


def test_sandbox_mata_travamento_e_se_recupera(sbx):
    with pytest.raises(SandboxError, match="excedeu"):
        sbx("sum(range(10**12))")
    assert sbx("print(soma(1, 1))").logs.strip() == "2"   # novo processo, ferramentas reenviadas


def test_sandbox_dataframe_em_memoria_permitido(sbx):
    out = sbx("import pandas as pd\ndf = pd.DataFrame({'a':[1,2,3]})\nprint(df['a'].mean(), len(df.to_csv()))")
    assert out.logs.split()[0] == "2.0"


# ------------------------------------------------------------------ escopo de fontes
def test_escopo_de_fontes_restringe_ferramentas(store):
    docs = {d["name"]: d["id"] for d in store.documents()}
    led = EvidenceLedger()
    tools = {t.name: t.fn for t in build_tools(store, led, {docs["vendas_2025.xlsx"]})}
    assert [d["name"] for d in tools["list_documents"]()] == ["vendas_2025.xlsx"]
    assert all(t["doc"] == "vendas_2025.xlsx" for t in tools["list_tables"]())
    assert tools["search_documents"](query="limite hospedagem") == [] or all(
        h["doc"] == "vendas_2025.xlsx" for h in tools["search_documents"](query="limite hospedagem"))
    other = next(t["id"] for t in store.tables() if t["doc"] != "vendas_2025.xlsx")
    with pytest.raises(PermissionError):
        tools["load_table"](table_id=other)


# ------------------------------------------------------------------ verificacao revisada
def _led(store, q):
    led = EvidenceLedger()
    for h in store.search(q, k=4):
        _see(led, h)
    led.log("search_documents", {"query": q}, 4)
    return led


def test_inferencia_nao_exige_citacao_literal(store):
    led = _led(store, "memorando hospedagem limite")
    mem = next(k for k, v in led.texts.items() if "420" in v)
    pol = next(k for k, v in led.texts.items() if "350" in v)
    raw = {"answer": "Hoje vale R$ 420, pois o memorando de 2026 substitui a politica de 2025.",
           "claims": [
               {"text": "Politica 2025: hospedagem R$ 350", "kind": "documented", "sources": [pol], "quote": "350"},
               {"text": "Memorando: R$ 420 a partir de julho de 2026", "kind": "documented", "sources": [mem],
                "quote": "hospedagem passa a ser R$ 420"},
               {"text": "As fontes se contradizem; a mais recente prevalece: R$ 420", "kind": "inferred",
                "basis": [0, 1], "reasoning": "memorando posterior e explicito sobre a mudanca"}]}
    ans, blocks, warns = assess(raw, led, [])
    assert blocks == [] and ans.claims[2].kind == "inferred"


def test_calculo_exige_valor_nas_saidas_reais(store):
    led = _led(store, "ferramentas dano")
    tid = next(k for k, v in led.meta.items() if v["kind"] == "table")
    raw = {"answer": "x", "claims": [{"text": "media do dano = 6.3", "kind": "computed", "sources": [tid]}]}
    with pytest.raises(AnswerCheckError, match="6.3"):
        gate(raw, led, ["Execution logs:\nBesta pesada 7.5"])        # 6.3 nunca foi impresso
    raw["claims"][0]["text"] = "media do dano = 7,5"
    gate(raw, led, ["Execution logs:\nBesta pesada 7.5"])              # virgula decimal tolerada


def test_estimativa_exige_premissas_e_hipotese_e_livre(store):
    led = _led(store, "vendas")
    with pytest.raises(AnswerCheckError, match="estimativa"):
        gate({"answer": "x", "claims": [{"text": "cerca de 200 em 2026", "kind": "estimate"}]}, led, [])
    gate({"answer": "x", "claims": [{"text": "cerca de 200 em 2026", "kind": "estimate",
                                     "reasoning": "tendencia linear de jul-dez"},
                                    {"text": "talvez sazonalidade", "kind": "hypothesis"}]}, led, [])


def test_inferencia_sobre_hipotese_gera_alerta_nao_bloqueio(store):
    led = _led(store, "vendas")
    raw = {"answer": "x", "claims": [{"text": "talvez sazonal", "kind": "hypothesis"},
                                     {"text": "logo vai cair", "kind": "inferred", "basis": [0], "reasoning": "r"}]}
    _, blocks, warns = assess(raw, led, [])
    assert blocks == [] and any("hipotese" in w for w in warns)


def test_contrato_do_motor_e_independente_do_smolagents():
    """cognition/ e core/ nao importam smolagents (exceto critic, que so usa o tipo Model)."""
    for f in list((ROOT / "campanario_lab" / "cognition").glob("*.py")) + list((ROOT / "campanario_lab" / "core").glob("*.py")):
        if f.name == "critic.py":
            continue
        src = f.read_text(encoding="utf-8")
        assert "import smolagents" not in src and "from smolagents" not in src, f.name
    assert os.path.exists(ROOT / "campanario_lab" / "engines" / "smolagents_engine.py")
