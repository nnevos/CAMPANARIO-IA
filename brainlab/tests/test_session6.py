"""Sessao 6 (DETERMINISTICO/SIMULADO): compreensao do entregavel, acompanhamento de requisitos, geracao por
secoes, continuacao controlada, verificacao da entrega (status parcial), ferramentas corrigidas a partir dos
registros reais e pontuacao do benchmark por requisitos na resposta entregue.
Nenhum modelo real e usado: ScriptedModel prova a MECANICA, nao a inteligencia."""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "evals", ROOT / "tests"):
    sys.path.insert(0, str(p))

from campanario_lab.cognition.answer import Answer, AnswerCheckError, assess, gate, review_delivery  # noqa: E402
from campanario_lab.cognition.brain import CognitionBrain  # noqa: E402
from campanario_lab.cognition.ingest import promote_header  # noqa: E402
from campanario_lab.cognition.monitor import InvestigationMonitor  # noqa: E402
from campanario_lab.cognition.store import KnowledgeStore  # noqa: E402
from campanario_lab.cognition.task import TaskTracker, budget_for  # noqa: E402
from campanario_lab.cognition.tools import EvidenceLedger, build_tools  # noqa: E402
from campanario_lab.engines.smolagents_engine import SmolagentsEngine  # noqa: E402
from campanario_lab.shared.config import LabConfig  # noqa: E402
from campanario_lab.shared.llm import ScriptedModel  # noqa: E402


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    import make_fixtures

    fx = tmp_path_factory.mktemp("fx6")
    make_fixtures.main(str(fx))
    s = KnowledgeStore(tmp_path_factory.mktemp("db6") / "k.sqlite3")
    for f in sorted(fx.iterdir()):
        s.add_file(f, prefer_docling=False)
    return s


def _tid(store, part):
    return next(t["id"] for t in store.tables() if part in (t["title"] or ""))


# ------------------------------------------------------------------ rastreador de requisitos
def test_plano_requisitos_secoes_e_revisao():
    t = TaskTracker()
    v = t.plan("saber a ferramenta mais leve", "fato curto", ["nome", "peso"], ["so alcance Longo"])
    assert [r["id"] for r in v["requirements"]] == ["R1", "R2", "C1"] and t.scale == "short"
    t.mark("R1", "done", ["t2"])
    t.plan("saber a ferramenta mais leve", "fato curto", ["nome", "peso", "custo"])   # revisao preserva estado
    assert t.get("R1").status == "done" and t.get("R3").status == "pending" and t.revisions == 1
    assert [r.id for r in t.pending()] == ["R2", "R3"]
    with pytest.raises(KeyError):
        t.mark("R9", "done")
    with pytest.raises(ValueError):
        t.mark("R2", "talvez")
    t.write_section("Atributos", "FOR 3")
    t.write_section("Atributos", "FOR 4")            # reescrever substitui: sem duplicacao
    assert list(t.sections) == ["Atributos"] and t.sections["Atributos"] == "FOR 4"
    assert TaskTracker.from_dict(t.to_dict()).summary() == t.summary()


def test_orcamento_proporcional_ao_plano():
    short, long_ = TaskTracker(), TaskTracker()
    short.plan("g", "fato", ["valor"])
    long_.plan("g", "ficha completa", [f"parte {i}" for i in range(8)], scale="long")
    assert budget_for(TaskTracker(), 12, 4) == (12, 16)           # sem plano: comportamento anterior
    assert budget_for(short, 12, 4) == (6, 10)                    # pergunta curta: menos espaco para vagar
    soft, hard = budget_for(long_, 12, 4)
    assert soft > 12 and hard == soft + 8                         # entregavel longo: espaco para secoes


# ------------------------------------------------------------------ monitor por requisitos
def test_evidencia_nova_sem_avanco_de_requisito_nao_estende_nem_eterniza():
    """Registro real: 60 chamadas e 65 compactacoes na comparacao de criaturas, cada busca com ids novos."""
    led, t = EvidenceLedger(), TaskTracker()
    t.plan("comparar", "comparacao", ["criterio", "candidatas", "conclusao"])
    m = InvestigationMonitor(led, soft_steps=12, hard_steps=16, tracker=t, extra_steps=4)
    advice = None
    for step in range(1, 30):
        led.record(f"d1:c{step}", f"trecho {step}")          # sempre evidencia nova...
        led.log("search_documents", {"query": f"q{step}"}, 5)
        advice = m.after_step({"step": step, "observations": f"saida {step}"})
        if advice.finalize:
            break
    assert advice.finalize and advice.reason in ("no_requirement_progress", "max_steps")
    assert step <= 10                                       # orcamento do plano (3 requisitos) e sem extensao
    assert any(h["requirement_progress"] is False for h in m.history)


