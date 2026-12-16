"""Estado factual das operacoes de uma conversa (M17, §36.3).

Fonte de verdade: as tabelas do executor (`exec_aprovacoes`, `exec_eventos`, `exec_tarefas`). O texto de cada estado e
escrito AQUI, de forma deterministica, e mostrado a pessoa pelo sistema (quadro proprio na interface), separado do
texto do habitante. O modelo nunca decide nem descreve o estado: a compreensao so diz SE a mensagem e sobre as
operacoes da conversa (campo booleano), e o resto e consulta ao banco.

Estados: pendente | recusada | expirada | em_andamento | pausada | falhou | concluida | concluida_sem_conferencia |
cancelada | desconhecido.
"""
from __future__ import annotations

import json

# argumentos que dizem QUAL e o alvo da operacao, na ordem de preferencia (nomes dos parametros do proprio registro)
_ALVO = ("caminho", "destino", "arquivo", "nome", "programa", "busca", "titulo", "canal", "comando", "acao", "alvo",
         "url", "consulta")


def _alvo(args: dict) -> str:
    args = {k: v for k, v in (args or {}).items() if not str(k).startswith("_") and v not in (None, "")}
    for k in _ALVO:
        if k in args:
            return str(args[k])[:70]
    return next((str(v)[:70] for v in args.values()), "")


def _desc(operacao: str, args: dict) -> str:
    alvo = _alvo(args)
    return f"{operacao} {alvo}".strip()


def _j(txt) -> dict:
    try:
        d = json.loads(txt) if isinstance(txt, str) else (txt or {})
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def texto(op: dict) -> str:
    """Frase factual de um estado. Nada aqui vem do modelo."""
    d, e, x = op["desc"], op["estado"], (op.get("detalhe") or "").strip()
    return {
        "pendente": f"«{d}» está esperando a sua aprovação (botões Aprovar/Recusar). Ainda não foi feita: o alvo "
                    "continua exatamente como estava.",
        "recusada": f"«{d}» foi recusada. Não foi executada: o alvo continua como estava.",
        "expirada": f"A aprovação de «{d}» expirou. Não foi executada: o alvo continua como estava.",
        "em_andamento": f"«{d}» está em andamento{': ' + x if x else ''}.",
        "pausada": f"«{d}» está pausada{': ' + x if x else ''}.",
        "falhou": f"«{d}» falhou: {x or 'sem detalhe registrado'}.",
        "concluida": f"«{d}» foi feita e conferida{': ' + x if x else ''}.",
        "concluida_sem_conferencia": f"«{d}» foi executada, mas o resultado não foi conferido{': ' + x if x else ''}.",
        "cancelada": f"«{d}» foi cancelada{': ' + x if x else ''}.",
        "desconhecido": f"Não é possível confirmar o estado de «{d}»{': ' + x if x else ''}.",
    }.get(e, f"Não é possível confirmar o estado de «{d}».")


