"""Diagnostico de execucoes: em que etapa uma resposta falhou?

Etapas, na ordem do pipeline:
  modelo        - o modelo nao respondeu, ou respondeu fora do formato (codigo nao parseavel)
  contexto      - a janela de contexto encheu: geracao cortada (resposta/codigo truncado)
  ferramentas   - nao usou ferramentas de investigacao (respondeu "de cabeca")
  planejamento  - a investigacao estagnou ou repetiu acoes (mesmas buscas/leituras) sem evidencia nova
  execucao      - o codigo/ferramentas falharam e o agente nao se recuperou (sandbox, excecoes, timeout)
  extracao      - a informacao esperada nao existe na base indexada (PDF/tabela mal extraidos ou ausentes)
  recuperacao   - a informacao existe na base, mas o agente nunca a leu
  compreensao   - o agente leu a informacao, mas a resposta nao a usa corretamente
  verificacao   - o conteudo esta certo, mas a verificacao reprovou/marcou a resposta
  completude    - (sessao 6) a resposta verificada nao entrega todas as partes do pedido (requisitos do plano
                  pendentes/parciais, valores omitidos, valor sem sustentacao no texto, critico da entrega)
  finalizacao   - o modelo nao concluiu sozinho: o motor sintetizou ao fim do orcamento, ou a sintese nao veio
                  no formato verificavel
Quando os sinais nao bastam para apontar uma etapa, a etapa principal e "indeterminada" (nunca um palpite).
Sem gabarito (`expected`), so os sinais de modelo/ferramentas/execucao/verificacao podem ser avaliados;
extracao/recuperacao/compreensao exigem saber o que a resposta deveria conter (benchmark ou casos reais).
E uma ferramenta de diagnostico sobre o registro (heuristica declarada), nao parte da inteligencia.
"""
from __future__ import annotations

import json
import unicodedata
from typing import Any

STAGES = ("modelo", "contexto", "ferramentas", "planejamento", "execucao", "extracao", "recuperacao", "compreensao",
          "verificacao", "completude", "finalizacao")
UNDETERMINED = "indeterminada"
INVESTIGATION_TOOLS = {"search_documents", "read_context", "read_page", "list_tables", "load_table", "list_documents"}
MODEL_ERRORS = ("error in generating model output", "connection", "timed out", "readtimeout", "httpstatuserror")
FORMAT_ERRORS = ("error in code parsing", "regex pattern", "code snippet is invalid", "invalid syntax",
                 "make sure to include code")


def fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", (s or "").lower()) if not unicodedata.combining(c))


def _step_errors(run: dict) -> list[str]:
    return [fold(s.get("error") or "") for s in run.get("steps", []) if s.get("error")]


