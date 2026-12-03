"""Sessao 7 (DETERMINISTICO/SIMULADO): regressoes das falhas reais da sessao 6 (qwen3.5:9b, Windows).

- restricoes como string viravam C1 'u', C2 's', ... (contrato de listas);
- "Arco longo, 1,0 kg" reprovado porque o peso de OUTRA ferramenta (usado so na comparacao) nao estava no texto;
- citacoes de varias linhas de tabela rejeitadas; referencia estruturada a linha (tN:rK);
- final_answer("texto"), sources/basis/coverage em formatos alternativos;
- numeros como texto, `exp = ...` reservado, numpy, ferramenta inexistente;
- plano proporcional, continuacao com pendencias reais, continuacao autonoma limitada;
- versao do codigo em execucao, diagnostico com conversas livres, variante simples (experimento).
Nenhum modelo real e usado: ScriptedModel prova a MECANICA, nao a inteligencia."""
from __future__ import annotations

import io
import json
import sys
import zipfile
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "evals", ROOT / "tests"):
    sys.path.insert(0, str(p))

from campanario_lab.cognition.answer import AnswerCheckError, assess, gate, normalize_answer, review_delivery  # noqa: E402
from campanario_lab.cognition.brain import CognitionBrain, instructions  # noqa: E402
from campanario_lab.cognition.monitor import InvestigationMonitor  # noqa: E402
from campanario_lab.cognition.store import KnowledgeStore  # noqa: E402
from campanario_lab.cognition.task import TaskTracker, as_text_list, build_task_tools  # noqa: E402
from campanario_lab.cognition.tools import EvidenceLedger, build_tools  # noqa: E402
from campanario_lab.engines.smolagents_engine import SmolagentsEngine  # noqa: E402
from campanario_lab.shared.config import LabConfig  # noqa: E402
from campanario_lab.shared.llm import ScriptedModel  # noqa: E402
from campanario_lab.shared.numbers import numeric_columns, to_number  # noqa: E402


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    import make_fixtures

    fx = tmp_path_factory.mktemp("fx7")
    make_fixtures.main(str(fx))
    s = KnowledgeStore(tmp_path_factory.mktemp("db7") / "k.sqlite3")
    for f in sorted(fx.iterdir()):
        s.add_file(f, prefer_docling=False)
    return s


def _ledger_tabela(store):
    led = EvidenceLedger()
    tools = {t.name: t.fn for t in build_tools(store, led)}
    tid = next(t["id"] for t in store.tables() if "Ferramentas" in (t["title"] or ""))
    df = tools["load_table"](table_id=tid)
    return led, tid, df


# ------------------------------------------------------------------ 1. contrato de listas (bug das restricoes)
def test_restricao_em_string_nao_vira_lista_de_caracteres():
    t = TaskTracker()
    t.plan("g", "d", ["identificar a ferramenta", "obter o peso"],
           constraints="usar apenas informacoes do documento manual_expedicao.pdf",          # registro real
           assumptions="ferramenta de defesa = itens da secao de equipamentos")
    cons = [r for r in t.requirements if r.kind == "constraint"]
    assert [c.text for c in cons] == ["usar apenas informacoes do documento manual_expedicao.pdf"]
    assert t.assumptions == ["ferramenta de defesa = itens da secao de equipamentos"]
    assert all(len(r.text) > 2 for r in t.requirements)


@pytest.mark.parametrize("value,expected", [
    (None, []), ("", []), ([], []), ("   ", []),
    ("uma parte", ["uma parte"]),
    ("linha 1\nlinha 2", ["linha 1", "linha 2"]),
    ('["a parte", "b parte"]', ["a parte", "b parte"]),                       # lista serializada como texto
    (["R1: Listar equipamentos", "R2: Definir criterio"], ["Listar equipamentos", "Definir criterio"]),  # real
    ([["x parte", "y parte"], {"text": "z parte"}], ["x parte", "y parte", "z parte"]),
    (["u", "s", "a"], []),                                                     # lixo de 1 caractere
    (["dup", "DUP", "dup"], ["dup"]),
    (42, ["42"]),
])
def test_normalizacao_de_listas_textuais(value, expected):
    assert as_text_list(value) == expected


