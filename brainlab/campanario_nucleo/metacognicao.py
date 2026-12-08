"""Apoio deterministico a cognicao (macrossessao 16): decisao multicriterio, consolidacao de memoria e conhecimento,
autoconhecimento funcional e diagnostico de falhas a partir de REGISTROS reais.

Nada aqui chama o modelo. O que pede julgamento (o que guardar, qual hipotese vale, como apresentar) continua com o
modelo; o que e conta, comparacao ou leitura de registros fica aqui, onde nao erra nem custa inferencia.
"""
from __future__ import annotations

import importlib.util
import re
import time

from .memoria import _fold, _tokens

# ====================================================================== decisao multicriterio
def decidir(alternativas: list[str], criterios: list[dict], valores: dict) -> dict:
    """Soma ponderada com normalizacao min-max por criterio, dominancia de Pareto e sensibilidade aos pesos.

    criterios: [{nome, peso?, sentido: maior|menor, tipo: objetivo|subjetivo}]; valores: {alternativa: {criterio: n}}.
    Valor ausente NAO e inventado: a alternativa e avaliada nos criterios que tem e a cobertura e informada.
    Pesos ausentes = iguais (e isso e dito). O resultado e apoio a decisao, nao a decisao.
    """
    alts = [str(a).strip() for a in alternativas if str(a).strip()]
    crits = []
    for c in criterios:
        c = {"nome": c} if isinstance(c, str) else dict(c)
        nome = str(c.get("nome") or "").strip()
        if not nome:
            continue
        peso = c.get("peso")
        crits.append({"nome": nome, "peso": float(peso) if isinstance(peso, (int, float)) and peso > 0 else None,
                      "sentido": "menor" if str(c.get("sentido", "")).startswith("men") else "maior",
                      "tipo": "subjetivo" if str(c.get("tipo", "")).startswith("sub") else "objetivo"})
    if len(alts) < 2 or not crits:
        raise ValueError("informe pelo menos 2 alternativas e 1 criterio")
    pesos_informados = all(c["peso"] is not None for c in crits)
    for c in crits:
        if c["peso"] is None:
            c["peso"] = 1.0
    soma = sum(c["peso"] for c in crits)
    for c in crits:
        c["peso"] /= soma

    def val(a, c):
        v = (valores.get(a) or {}).get(c)
        if isinstance(v, bool) or v is None:
            return None
        if isinstance(v, (int, float)):
            return float(v)
        m = re.fullmatch(r"\s*(-?\d+(?:[.,]\d+)?)\s*", str(v))
        return float(m.group(1).replace(",", ".")) if m else None

    tabela = {a: {c["nome"]: val(a, c["nome"]) for c in crits} for a in alts}
    norm = {a: {} for a in alts}
    for c in crits:
        vs = [tabela[a][c["nome"]] for a in alts if tabela[a][c["nome"]] is not None]
        lo, hi = (min(vs), max(vs)) if vs else (0, 0)
        for a in alts:
            v = tabela[a][c["nome"]]
            if v is None:
                continue
            x = 1.0 if hi == lo else (v - lo) / (hi - lo)
            norm[a][c["nome"]] = 1 - x if c["sentido"] == "menor" else x

    def pontuar(pesos, ausente=0.0):
        """Valor ausente entra como o PIOR (0) no ranking conservador e como o MELHOR (1) no teto: o intervalo mostra
        quanto a lacuna pode mudar a posicao, sem inventar o valor."""
        return {a: sum(pesos[c["nome"]] * norm[a].get(c["nome"], ausente) for c in crits) for a in alts}

    pesos = {c["nome"]: c["peso"] for c in crits}
    score = pontuar(pesos)
    teto = pontuar(pesos, 1.0)
    rank = sorted(alts, key=lambda a: (-score[a], -teto[a]))
    cobertura = {a: sum(1 for c in crits if tabela[a][c["nome"]] is not None) for a in alts}
    dominadas = []
    for a in alts:
        for b in alts:
            if a == b:
                continue
            comuns = [c for c in crits if c["nome"] in norm[a] and c["nome"] in norm[b]]
            if len(comuns) == len(crits) and all(norm[b][c["nome"]] >= norm[a][c["nome"]] for c in comuns) and \
                    any(norm[b][c["nome"]] > norm[a][c["nome"]] for c in comuns):
                dominadas.append({"alternativa": a, "dominada_por": b})
                break
    sens = []
    for c in crits:
        for f in (0.5, 1.5):
            p2 = dict(pesos)
            p2[c["nome"]] *= f
            t = sum(p2.values())
            p2 = {k: v / t for k, v in p2.items()}
            s2 = pontuar(p2)
            top = max(alts, key=lambda a: s2[a])
            if top != rank[0]:
                sens.append(f"com o peso de '{c['nome']}' x{f}, a primeira passa a ser {top}")
    linhas = [f"{i + 1}. {a}: {score[a]:.2f}" + (f" a {teto[a]:.2f} (avaliada em {cobertura[a]}/{len(crits)} criterios; o "
                                                 "intervalo depende do valor ausente)" if cobertura[a] < len(crits) else "")
              for i, a in enumerate(rank)]
    avisos = []
    if not pesos_informados:
        avisos.append("pesos nao informados: todos os criterios valeram o mesmo; pergunte a pessoa se algum importa mais")
    faltas = [f"{a}/{c['nome']}" for a in alts for c in crits if tabela[a][c["nome"]] is None]
    if faltas:
        avisos.append("valores ausentes (nao foram inventados): " + ", ".join(faltas))
    subj = [c["nome"] for c in crits if c["tipo"] == "subjetivo"]
    if subj:
        avisos.append("criterios subjetivos (notas de preferencia, nao medidas): " + ", ".join(subj))
    viradas = [a for a in rank[1:] if cobertura[a] < len(crits) and teto[a] > score[rank[0]]]
    if viradas:
        avisos.append("com os valores que faltam, poderia(m) passar a primeira: " + ", ".join(viradas)
                      + " - vale obter esses dados antes de decidir")
    if abs(score[rank[0]] - score[rank[1]]) < 0.05:
        avisos.append(f"empate tecnico entre {rank[0]} e {rank[1]} (diferenca < 0,05)")
    return {"ranking": rank, "pontuacao": {a: round(score[a], 3) for a in alts},
            "teto": {a: round(teto[a], 3) for a in alts}, "cobertura": cobertura, "linhas": linhas,
            "dominadas": dominadas, "sensibilidade": sens or ["a primeira colocada nao muda com pesos 50% menores ou "
                                                                "maiores em cada criterio"],
            "pesos_usados": {k: round(v, 3) for k, v in pesos.items()}, "avisos": avisos}