def operacoes(db, conv_id: int, limite: int = 3) -> list[dict]:
    """As operacoes mais recentes desta conversa que tiveram (ou pedem) efeito, com o estado REAL. Leituras (nivel 0)
    ficam de fora: nao mudam nada e encheriam a lista."""
    ops: list[dict] = []
    # 1. operacoes que passaram por aprovacao: o pedido e o registro de cada uma
    for a in db.execute("SELECT * FROM exec_aprovacoes WHERE conv_id=? AND tarefa IS NULL ORDER BY id DESC LIMIT 10",
                        (conv_id,)).fetchall():
        a = dict(a)
        args = _j(a.get("args"))
        res = _j(a.get("resultado")) if a.get("resultado") else None
        est = {"pendente": "pendente", "negada": "recusada", "expirada": "expirada"}.get(a["estado"])
        det = ""
        if est is None:                                  # aprovada / usada: o que o executor registrou
            if not res:
                est, det = "em_andamento", "aprovada, executando"
            elif not res.get("ok"):
                est, det = "falhou", str(res.get("erro") or "")[:240]
            elif res.get("verificado"):
                est, det = "concluida", str(res.get("verificacao") or res.get("resumo") or "")[:240]
            else:
                est, det = "concluida_sem_conferencia", str(res.get("resumo") or "")[:240]
        ops.append({"ref": f"a{a['id']}", "desc": _desc(a["operacao"], args), "estado": est, "detalhe": det,
                    "quando": max(a.get("criada") or 0, a.get("decidida") or 0)})
    # 2. operacoes diretas sem aprovacao (nivel 1-2): pares inicio -> fim/falha/erro no registro de eventos
    evs = [dict(r) for r in db.execute(
        "SELECT * FROM exec_eventos WHERE conv_id=? AND tarefa IS NULL AND operacao != 'tarefa' ORDER BY id DESC "
        "LIMIT 80", (conv_id,)).fetchall()]
    vistos = set()
    for i, ev in enumerate(evs):
        if ev["evento"] not in ("fim", "falha", "erro") or ev["id"] in vistos or not (ev.get("nivel") or 0):
            continue
        ini = next((x for x in evs[i + 1:] if x["operacao"] == ev["operacao"] and x["evento"] == "inicio"), None)
        dados_ini = _j(ini["detalhe"]) if ini else {}
        if dados_ini.get("aprovacao"):                   # ja contada pela aprovacao
            continue
        if ini:
            vistos.add(ini["id"])
        args = dados_ini.get("args") or {}
        if ev["evento"] == "fim":
            d = _j(ev["detalhe"])
            if not d.get("ok"):
                est, det = "falhou", str(d.get("resumo") or "")[:240]
            elif d.get("verificado"):
                est, det = "concluida", str(d.get("verificacao") or d.get("resumo") or "")[:240]
            else:
                est, det = "concluida_sem_conferencia", str(d.get("resumo") or "")[:240]
        else:
            est, det = "falhou", str(ev["detalhe"] or "").strip().splitlines()[-1][:240] if ev["detalhe"] else ""
        ops.append({"ref": f"e{ev['id']}", "desc": _desc(ev["operacao"], args), "estado": est, "detalhe": det,
                    "quando": ev["quando"] or 0})
    # 3. tarefas em segundo plano
    for t in db.execute("SELECT * FROM exec_tarefas WHERE conv_id=? ORDER BY id DESC LIMIT 5", (conv_id,)).fetchall():
        t = dict(t)
        etapas = [dict(r) for r in db.execute("SELECT estado FROM exec_etapas WHERE tarefa=?", (t["id"],))]
        feitas = sum(1 for e in etapas if e["estado"] == "concluida")
        prog = f"{feitas}/{len(etapas)} etapas"
        incerta = any(e["estado"] == "incerta" for e in etapas)
        est, det = {
            "planejada": ("em_andamento", f"planejada, {prog}"),
            "em_execucao": ("em_andamento", prog),
            "aguardando_autorizacao": ("pendente", prog),
            "pausada": ("pausada", prog),
            "concluida": ("concluida", prog),
            "concluida_com_ressalvas": ("concluida_sem_conferencia", f"{prog}, com ressalvas"),
            "falhou": ("falhou", (t.get("erro") or "")[:240]),
            "cancelada": ("cancelada", prog),
            "interrompida": ("desconhecido", "o Campanário fechou durante a tarefa"
                             + ("; uma etapa pode ter ficado pela metade" if incerta else "") + f" ({prog})"),
        }.get(t["estado"], ("desconhecido", t["estado"]))
        ops.append({"ref": f"t{t['id']}", "desc": f"tarefa #{t['id']} {t['objetivo'][:60]}", "estado": est,
                    "detalhe": det, "quando": max(t.get("atualizada") or 0, t.get("criada") or 0)})
    ops.sort(key=lambda o: o["quando"], reverse=True)
    out = ops[:limite]
    for o in out:
        o["texto"] = texto(o)
    return out


def catalogo(ops: list[dict]) -> str:
    """Linhas para a compreensao: QUAIS operacoes existem (sem o estado: o estado nao e decisao dela)."""
    if not ops:
        return ""
    return "Operacoes no computador desta conversa (pedidas antes):\n" + "\n".join(f"- {o['desc']}" for o in ops)
