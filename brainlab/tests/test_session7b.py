"""Sessao 7b (DETERMINISTICO): falsos negativos de evidencia tabular do experimento REAL de fluxo (qwen3.5:9b,
EXPERIMENTO_FLUXO, suite controlada). Cada caso reproduz uma rejeicao registrada no terminal:
  - "fato documentado exige sources e quote literal" (tabela citada sem quote nem linha);
  - "a referencia t2:r5 aponta para linha inexistente" (linha contada a partir de 1);
  - "a quote 'Arco longo   1d8+2   Longo   1.0   45' nao aparece" (linha copiada do print do pandas);
  - "fontes ['d1:t2:r3'] nao foram lidas" (id com prefixo do documento);
  - "a quote '[tabela t2: ...' nao aparece" (resumo da tabela que o modelo viu).
E as salvaguardas: valor de outra linha, item ambiguo e linha inexistente sem conteudo continuam bloqueados.
Inclui uma tabela de outro dominio (vendas) para garantir que nada e especifico do documento de teste."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "evals", ROOT / "tests"):
    sys.path.insert(0, str(p))

from campanario_lab.cognition.answer import assess, locate_rows, normalize_answer  # noqa: E402
from campanario_lab.cognition.ingest import df_to_markdown  # noqa: E402
from campanario_lab.cognition.store import KnowledgeStore  # noqa: E402
from campanario_lab.cognition.tools import EvidenceLedger, build_tools  # noqa: E402


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    import make_fixtures

    fx = tmp_path_factory.mktemp("fx7b")
    make_fixtures.main(str(fx))
    s = KnowledgeStore(tmp_path_factory.mktemp("db7b") / "k.sqlite3")
    for f in sorted(fx.iterdir()):
        s.add_file(f, prefer_docling=False)
    return s


def _tab(store):
    led = EvidenceLedger()
    tools = {t.name: t.fn for t in build_tools(store, led)}
    tid = next(t["id"] for t in store.tables() if "Ferramentas" in (t["title"] or ""))
    df = tools["load_table"](table_id=tid)
    return led, tools, tid, df


def _idx(df, name):
    return int(df.index[df["Ferramenta"] == name][0])


def _blocks(led, claims):
    _, blocks, warns = assess({"answer": "a", "claims": claims}, led, ["x"])
    return blocks, warns


def test_tabela_sem_quote_nem_linha_localiza_pelo_conteudo(store):
    led, _, tid, df = _tab(store)
    blocks, warns = _blocks(led, [{"text": "Arco longo pesa 1,0 kg e custa 45", "kind": "documented",
                                   "sources": [tid]}])
    assert not blocks and any(f"{tid}:r{_idx(df, 'Arco longo')}" in w for w in warns)
    blocks, _ = _blocks(led, [{"text": "Arco longo custa 60", "kind": "documented", "sources": [tid]}])
    assert blocks                                               # 60 e de outra linha


def test_referencia_contada_a_partir_de_1_e_corrigida(store):
    led, _, tid, df = _tab(store)
    i = _idx(df, "Arco longo")
    n = len(df)
    for ref in (f"{tid}:r{i + 1}", f"{tid}:r{n}"):              # deslocada / inexistente (registro real: t2:r5)
        blocks, warns = _blocks(led, [{"text": "Arco longo pesa 1,0 kg", "kind": "documented", "sources": [ref]}])
        assert not blocks and any("corrigida" in w for w in warns), (ref, blocks)
    blocks, _ = _blocks(led, [{"text": "x", "kind": "documented", "sources": [f"{tid}:r{n + 5}"]}])
    assert blocks and "linha inexistente" in blocks[0]


def test_quote_copiada_do_print_do_pandas(store):
    led, _, tid, df = _tab(store)
    i = _idx(df, "Arco longo")
    for q in ("Arco longo   1d8+2   Longo        1.0              45",          # registro real (numero convertido)
              f"{i}  Arco longo   1d8+2   Longo   1.0   45"):                  # com indice do DataFrame
        blocks, _ = _blocks(led, [{"text": "Arco longo: 1,0 kg", "kind": "documented", "sources": [tid], "quote": q}])
        assert not blocks, (q, blocks)
    blocks, _ = _blocks(led, [{"text": "Arco longo: 5,5 kg", "kind": "documented", "sources": [tid],
                               "quote": "Arco longo   1d8+2   Longo   5.5   45"}])
    assert blocks                                               # 5,5 e o peso de outra linha


def test_id_com_prefixo_do_documento(store):
    led, _, tid, df = _tab(store)
    i = _idx(df, "Arco longo")
    blocks, warns = _blocks(led, [{"text": "Arco longo pesa 1,0 kg", "kind": "documented",
                                   "sources": [f"d1:{tid}:r{i}"]}])
    assert not blocks and any("lida como" in w for w in warns)
    blocks, _ = _blocks(led, [{"text": "Arco longo pesa 1,0 kg", "kind": "documented", "sources": ["d1:t999"]}])
    assert blocks and "nao foram lidas" in blocks[0]          # id nunca lido continua nao lido


def test_resumo_da_tabela_visto_pelo_modelo_e_citavel(store):
    led, tools, tid, _ = _tab(store)
    hits = tools["search_documents"]("Ferramentas de defesa")
    shown = next(h for h in hits if h.get("table_id") == tid and h["text"].startswith("[tabela"))
    blocks, warns = _blocks(led, [{"text": f"A tabela {tid} lista as ferramentas", "kind": "documented",
                                   "sources": [tid], "quote": shown["text"][:60]}])
    assert not blocks, blocks
    assert any("fonte corrigida" in w for w in warns)


def test_outro_dominio_e_ambiguidade():
    led = EvidenceLedger()
    df = pd.DataFrame({"Produto": ["Caderno", "Caneta", "Lapis"], "Regiao": ["Sul", "Sul", "Norte"],
                       "Receita": ["1.250,00", "980,50", "1.250,00"]})
    led.record("t9", df_to_markdown(df) + "\n" + df.to_csv(index=False), kind="table", table_id="t9")
    txt = led.texts["t9"]
    assert locate_rows("A Caneta rendeu 980,50 no Sul", txt) == [1]
    assert locate_rows("Rendeu 1.250,00 no Sul", txt) == []           # nenhum item nomeado: nao adivinha
    assert locate_rows("Caderno e Lapis renderam 1.250,00", txt) == []  # dois itens: nao escolhe um
    assert locate_rows("O Lapis rendeu 980,50", txt) == []            # valor de outra linha
    blocks, warns = _blocks(led, [{"text": "Caneta: receita de 980,50", "kind": "documented",
                                   "sources": ["d3:T9:r2"]}])          # prefixo + maiuscula + contagem a partir de 1
    assert not blocks and any("t9:r1" in w for w in warns), blocks


def test_final_answer_como_repr_de_dict_python():
    raw = normalize_answer("{'answer': 'ok', 'claims': [{'text': 'x', 'kind': 'Unknown'}], 'gaps': None}")
    assert isinstance(raw, dict) and raw["claims"][0]["kind"] == "unknown" and raw["gaps"] == []
    assert normalize_answer("{isto nao e dict") == "{isto nao e dict"