def decidir_texto(r: dict) -> str:
    L = ["Ranking (soma ponderada, criterios normalizados de 0 a 1):", *r["linhas"],
         "Pesos usados: " + ", ".join(f"{k} {v}" for k, v in r["pesos_usados"].items())]
    if r["dominadas"]:
        L.append("Dominadas (outra e melhor ou igual em todos os criterios): "
                 + "; ".join(f"{d['alternativa']} por {d['dominada_por']}" for d in r["dominadas"]))
    L.append("Sensibilidade: " + "; ".join(r["sensibilidade"]))
    if r["avisos"]:
        L.append("Avisos: " + " | ".join(r["avisos"]))
    L.append("(Apoio a decisao calculado; a escolha e da pessoa. Explique os criterios e as incertezas.)")
    return "\n".join(L)


# ====================================================================== consolidacao
def _jaccard(a: str, b: str) -> float:
    ta, tb = set(_tokens(a)), set(_tokens(b))
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def consolidar(camp, aplicar: bool = False, autor: str = "sistema") -> dict:
    """Revisao periodica sem modelo: duplicatas quase identicas (mesmo tipo e dono), validade vencida, relacoes
    em conflito, pendencias antigas e planos/investigacoes parados. Com aplicar=True so faz o que e reversivel:
    ARQUIVA a duplicata mais antiga (status 'arquivada', continua na tela Memoria) e marca a validade vencida como
    'desatualizada'. Nunca apaga."""
    db = camp.db.db
    now = time.time()
    mems = [dict(r) for r in db.execute("SELECT * FROM memories WHERE status='ativa' ORDER BY id")]
    grupos: dict[tuple, list[dict]] = {}
    for m in mems:
        grupos.setdefault((m["kind"], m["persona"] or "", m["user_id"], m.get("about") or ""), []).append(m)
    duplicatas = []
    for itens in grupos.values():
        usados = set()
        for i, a in enumerate(itens):
            if a["id"] in usados:
                continue
            for b in itens[i + 1:]:
                if b["id"] in usados:
                    continue
                if _fold(a["text"]) == _fold(b["text"]) or _jaccard(a["text"], b["text"]) >= 0.85:
                    duplicatas.append({"manter": b["id"], "arquivar": a["id"], "texto": b["text"][:160]})
                    usados.add(a["id"])
                    break
    vencidas = [m for m in mems if m.get("valido_ate") and m["valido_ate"] < now]
    pendencias_antigas = [m for m in mems if m["kind"] == "pendencia" and now - (m["updated"] or m["created"]) > 60 * 86400]
    conflitos = camp.cognicao.conflitos(None)
    parados = [dict(r) for r in db.execute(
        "SELECT 'plano' t, id, titulo AS nome, atualizado FROM planos WHERE estado IN ('aprovado','em_execucao') AND "
        "atualizado < ? UNION ALL SELECT 'investigacao', id, pergunta, atualizado FROM investigacoes WHERE "
        "estado='aberta' AND atualizado < ?", (now - 30 * 86400, now - 30 * 86400))]
    feitos = {"arquivadas": 0, "desatualizadas": 0}
    if aplicar:
        for d in duplicatas:
            db.execute("UPDATE memories SET status='arquivada', updated=? WHERE id=? AND status='ativa'", (now, d["arquivar"]))
            feitos["arquivadas"] += 1
        for m in vencidas:
            db.execute("UPDATE memories SET status='desatualizada', updated=? WHERE id=?", (now, m["id"]))
            feitos["desatualizadas"] += 1
        db.execute("CREATE TABLE IF NOT EXISTS consolidacoes(id INTEGER PRIMARY KEY AUTOINCREMENT, quando REAL, autor TEXT, "
                   "arquivadas INTEGER, desatualizadas INTEGER)")
        db.execute("INSERT INTO consolidacoes(quando, autor, arquivadas, desatualizadas) VALUES(?,?,?,?)",
                   (now, autor, feitos["arquivadas"], feitos["desatualizadas"]))
        db.commit()
    return {"duplicatas": duplicatas, "vencidas": [{"id": m["id"], "texto": m["text"][:160]} for m in vencidas],
            "pendencias_antigas": [{"id": m["id"], "texto": m["text"][:160]} for m in pendencias_antigas],
            "conflitos_de_relacoes": [{"sujeito": c["sujeito"], "relacao": c["relacao"], "contexto": c["contexto"],
                                       "valores": [v["objeto"] for v in c["valores"]]} for c in conflitos],
            "parados": parados, "aplicado": aplicar, "feitos": feitos}


