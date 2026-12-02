"""Testes SEM LLM: ingestao, busca, verificacao e mecanica do laco agente.

Estes testes NAO medem inteligencia. A inteligencia so e medida por evals/run_eval.py com modelo real.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))

from campanario_lab.cognition.answer import AnswerCheckError, gate  # noqa: E402
from campanario_lab.cognition.brain import CognitionBrain  # noqa: E402
from campanario_lab.cognition.store import KnowledgeStore  # noqa: E402
from campanario_lab.cognition.tools import EvidenceLedger, _see, build_tools  # noqa: E402
from campanario_lab.engines.smolagents_engine import SmolagentsEngine  # noqa: E402
from campanario_lab.shared.config import LabConfig  # noqa: E402
from campanario_lab.shared.llm import ScriptedModel  # noqa: E402


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    import make_fixtures

    fx = tmp_path_factory.mktemp("fx")
    make_fixtures.main(str(fx))
    s = KnowledgeStore(tmp_path_factory.mktemp("db") / "k.sqlite3")
    for f in sorted(fx.iterdir()):
        s.add_file(f, prefer_docling=False)
    return s


def _table(store, title_part):
    return next(t for t in store.tables() if title_part in (t["title"] or ""))


def test_tabelas_extraidas_como_dados(store):
    prog = _table(store, "Progressão")
    assert prog["columns"] == ["Patente", "Capacidades recebidas"] and prog["n_rows"] == 5
    df = store.load_table(_table(store, "Ferramentas")["id"])
    assert list(df["Dano"]) == ["1d8", "1d10", "1d8+2", "2d6", "1d12+1"]
    assert _table(store, "Limites")["n_rows"] == 3          # docx
    assert _table(store, "Vendas")["n_rows"] == 12          # xlsx


def test_reindexar_mesmo_arquivo_nao_duplica(store, tmp_path):
    import make_fixtures

    make_fixtures.make_md(tmp_path / "m.md")
    a = store.add_file(tmp_path / "m.md")
    assert store.add_file(tmp_path / "m.md")["status"] == "ja_indexado" and a["status"] in ("indexado", "ja_indexado")


def test_busca_sem_acento_e_com_flexao(store):
    ids = [h.table_id for h in store.search("cartografos progressao", k=4)]
    assert _table(store, "Progressão")["id"] in ids
    assert any("hospedagem" in h.text.lower() for h in store.search("hospedagens", k=3))


def test_ferramentas_registram_evidencia(store):
    led = EvidenceLedger()
    tools = {t.name: t.fn for t in build_tools(store, led)}
    hits = tools["search_documents"](query="limite hospedagem")
    assert hits and all(h["chunk_id"] in led.texts for h in hits)
    tid = _table(store, "Vendas")["id"]
    df = tools["load_table"](table_id=tid)
    assert len(df) == 12 and tid in led.texts


def _va(raw, led, n):
    """compat: n>0 simula saidas executadas contendo os numeros do texto das afirmacoes."""
    obs = [str(raw)] if n else []
    gate(raw, led, obs)
    from campanario_lab.cognition.answer import Answer
    return Answer.model_validate(raw)


def _ledger_with(store, query):
    led = EvidenceLedger()
    for h in store.search(query, k=3):
        _see(led, h)
    led.searches.append(query)
    led.log("search_documents", {"query": query}, 3)
    return led


def test_verificacao_rejeita_fonte_nao_lida_e_quote_inventada(store):
    led = _ledger_with(store, "memorando hospedagem")
    cid = next(k for k, v in led.texts.items() if "420" in v)
    with pytest.raises(AnswerCheckError, match="nao foram lidas"):
        _va({"answer": "x", "claims": [{"text": "x", "kind": "documented", "sources": ["d99:c1"],
                                                    "quote": "x"}]}, led, 0)
    with pytest.raises(AnswerCheckError, match="nao aparece"):
        _va({"answer": "x", "claims": [{"text": "x", "kind": "documented", "sources": [cid],
                                                    "quote": "limite de R$ 999"}]}, led, 0)
    ok = _va({"answer": "R$ 420", "claims": [{"text": "limite 420", "kind": "documented",
                          "sources": [cid], "quote": "hospedagem passa a ser R$ 420"}]}, led, 0)
    assert ok.claims[0].kind == "documented"


def test_verificacao_rejeita_desistencia_sem_investigar(store):
    led = EvidenceLedger()
    with pytest.raises(AnswerCheckError, match="sem investigar"):
        _va({"answer": "nao sei", "claims": [{"text": "nao sei", "kind": "unknown"}]}, led, 0)
    led.log("search_documents", {}, 0)  # depois de investigar, "desconhecido" e uma resposta legitima
    led.log("list_tables", {}, 0)
    _va({"answer": "nao encontrado", "claims": [{"text": "nao encontrado", "kind": "unknown"}]}, led, 0)


def test_computed_exige_codigo_executado(store):
    led = _ledger_with(store, "ferramentas dano")
    tid = next(k for k, v in led.meta.items() if v["kind"] == "table")
    with pytest.raises(AnswerCheckError, match="nenhum codigo"):
        _va({"answer": "x", "claims": [{"text": "media 7", "kind": "computed", "sources": [tid]}]}, led, 0)


# ---------------------------------------------------------------- mecanica do laco (modelo roteirizado)
SCRIPT = [
    # passo 1: descobre tabelas e busca
    """Thought: preciso localizar dados de ferramentas.