def test_status_aliases_entrada_invalida_e_revisao_nao_corrompem_o_plano():
    t = TaskTracker()
    with pytest.raises(ValueError):
        t.plan("g", "d", "")                                   # sem requisito: erro claro, estado intacto
    assert not t.planned
    t.plan("g", "d", "nome do item")
    assert t.mark("r1", "Completed")["status"] == "done"       # id minusculo, status alternativo
    assert t.mark("R1", "not found")["status"] == "not_found"
    with pytest.raises(ValueError):
        t.mark("R1", "talvez")
    t.plan("g", "d", ["nome do item", "preco"], constraints=["nome do item"])   # restricao duplicada ignorada
    assert [r.id for r in t.requirements] == ["R1", "R2"] and t.get("R1").status == "not_found"


def test_plano_corrompido_da_sessao_6_e_descartado_ao_continuar():
    old = {"goal": "g", "deliverable": "d", "requirements": [
        {"id": "R1", "text": "comparar", "kind": "requirement", "status": "done"},
        *({"id": f"C{i}", "text": ch, "kind": "constraint", "status": "pending"} for i, ch in enumerate("usar", 1))]}
    t = TaskTracker.from_dict(old)
    assert [r.id for r in t.requirements] == ["R1"]


def test_ferramenta_plan_task_aceita_string_e_lista():
    t = TaskTracker()
    tools = {s.name: s.fn for s in build_task_tools(t)}
    tools["plan_task"](goal="g", deliverable="d", requirements="parte unica", constraints="so o documento X",
                       assumptions=None, scale="SHORT")
    assert [r.text for r in t.requirements] == ["parte unica", "so o documento X"] and t.scale == "short"


# ------------------------------------------------------------------ 2. completude: fundamentacao != entrega
def test_valor_usado_so_para_comparar_nao_precisa_estar_na_resposta(store):
    led, tid, _ = _ledger_tabela(store)
    t = TaskTracker()
    t.plan("mais leve de alcance Longo", "fato", ["nome", "peso"], constraints="usar apenas o manual")
    raw = {"answer": "Arco longo, 1,0 kg.", "claims": [
        {"text": "Arco longo pesa 1,0 kg", "kind": "documented", "sources": [tid], "quote": "Arco longo | 1,0"},
        {"text": "Besta pesada pesa 5,5 kg", "kind": "documented", "sources": [tid], "quote": "Besta pesada | 5,5"}],
        "coverage": [{"requirement": "R1", "status": "done", "claims": [0]},
                     {"requirement": "R2", "status": "done", "claims": [0, 1]}]}
    q = "Entre as ferramentas de alcance Longo, qual e a mais leve e quanto pesa?"
    ans, blocks, _ = assess(raw, led, ["x"], q, t)
    assert not blocks                                           # restricao nao marcada nao bloqueia
    d = review_delivery(ans, led, ["x"], q, t, ans.answer)
    assert d["complete"], d["issues"]
    assert d["dimensions"]["restricoes"] == "nao_confirmadas" and not d["alerts"]


def test_restricao_declarada_nao_atendida_reprova_e_calculo_pedido_e_requisito(store):
    led, tid, _ = _ledger_tabela(store)
    t = TaskTracker()
    t.plan("maior dano medio", "fato + calculo", ["arma de maior dano medio", "apresentar o calculo"],
           constraints=["so armas da tabela"])
    raw = {"answer": "Besta pesada.", "claims": [
        {"text": "Besta pesada | 1d12+1", "kind": "documented", "sources": [tid], "quote": "Besta pesada | 1d12+1"}],
        "coverage": [{"requirement": "R1", "status": "done", "claims": [0]},
                     {"requirement": "R2", "status": "pending"}, {"requirement": "C1", "status": "partial"}]}
    ans, blocks, _ = assess(raw, led, ["x"], "q", t)
    d = review_delivery(ans, led, ["x"], "q", t, ans.answer)
    assert not d["complete"] and d["dimensions"]["completude"] == "parcial"
    assert d["dimensions"]["restricoes"] == "parcial" and any("R2" in i for i in d["issues"])