def consolidar_texto(r: dict) -> str:
    L = [f"Consolidacao {'APLICADA' if r['aplicado'] else '(so relatorio; nada mudou)'}:"]
    L.append(f"- duplicatas quase identicas: {len(r['duplicatas'])}"
             + "".join(f"\n  · m{d['arquivar']} repete m{d['manter']}: {d['texto']}" for d in r["duplicatas"][:10]))
    L.append(f"- memorias com validade vencida: {len(r['vencidas'])}"
             + "".join(f"\n  · m{v['id']}: {v['texto']}" for v in r["vencidas"][:10]))
    L.append(f"- pendencias com mais de 60 dias: {len(r['pendencias_antigas'])}"
             + "".join(f"\n  · m{v['id']}: {v['texto']}" for v in r["pendencias_antigas"][:10]))
    L.append(f"- relacoes com valores diferentes no mesmo contexto: {len(r['conflitos_de_relacoes'])}"
             + "".join(f"\n  · {c['sujeito']} {c['relacao']}: {' | '.join(c['valores'])}"
                       for c in r["conflitos_de_relacoes"][:10]))
    L.append(f"- planos/investigacoes parados ha mais de 30 dias: {len(r['parados'])}"
             + "".join(f"\n  · {p['t']} {p['id']}: {str(p['nome'])[:100]}" for p in r["parados"][:10]))
    if r["aplicado"]:
        L.append(f"Feito: {r['feitos']['arquivadas']} arquivada(s), {r['feitos']['desatualizadas']} marcada(s) como "
                 "desatualizada(s). Nada foi apagado.")
    return "\n".join(L)


