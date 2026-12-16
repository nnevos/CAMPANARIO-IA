"""RC10 §16 — reproducao do laco de repeticao do 9b com o modelo real.

Recria o historico GRAVADO de uma execucao que entrou em laco (turnos 1..T-1: mensagens da pessoa e falas dos
habitantes, com autor) e reenvia a mensagem do turno T, N vezes, cada uma numa conversa nova, pelo fluxo normal
(camp.send). Limite: as falas recriadas nao trazem os passos de ferramenta da execucao original (o registro de fontes
do historico fica diferente). So mede: nada aqui altera o nucleo, gabaritos ou casos.

uso: python viability/rc10_repro_laco.py --origem ../docs/validacao/m169_....jsonl --turno 5 --tentativas 10 --saida X
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from m168_bateria import _camp, _config  # noqa: E402
from m169_bateria import _casos, _docs, _importavel  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--origem", required=True)
    ap.add_argument("--conjunto", default="indep4")
    ap.add_argument("--turno", type=int, default=5)
    ap.add_argument("--tentativas", type=int, default=10)
    ap.add_argument("--saida", required=True)
    ap.add_argument("--rep", type=int, help="grupo B (rc10_bateria): repeticao de onde vem o historico")
    ap.add_argument("--id", help="grupo B: id do turno reenviado (ex.: b_historico_x_regra)")
    ap.add_argument("--observar", action="store_true",
                    help="diagnostico: o detector so registra onde cortaria; a geracao vai ate o fim")
    ap.add_argument("--sem-teto", action="store_true",
                    help="diagnostico A/B: roda sem o teto de saida da conversa (como antes da §16)")
    ap.add_argument("--backend"), ap.add_argument("--url"), ap.add_argument("--modelo")
    args = ap.parse_args()
    if args.observar:
        import campanario_nucleo.agent as agent
        agent.INTERROMPER_LACO = False
    if args.sem_teto:
        import campanario_nucleo.v4.motor as motor
        motor.SAIDA_MAX_CONVERSA = None
    regs = [json.loads(x) for x in open(args.origem, encoding="utf-8")]
    if args.id:   # grupo B: registros {rep, turno, id, msg, turnos:[{autor, resposta, status}]}
        seq = [r for r in regs if r.get("rep") == args.rep and r.get("msg")]
        k = next(i for i, r in enumerate(seq) if r.get("id") == args.id or r.get("turno") == args.id)
        turnos = [{"turno": i + 1, "mensagem": r["msg"], "falas": [{"autor": t.get("autor"), "texto": t.get("resposta") or "",
                   "status": t.get("status")} for t in r["turnos"]]} for i, r in enumerate(seq)]
        args.turno = k + 1
        conv_id = "b"
        caso = {"material": [], "agentes": ["morgana", "todd"]}
        args.conjunto = None
    else:
        turnos = sorted([r for r in regs if r.get("tipo") == "turno"], key=lambda r: r["turno"])
        conv_id = turnos[0]["conversa"]
        caso = next(c for c in _casos(args.conjunto)["conversas"] if c["id"] == conv_id)
    alvo = next(r for r in turnos if r["turno"] == args.turno)
    saida = Path(args.saida)
    tmp = Path(tempfile.mkdtemp(prefix="rc10_repro_"))
    try:
        camp = _camp(args, tmp)
        if args.id:   # mesma configuracao do grupo B (rc8_bateria._camp)
            camp.update_settings({"auto_titles": False, "reflexao": False, "memoria_automatica": False})
            camp.rotinas.candidatas_conversa = lambda: []
        for p in (_docs(args.conjunto) if args.conjunto else []):
            if p.name in caso["material"]:
                arq, _ = _importavel(p, tmp)
                camp.import_file(arq, arq.name)
        print(f"== {conv_id} t{args.turno} x{args.tentativas} origem {Path(args.origem).name} "
              f"{json.dumps(_config(camp), ensure_ascii=False)}", flush=True)
        for k in range(1, args.tentativas + 1):
            c = camp.db.create_conversation(title=f"repro {conv_id} {k}")
            for a in caso["agentes"]:
                camp.participantes.add(c["id"], a)
            for r in turnos:
                if r["turno"] >= args.turno:
                    break
                camp.db.add_message(c["id"], "user", r["mensagem"])
                for fa in r["falas"]:
                    camp.db.add_message(c["id"], "assistant", fa["texto"], {"status": fa.get("status") or "ok"},
                                        author=fa.get("autor") or "")
            antes = len(camp.db.messages(c["id"]))
            t0, erro = time.time(), ""
            try:
                camp.send(c["id"], alvo["mensagem"], lambda *_a: None)
            except Exception as exc:  # noqa: BLE001
                erro = f"{type(exc).__name__}: {exc}"
            seg = round(time.time() - t0, 1)
            falas = []
            for m in camp.db.messages(c["id"])[antes:]:
                if m["role"] != "assistant":
                    continue
                meta = m["meta"] or {}
                falas.append({"autor": m.get("author"), "status": meta.get("status"), "texto": m["content"],
                              "tokens_saida": meta.get("tokens_out"), "segundos": meta.get("seconds"),
                              "interrupcao": (meta.get("v4") or {}).get("interrupcao"),
                              "rota": (meta.get("v4") or {}).get("rota")})
            hist = camp._history(camp.db.conversation(c["id"]))
            nota = any("INCOMPLETA" in m["content"] for m in hist if m["role"] == "assistant")
            with saida.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"tentativa": k, "conversa": conv_id, "turno": args.turno, "origem":
                                    Path(args.origem).name, "segundos": seg, "erro": erro, "falas": falas,
                                    "historico_marca_incompleta": nota}, ensure_ascii=False) + "\n")
            print(f"  {k:2d} {seg:6.1f}s " + " | ".join(
                f"{fa['autor']} {fa['status']} {len(fa['texto'])}c tok={fa['tokens_saida']}"
                + (f" INTERROMPIDA padrao={fa['interrupcao'].get('padrao', '')[:60]!r}" if fa["interrupcao"] else "")
                for fa in falas) + (f" ERRO {erro}" if erro else ""), flush=True)
    finally:
        try:
            camp.close()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
