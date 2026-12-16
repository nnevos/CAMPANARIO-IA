"""Evolucao gradual dos agentes por experiencia (sessao 12).

Depois de algumas falas de um agente numa conversa, em segundo plano e so com a GPU livre, o MESMO modelo relê o
trecho como aquele agente e devolve o que ele formou de verdade: gostos, interesses, opinioes (memoria individual,
`persona`) e percepcoes sobre os participantes (memoria relacional, `relacao`). Cada item precisa citar as mensagens
que o sustentam; itens sem evidencia valida no trecho sao descartados. Nada e roteirizado: sem conversa real, nao ha
evolucao. Tudo fica visivel, corrigivel e apagavel na tela Memoria (autor `reflexao:<agente>`).
"""
from __future__ import annotations

from .coletivo import parse_json
from .usuarios import author_label

LIMIAR = 4            # falas do agente desde a ultima reflexao nesta conversa
MAX_ITENS = 4

PROMPT = """Voce e {nome}, um agente artificial do Campanario. Releia o trecho de conversa abaixo (cada mensagem tem
um id) e identifique, SO se houver, o que voce formou de verdade nesta experiencia:
- "persona": gostos, desgostos, interesses, opinioes ou jeitos seus que surgiram, se firmaram ou mudaram;
- "relacao": algo que voce percebeu sobre um participante (como prefere conversar, interesses dele, acordos,
  divergencias entre voces). Use "sobre" com o id do participante.
Regras: nao invente; nao repita o que ja esta na sua memoria; nao registre fatos gerais, conteudo de documentos nem
dados sensiveis; o que a pessoa pediu ou ensinou sobre uma tarefa (como ela quer um resultado) e dela, nao gosto
seu, e o sistema aprende isso separadamente; nao atribua a alguem o que outra pessoa disse; cite em "evidencia" os ids das mensagens que
sustentam cada item. Se nada significativo aconteceu, devolva a lista vazia.
Participantes (ids): {participantes}
Sua memoria atual:
{memoria}
Responda SO com JSON: {{"memorias": [{{"tipo": "persona|relacao", "sobre": "<id do participante ou vazio>", "texto": "<curto, em primeira pessoa, com o contexto em que surgiu (ex.: 'Numa partida de RPG, gostei de jogar com um personagem de combate')>", "evidencia": [<ids>]}}]}}"""


def _marca(camp, conv_id: int, slug: str) -> int:
    r = camp.db.db.execute("SELECT value FROM app_meta WHERE key=?", (f"reflexao:{conv_id}:{slug}",)).fetchone()
    return int(r[0]) if r and str(r[0]).isdigit() else 0


def pendente(camp, conv_id: int, slug: str) -> bool:
    n = camp.db.db.execute("SELECT COUNT(*) FROM messages WHERE conv_id=? AND author=? AND id>?",
                           (conv_id, f"agente:{slug}", _marca(camp, conv_id, slug))).fetchone()[0]
    return n >= LIMIAR


def refletir(camp, conv_id: int, slug: str, chat) -> list[dict]:
    """Executa uma reflexao. `chat(messages) -> texto` (mesmo modelo). Devolve as memorias guardadas."""
    conv = camp.db.conversation(conv_id)
    ag = camp.personas.get(slug)
    if not conv or not ag:
        return []
    desde = _marca(camp, conv_id, slug)
    msgs = [m for m in camp.db.messages(conv_id) if m["content"].strip()]
    trecho = [m for m in msgs if m["id"] > desde][-24:]
    if not trecho:
        return []
    user_id = None if conv.get("anonima") else conv.get("user_id")
    autores = {m.get("author") or "" for m in trecho} - {f"agente:{slug}", "campanario", "anonimo", ""}
    if user_id:
        autores.add(f"usuario:{user_id}")
    part = ", ".join(f"{a} = {author_label(a, camp.usuarios, camp.personas)}" for a in sorted(autores)) or "nenhum"
    atual = camp.memory.active("persona", slug) + [m for m in camp.memory.active("relacao", slug)
                                                   if m["about"] in autores]
    mem_txt = "\n".join(f"- {m['text']}" for m in atual[-30:]) or "(vazia)"
    linhas = "\n".join(f"#{m['id']} [{author_label(m.get('author') or '', camp.usuarios, camp.personas)}]: "
                       f"{' '.join(m['content'].split())[:700]}" for m in trecho)
    d = parse_json(chat([{"role": "system", "content": PROMPT.format(nome=ag["nome"], participantes=part, memoria=mem_txt)},
                         {"role": "user", "content": linhas}])) or {}
    ids = {m["id"] for m in trecho}
    feitas = []
    for item in (d.get("memorias") or [])[:MAX_ITENS]:
        if not isinstance(item, dict):
            continue
        tipo, texto = item.get("tipo"), " ".join(str(item.get("texto") or "").split())[:300]
        evid = set()
        for x in item.get("evidencia") or []:
            t = str(x).lstrip("#")
            if t.isdigit():
                evid.add(int(t))
        if tipo not in ("persona", "relacao") or not texto or not (evid & ids):
            continue                                      # sem evidencia no trecho: descartado
        about = ""
        if tipo == "relacao":
            about = str(item.get("sobre") or "").strip()
            if about not in autores:
                continue
            if about.startswith("usuario:") and not user_id:
                continue
        try:
            r = camp.memory.add(texto, tipo, slug, conv_id, user_id=user_id, about=about, author=f"reflexao:{slug}")
        except ValueError:
            continue
        if r["status"] == "novo":
            feitas.append({"id": r["id"], "tipo": tipo, "texto": texto, "sobre": about, "evidencia": sorted(evid & ids)})
    camp.db.db.execute("INSERT OR REPLACE INTO app_meta(key, value) VALUES(?, ?)",
                       (f"reflexao:{conv_id}:{slug}", str(trecho[-1]["id"])))
    camp.db.db.commit()
    return feitas