# ====================================================================== diagnostico de falhas reais
CATEGORIAS = {
    "argumentos": "argumentos incorretos na chamada de ferramenta",
    "ferramenta": "falha de execucao da ferramenta",
    "formato": "formato da chamada rejeitado pelo servidor (limitacao do modelo/servidor)",
    "limite": "limite de etapas atingido (estrategia longa demais ou tarefa grande)",
    "vazia": "o modelo encerrou sem resposta final (limitacao do modelo)",
    "citacao": "citacao de documento nao conferida (possivel trecho nao lido)",
    "internet": "recurso indisponivel: internet desligada",
    "erro": "erro do servidor/modelo durante a resposta",
}


def _categoria_erro(saida: str) -> str:
    s = (saida or "").lower()
    if "internet esta desligada" in s:
        return "internet"
    if any(k in s for k in ("argument", "json valido", "parametro", "faltou", "invalid", "esquema", "unexpected keyword")):
        return "argumentos"
    return "ferramenta"


def diagnostico(camp, limite_msgs: int = 200) -> dict:
    """Le as ultimas respostas registradas (meta.steps, status, citacoes) e classifica o que falhou. Evidencia
    observavel, nao introspeccao: a categoria vem do registro, a causa profunda continua sendo hipotese."""
    rows = camp.db.db.execute("SELECT id, conv_id, meta, created FROM messages WHERE role='assistant' ORDER BY id DESC "
                              "LIMIT ?", (limite_msgs,)).fetchall()
    import json
    cont: dict[str, int] = {}
    por_ferr: dict[str, int] = {}
    usos: dict[str, int] = {}
    exemplos: dict[str, list] = {}
    respostas = 0
    for r in rows:
        try:
            meta = json.loads(r["meta"] or "{}")
        except ValueError:
            continue
        respostas += 1
        for st in meta.get("steps") or []:
            if st.get("type") != "tool":
                continue
            usos[st.get("name", "?")] = usos.get(st.get("name", "?"), 0) + 1
            if st.get("error") or str(st.get("output", "")).startswith("ERRO"):
                cat = _categoria_erro(st.get("output", ""))
                cont[cat] = cont.get(cat, 0) + 1
                por_ferr[st.get("name", "?")] = por_ferr.get(st.get("name", "?"), 0) + 1
                exemplos.setdefault(cat, []).append({"msg": r["id"], "conversa": r["conv_id"], "ferramenta": st.get("name"),
                                                     "saida": str(st.get("output", ""))[:200]})
        status = meta.get("status")
        if status == "limit":
            cont["limite"] = cont.get("limite", 0) + 1
        elif status == "error":
            cont["erro"] = cont.get("erro", 0) + 1
            exemplos.setdefault("erro", []).append({"msg": r["id"], "conversa": r["conv_id"], "saida": meta.get("error", "")[:200]})
        if meta.get("format_errors"):
            cont["formato"] = cont.get("formato", 0) + int(meta["format_errors"])
        if meta.get("unverified"):
            cont["citacao"] = cont.get("citacao", 0) + len(meta["unverified"])
    return {"respostas_analisadas": respostas, "falhas": {k: {"n": v, "descricao": CATEGORIAS[k],
                                                              "exemplos": exemplos.get(k, [])[:3]}
                                                          for k, v in sorted(cont.items(), key=lambda x: -x[1])},
            "erros_por_ferramenta": por_ferr, "usos_por_ferramenta": usos}