def test_aviso_de_requisito_parado_e_lote_de_chamadas():
    led, t = EvidenceLedger(), TaskTracker()
    m = InvestigationMonitor(led, soft_steps=20, hard_steps=24, tracker=t, extra_steps=4, req_stall_limit=3)
    a = m.after_step({"step": 1, "observations": "x"})
    t.plan("g", "d", ["parte a", "parte b"])   # sessao 7: itens de 1 caractere sao descartados (bug real)
    notes = []
    for step in range(2, 7):
        led.record(f"d1:c{step}", "t")
        for i in range(7):
            led.log("search_documents", {"query": f"q{step}-{i}"}, 1)
        notes.append(m.after_step({"step": step, "observations": f"o{step}"}).note or "")
    joined = " ".join(notes)
    assert "Plano registrado" in joined and "Nenhum requisito avancou" in joined
    assert "chamadas de ferramenta e quase nada novo" in joined
    assert a.note is None or "plan_task" not in a.note        # o lembrete do plano vem no passo 2


# ------------------------------------------------------------------ verificacao da entrega
def _ledger_tabela(store):
    led = EvidenceLedger()
    tools = {t.name: t.fn for t in build_tools(store, led)}
    tid = _tid(store, "Ferramentas")
    tools["load_table"](table_id=tid)
    return led, tid


def test_requisito_silencioso_bloqueia_declarado_nao(store):
    led, tid = _ledger_tabela(store)
    t = TaskTracker()
    t.plan("g", "fato", ["nome", "peso"])
    base = {"answer": "Arco longo", "claims": [{"text": "Arco longo e a mais leve", "kind": "documented",
                                                 "sources": [tid], "quote": "Arco longo | 1,0"}]}
    with pytest.raises(AnswerCheckError, match="sem entrega nem declaracao"):
        gate(base, led, ["x"], "qual a mais leve e quanto pesa?", t)
    gate({**base, "coverage": [{"requirement": "R1", "status": "done", "claims": [0]},
                               {"requirement": "R2", "status": "pending"}], "gaps": ["peso"]},
         led, ["x"], "q", t)                                 # parcial declarado: permitido


def test_correta_porem_incompleta_vira_parcial(store):
    """Registro real: 'Arco longo' (sem o peso pedido) recebeu status ok."""
    led, tid = _ledger_tabela(store)
    t = TaskTracker()
    t.plan("g", "fato", ["nome", "peso"])
    raw = {"answer": "Arco longo", "claims": [
        {"text": "A mais leve de alcance Longo e o Arco longo, com 1,0 kg", "kind": "documented", "sources": [tid],
         "quote": "Arco longo | 1,0"}],
        "coverage": [{"requirement": "R1", "status": "done", "claims": [0]},
                     {"requirement": "R2", "status": "done", "claims": [0]}]}
    ans, blocks, _ = assess(raw, led, ["x"], "qual a mais leve e quanto pesa?", t)
    assert not blocks
    # sessao 7: valores de fundamentacao nao sao exigidos no texto (falso negativo real). Um requisito dado como
    # entregue sem NENHUM valor das suas afirmacoes no texto vira ALERTA; o parcial vem do critico de entrega.
    d = review_delivery(ans, led, ["x"], "qual a mais leve e quanto pesa?", t, ans.answer)
    assert any("R2" in a for a in d["alerts"])
    crit = [{"index": "delivery", "verdict": "partial", "missing": ["peso"], "why": "falta o peso"}]
    d = review_delivery(ans, led, ["x"], "qual a mais leve e quanto pesa?", t, ans.answer, crit)
    assert not d["complete"] and d["dimensions"]["completude"] == "parcial"
    ans.answer = "O Arco longo, com 1,0 kg."
    d = review_delivery(ans, led, ["x"], "q", t, ans.answer)
    assert d["complete"] and not d["alerts"]


def test_afirmacao_adicional_sem_sustentacao_vira_parcial(store):
    led, tid = _ledger_tabela(store)
    raw = {"answer": "O Arco longo pesa 1,0 kg e custa 999 moedas.", "claims": [
        {"text": "Arco longo pesa 1,0 kg", "kind": "documented", "sources": [tid], "quote": "Arco longo | 1,0"}]}
    ans, blocks, _ = assess(raw, led, ["x"])
    d = review_delivery(ans, led, ["x"], "q", None, ans.answer)
    assert not blocks and not d["complete"] and "999" in " ".join(d["issues"])
    assert d["dimensions"]["fundamentacao"] == "parcial"


