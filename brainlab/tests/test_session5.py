"""Sessao 5 (DETERMINISTICO/SIMULADO): gerenciamento de contexto, monitor da investigacao, sintese final
estruturada, evidencia tabular, critico, executor, porta ocupada. Nenhum modelo real e usado: estes testes
provam a MECANICA, nao a inteligencia."""
from __future__ import annotations

import json
import sys
import threading
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "evals", ROOT / "tests"):
    sys.path.insert(0, str(p))

from smolagents.models import ChatMessage, MessageRole, Model  # noqa: E402
from smolagents.monitoring import TokenUsage  # noqa: E402

from campanario_lab.cognition.answer import AnswerCheckError, gate  # noqa: E402
from campanario_lab.cognition.brain import CognitionBrain  # noqa: E402
from campanario_lab.cognition.monitor import InvestigationMonitor  # noqa: E402
from campanario_lab.cognition.store import KnowledgeStore  # noqa: E402
from campanario_lab.cognition.tools import build_tools  # noqa: E402
from campanario_lab.core.evidence import EvidenceLedger  # noqa: E402
from campanario_lab.engines.smolagents_engine import SmolagentsEngine, _ObservedModel  # noqa: E402
from campanario_lab.shared.config import LabConfig  # noqa: E402
from campanario_lab.shared.llm import ScriptedModel  # noqa: E402


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    import make_fixtures

    fx = tmp_path_factory.mktemp("fx5")
    make_fixtures.main(str(fx))
    s = KnowledgeStore(tmp_path_factory.mktemp("db5") / "k.sqlite3")
    for f in sorted(fx.iterdir()):
        s.add_file(f, prefer_docling=False)
    return s


def _msg(role, text):
    return ChatMessage(role=role, content=[{"type": "text", "text": text}])