def test_requisito_silencioso_e_cobrado_uma_vez_depois_vira_alerta(store):
    led, tid, _ = _ledger_tabela(store)
    t = TaskTracker()
    t.plan("g", "d", ["nome", "peso"])
    raw = {"answer": "Arco longo, 1,0 kg", "claims": [
        {"text": "Arco longo pesa 1,0 kg", "kind": "documented", "sources": [tid], "quote": "Arco longo | 1,0"}]}
    with pytest.raises(AnswerCheckError, match="requisitos do seu plano"):
        gate(raw, led, ["x"], "q", t)
    _, blocks, warns = assess(raw, led, ["x"], "q", t)          # 2a vez: nao trava a resposta
    assert not blocks and any("sem declaracao" in w for w in warns)


# ------------------------------------------------------------------ 3. evidencia tabular estruturada
def test_citacao_de_varias_linhas_e_referencia_de_linha(store):
    led, tid, df = _ledger_tabela(store)
    i_arco = int(df.index[df["Ferramenta"] == "Arco longo"][0])
    multi = "Arco longo | 1d8+2 | Longo | 1,0 | 45\nBesta pesada | 1d12+1 | Longo | 5,5 | 60"   # registro real
    ok = [{"text": "Arco longo 1,0 kg; Besta 5,5 kg", "kind": "documented", "sources": [tid], "quote": multi},
          {"text": "Arco longo pesa 1,0 kg e custa 45", "kind": "documented", "sources": [f"{tid}:r{i_arco}"]}]
    _, blocks, _ = assess({"answer": "a", "claims": ok}, led, ["x"])
    assert not blocks, blocks
    header = "Ferramenta | Dano | Alcance | Peso (kg) | Custo (moedas)\nArco longo | 1d8+2 | Longo | 1,0 | 45"
    _, blocks, _ = assess({"answer": "a", "claims": [
        {"text": "x", "kind": "documented", "sources": [tid], "quote": header}]}, led, ["x"])
    assert not blocks                                           # cabecalho conta como linha
    bad = [{"text": "Arco longo custa 60", "kind": "documented", "sources": [f"{tid}:r{i_arco}"]},     # valor errado
           {"text": "x", "kind": "documented", "sources": [f"{tid}:r999"]},                         # linha inexistente
           {"text": "x", "kind": "documented", "sources": [tid], "quote": "Arco longo | 5,5"}]        # linhas misturadas
    _, blocks, _ = assess({"answer": "a", "claims": bad}, led, ["x"])
    assert len(blocks) == 3 and "linha inexistente" in " ".join(blocks)


# ------------------------------------------------------------------ 4. contrato do final_answer
def test_final_answer_em_formatos_alternativos(store):
    led, tid, _ = _ledger_tabela(store)
    with pytest.raises(AnswerCheckError, match="Formato minimo"):
        gate("Besta pesada", led, ["x"])                        # registro real: string solta
    raw = json.dumps({"answer": "Arco longo, 1,0 kg", "claims": {"text": "Arco longo pesa 1,0 kg",
                      "kind": "Documented", "sources": tid, "quote": "Arco longo | 1,0", "basis": "1"},
                      "gaps": "custo nao verificado", "coverage": {"r1": "complete"}})
    ans, blocks, warns = assess(raw, led, ["x"])
    assert not blocks and ans.claims[0].kind == "documented" and ans.claims[0].sources == [tid]
    assert ans.gaps == ["custo nao verificado"] and ans.coverage[0].requirement == "R1"
    assert ans.coverage[0].status == "done" and ans.claims[0].basis == []        # basis de si mesma: ignorada
    n = normalize_answer({"answer": "a", "claims": ["texto solto"]})
    with pytest.raises(AnswerCheckError, match="tipo invalido"):
        gate(n, led, ["x"])


# ------------------------------------------------------------------ 5. numeros e execucao
def test_normalizacao_numerica_preserva_original(store):
    assert [to_number(x) for x in ("1.234,50", "1,0", "R$ 350", "12%", "n/d", "1d8+2", "-3,5")] == \
        [1234.5, 1.0, 350.0, 12.0, None, None, -3.5]
    led, tid, df = _ledger_tabela(store)
    assert df["Peso (kg)"].dtype.kind == "f" and df["Custo (moedas)"].dtype.kind in "iu"
    assert df["Dano"].dtype.kind not in "iuf"                   # coluna mista fica como texto
    assert "| 1,0 |" in led.texts[tid]                          # o original continua citavel
    vendas = pd.DataFrame({"regiao": ["Norte", "Sul"], "total": ["1.234,50", "R$ 99,90"], "q": ["140", "n/d"]})
    out = numeric_columns(vendas)
    assert out["total"].dtype.kind not in "iuf" and out["q"].dtype.kind not in "iuf"   # moeda/ausente: nao adivinha
    assert numeric_columns(pd.DataFrame({"v": ["1.234,50", "2,25"]}))["v"].tolist() == [1234.5, 2.25]