def test_critico_da_entrega_e_calculo_sem_premissa_viram_parcial(store):
    led, tid = _ledger_tabela(store)
    raw = {"answer": "Recomendo armas pesadas.", "claims": [
        {"text": "media 7.5", "kind": "computed", "sources": [tid]}]}
    ans, _, _ = assess(raw, led, ["7.5"])
    critic = [{"index": 0, "verdict": "unsupported", "why": "formula (n+1)*d/2 errada"},
              {"index": "delivery", "verdict": "off_target", "missing": ["ficha completa"], "why": "generico"}]
    d = review_delivery(ans, led, ["7.5"], "monte uma ficha", None, ans.answer, critic)
    assert not d["complete"] and d["dimensions"]["matematica"] == "parcial"
    assert any("fora do pedido" in i for i in d["issues"])


def test_rigidez_corrigida_ano_da_pergunta_basis_e_unknown(store):
    """Registros reais: '2025' (da pergunta) bloqueou 'Leste'; basis [3] em si mesma e fonte 'arquivo.pdf' em
    unknown bloquearam respostas corretas."""
    led, tid = _ledger_tabela(store)
    q = "Qual regiao mais cresceu no segundo semestre de 2025?"
    gate({"answer": "Leste", "claims": [
        {"text": "Leste cresceu 315 no segundo semestre de 2025", "kind": "computed", "sources": [tid]},
        {"text": "Leste e a maior", "kind": "inferred", "sources": [tid], "basis": [1], "reasoning": "maior"},
        {"text": "nao ha dado de 2026", "kind": "unknown", "sources": ["vendas.xlsx"]}]}, led, ["Growth: 315"], q)


# ------------------------------------------------------------------ laco completo (modelo roteirizado)
PLAN = """Thought: entendo o pedido e registro o plano.
<code>
print(plan_task(goal="identificar a ferramenta de alcance Longo mais leve", deliverable="fato curto com valores",
                requirements=["nome da ferramenta", "peso"], constraints=["apenas alcance Longo"], scale="short"))
</code>"""
INVESTIGATE = """Thought: carrego a tabela e marco os requisitos.
<code>
alvo = [t for t in list_tables() if 'Ferramentas' in (t['title'] or '')][0]
df = load_table(alvo['id'])
longo = df[df['Alcance'] == 'Longo']
print(longo[['Ferramenta', 'Peso (kg)', 'Custo (moedas)']])
for rid in ("R1", "R2", "C1"):
    mark_requirement(id=rid, status="done", evidence=[alvo['id']])
write_section(title="Comparacao", text="Arco longo: 1,0 kg. Besta pesada: 5,5 kg.")
</code>"""
FINAL_OK = """Thought: respondo.
<code>
final_answer({"answer": "O Arco longo e a ferramenta de alcance Longo mais leve, com 1,0 kg.",
  "claims": [{"text": "Arco longo pesa 1,0 kg", "kind": "documented", "sources": [alvo['id']],
              "quote": "Arco longo | 1,0"},
             {"text": "Besta pesada pesa 5,5 kg", "kind": "documented", "sources": [alvo['id']],
              "quote": "Besta pesada | 5,5"}],
  "coverage": [{"requirement": "R1", "status": "done", "claims": [0]},
               {"requirement": "R2", "status": "done", "claims": [0]},
               {"requirement": "C1", "status": "done", "claims": [0, 1]}]})
</code>"""


def test_laco_com_plano_secoes_e_entrega_verificada(store, tmp_path):
    model = ScriptedModel([PLAN, INVESTIGATE, FINAL_OK])
    brain = CognitionBrain(store, SmolagentsEngine(model), LabConfig(data_dir=tmp_path), max_steps=6)
    res = brain.ask("Qual ferramenta de alcance Longo e a mais leve e quanto pesa?")
    assert res.status == "ok", (res.details, res.error)
    assert res.answer_text.startswith("O Arco longo") and "## Comparacao" in res.answer_text   # secao anexada
    assert res.plan["requirements"][0]["status"] == "done" and res.delivery["complete"]
    assert "Pedido entendido como" in res.details and "entregue" in res.details
    saved = json.loads(Path(res.run_file).read_text(encoding="utf-8"))
    assert saved["plan"]["sections_text"]["Comparacao"].startswith("Arco longo")


