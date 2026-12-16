"""Validacao REAL do provedor Google (Custom Search JSON API), 15/12/2026. Internet real; modelo real so com --turno.

Etapas (cada uma grava uma linha no jsonl de saida):
1. credenciais: se CAMPANARIO_GOOGLE_API_KEY e CAMPANARIO_GOOGLE_CSE_ID existem (ambiente ou .env da raiz). Os
   valores nunca sao impressos nem gravados.
2. conexao: uma chamada SEM chave ao endereco da API (consulta "teste"); prova que a API responde daqui e como ela
   recusa um pedido sem credencial. Nenhum dado da pessoa vai junto.
3. busca: com credenciais, buscas reais pelo provedor (`web_acesso.search(..., "google")`), URLs, deduplicacao e a
   leitura real das 2 primeiras paginas (`web_acesso.fetch`). Sem credenciais, registra que nao foi possivel.
4. --turno: um turno inteiro do Campanario (pasta temporaria; Qwen local pelo Ollama) com o buscador "google":
   compreensao -> busca -> leitura -> resposta. Sem credenciais, mede a reserva (ddgs) dentro do fluxo real.

Cada consulta real ao Google gasta 1 da cota gratis de 100/dia da chave da pessoa (e conta no limite local).
Uso: python viability/pesquisa_google_real.py --saida <pasta> [--turno] [--consultas "a" "b"]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "viability"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import httpx  # noqa: E402

from campanario_nucleo import web_acesso  # noqa: E402

CONSULTAS = ["quem é Cellbit?", "Havan fundador", "previsão do tempo Curitiba"]
PERGUNTA_TURNO = "quem é Cellbit?"


def _grava(saida: Path, reg: dict) -> None:
    reg["quando"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with saida.open("a", encoding="utf-8") as f:
        f.write(json.dumps(reg, ensure_ascii=False) + "\n")
    print(json.dumps(reg, ensure_ascii=False)[:600])


def credenciais() -> dict:
    chave, cx = web_acesso.google_credenciais()
    return {"etapa": "credenciais", "api_key": bool(chave), "cse_id": bool(cx),
            "fonte": "ambiente/.env da raiz", "configurado": bool(chave and cx)}


def conexao() -> dict:
    t0 = time.time()
    try:
        r = httpx.get(web_acesso.GOOGLE_URL, params={"q": "teste"}, timeout=20)
        try:
            err = r.json().get("error") or {}
        except ValueError:
            err = {}
        return {"etapa": "conexao", "http": r.status_code, "status": err.get("status"),
                "mensagem": str(err.get("message") or "")[:200], "s": round(time.time() - t0, 1)}
    except httpx.HTTPError as exc:
        return {"etapa": "conexao", "erro": type(exc).__name__, "s": round(time.time() - t0, 1)}


def busca(consultas: list[str], uso: Path) -> list[dict]:
    if not web_acesso.google_configurado():
        return [{"etapa": "busca", "executada": False,
                 "motivo": "sem credenciais do Google: a busca real no Google NAO foi validada"}]
    out = []
    for q in consultas:
        t0 = time.time()
        reg = {"etapa": "busca", "consulta": q}
        try:
            r = web_acesso.search(q, 10, "google", uso_google=str(uso))
            urls = [x["url"] for x in r]
            reg.update({"provedor": r.provedor, "avisos": r.avisos, "n": len(r),
                        "urls_unicas": len({web_acesso.normalize_url(u) for u in urls}) == len(urls),
                        "todas_http": all(u.startswith(("http://", "https://")) for u in urls),
                        "resultados": [{k: x.get(k, "") for k in ("titulo", "url", "site", "data")} | {
                            "resumo": x.get("resumo", "")[:160]} for x in r]})
            leituras = []
            for x in list(r)[:2]:
                t1 = time.time()
                try:
                    p = web_acesso.fetch(x["url"])
                    leituras.append({"url": x["url"], "titulo": p.title[:100], "chars": len(p.text),
                                     "s": round(time.time() - t1, 1)})
                except Exception as exc:  # noqa: BLE001
                    leituras.append({"url": x["url"], "erro": f"{type(exc).__name__}: {str(exc)[:150]}"})
            reg["leituras"] = leituras
        except Exception as exc:  # noqa: BLE001
            reg["erro"] = f"{type(exc).__name__}: {str(exc)[:300]}"
        reg["s"] = round(time.time() - t0, 1)
        out.append(reg)
    reg = web_acesso.google_uso({"uso_google": str(uso)})
    out.append({"etapa": "uso_local", **reg})
    return out


def turno(pergunta: str) -> dict:
    import rc8_bateria as rc8
    from campanario_nucleo.v4 import evidencias as ev
    tmp = Path(tempfile.mkdtemp(prefix="camp_google_"))
    try:
        camp, _ids = rc8._camp(tmp, [])
        camp.update_settings({"search_provider": "google"})
        cid = rc8._conv(camp, ("morgana",), web=True)
        t0 = time.time()
        erro = ""
        try:
            camp.send(cid, pergunta, lambda *_a: None)
        except Exception as exc:  # noqa: BLE001
            erro = f"{type(exc).__name__}: {exc}"
        m = next((x for x in reversed(camp.db.messages(cid)) if x["role"] == "assistant"), None) or {}
        meta = m.get("meta") or {}
        v4 = meta.get("v4") or {}
        passos = [{"nome": st.get("name"), "args": st.get("args"), "erro": bool(st.get("error")),
                   "saida": str(st.get("output") or "")[:700]}
                  for st in meta.get("steps") or [] if st.get("type") == "tool"]
        fontes = ev.fontes(camp.db.db, cid)
        return {"etapa": "turno", "pergunta": pergunta, "erro": erro, "s": round(time.time() - t0, 1),
                "estrategias": (v4.get("compreensao") or {}).get("estrategias"), "rota": v4.get("rota"),
                "pesquisa": v4.get("pesquisa"), "passos": passos,
                "fontes": [{"w": f"w{f['n']}", "url": f["url"], "site": f["site"], "lida": f["lida"]} for f in fontes],
                "resposta": m.get("content", ""), "status": meta.get("status"), "modelo": meta.get("model")}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", required=True)
    ap.add_argument("--turno", action="store_true")
    ap.add_argument("--consultas", nargs="*", default=CONSULTAS)
    a = ap.parse_args()
    pasta = Path(a.saida)
    pasta.mkdir(parents=True, exist_ok=True)
    saida = pasta / f"google_real_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
    _grava(saida, credenciais())
    _grava(saida, conexao())
    for reg in busca(a.consultas, pasta / "uso_google.json"):
        _grava(saida, reg)
    if a.turno:
        _grava(saida, turno(PERGUNTA_TURNO))
    print("gravado em", saida)


if __name__ == "__main__":
    main()