<code>
tabs = list_tables()
alvo = [t for t in tabs if 'Ferramentas' in (t['title'] or '')][0]
print(alvo['id'], alvo['columns'])
</code>""",
    # passo 2: carrega e calcula (interpretacao de notacao feita pelo codigo do agente, nao pelo sistema)
    """Thought: carrego a tabela e calculo o dano medio.
<code>
import re
df = load_table(alvo['id'])
def media(expr):
    m = re.fullmatch(r"(\\d+)d(\\d+)([+-]\\d+)?", expr.strip())
    n, f, b = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    return n * (f + 1) / 2 + b
df['media'] = df['Dano'].map(media)
top = df.sort_values('media', ascending=False).iloc[0]
print(top['Ferramenta'], top['media'])
</code>""",
    # passo 3: resposta com fonte inexistente -> deve ser rejeitada pela verificacao
    """Thought: respondo.
<code>
final_answer({"answer": "Besta pesada", "claims": [{"text": "Besta pesada tem maior dano medio",
  "kind": "computed", "sources": ["t999"]}]})
</code>""",
    # passo 4: corrige a citacao apos o erro
    """Thought: a verificacao rejeitou a fonte; uso o id real.
<code>
final_answer({"answer": "Pelo criterio de dano medio, a Besta pesada (1d12+1, media 7,5) e a mais forte.",
  "claims": [
    {"text": "Besta pesada tem dano 1d12+1", "kind": "documented", "sources": [alvo['id']], "quote": "1d12+1"},
    {"text": "Dano medio da Besta pesada = 7.5, o maior da tabela", "kind": "computed", "sources": [alvo['id']]},
    {"text": "Pelo criterio adotado, a Besta pesada e a mais forte", "kind": "inferred",
     "sources": [alvo['id']], "basis": [1], "reasoning": "mais forte = maior dano medio; ignora alcance e custo"}],
  "method": "list_tables -> load_table -> media de dados -> ordenacao", "gaps": []})
</code>""",
]


def test_laco_agente_executa_ferramentas_reais_e_corrige_citacao(store, tmp_path):
    model = ScriptedModel(SCRIPT)
    brain = CognitionBrain(store, SmolagentsEngine(model), LabConfig(data_dir=tmp_path), max_steps=6)
    res = brain.ask("qual a ferramenta mais forte?")
    assert res.status == "ok", res.text + str(res.error)
    assert "Besta pesada" in res.text and "[CÁLCULO]" in res.text and "[INFERÊNCIA]" in res.text
    assert [c["tool"] for c in res.tool_calls][:2] == ["list_tables", "load_table"]
    assert len(model.calls) == 4  # a 3a resposta foi rejeitada e o agente recebeu o erro
    assert Path(res.run_file).exists()