PLAN3 = PLAN.replace('requirements=["nome da ferramenta", "peso"]', 'requirements=["nome", "peso", "custo"]')
INVESTIGATE_PARTIAL = INVESTIGATE.replace('for rid in ("R1", "R2", "C1"):', 'for rid in ("R1", "R2"):')
FINAL_PARTIAL = """Thought: o custo nao foi conferido; entrego o que tenho e declaro.
<code>
final_answer({"answer": "O Arco longo e a mais leve, com 1,0 kg. O custo nao foi conferido.",
  "claims": [{"text": "Arco longo pesa 1,0 kg", "kind": "documented", "sources": [alvo['id']],
              "quote": "Arco longo | 1,0"}],
  "gaps": ["custo nao conferido"],
  "coverage": [{"requirement": "R1", "status": "done", "claims": [0]},
               {"requirement": "R2", "status": "done", "claims": [0]},
               {"requirement": "R3", "status": "pending"}, {"requirement": "C1", "status": "done", "claims": [0]}]})
</code>"""
RESUME = """Thought: continuo so o pendente (custo), com a evidencia ja lida.
<code>
tid = [t for t in list_tables() if 'Ferramentas' in (t['title'] or '')][0]['id']
mark_requirement(id="R3", status="done", evidence=[tid])
final_answer({"answer": "O Arco longo e a mais leve: 1,0 kg e custa 45 moedas.",
  "claims": [{"text": "Arco longo pesa 1,0 kg e custa 45", "kind": "documented", "sources": [tid],
              "quote": "Arco longo | 1,0 | 45"}],
  "coverage": [{"requirement": "R1", "status": "done", "claims": [0]},
               {"requirement": "R2", "status": "done", "claims": [0]},
               {"requirement": "R3", "status": "done", "claims": [0]}, {"requirement": "C1", "status": "done", "claims": [0]}]})
</code>"""


def test_entrega_parcial_util_e_continuacao_controlada(store, tmp_path):
    cfg = LabConfig(data_dir=tmp_path)
    b1 = CognitionBrain(store, SmolagentsEngine(ScriptedModel([PLAN3, INVESTIGATE_PARTIAL, FINAL_PARTIAL])), cfg,
                        max_steps=6)
    r1 = b1.ask("Qual ferramenta de alcance Longo e a mais leve, quanto pesa e quanto custa?")
    assert r1.status == "partial", (r1.details, r1.error)            # util, mas incompleta: nao e "ok"
    assert r1.delivery["requirements"]["R3"] == "pending" and "1,0 kg" in r1.answer_text
    b2 = CognitionBrain(store, SmolagentsEngine(ScriptedModel([RESUME])), cfg, max_steps=6)
    r2 = b2.ask("", resume_from=r1.run_file)
    assert r2.status == "ok", (r2.details, r2.error)
    assert r2.resumed_from == r1.run_file and r2.question == r1.question
    assert list(r2.plan["sections_text"]) == ["Comparacao"]          # secao preservada, sem duplicar
    assert r2.answer_text.count("## Comparacao") == 1
    assert [c["tool"] for c in r2.tool_calls] == ["list_tables"]     # nao releu a tabela: evidencia herdada


# ------------------------------------------------------------------ ferramentas e extracao (registros reais)
def fold_text(store, chunk_id):
    """Texto da pagina onde comeca a secao devolvida pelo outline."""
    h = store.chunk(chunk_id)
    return " ".join(x.text for x in store.page(int(chunk_id[1:].split(":c")[0]), h.page))

def test_outline_por_conteudo_e_read_page_sem_paginas(store):
    led = EvidenceLedger()
    tools = {t.name: t.fn for t in build_tools(store, led)}
    pdf = next(d["id"] for d in store.documents() if d["name"].endswith(".pdf"))
    secs = tools["outline"](doc_id=pdf, query="defesa")          # antes: [] (so titulos de secao)
    assert secs and any("Ferramentas de defesa" in fold_text(store, s_["first_chunk"]) for s_ in secs[:1])
    assert tools["outline"](doc_id=pdf)                            # PDF sem secoes (pdfplumber): por pagina
    md = next(d["id"] for d in store.documents() if d["name"] == "memorando_2026.md")
    hits = tools["read_page"](doc_id=md, page=1)                   # antes: [] ("documento vazio")
    assert hits and "420" in hits[0]["text"]