def diagnose(run: dict[str, Any], expected: list[list[str]] | None = None, store=None) -> dict[str, Any]:
    """run = conteudo do registro JSON de uma execucao. expected = grupos de termos (qualquer um do grupo)."""
    signals: dict[str, Any] = {}
    findings: list[dict] = []
    errors = _step_errors(run)
    status = run.get("status")
    tools = [c.get("tool") for c in run.get("tool_calls", [])]
    rejections = [e for e in run.get("events", []) if e.get("kind") == "check" and not e.get("ok")]
    signals.update(status=status, steps=len(run.get("steps", [])), tool_calls=len(tools),
                   tools_used=sorted(set(tools)), step_errors=len(errors), verification_rejections=len(rejections),
                   blocks=len(run.get("blocks") or []), warnings=len(run.get("warnings") or []))

    def add(stage: str, why: str, severity: str = "falha") -> None:
        findings.append({"stage": stage, "severity": severity, "why": why})

    top_error = fold(run.get("error") or "")
    model_err = [e for e in errors + [top_error] if any(m in e for m in MODEL_ERRORS)]
    fmt_err = [e for e in errors if any(m in e for m in FORMAT_ERRORS)]
    if status == "error" or model_err:
        add("modelo", "modelo indisponivel ou erro de geracao: " + (model_err[0] if model_err else top_error)[:200])
    if fmt_err:
        add("modelo", f"{len(fmt_err)} passo(s) com saida fora do formato de codigo esperado",
            "falha" if len(fmt_err) >= max(2, len(errors)) else "alerta")
    if status != "error" and not (set(tools) & INVESTIGATION_TOOLS):
        add("ferramentas", "nenhuma ferramenta de investigacao foi usada: a resposta nao se apoia na base")
    exec_err = [e for e in errors if e not in fmt_err and not any(m in e for m in MODEL_ERRORS)]
    if exec_err:
        last_failed = bool(run.get("steps")) and bool(run["steps"][-1].get("error"))
        add("execucao", f"{len(exec_err)} erro(s) de codigo/ferramenta"
            + ("; o ultimo passo terminou em erro" if last_failed else "; o agente se recuperou"),
            "falha" if last_failed else "alerta")
    ctx = run.get("context") or {}
    signals.update(finalization=run.get("finalization"), peak_prompt_tokens=ctx.get("peak_prompt_tokens"),
                   context_window=ctx.get("window"), truncated_calls=ctx.get("truncated_calls", 0),
                   compactions=ctx.get("compactions", 0))
    if ctx.get("truncated_calls"):
        add("contexto", f"{ctx['truncated_calls']} chamada(s) do modelo atingiram o limite da janela "
            f"({ctx.get('window')} tokens): a geracao foi cortada")
    calls = run.get("tool_calls", [])
    keys = [(c.get("tool"), json.dumps(c.get("args") or {}, sort_keys=True, ensure_ascii=False)) for c in calls]
    repeated = len(keys) - len(set(keys))
    signals["repeated_tool_calls"] = repeated
    fin = run.get("finalization")
    if fin == "stagnation":
        tail = run.get("steps", [])[-3:]
        by_errors = sum(1 for st in tail if st.get("error")) >= 2   # estagnou porque o codigo falhava
        add("planejamento", "a investigacao ficou varios passos sem evidencia nem resultado novo"
            + (f" ({repeated} chamada(s) de ferramenta repetida(s))" if repeated else "")
            + ("; os ultimos passos terminaram em erro (causa provavel: execucao)" if by_errors else ""),
            "alerta" if by_errors else "falha")
        if by_errors and not any(f["stage"] == "execucao" and f["severity"] == "falha" for f in findings):
            add("execucao", "erros de codigo nos ultimos passos impediram o progresso")
    elif repeated >= 2:
        add("planejamento", f"{repeated} chamada(s) de ferramenta repetida(s) com os mesmos argumentos", "alerta")
    if any("max steps" in e or "maximo de passos" in e for e in errors + [top_error]) or fin == "max_steps":
        add("planejamento", "orcamento de passos esgotado antes de o modelo concluir", "alerta")
    if fin:
        unverifiable = status == "unverified" and "formato" in fold(run.get("text") or "")[:120]
        add("finalizacao", f"o modelo nao concluiu sozinho; o motor sintetizou a resposta (motivo: {fin})"
            + ("; a sintese nao veio no formato verificavel" if unverifiable else ""),
            "falha" if unverifiable else "alerta")
    plan = run.get("plan") or {}
    delivery = run.get("delivery") or {}
    signals.update(planned=bool(plan.get("requirements")), plan_revisions=plan.get("revisions", 0),
                   requirements={r["id"]: r.get("status") for r in plan.get("requirements") or []},
                   delivery_dimensions=delivery.get("dimensions"))
    if status == "partial" or delivery.get("issues"):
        add("completude", "entrega incompleta: " + " | ".join(delivery.get("issues") or ["status parcial"])[:400],
            "falha" if status == "partial" else "alerta")
    # sessao 7: plano e proporcional (pergunta de um fato dispensa); so e sinal quando a resposta nao ficou ok
    if (status not in ("error", "cancelled", "ok") and not plan.get("requirements")
            and run.get("variant", "completo") == "completo" and len(run.get("steps", [])) > 4):
        add("planejamento", "o agente nao registrou o plano da tarefa (requisitos), entao a completude nao pode "
            "ser acompanhada", "alerta")
    if status == "unverified" or rejections:
        add("verificacao", f"{len(rejections)} rejeicao(oes) da verificacao; status final {status}",
            "falha" if status == "unverified" else "alerta")

    if expected:
        answer = fold(run.get("text") or "")
        evidence = fold(" ".join(v.get("text", "") for v in (run.get("evidence") or {}).values()))
        per_group = []
        for group in expected:
            g = [fold(t) for t in group]
            in_answer = any(t in answer for t in g)
            in_evidence = any(t in evidence for t in g)
            in_base = None
            if store is not None:
                in_base = any(store.contains(t) for t in group)
            per_group.append({"terms": group, "in_answer": in_answer, "in_evidence_read": in_evidence,
                              "in_base": in_base})
            if in_answer:
                continue
            if in_evidence:
                add("compreensao", f"'{group[0]}' foi lido pelo agente, mas nao aparece na resposta")
            elif in_base is False:
                add("extracao", f"'{group[0]}' nao existe na base indexada (extracao incompleta, documento ausente "
                    "ou gabarito escrito de outra forma)")
            elif in_base:
                add("recuperacao", f"'{group[0]}' existe na base, mas o agente nunca leu o trecho/tabela que o contem")
            else:   # sem a base nao ha como separar extracao de recuperacao: nao atribuir
                add(UNDETERMINED, f"'{group[0]}' nao foi lido; sem acesso a base para distinguir extracao de "
                    "recuperacao", "alerta")
        signals["expected"] = per_group
        content_ok = all(p["in_answer"] for p in per_group)
        signals["content_ok"] = content_ok
        if content_ok and status == "unverified":
            for f in findings:
                if f["stage"] == "verificacao":
                    f["why"] += " (conteudo correto: verificacao possivelmente rigida demais)"

    failures = [f for f in findings if f["severity"] == "falha"]
    primary = min(failures, key=lambda f: STAGES.index(f["stage"]))["stage"] if failures else None
    if primary is None and expected and not signals.get("content_ok", True):
        primary = UNDETERMINED      # resposta errada sem sinal suficiente: nao atribuir causa
    return {"primary_stage": primary, "findings": findings, "signals": signals,
            "has_ground_truth": bool(expected)}