# ====================================================================== autoconhecimento funcional
def autoconhecimento(camp, toolbox=None) -> dict:
    """O que o sistema PODE fazer agora, lido do estado real (configuracao, servidor, registros), nao do prompt."""
    s = camp.settings
    try:
        st = camp.status()
    except Exception as exc:  # noqa: BLE001
        st = {"server_ok": False, "erro": str(exc)}
    web = bool(toolbox is not None and toolbox.web is not None)
    docs = camp.store.documents()
    indisponiveis = {}
    if not web:
        indisponiveis["pesquisar_web, ler_pagina, buscar_noticias, consultar_clima"] = \
            ("internet desligada nesta conversa (a pessoa liga pelo botao 🌐)" if toolbox is not None else
             "so com a internet autorizada pela pessoa, conversa a conversa (botao 🌐); desligada por padrao")
    if not st.get("vision_model"):
        indisponiveis["ver_imagem"] = "nenhum modelo de visao configurado/instalado"
    if not importlib.util.find_spec("faster_whisper"):
        indisponiveis["transcrever_audio"] = "faster-whisper nao instalado"
    if not docs:
        indisponiveis["buscar_documentos, ler_documento"] = "a base de conhecimento esta vazia"
    if not getattr(camp.store, "embedder", None):
        indisponiveis["busca semantica"] = "sem modelo de embeddings: a busca nos documentos e so lexical (BM25)"
    mem = {r[0]: r[1] for r in camp.db.db.execute(
        "SELECT kind, COUNT(*) FROM memories WHERE status='ativa' GROUP BY kind")}
    return {"modelo": s.model, "backend": s.backend, "servidor_respondendo": bool(st.get("server_ok")),
            "modelo_instalado": bool(st.get("model_ok")), "janela_de_contexto": s.num_ctx,
            "raciocinio_configurado": s.reasoning, "limite_de_etapas": s.max_steps,
            "raciocinio_agora": getattr(camp.backend, "reasoning", s.reasoning),
            "internet_nesta_conversa": web, "documentos": len(docs), "memorias_ativas": mem,
            "estruturas": camp.cognicao.contagens(), "indisponiveis": indisponiveis,
            "sympy_no_sandbox": bool(importlib.util.find_spec("sympy")),
            "embeddings": s.embed_model if getattr(camp.store, "embedder", None) else "desligado"}


def autoconhecimento_texto(a: dict, d: dict | None = None) -> str:
    L = [f"Estado real agora: modelo {a['modelo']} ({a['backend']}; servidor "
         f"{'respondendo' if a['servidor_respondendo'] else 'SEM resposta'}; modelo "
         f"{'instalado' if a['modelo_instalado'] else 'NAO instalado'}), contexto {a['janela_de_contexto']} tokens, "
         f"raciocinio {a['raciocinio_agora']} (configurado: {a['raciocinio_configurado']}), ate {a['limite_de_etapas']} "
         "etapas por resposta.",
         f"Internet nesta conversa: {'ligada' if a['internet_nesta_conversa'] else 'desligada'}. Documentos na base: "
         f"{a['documentos']}. Embeddings: {a['embeddings']}. SymPy no sandbox: {'sim' if a['sympy_no_sandbox'] else 'nao'}.",
         "Memorias ativas por tipo: " + (", ".join(f"{k} {v}" for k, v in a["memorias_ativas"].items()) or "nenhuma"),
         "Estruturas: " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in a["estruturas"].items())]
    if a["indisponiveis"]:
        L.append("Indisponivel agora (nao prometa estes recursos):")
        L += [f"- {k}: {v}" for k, v in a["indisponiveis"].items()]
    if d is not None:
        if d["falhas"]:
            L.append(f"Falhas registradas nas ultimas {d['respostas_analisadas']} respostas (do registro, nao de memoria):")
            L += [f"- {v['descricao']}: {v['n']}" for v in d["falhas"].values()]
            if d["erros_por_ferramenta"]:
                L.append("Erros por ferramenta: " + ", ".join(
                    f"{k} {v}/{d['usos_por_ferramenta'].get(k, v)} usos" for k, v in d["erros_por_ferramenta"].items()))
        else:
            L.append(f"Nenhuma falha registrada nas ultimas {d['respostas_analisadas']} respostas.")
    return "\n".join(L)