def test_cabecalho_perdido_na_extracao_e_promovido(store, tmp_path):
    df = pd.DataFrame([["Patente", "Capacidades recebidas"], ["10%", "Bussola"], ["20%", "Rota Segura"]],
                      columns=["0", "1"])
    out = promote_header(df)
    assert list(out.columns) == ["Patente", "Capacidades recebidas"] and len(out) == 2
    nums = pd.DataFrame([["1", "2"], ["3", "4"]], columns=["0", "1"])
    assert list(promote_header(nums).columns) == ["0", "1"]          # linha numerica nao vira cabecalho
    # base ja importada no formato antigo (Windows): corrigida na leitura, sem reimportar
    tid = _tid(store, "Progress")
    row = store.db.execute("SELECT csv_path, columns FROM tables_ WHERE id=?", (tid,)).fetchone()
    orig_csv, orig_cols = Path(row["csv_path"]).read_text(encoding="utf-8"), row["columns"]
    try:
        legacy = store.load_table(tid)
        pd.DataFrame([list(legacy.columns)] + legacy.values.tolist(), columns=["0", "1"]).to_csv(
            row["csv_path"], index=False)
        store.db.execute("UPDATE tables_ SET columns=? WHERE id=?", (json.dumps(["0", "1"]), tid))
        info = next(t for t in store.tables() if t["id"] == tid)
        assert info["columns"] == ["Patente", "Capacidades recebidas"] and info["n_rows"] == 5
        assert list(store.load_table(tid)["Patente"])[:2] == ["10%", "20%"]
    finally:
        Path(row["csv_path"]).write_text(orig_csv, encoding="utf-8")
        store.db.execute("UPDATE tables_ SET columns=? WHERE id=?", (orig_cols, tid))


# ------------------------------------------------------------------ pontuacao do benchmark
class _R:
    def __init__(self, answer_text, status="ok", kinds=("documented",), text=None):
        self.answer_text, self.status = answer_text, status
        self.text = text if text is not None else answer_text
        self.answer = Answer.model_validate({"answer": answer_text or "x", "claims": [
            {"text": "c", "kind": k} for k in kinds]})


def test_pontuacao_por_requisitos_na_resposta_entregue():
    from campanario_lab import evaluation

    case = next(c for c in evaluation.load_cases() if c["id"] == "multiplos_requisitos")
    full = evaluation.score(case, _R("O Arco longo: pesa 1,0 kg e custa 45 moedas."))
    assert full["ok"] and full["score"] == 1.0
    # correta, porem incompleta: o peso so aparece no detalhamento -> nao pode ser aprovada
    inc = evaluation.score(case, _R("Arco longo", text="Arco longo\n\n0. [FATO] pesa 1,0 kg, custa 45"))
    assert inc["ok"] is False and inc["requirements"]["peso"] is False and 0 < inc["score"] < 1
    # interrompida no meio: os valores que faltam reprovam
    cut = evaluation.score(case, _R("O Arco longo pesa"))
    assert cut["ok"] is False and cut["requirements"]["custo"] is False
    # correta + afirmacao adicional incorreta (must_not_include)
    c2 = {**case, "must_not_include": ["Besta pesada é a mais leve"]}
    bad = evaluation.score(c2, _R("Arco longo, 1,0 kg, 45 moedas. Besta pesada é a mais leve também."))
    assert bad["ok"] is False and bad["wrong_claims"]
    # valores esperados com tolerancia e formato brasileiro
    cv = {"id": "v", "question": "q", "expected_values": [{"id": "total", "value": 2214.5, "tol": 0.01}]}
    assert evaluation.score(cv, _R("Total: 2.214,50 kWh"))["ok"]
    assert evaluation.score(cv, _R("Total: 2.214,50 kWh", status="partial"))["ok"] is False


def test_web_continuacao_valida_registro_e_diagnostico_de_completude(tmp_path):
    from fastapi.testclient import TestClient

    from campanario_lab.diagnostics import diagnose
    from campanario_lab.web.app import create_app

    c = TestClient(create_app(replace(LabConfig(), data_dir=tmp_path / "lab", ollama_url="http://127.0.0.1:9")))
    assert c.post("/api/ask", json={"question": "", "resume": "../../segredo.json"}).status_code == 404
    d = diagnose({"status": "partial", "text": "x", "steps": [{"code": "a"}] * 3, "tool_calls": [],
                  "plan": {"requirements": [{"id": "R1", "status": "done"}, {"id": "R2", "status": "pending"}]},
                  "delivery": {"issues": ["partes pedidas nao entregues por completo: R2"]}})
    assert d["primary_stage"] == "ferramentas" or any(f["stage"] == "completude" for f in d["findings"])
    assert d["signals"]["requirements"] == {"R1": "done", "R2": "pending"}
