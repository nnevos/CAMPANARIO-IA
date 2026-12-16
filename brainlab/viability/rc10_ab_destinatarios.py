"""rc10: A/B so da compreensao (4b real) para destinatarios quando a pessoa fala com um habitante SOBRE o outro.
Frases novas (nenhuma e a do indep4 t14). Uso: python viability/rc10_ab_destinatarios.py --reps 3 [--prompt arquivo]
Grava em docs/validacao/rc10/ab_destinatarios_<data>.jsonl."""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
CASOS = [  # (mensagem, destinatario esperado)
    ("Morgana, o que o Todd respondeu quando eu perguntei do horario?", ["morgana"]),
    ("Todd, voce lembra o que a Morgana falou sobre o prazo?", ["todd"]),
    ("Morgana, o Todd concordou com voce naquela hora?", ["morgana"]),
    ("Me diz, Todd: a Morgana chegou a citar o regulamento?", ["todd"]),
    ("O que o Todd disse sobre o folheto?", []),
    ("Todd, o que voce acha disso?", ["todd"]),
    ("Morgana, e voce, concorda com o Todd?", ["morgana"]),
    ("A Morgana falou alguma coisa sobre multas?", []),
]
HIST = [{"role": "user", "content": "Quantos livros posso pegar?"},
        {"role": "assistant", "content": "Ate 3 livros por 14 dias, segundo o regulamento.", "rotulo": "MORGANA"},
        {"role": "user", "content": "Todd, voce concorda?"},
        {"role": "assistant", "content": "Concordo, o regulamento e o que vale.", "rotulo": "TODD"}]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--reps", type=int, default=3); ap.add_argument("--rotulo", default="")
    a = ap.parse_args()
    from campanario_nucleo.service import Campanario
    from campanario_nucleo.v4 import compreensao
    import tempfile
    camp = Campanario(Path(tempfile.mkdtemp(prefix="rc10_ab_")))
    hab = [{"agente": "morgana", "nome": "Morgana"}, {"agente": "todd", "nome": "Todd"}]
    out = RAIZ.parent / "docs" / "validacao" / "rc10" / f"ab_destinatarios_{a.rotulo}_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    ok = n = 0
    try:
        for rep in range(a.reps):
            for msg, esp in CASOS:
                c = compreensao.compreender(camp.motor_v4.aux(), msg, HIST, [], hab)
                acerto = sorted(c.destinatarios) == sorted(esp)
                ok += acerto; n += 1
                with out.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"rep": rep + 1, "msg": msg, "esperado": esp, "obtido": c.destinatarios,
                                        "valida": c.valida, "ok": acerto}, ensure_ascii=False) + "\n")
                print(f"rep{rep+1} {'OK' if acerto else 'X '} {msg!r} -> {c.destinatarios}", flush=True)
    finally:
        camp.close()
    print(f"total {ok}/{n} -> {out}")

if __name__ == "__main__":
    main()