def test_executor_nomes_reservados_auxiliares_e_dicas_acionaveis():
    from campanario_lab.engines.smolagents_engine import AUTHORIZED_IMPORTS
    from campanario_lab.sandbox.executor import SandboxError, SubprocessExecutor

    ex = SubprocessExecutor(AUTHORIZED_IMPORTS, timeout_seconds=30)
    ex.send_tools({})
    try:
        out = ex("exp = to_number('1,5') * 2\nprint(exp, to_number('n/d'))")      # registro real: 'exp'
        assert "3.0 None" in out.logs
        with pytest.raises(SandboxError, match="statistics"):
            ex("import numpy as np")
        with pytest.raises(SandboxError, match="Ferramentas disponiveis"):
            ex("visit_webpage('https://example.com')")
        with pytest.raises(SandboxError, match="to_number"):
            ex("x = '140' - '130'")
        with pytest.raises(SandboxError, match="LISTA"):
            ex("r = [{'a': 1}]\nr.get('a')")
    finally:
        ex.cleanup()


# ------------------------------------------------------------------ 6. planejamento proporcional
def test_monitor_nao_exige_plano_em_pergunta_simples():
    led, t = EvidenceLedger(), TaskTracker()
    m = InvestigationMonitor(led, soft_steps=12, hard_steps=16, tracker=t, extra_steps=4)
    notes = []
    for step in range(1, 5):
        led.record(f"d1:c{step}", "t")
        notes.append(m.after_step({"step": step, "observations": f"o{step}"}).note or "")
    assert all("plan_task" not in n for n in notes[:3]) and "plan_task" in notes[3]
    assert "PLANO (proporcional)" in instructions(True) and "plan_task" not in instructions(False)
    assert "coverage" not in instructions(False)


# ------------------------------------------------------------------ 7. continuacao com pendencias reais
PLAN = """Thought: varias partes: registro o plano junto da primeira ferramenta.
<code>
plan_task(goal="ferramenta mais leve de alcance Longo", deliverable="fato curto com valores",
          requirements=["nome", "peso", "custo"], constraints="usar apenas o manual")
alvo = [t for t in list_tables() if 'Ferramentas' in (t['title'] or '')][0]
df = load_table(alvo['id'])
longo = df[df['Alcance'] == 'Longo']
print(longo[['Ferramenta', 'Peso (kg)']])
mark_requirement("R1", "done", evidence=[alvo['id']])
mark_requirement("R2", "done", evidence=[alvo['id']])
</code>"""
FINAL_PARTIAL = """Thought: falta o custo.
<code>
final_answer({"answer": "O Arco longo e a mais leve, com 1,0 kg.",
  "claims": [{"text": "Arco longo pesa 1,0 kg", "kind": "documented", "sources": [alvo['id']],
              "quote": "Arco longo | 1,0"}],
  "gaps": ["custo nao conferido"],
  "coverage": [{"requirement": "R1", "status": "done", "claims": [0]},
               {"requirement": "R2", "status": "done", "claims": [0]}, {"requirement": "R3", "status": "pending"}]})
</code>"""
RESUME = """Thought: so o custo.
<code>
tid = [t for t in list_tables() if 'Ferramentas' in (t['title'] or '')][0]['id']
mark_requirement("R3", "done", evidence=[tid])
final_answer({"answer": "O Arco longo e a mais leve: 1,0 kg e 45 moedas.",
  "claims": [{"text": "Arco longo pesa 1,0 kg e custa 45", "kind": "documented", "sources": [tid + ":r2"]}],
  "coverage": [{"requirement": "R1", "status": "done", "claims": [0]},
               {"requirement": "R2", "status": "done", "claims": [0]}, {"requirement": "R3", "status": "done", "claims": [0]}]})
</code>"""