# ------------------------------------------------------------------ contexto
class _Echo(Model):
    """Modelo falso que relata quantos 'tokens' recebeu (1 token = 4 caracteres)."""

    def __init__(self):
        super().__init__(model_id="eco")
        self.num_ctx = 4000
        self.seen = []

    def generate(self, messages, **kw):
        chars = sum(len(m.content[0]["text"]) for m in messages)
        self.seen.append(messages)
        return ChatMessage(role=MessageRole.ASSISTANT, content="ok",
                           token_usage=TokenUsage(input_tokens=chars // 4, output_tokens=5))


def test_ajuste_de_contexto_compacta_observacoes_antigas_e_preserva_recentes():
    inner = _Echo()
    m = _ObservedModel(inner, None, None)
    big = "linha d1:c7 relevante " + "x" * 6000
    msgs = [_msg(MessageRole.SYSTEM, "INSTRUCOES " * 50)]
    for i in range(6):
        msgs += [_msg(MessageRole.ASSISTANT, f"Thought {i}\n<code>print({i})</code>"),
                 _msg(MessageRole.TOOL_RESPONSE, f"Observation {i}: " + big)]
    m.generate(msgs)
    sent = inner.seen[-1]
    total = sum(len(x.content[0]["text"]) for x in sent)
    assert total / m.chars_per_token <= 4000 - m.reserve           # cabe na janela com reserva para a resposta
    assert sent[0].content[0]["text"] == msgs[0].content[0]["text"]  # instrucoes intactas
    assert "compactada" in sent[2].content[0]["text"] and "d1:c7" in sent[2].content[0]["text"]  # id preservado
    assert m.report()["compactions"] > 0 and m.report()["per_call"]


def test_truncamento_na_janela_e_registrado():
    class Full(_Echo):
        def generate(self, messages, **kw):
            return ChatMessage(role=MessageRole.ASSISTANT, content="ok",
                               token_usage=TokenUsage(input_tokens=3990, output_tokens=10))
    m = _ObservedModel(Full(), None, None)
    m.generate([_msg(MessageRole.USER, "oi")])
    assert m.report()["truncated_calls"] == 1 and m.report()["peak_prompt_tokens"] == 3990


# ------------------------------------------------------------------ ferramentas compactas
def test_ferramentas_nao_repetem_trechos_ja_vistos_e_resumem_tabelas(store):
    led = EvidenceLedger()
    tools = {t.name: t.fn for t in build_tools(store, led)}
    a = tools["search_documents"]("Besta pesada dano")
    b = tools["search_documents"]("Besta pesada dano")
    assert all("already_seen" not in x for x in a) and all(x.get("already_seen") or x.get("table_id") for x in b)
    assert all(len(led.texts[x["chunk_id"]]) >= len(x["text"]) for x in b)     # ledger guarda o texto completo
    tab = [x for x in a + b if x.get("table_id")]
    assert tab and "load_table" in tab[0]["text"]
    docs = tools["list_documents"]()
    assert "stats" not in docs[0]                                               # sem metadados de importacao
    out = tools["outline"]()
    assert out and {"section", "page", "first_chunk"} <= set(out[0])


# ------------------------------------------------------------------ verificacao tabular
def test_quote_tabular_por_celulas_da_mesma_linha(store):
    led = EvidenceLedger()
    tools = {t.name: t.fn for t in build_tools(store, led)}
    tid = next(t["id"] for t in tools["list_tables"]() if "Ferramentas" in (t["title"] or ""))
    tools["load_table"](tid)
    ok = {"answer": "x", "claims": [{"text": "Besta pesada causa 1d12+1", "kind": "documented",
                                     "sources": [tid], "quote": "Besta pesada | 1d12+1"}]}
    gate(ok, led, [])
    ok["claims"][0]["quote"] = "Besta pesada 1d12+1"
    gate(ok, led, [])
    bad = {"answer": "x", "claims": [{"text": "Besta pesada causa 1d4", "kind": "documented",
                                      "sources": [tid], "quote": "Besta pesada | 1d4"}]}   # valor de outra linha
    with pytest.raises(AnswerCheckError, match="linhas da tabela"):
        gate(bad, led, [])


# ------------------------------------------------------------------ monitor
def test_monitor_estagnacao_repeticao_erros_e_orcamento():
    led = EvidenceLedger()
    mon = InvestigationMonitor(led, soft_steps=4, hard_steps=6)
    led.record("d1:c1", "texto")
    led.log("search_documents", {"query": "arma forte"}, 1)
    assert mon.after_step({"step": 1, "observations": "a"}).note is None
    led.log("search_documents", {"query": "forte arma"}, 0)
    adv = mon.after_step({"step": 2, "observations": "a"})                 # sem progresso, consulta repetida
    assert "repete" in adv.note and "nao retornou" in adv.note and not adv.finalize
    adv = mon.after_step({"step": 3, "error": "InterpreterError: The variable `alvo` is not defined.",
                          "variables": ["df"]})
    assert "df" in adv.note and "orcamento" in adv.note.lower()
    assert mon.after_step({"step": 4, "observations": "a"}).finalize       # 3 passos sem progresso
    # progresso no limite base -> extensao; sem progresso -> sintese
    led2 = EvidenceLedger()
    m2 = InvestigationMonitor(led2, soft_steps=2, hard_steps=4)
    led2.record("a", "x")
    m2.after_step({"step": 1, "observations": "1"})
    led2.record("b", "y")
    adv = m2.after_step({"step": 2, "observations": "2"})
    assert not adv.finalize and "extensao" in adv.note
    adv = m2.after_step({"step": 3, "observations": "2"})
    assert adv.finalize and adv.reason == "max_steps"
    assert m2.after_step({"step": 1, "prompt_tokens": 950, "context_window": 1000}).reason == "context"
    assert "a |" in m2.working_memory() or "- a" in m2.working_memory()


# ------------------------------------------------------------------ sintese final estruturada
LOOP = """Thought: procuro de novo.
<code>
r = search_documents("Besta pesada")
print(len(r))
</code>"""
FINAL = """<code>
ids = [c for c in ["{cid}"]]
final_answer({{"answer": "Parcial: a Besta pesada aparece na tabela de ferramentas.",
  "claims": [{{"text": "Besta pesada aparece no documento", "kind": "documented", "sources": ids,
              "quote": "Besta pesada"}},
             {{"text": "Nao determinei o dano medio de todas as ferramentas", "kind": "unknown"}}],
  "gaps": ["comparacao completa nao realizada"]}})
</code>"""


def test_estagnacao_gera_sintese_estruturada_e_verificada(store, tmp_path):
    hit = store.search("Besta pesada", k=1)[0].chunk_id
    model = ScriptedModel([LOOP] * 5 + [FINAL.format(cid=hit)])
    brain = CognitionBrain(store, SmolagentsEngine(model), LabConfig(data_dir=tmp_path), max_steps=8,
                           extra_steps=0)
    events = []
    res = brain.ask("qual a ferramenta mais forte?", on_event=events.append)
    assert res.finalization == "stagnation", (res.finalization, res.text)
    assert res.status == "ok" and res.answer and "NÃO VERIFICADO" not in res.text
    assert res.answer_text.startswith("Parcial") and "[DESCONHECIDO]" in res.details
    assert any("sintetizada" in w for w in res.warnings)
    assert any(e.kind == "monitor" for e in events) and any(e.kind == "finalize" for e in events)
    assert res.context["calls"] == len(model.calls) and res.context["window"] is None
    run = json.loads(Path(res.run_file).read_text(encoding="utf-8"))
    assert run["finalization"] == "stagnation" and "per_call" in run["context"]


def test_limite_de_passos_nao_produz_texto_livre(store, tmp_path):
    hit = store.search("Besta pesada", k=1)[0].chunk_id
    steps = [LOOP] + [LOOP.replace("Besta pesada", f"Besta pesada termo{i}") for i in range(2)]
    model = ScriptedModel(steps + [FINAL.format(cid=hit)])
    brain = CognitionBrain(store, SmolagentsEngine(model), LabConfig(data_dir=tmp_path), max_steps=3,
                           extra_steps=0)
    res = brain.ask("pergunta qualquer")
    assert res.finalization in ("max_steps", "stagnation") and res.status == "ok", res.text


def test_sintese_sem_modelo_e_marcada_nao_inventada(store, tmp_path):
    model = ScriptedModel([LOOP] * 3)     # roteiro acaba: a sintese nao consegue gerar
    brain = CognitionBrain(store, SmolagentsEngine(model), LabConfig(data_dir=tmp_path), max_steps=3,
                           extra_steps=0)
    res = brain.ask("pergunta qualquer")
    assert res.status in ("unverified", "error") and res.answer is None


# ------------------------------------------------------------------ executor
def test_executor_limita_saida_mostrada_mas_verifica_com_saida_completa():
    from campanario_lab.engines.smolagents_engine import AUTHORIZED_IMPORTS
    from campanario_lab.sandbox.executor import SandboxError, SubprocessExecutor

    ex = SubprocessExecutor(AUTHORIZED_IMPORTS, max_output_chars=500)
    ex.send_tools({})
    try:
        out = ex("for i in range(400):\n    print('valor', i)\nprint('FIM', 12345)")
        assert len(out.logs) < 900 and "truncada" in out.logs and "12345" in out.logs
        assert "valor 200" in ex.history[-1]                         # historico completo para a verificacao
        with pytest.raises(SandboxError, match="sintaxe"):
            ex("x = soma(1,")
        ex("a = 1\nb = 2")
        with pytest.raises(SandboxError, match="Variaveis existentes agora: a, b"):
            ex("print(c)")
    finally:
        ex.cleanup()


# ------------------------------------------------------------------ critico e porta
def test_critico_nunca_mostra_none(store):
    from campanario_lab.cognition.answer import Answer, render
    from campanario_lab.cognition.critic import review

    class Odd(Model):
        def generate(self, messages, **kw):
            return ChatMessage(role=MessageRole.ASSISTANT, content='{"reviews": [{"index": 0, "why": "x"}]}')
    ans = Answer.model_validate({"answer": "a", "claims": [{"text": "t", "kind": "hypothesis"}]})
    r = review(Odd(model_id="o"), ans, EvidenceLedger(), [])
    assert r[0]["verdict"] == "sem_veredito"
    assert "None" not in render(ans, EvidenceLedger(), critic=r)


def test_porta_ocupada_identifica_instancia_e_nao_encerra_outro_programa(tmp_path):
    import socket
    import time

    import uvicorn

    from campanario_lab.cli import choose_port, port_state
    from campanario_lab.web.app import create_app

    other = socket.socket()
    other.bind(("127.0.0.1", 0))
    other.listen()
    busy = other.getsockname()[1]
    assert port_state("127.0.0.1", busy) == "other"
    port, st = choose_port("127.0.0.1", busy, tries=5)
    assert st == "free" and port != busy
    other.close()

    cfg = replace(LabConfig(), data_dir=tmp_path / "lab", ollama_url="http://127.0.0.1:9")
    srv = uvicorn.Server(uvicorn.Config(create_app(cfg), host="127.0.0.1", port=port, log_level="error"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    try:
        assert choose_port("127.0.0.1", port) == (port, "brainlab")
    finally:
        srv.should_exit = True
        th.join(5)
