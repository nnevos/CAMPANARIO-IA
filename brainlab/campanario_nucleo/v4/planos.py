"""Execucao de planos aprovados (M17-E3).

O v3 tinha planos (cognicao.py) com aprovacao da pessoa, etapas, dependencias e revisoes, mas nenhum motor os
executava: dependia do modelo chamar ferramentas. Aqui o SISTEMA conduz:
- so plano aprovado pela pessoa (ou ja em execucao) roda;
- a proxima etapa vem de `progresso` (dependencias satisfeitas), nunca da escolha livre do modelo;
- cada etapa e um turno normal do motor v4 (compreensao, evidencia, verificacao), com a mensagem de origem gravada
  como do sistema (autor `sistema`), nunca como se fosse da pessoa;
- conclusao exige evidencia: resposta entregue e conferencia sem problemas -> `concluida` com a evidencia (id da
  resposta e fontes); senao -> `bloqueada` com os problemas, e a execucao para;
- limite de etapas por chamada; cancelavel; retomavel (o estado esta no banco: chamar de novo continua).
"""
from __future__ import annotations


class ExecutorDePlanos:
    def __init__(self, camp):
        self.camp = camp

    def executar(self, plid: int, conv_id: int, emit=lambda *a: None, max_etapas: int = 3) -> dict:
        cog = self.camp.cognicao
        p = cog.plano(plid)
        if not p:
            raise KeyError(plid)
        if p["estado"] not in ("aprovado", "em_execucao"):
            raise ValueError("so um plano aprovado pela pessoa pode ser executado")
        if p["estado"] == "aprovado":
            cog.mudar_plano(plid, "em_execucao", "sistema", "execucao iniciada")
        feitas = []
        cancel = self.camp.cancels.get(conv_id)
        for _ in range(max(1, min(int(max_etapas), 10))):
            if cancel is not None and cancel.is_set():
                break
            prog = cog.progresso(plid)
            prontas = [e for e in prog["prontas"] if e["estado"] in ("pendente", "em_andamento")]
            if not prontas:
                if prog["total"] and prog["concluidas"] == prog["total"]:
                    cog.mudar_plano(plid, "concluido", "sistema", "todas as etapas concluidas com evidencia")
                break
            e = prontas[0]
            if e.get("tarefa"):
                feitas.append({"etapa": e["id"], "estado": "ligada a tarefa", "nota": "a pessoa conclui tarefas"})
                break
            cog.etapa(e["id"], "em_andamento", "sistema", "execucao pelo motor")
            texto = (f"[Plano «{p['titulo']}»] Execute a etapa: {e['titulo']}."
                     + (f" Criterio de conclusao: {e['criterio']}." if e.get("criterio") else "")
                     + (f" Objetivo do plano: {p['objetivo']}." if p.get("objetivo") else ""))
            try:
                out = self.camp.motor_v4.send(conv_id, texto, emit, origem="plano")
            except Exception as exc:  # noqa: BLE001 - falha vira etapa bloqueada com o motivo, nunca some
                cog.etapa(e["id"], "bloqueada", "sistema", f"falha na execucao: {exc}"[:500])
                feitas.append({"etapa": e["id"], "estado": "bloqueada", "erro": str(exc)[:300]})
                break
            v4 = (out.get("meta") or {}).get("v4") or {}
            probs = [x["tipo"] for x in (v4.get("verificacao") or {}).get("problemas", [])]
            graves = [x for x in probs if x != "evidencia_vazia"]   # etapa sem documento nao e etapa com erro
            if out.get("content", "").strip() and out.get("meta", {}).get("status") == "ok" and not graves:
                fontes = ", ".join((v4.get("verificacao") or {}).get("citados") or []) or "sem fontes documentais"
                cog.etapa(e["id"], "concluida", "sistema", f"resposta #{out['id']}; fontes: {fontes}")
                feitas.append({"etapa": e["id"], "estado": "concluida", "mensagem": out["id"]})
            else:
                motivo = f"resposta #{out.get('id')} com conferencia pendente: {', '.join(probs) or 'resposta vazia'}"
                cog.etapa(e["id"], "bloqueada", "sistema", motivo)
                feitas.append({"etapa": e["id"], "estado": "bloqueada", "problemas": probs})
                break
        return {"plano": cog.plano(plid), "etapas": feitas, "progresso": cog.progresso(plid)}