def test_continuacao_autonoma_resolve_pendencia_real_sem_ciclo(store, tmp_path):
    cfg = LabConfig(data_dir=tmp_path)
    model = ScriptedModel([PLAN, FINAL_PARTIAL, RESUME])
    brain = CognitionBrain(store, SmolagentsEngine(model), cfg, max_steps=6, auto_continue=2)
    res = brain.ask("Entre as ferramentas de alcance Longo, qual e a mais leve, quanto pesa e quanto custa?")
    assert res.status == "ok", (res.details, res.error)
    assert res.resumed_from and "45" in res.answer_text
    first = json.loads(Path(res.resumed_from).read_text(encoding="utf-8"))
    assert first["status"] == "partial" and first["variant"] == "completo" and first["version"]["code_hash"]
    task = CognitionBrain._continuation(first, TaskTracker.from_dict(first["plan"]), EvidenceLedger())
    assert "PENDENCIAS REAIS" in task and "R3: custo" in task and "C1" not in task.split("PENDENCIAS REAIS")[1][:40]
    assert "Afirmacoes ja verificadas" in task


def test_continuacao_autonoma_sem_melhora_mantem_a_anterior(store, tmp_path):
    cfg = LabConfig(data_dir=tmp_path)
    brain = CognitionBrain(store, SmolagentsEngine(ScriptedModel([PLAN, FINAL_PARTIAL])), cfg, max_steps=6,
                           auto_continue=3)
    res = brain.ask("Entre as ferramentas de alcance Longo, qual e a mais leve, quanto pesa e quanto custa?")
    assert res.status == "partial" and not res.resumed_from     # 2a rodada falhou (sem roteiro): fica a 1a
    assert any("sem melhora" in w for w in res.warnings)
    assert len(list((tmp_path / "runs").glob("*.json"))) == 2   # uma tentativa so, nao um ciclo


# ------------------------------------------------------------------ 8. versao, diagnostico e experimento
def test_versao_do_codigo_e_diagnostico_com_conversas(tmp_path, store):
    from fastapi.testclient import TestClient

    from campanario_lab.shared.version import code_hash, version_info
    from campanario_lab.web.app import create_app

    v = version_info()
    assert v["release"].startswith("sessao-7") and len(code_hash()) == 10
    cfg = replace(LabConfig(), data_dir=tmp_path / "lab", ollama_url="http://127.0.0.1:9")
    brain = CognitionBrain(store, SmolagentsEngine(ScriptedModel([PLAN, FINAL_PARTIAL])), cfg, max_steps=6)
    brain.ask("Qual a mais leve, quanto pesa e quanto custa?")
    c = TestClient(create_app(cfg))
    assert c.get("/api/health").json()["version"]["code_hash"] == v["code_hash"]
    z = zipfile.ZipFile(io.BytesIO(c.get("/api/diagnostics.zip").content))
    conv = z.read("conversas.md").decode("utf-8")
    assert "Qual a mais leve" in conv and "**Plano:**" in conv and "R3 [pending] custo" in conv
    assert any(n.startswith("runs/") for n in z.namelist())


def test_experimento_variante_simples_no_benchmark(tmp_path, store):
    from campanario_lab import evaluation

    SIMPLE = """Thought: direto.
<code>
alvo = [t for t in list_tables() if 'Ferramentas' in (t['title'] or '')][0]
df = load_table(alvo['id'])
print(df[df['Alcance'] == 'Longo'][['Ferramenta', 'Peso (kg)', 'Custo (moedas)']])
final_answer({"answer": "O Arco longo e a mais leve: 1,0 kg, 45 moedas.",
  "claims": [{"text": "Arco longo pesa 1,0 kg e custa 45", "kind": "documented", "sources": [alvo['id'] + ":r2"]}]})
</code>"""
    seen = []

    def factory(cfg, st, model, critic):
        b = CognitionBrain(st, SmolagentsEngine(ScriptedModel([SIMPLE])), cfg, max_steps=4)
        seen.append(b)
        return b

    cases = evaluation.load_cases(None, ["multiplos_requisitos"])
    res = evaluation.run(replace(LabConfig(), data_dir=tmp_path), ["m"], cases, brain_factory=factory,
                         variants=["completo", "simples"])
    assert [r["model"] for r in res["rows"]] == ["m", "m [simples]"]
    assert [b.task_tools for b in seen] == [True, False]
    assert all(r["ok"] for r in res["rows"]), [(r["model"], r["checks"], r["missing"]) for r in res["rows"]]
    assert {s["model"] for s in res["summary"]} == {"m", "m [simples]"}
