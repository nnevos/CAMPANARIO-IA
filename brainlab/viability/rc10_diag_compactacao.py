"""RC10 §14 — diagnostico da compactacao do perfil rapido (so mede; nao altera bancos nem codigo).

Reconstroi, a partir dos bancos das baterias (lidos com mode=ro), a ENTRADA exata que `memoria.compactar` envia ao
modelo rapido em pontos reais da conversa e grava a saida BRUTA de N chamadas: tokens de entrada e saida,
done_reason, JSON valido, maior campo, repeticao. A chamada usa o mesmo backend do perfil rapido (config.yaml) e o
mesmo esquema; o teto de saida aqui e so para a medicao terminar (`--teto`).

Uso: .venv\\Scripts\\python viability\\rc10_diag_compactacao.py --bancos DIR1 DIR2 ... --reps 3 --saida ARQ.jsonl
     [--variante rc10_13|rc10_14]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campanario_nucleo.agent import messages_tokens  # noqa: E402
from campanario_nucleo.llm import OllamaBackend  # noqa: E402
from campanario_nucleo.v4 import memoria as mem  # noqa: E402
from campanario_nucleo.v4.estruturado import _extrai_json  # noqa: E402

ORC_HIST = max(2000, int(16384 * 0.30))      # motor: orcamento com a janela da conversa (16k) = 4915
JANELA_RAPIDO = 8192

# Esquema ate a §13 (congelado aqui para a medicao "antes" ser reproduzivel): strings e ids sem limite.
_s = {"type": "string"}
SCHEMA_RC10_13 = {"type": "object", "properties": {
    "objetivos": {"type": "array", "items": _s, "maxItems": 8},
    "decisoes": {"type": "array", "items": _s, "maxItems": 12},
    "afirmado_pela_pessoa": {"type": "array", "items": _s, "maxItems": 15},
    "fatos_com_fonte": {"type": "array", "maxItems": 20, "items": {"type": "object", "properties": {
        "texto": _s, "ids": {"type": "array", "items": _s}}}},
    "hipoteses": {"type": "array", "items": _s, "maxItems": 10},
    "pendencias": {"type": "array", "items": _s, "maxItems": 10},
    "perguntas_abertas": {"type": "array", "items": _s, "maxItems": 10},
    "resumo": _s},
    "required": ["objetivos", "decisoes", "afirmado_pela_pessoa", "fatos_com_fonte", "hipoteses", "pendencias",
                 "perguntas_abertas", "resumo"]}


def _rotulo(author: str) -> str:
    if author.startswith("agente:"):
        return author.split(":", 1)[1].upper()
    if author.startswith(("usuario", "anonimo", "pessoa")) or not author:
        return "PESSOA"
    return author.upper()


def historicos(banco: Path) -> list[tuple[str, list[dict]]]:
    """Pontos de corte: a 1a mensagem da pessoa em que o historico passa do orcamento, e o fim da conversa."""
    db = sqlite3.connect(f"file:{banco.as_posix()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    out = []
    for conv in db.execute("SELECT id FROM conversations ORDER BY id"):
        msgs = [{"role": r["role"], "content": r["content"], "_id": r["id"], "author": r["author"] or ""}
                for r in db.execute("SELECT id, role, content, author FROM messages WHERE conv_id=? ORDER BY id",
                                    (conv["id"],))]
        msgs = [m for m in msgs if m["role"] in ("user", "assistant") and m["content"].strip()]
        primeiro = None
        for i, m in enumerate(msgs):
            if m["role"] == "user" and messages_tokens(msgs[: i + 1]) > ORC_HIST and i + 1 >= 6:
                primeiro = i + 1
                break
        if primeiro:
            out.append((f"{banco.parent.name}/c{conv['id']}/m{primeiro}", msgs[:primeiro]))
            if len(msgs) > primeiro + 4:
                out.append((f"{banco.parent.name}/c{conv['id']}/fim", msgs))
    db.close()
    return out


def entrada(hist: list[dict], orc: int = ORC_HIST, limite: int | None = None) -> str:
    """Mesma montagem de `MemoriaV4.compactar` (sem estado anterior: o 1o ponto de cada conversa)."""
    manter, tam = [], 0
    for m in reversed(hist):
        tam += messages_tokens([m])
        if tam > orc * 0.5 and len(manter) >= 2:
            break
        manter.append(m)
    antigas = hist[: len(hist) - len(manter)]
    transcr = "\n\n".join(f"{_rotulo(m['author'])}: {m['content']}" for m in antigas)
    return "Conversa:\n" + transcr[-(limite or int(orc * 2 * 3.2)):]


def medir(backend, sistema: str, usuario: str, schema: dict, teto: int) -> dict:
    msgs = [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}]
    t0 = time.monotonic()
    rep = backend.chat(msgs, formato=schema, max_saida=teto)
    bruto = rep.content or ""
    js = _extrai_json(bruto)
    campos = {}
    if isinstance(js, dict):
        for k, v in js.items():
            itens = v if isinstance(v, list) else [v]
            txts = [(x.get("texto", "") if isinstance(x, dict) else str(x)) for x in itens]
            campos[k] = {"n": len(itens), "maior": max((len(t) for t in txts), default=0),
                         "repetidos": len(txts) - len(set(txts))}
    return {"segundos": round(time.monotonic() - t0, 1), "tokens_in": rep.tokens_in, "tokens_out": rep.tokens_out,
            "done_reason": rep.done_reason, "json_valido": isinstance(js, dict), "chars": len(bruto),
            "campos": campos, "bruto_inicio": bruto[:1500], "bruto_fim": bruto[-800:]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bancos", nargs="+", required=True)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--teto", type=int, default=6000)
    ap.add_argument("--variante", default="rc10_14")
    ap.add_argument("--saida", required=True)
    a = ap.parse_args()
    b = OllamaBackend("qwen3:4b-instruct", num_ctx=8192, reasoning="baixo", temperature=0.4, keep_alive="30m")
    from campanario_nucleo.agent import est_tokens
    saida, limite = mem.orcamento_compactacao(JANELA_RAPIDO, ORC_HIST, est_tokens(mem.SISTEMA_ESTADO))
    # "rc10_13": esquema e entrada ate a §13 (teto --teto so para a medicao terminar);
    # "rc10_14": esquema com maxLength/maxItems, entrada pela janela do rapido e o teto de producao.
    variantes = {"rc10_13": (mem.SISTEMA_ESTADO, SCHEMA_RC10_13, entrada, a.teto),
                 "rc10_14": (mem.SISTEMA_ESTADO, mem.SCHEMA_ESTADO, lambda h: entrada(h, limite=limite), saida)}
    sistema, schema, montar, teto = variantes[a.variante]
    with open(a.saida, "a", encoding="utf-8") as f:
        for d in a.bancos:
            for nome, hist in historicos(Path(d) / "campanario.sqlite3"):
                usuario = montar(hist)
                for r in range(1, a.reps + 1):
                    try:
                        res = medir(b, sistema, usuario, schema, teto)
                    except Exception as exc:  # noqa: BLE001 - a medicao registra a falha e segue
                        res = {"erro": f"{type(exc).__name__}: {exc}"[:300], "json_valido": False, "campos": {},
                               "tokens_in": 0, "tokens_out": 0, "done_reason": "erro", "segundos": 0}
                    res.update(ponto=nome, rep=r, variante=a.variante, entrada_chars=len(usuario))
                    f.write(json.dumps(res, ensure_ascii=False) + "\n")
                    f.flush()
                    print(f"{nome} rep{r} in={res['tokens_in']} out={res['tokens_out']} {res['done_reason']} "
                          f"json={res['json_valido']} {res['segundos']}s "
                          f"maior={max((c['maior'] for c in res['campos'].values()), default=0)}", flush=True)


if __name__ == "__main__":
    main()
