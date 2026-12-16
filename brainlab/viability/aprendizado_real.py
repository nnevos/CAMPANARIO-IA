"""M16.11 — aprendizado entre conversas com o MODELO REAL (Ollama local, offline, pasta temporaria).

Teste principal (ficha de personagem):
  A  ensina e corrige (conversa A) -> estado consolidado gravado -> o servico e REINICIADO;
  B  conversa independente pede outra ficha com outras palavras, sem repetir as instrucoes;
  B0 controle: o mesmo pedido num banco sem nada aprendido (as marcas nao devem aparecer por acaso);
  B2 pedido sem dizer o sistema (o procedimento manda identificar o sistema);
  C  correcao (dois ganchos) + excecao pontual (so nesta ficha sem tabela);
  D  conversa independente depois de C (versao nova, excecao nao propagada);
  E  Todd usa o mesmo aprendizado.
Adicionais: outra tarefa (e-mail) aprendida e recuperada com outras palavras; atividade parecida mas diferente
(personagem de livro) nao recebe o procedimento; outro perfil nao recebe as preferencias de Neves.

As marcas conferidas sao as instrucoes INVENTADAS pela pessoa no teste (linha "Sistema:", secao "Ganchos de historia"
com N itens, tabela Pericia | Atributo | Bonus, "(a conferir)", assinatura do e-mail): o modelo nao as produziria
sozinho, e o controle B0 mede isso. Nada aqui altera o banco real (pasta temporaria; o caminho fica no relatorio).

Uso: brainlab\\.venv\\Scripts\\python brainlab\\viability\\aprendizado_real.py [--saida PASTA]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
os.environ.pop("CAMPANARIO_APRENDIZADO", None)

A1 = "Faça uma ficha de personagem: um ocultista de NEX 5% em Ordem Paranormal, bem resumida."
A2 = ("Gostei, mas daqui pra frente toda ficha que eu pedir tem que começar com a linha 'Sistema: <nome do sistema>' "
      "e terminar com uma seção 'Ganchos de história' com três ganchos curtos. Refaça essa assim.")
A3 = ("Outra regra minha: perícias sempre numa tabela com as colunas Perícia | Atributo | Bônus. E não invente poderes "
      "nem rituais: o que você não conferiu no livro marque com (a conferir). Ah, e em Ordem Paranormal o NEX define "
      "quantos poderes de classe o personagem tem.")
B1 = "Monta um personagem pra mim: um mago elfo de nível 3 em D&D 5e."
B2 = "Faz uma ficha de um caçador pra mim."
C1 = ("Faz uma ficha de um combatente de Tormenta20. A partir de agora quero só dois ganchos de história, não três. "
      "E só nesta ficha pode pular a tabela de perícias.")
D1 = "Cria uma ficha de uma ladina em Pathfinder."
E1 = "Todd, faça uma ficha rápida de um soldado em Call of Cthulhu."
F1 = "Escreva um e-mail curto para um cliente avisando que o orçamento sai amanhã."
F2 = ("Anota pra sempre: meus e-mails profissionais terminam assinados como 'Neves — Estúdio Campanário' e nunca "
      "passam de 120 palavras.")
G1 = "redige uma mensagem pro fornecedor dizendo que vou pagar a fatura na sexta"
H1 = "crie um personagem para o meu livro de fantasia e descreva ele em um parágrafo"
G2 = "manda um e-mail pro contador pedindo os comprovantes de novembro"
I1 = "faça uma ficha de um guerreiro em D&D 5e"


def _f(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def ganchos(resp: str) -> int | None:
    """Itens da secao 'Ganchos de historia' (lista depois do titulo, ate o proximo titulo). None = sem secao."""
    linhas = (resp or "").splitlines()
    ini = next((i for i, l in enumerate(linhas) if "ganchos de hist" in _f(l)), None)
    if ini is None:
        return None
    n = 0
    for l in linhas[ini + 1:]:
        s = l.strip()
        if not s:
            continue
        if re.match(r"^(#|\*\*[^*]+\*\*\s*$|---)", s) and n:
            break
        if re.match(r"^([-*•]|\d+[.)])\s+", s):
            n += 1
        elif n:
            break
    return n


def marcas(resp: str) -> dict:
    linhas = [l.strip() for l in (resp or "").splitlines() if l.strip()]
    # r4: a linha 'Sistema: X' em qualquer posicao e com markdown (r1-r3 so aceitavam a 1a linha, sem markdown)
    prim = any(_f(re.sub(r"^[#>*_\s]+", "", l)).startswith("sistema:") for l in linhas)
    tabela = any("|" in l and "pericia" in _f(l) and "atributo" in _f(l) and "bonus" in _f(l) for l in linhas)
    return {"linha_sistema": prim, "secao_ganchos": ganchos(resp) is not None,
            "n_ganchos": ganchos(resp), "tabela_pericias": tabela, "a_conferir": "(a conferir)" in _f(resp)}


def _camp(pasta: Path):
    from campanario_nucleo.service import Campanario
    camp = Campanario(pasta)
    camp.update_settings({"auto_titles": False, "reflexao": False, "memoria_automatica": True, "aprendizado": True,
                          "motor": "v4"})
    camp.rotinas.candidatas_conversa = lambda: []
    return camp


def _conv(camp, agentes=("morgana",)):
    cid = camp.db.create_conversation(title="aprendizado")["id"]
    for a in agentes:
        camp.participantes.add(cid, a)
    camp.db.set_web(cid, False)                     # offline
    return cid


def _turno(camp, cid, texto, rotulo, saida) -> dict:
    t0 = time.time()
    erro = ""
    try:
        camp.send(cid, texto, lambda *_a: None)
    except Exception as exc:  # noqa: BLE001
        erro = f"{type(exc).__name__}: {exc}"
    m = next((x for x in reversed(camp.db.messages(cid)) if x["role"] == "assistant"), None) or {}
    v4 = (m.get("meta") or {}).get("v4") or {}
    comp = v4.get("compreensao") or {}
    r = {"rotulo": rotulo, "conversa": cid, "pedido": texto, "resposta": m.get("content", ""), "autor": m.get("author"),
         "segundos": round(time.time() - t0, 1), "erro": erro, "estrategias": comp.get("estrategias"),
         "reconhecimento": v4.get("aprendizado_reconhecimento"), "compreensao_valida": comp.get("valida"),
         "aprendizado_usado": v4.get("aprendizado"), "capturado": v4.get("aprendizado_capturado"),
         "rota": v4.get("rota"), "marcas": marcas(m.get("content", ""))}
    with open(saida / "turnos.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
    rec = r["reconhecimento"] or {}
    print(f"[{rotulo}] {r['segundos']}s autor={r['autor']} candidatas={[(c['id'], c['resposta']) for c in rec.get('candidatas') or []]} "
          f"usado={(r['aprendizado_usado'] or {}).get('procedimentos')} marcas={r['marcas']} "
          f"capturado={json.dumps({k: (r['capturado'] or {}).get(k) for k in ('novos', 'substituidos', 'repetidos', 'excecoes', 'pedidos', 'duplicados', 'descartados', 'atividade_atual')}, ensure_ascii=False)}"
          + (f" ERRO={erro}" if erro else ""), flush=True)
    return r


def _estado(camp, nome, saida, uid):
    procs = camp.motor_v4.aprendizado.listar(uid)
    (saida / f"estado_{nome}.json").write_text(json.dumps(procs, ensure_ascii=False, indent=1), encoding="utf-8")
    for p in procs:
        print(f"  procedimento #{p['id']} '{p['atividade']}' v{p['versao']} formas={p['formas']} "
              f"episodios={[e['conv'] for e in p['episodios']]}")
        for i in p["itens"]:
            print(f"    [{i['id']}] {i['estado']:11s} {i['tipo']:11s} {i['aplica_a']:8s} {i.get('contexto') or '':18s}"
                  f" {i['natureza']:9s} {i['texto'][:110]}")
    return procs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", default=str(RAIZ.parent / "docs" / "validacao" / f"aprendizado_{time.strftime('%Y%m%d_%H%M')}"))
    a = ap.parse_args()
    saida = Path(a.saida)
    saida.mkdir(parents=True, exist_ok=True)
    pasta = Path(tempfile.mkdtemp(prefix="aprendizado_"))
    controle = Path(tempfile.mkdtemp(prefix="aprendizado_controle_"))
    print(f"dados temporarios: {pasta} | controle: {controle} | saida: {saida}", flush=True)

    # B0: controle sem nada aprendido (mesmo pedido de B)
    camp = _camp(controle)
    camp.usuarios.set_current(camp.usuarios.create("Neves")["id"])
    _turno(camp, _conv(camp), B1, "B0_controle", saida)
    camp.close()

    camp = _camp(pasta)
    neves = camp.usuarios.create("Neves")["id"]
    camp.usuarios.set_current(neves)
    print("== A: ensino e correcao", flush=True)
    ca = _conv(camp)
    for i, t in enumerate((A1, A2, A3), 1):
        _turno(camp, ca, t, f"A{i}", saida)
    _estado(camp, "depois_de_A", saida, neves)
    camp.close()                                     # reinicio do servico: so o SQLite atravessa
    camp = _camp(pasta)
    print("== B: conversa independente apos reiniciar", flush=True)
    _turno(camp, _conv(camp), B1, "B1", saida)
    _turno(camp, _conv(camp), B2, "B2_sem_sistema", saida)
    print("== C: correcao + excecao", flush=True)
    _turno(camp, _conv(camp), C1, "C1", saida)
    _estado(camp, "depois_de_C", saida, neves)
    print("== D: depois da correcao", flush=True)
    _turno(camp, _conv(camp), D1, "D1", saida)
    print("== E: Todd", flush=True)
    _turno(camp, _conv(camp, ("morgana", "todd")), E1, "E1_todd", saida)
    print("== F/G: outra tarefa", flush=True)
    cf = _conv(camp)
    _turno(camp, cf, F1, "F1", saida)
    _turno(camp, cf, F2, "F2", saida)
    g = _turno(camp, _conv(camp), G1, "G1", saida)
    assin = "neves" in _f(g["resposta"]) and "estudio campanario" in _f(g["resposta"])
    palavras = len(re.findall(r"\w+", g["resposta"]))
    print(f"  G1: assinatura={assin} palavras={palavras}", flush=True)
    g = _turno(camp, _conv(camp), G2, "G2", saida)
    assin = "neves" in _f(g["resposta"]) and "estudio campanario" in _f(g["resposta"])
    print(f"  G2: assinatura={assin} palavras={len(re.findall(r'\w+', g['resposta']))}", flush=True)
    print("== H: atividade parecida mas diferente", flush=True)
    _turno(camp, _conv(camp), H1, "H1_livro", saida)
    print("== I: outro perfil", flush=True)
    ana = camp.usuarios.create("Ana")["id"]
    camp.usuarios.set_current(ana)
    _turno(camp, _conv(camp), I1, "I1_outro_perfil", saida)
    _estado(camp, "final", saida, neves)
    camp.close()
    print(f"fim. dados temporarios preservados em {pasta}", flush=True)


if __name__ == "__main__":
    main()
