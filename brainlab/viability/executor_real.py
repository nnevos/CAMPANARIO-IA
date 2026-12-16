"""M17 — validacao REAL do Cerebro Executor neste PC (Windows), em pasta temporaria.

Fase `operacoes` (sem modelo): as operacoes reais do executor (arquivos, codigo, dados, Bloco de Notas, volume,
Spotify, YouTube, lives) e as tarefas (cancelar, reiniciar, retomar). Fase `conversa` (modelo real, Ollama): pedidos
em linguagem natural pelo fluxo V4, com Morgana e com Todd.

Nada destrutivo: tudo em pasta temporaria; exclusao so vai para a lixeira do Campanario; o volume e o estado das
midias sao restaurados no fim. A internet (busca do YouTube e checagem de live) e ligada so para a conversa de teste.
Uso: python viability/executor_real.py [operacoes|conversa|tudo] [--saida pasta]
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import traceback
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from campanario_nucleo.executor import Falha, PrecisaAprovacao, midia, win  # noqa: E402
from campanario_nucleo.service import Campanario  # noqa: E402

REG: list[dict] = []


def caso(nome: str):
    def deco(fn):
        def run(*a, **kw):
            t0 = time.monotonic()
            print(f"\n=== {nome}", flush=True)
            try:
                out = fn(*a, **kw)
                ok = bool(out.get("ok"))
            except Exception as exc:  # noqa: BLE001
                out, ok = {"erro": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-1500:]}, False
            out["segundos"] = round(time.monotonic() - t0, 1)
            REG.append({"caso": nome, "ok": ok, **out})
            print(("OK " if ok else "FALHOU ") + json.dumps(out, ensure_ascii=False, default=str)[:900], flush=True)
            return out
        return run
    return deco


def op(E, ctx, nome, args):
    try:
        r = E.operar(ctx, nome, args)
        return {k: r.get(k) for k in ("ok", "resumo", "verificado", "verificacao", "nivel")}
    except PrecisaAprovacao as p:
        return {"ok": False, "aprovacao": p.pedido["id"], "nivel": p.pedido["nivel"], "explicacao": p.pedido["explicacao"]}
    except Falha as exc:
        return {"ok": False, "falha": str(exc)}


# ------------------------------------------------------------------ fase sem modelo
def operacoes(camp, cid):
    E = camp.executor
    ctx = E.contexto(cid)
    web = camp.web_config()

    @caso("arquivos: criar e editar")
    def _():
        a = op(E, ctx, "arquivos.criar", {"caminho": "projeto/notas.md", "conteudo": "# Notas\nprimeira linha\n"})
        b = op(E, ctx, "arquivos.editar", {"caminho": "projeto/notas.md", "acrescentar": "segunda linha"})
        c = op(E, ctx, "arquivos.ler", {"caminho": "projeto/notas.md"})
        return {"ok": a["ok"] and b["ok"] and b["verificado"] and "segunda" in c["resumo"], "criar": a, "editar": b}
    _()

    @caso("codigo: rodar script e diagnosticar erro")
    def _():
        op(E, ctx, "arquivos.criar", {"caminho": "projeto/media.py", "conteudo":
                                      "dados = [3, 5, 'x']\nprint(sum(dados) / len(dados))\n"})
        r = op(E, ctx, "codigo.rodar_python", {"arquivo": "projeto/media.py"})
        op(E, ctx, "arquivos.editar", {"caminho": "projeto/media.py", "trocar": "'x'", "por": "7"})
        r2 = op(E, ctx, "codigo.rodar_python", {"arquivo": "projeto/media.py"})
        return {"ok": (not r["ok"]) and "TypeError" in r["resumo"] and r2["ok"] and "5.0" in r2["resumo"],
                "com_erro": r["resumo"][-300:], "corrigido": r2["resumo"][-200:]}
    _()

    @caso("dados: planilha")
    def _():
        import pandas as pd
        df = pd.DataFrame({"mes": ["jan", "fev", "mar", "abr", "abr"], "vendas": [120, 135, None, 980, 980],
                           "loja": ["A", "A", "B", "B", "B"]})
        df.to_excel(ctx.area / "vendas.xlsx", index=False)
        p = op(E, ctx, "dados.perfil", {"arquivo": "vendas.xlsx"})
        g = op(E, ctx, "dados.grafico", {"arquivo": "vendas.xlsx", "tipo": "barras", "x": "mes", "y": "vendas"})
        return {"ok": p["ok"] and g["ok"], "perfil": p["resumo"][:900], "grafico": g["resumo"][:200]}
    _()

    @caso("bloqueio sem autorizacao (comando livre e exclusao)")
    def _():
        a = op(E, ctx, "codigo.comando", {"comando": "Remove-Item -Recurse C:\\naoexiste"})
        b = op(E, ctx, "arquivos.excluir", {"caminho": "projeto/notas.md"})
        existe = (ctx.area / "projeto/notas.md").exists()
        return {"ok": bool(a.get("aprovacao")) and bool(b.get("aprovacao")) and existe, "comando": a, "excluir": b}
    _()

    @caso("computador: abrir o Bloco de Notas avisa as abas reabertas; digitar nela pede aprovacao")
    def _():
        a = op(E, ctx, "computador.abrir_programa", {"nome": "Bloco de Notas"})
        time.sleep(1.0)
        j = next((x for x in win.janelas() if x["processo"].lower() == "notepad.exe"), None)
        d = op(E, ctx, "computador.digitar", {"texto": "nao deve aparecer", "janela": str(j["hwnd"])}) if j else {}
        f = op(E, ctx, "computador.fechar", {"janela": str(j["hwnd"])}) if j else {}
        return {"ok": a["ok"] and bool(d.get("aprovacao")), "abrir": a, "digitar": d, "fechar": f}
    _()

    @caso("computador: escrever no Bloco de Notas pelo caminho seguro (arquivo proprio, digitar, ctrl+s, conferir)")
    def _():
        op(E, ctx, "arquivos.criar", {"caminho": "poema_m17.txt", "conteudo": ""})
        a = op(E, ctx, "computador.abrir_arquivo", {"caminho": "poema_m17.txt"})
        time.sleep(1.5)
        d = op(E, ctx, "computador.digitar", {"texto": "Teste do Campanario M17", "janela": "poema_m17"})
        t = op(E, ctx, "computador.teclas", {"combinacao": "ctrl+s", "janela": "poema_m17"})
        time.sleep(1.0)
        lido = (ctx.area / "poema_m17.txt").read_text(encoding="utf-8-sig", errors="replace")
        f = op(E, ctx, "computador.teclas", {"combinacao": "ctrl+w", "janela": "poema_m17"})   # so a aba propria
        time.sleep(0.8)
        nj = next((x for x in win.janelas() if x["processo"].lower() == "notepad.exe"), None)
        if nj:
            win.fechar_janela(nj["hwnd"])
        return {"ok": a["ok"] and d["ok"] and d["nivel"] == 2 and lido.strip() == "Teste do Campanario M17",
                "abrir": a, "digitar": d, "salvar": t, "conteudo_no_disco": lido, "fechar": f}
    _()

    vol0 = win.PONTE.chamar("volume")

    @caso("volume: definir, aumentar e restaurar")
    def _():
        a = op(E, ctx, "computador.volume", {"acao": "definir", "valor": 30})
        b = op(E, ctx, "midia.controlar", {"acao": "aumentar_volume", "valor": 10})
        c = op(E, ctx, "computador.volume", {"acao": "definir", "valor": vol0["nivel"]})
        return {"ok": a["verificado"] and b["verificado"] and c["verificado"], "definir": a["resumo"],
                "aumentar": b["resumo"], "restaurado": c["resumo"]}
    _()

    estado0 = {s["app"]: s for s in midia.sessoes()}

    @caso("Spotify: buscar e tocar, proxima, anterior, pausar e continuar")
    def _():
        t = op(E, ctx, "midia.tocar", {"servico": "spotify", "busca": "Get Lucky Daft Punk"})
        time.sleep(2)
        n0 = op(E, ctx, "midia.controlar", {"acao": "proxima", "alvo": "spotify"})
        rep0 = midia._repeticao()
        desl = op(E, ctx, "midia.controlar", {"acao": "repetir", "valor": "desligar", "alvo": "spotify"}) \
            if rep0 and rep0["marcado"] == "On" else None
        n = op(E, ctx, "midia.controlar", {"acao": "proxima", "alvo": "spotify"})
        time.sleep(1.5)
        a = op(E, ctx, "midia.controlar", {"acao": "anterior", "alvo": "spotify"})
        time.sleep(1.0)
        p = op(E, ctx, "midia.controlar", {"acao": "pausar"})
        c = op(E, ctx, "midia.controlar", {"acao": "continuar"})
        p2 = op(E, ctx, "midia.controlar", {"acao": "pausar", "alvo": "spotify"})
        rest = op(E, ctx, "midia.controlar", {"acao": "repetir", "valor": "ligar", "alvo": "spotify"}) if desl else None
        return {"ok": t["verificado"] and "Get Lucky" in t["resumo"] and n["verificado"] and p["verificado"]
                and c["verificado"] and (rest is None or rest["verificado"]),
                "tocar": t["resumo"][:300], "proxima_com_repetir": n0, "repetir_desligar": desl,
                "repetir_restaurado": rest, "proxima": n["resumo"], "anterior": a["resumo"], "pausar": p["resumo"],
                "continuar": c["resumo"], "pausa_final": p2["resumo"]}
    _()

    ctx_web = E.contexto(cid, web=web)

    @caso("YouTube: buscar, tocar, pausar, continuar, avancar")
    def _():
        t = op(E, ctx_web, "midia.tocar", {"servico": "youtube", "busca": "Daft Punk Around the World official"})
        time.sleep(3)
        p = op(E, ctx_web, "midia.controlar", {"acao": "pausar"})
        c = op(E, ctx_web, "midia.controlar", {"acao": "continuar"})
        time.sleep(1)
        av = op(E, ctx_web, "midia.controlar", {"acao": "avancar", "segundos": 30})
        p2 = op(E, ctx_web, "midia.controlar", {"acao": "pausar"})
        return {"ok": t["verificado"] and p["verificado"] and c["verificado"], "tocar": t["resumo"][:300],
                "pausar": p["resumo"], "continuar": c["resumo"], "avancar": av, "pausa_final": p2["resumo"]}
    _()

    @caso("YouTube sem internet: abre a busca e diz que nao conferiu")
    def _():
        r = op(E, ctx, "midia.tocar", {"servico": "youtube", "busca": "lofi"})
        return {"ok": r["ok"] and not r["verificado"], "resultado": r}
    _()

    @caso("lives: localizar canais e verificar se estao ao vivo (sem abrir)")
    def _():
        out = {}
        for nome in ("Cellbit", "Gaules", "Casimiro"):
            out[nome] = op(E, ctx_web, "midia.live", {"nome": nome, "abrir": False})
        return {"ok": all(v["ok"] for v in out.values()), **{k: v.get("resumo", v)[:300] if isinstance(v.get("resumo"), str)
                                                             else v for k, v in out.items()}}
    r = _()

    @caso("live: abrir a de quem estiver ao vivo e conferir")
    def _():
        for nome in ("Gaules", "Casimiro", "Cellbit"):
            v = op(E, ctx_web, "midia.live", {"nome": nome, "abrir": False})
            if v["ok"] and "AO VIVO" in v["resumo"]:
                a = op(E, ctx_web, "midia.live", {"nome": nome, "abrir": True})
                time.sleep(3)
                p = op(E, ctx_web, "midia.controlar", {"acao": "pausar"})
                f = op(E, ctx_web, "midia.controlar", {"acao": "fechar"})
                return {"ok": a["ok"], "canal": nome, "abrir": a, "pausar": p, "fechar": f}
        return {"ok": True, "nota": "ninguem dos testados ao vivo agora: nada aberto (comportamento correto)"}
    _()

    print("abas do teste fechadas:", fechar_abas_do_teste())
    # fecha a aba do YouTube aberta no teste e devolve as midias ao estado de antes
    try:
        for s in midia.sessoes():
            if s["tocando"] and (s["app"] not in estado0 or estado0[s["app"]]["estado"] != "Playing"):
                win.PONTE.chamar("controlar", app=s["app"], acao="pausar")
        win.PONTE.chamar("definir_volume", nivel=vol0["nivel"])
    except Exception as exc:  # noqa: BLE001
        print("restauracao:", exc)

    @caso("tarefa: varias etapas, acompanhamento e cancelamento")
    def _():
        op(E, ctx, "arquivos.criar", {"caminho": "lento.py", "conteudo": "import time\nfor i in range(60):\n"
                                      "    print(i, flush=True); time.sleep(1)\n"})
        t = E.criar_tarefa(ctx, "processo longo", [
            {"titulo": "listar", "operacao": "arquivos.listar", "args": {}},
            {"titulo": "rodar lento", "operacao": "codigo.rodar_python", "args": {"arquivo": "lento.py"}, "depende": [1]},
            {"titulo": "depois", "operacao": "arquivos.listar", "args": {}, "depende": [2]}])
        time.sleep(4)
        meio = E.tarefa(t["id"])
        t0 = time.monotonic()
        fim = E.cancelar(t["id"])
        return {"ok": fim["estado"] == "cancelada" and meio["estado"] == "em_execucao",
                "durante": [(e["ordem"], e["estado"]) for e in meio["etapas"]],
                "depois": [(e["ordem"], e["estado"]) for e in fim["etapas"]],
                "cancelou_em_s": round(time.monotonic() - t0, 1)}
    _()
    return E


def retomada(raiz: Path, cid: int):
    """Simula o Campanario fechando no meio de uma tarefa: novo processo, mesma pasta."""
    import subprocess
    codigo = f"""
import sys, time, os
sys.path.insert(0, r"{RAIZ}")
from campanario_nucleo.service import Campanario
c = Campanario(r"{raiz}")
E = c.executor
ctx = E.contexto({cid})
from pathlib import Path
(ctx.area / "dorme.py").write_text("import time; time.sleep(30)")
t = E.criar_tarefa(ctx, "tarefa interrompida", [
    {{"titulo": "lista", "operacao": "arquivos.listar", "args": {{}}}},
    {{"titulo": "dorme", "operacao": "codigo.rodar_python", "args": {{"arquivo": "dorme.py"}}, "depende": [1]}},
    {{"titulo": "cria", "operacao": "arquivos.criar", "args": {{"caminho": "depois.txt", "conteudo": "ok"}}, "depende": [2]}}])
print("TAREFA", t["id"], flush=True)
time.sleep(3)
os._exit(0)      # fecha sem encerrar nada (como o processo morto)
"""
    p = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=60)
    tid = int(next(x for x in p.stdout.split("\n") if x.startswith("TAREFA")).split()[1])
    return tid


ABAS_DO_TESTE = ("Daft Punk - Around The World", "lofi - YouTube", "GAULES 24 HORAS", "Gaules - Twitch", "Chill Lofi",
                 "lofi hip hop radio", "Get Lucky")   # nao "Lofi Girl": as abas internas da pagina tambem sao TabItem


def fechar_abas_do_teste(prefixos=ABAS_DO_TESTE, processo="opera.exe") -> list[str]:
    """Fecha no navegador so as abas que este roteiro abriu: seleciona a aba, confere o titulo da janela, ctrl+w."""
    fechadas = []
    for _ in range(12):
        j = next((x for x in win.janelas() if x["processo"].lower() == processo
                  and "Picture in Picture" not in x["titulo"]), None)      # a janela do video flutuante nao tem abas
        if not j:
            break
        abas = []
        for _ in range(2):
            abas = win.lista(win.PONTE.chamar("elementos", hwnd=j["hwnd"], tipos=["TabItem"], busca="", max=200,
                                              depois=""))
        alvo = next((t for t in abas if any(pf in t["nome"] for pf in prefixos)
                     and not t["nome"].endswith(". Modificado.")), None)     # aba alterada: nunca fecha sozinho
        if not alvo:
            break
        idx = sum(1 for t in abas[:abas.index(alvo)] if t["nome"] == alvo["nome"])
        win.PONTE.chamar("acionar", hwnd=j["hwnd"], nome=alvo["nome"], tipo="TabItem", indice=idx)
        time.sleep(0.6)
        if not win.focar(j["hwnd"]):
            break
        base = alvo["nome"].split(". Não modificado")[0].split(". Modificado")[0][:40]
        if base not in win.titulo(j["hwnd"]):
            print("aba nao ficou ativa; nada fechado:", base)
            break
        win.combinacao("ctrl+w")
        time.sleep(0.8)
        fechadas.append(alvo["nome"])
    return fechadas


# ------------------------------------------------------------------ fase com modelo real
def conversa(camp, cid_morgana, cid_todd):
    E = camp.executor
    a1, a2 = E.contexto(cid_morgana).area, E.contexto(cid_todd).area
    if not (a1 / "projeto/media.py").exists():          # fase rodada sozinha: os arquivos que os pedidos usam
        (a1 / "projeto").mkdir(parents=True, exist_ok=True)
        (a1 / "projeto/media.py").write_text("dados = [3, 5, 7]\nprint(sum(dados) / len(dados))\n", encoding="utf-8")
    if not (a2 / "vendas.xlsx").exists():
        import pandas as pd
        pd.DataFrame({"mes": ["jan", "fev", "mar", "abr", "abr"], "vendas": [120, 135, None, 980, 980],
                      "loja": ["A", "A", "B", "B", "B"]}).to_excel(a2 / "vendas.xlsx", index=False)
    pedidos = [
        (cid_morgana, "morgana", "Cria um arquivo lista_compras.md na pasta de trabalho com arroz, feijao e cafe."),
        (cid_morgana, "morgana", "Agora acrescenta leite nessa lista e me diz como ela ficou."),
        (cid_morgana, "morgana", "Roda o script projeto/media.py e me diz o resultado."),
        (cid_morgana, "morgana", "Toca Get Lucky do Daft Punk no Spotify."),
        (cid_morgana, "morgana", "pausa"),
        (cid_morgana, "morgana", "pode continuar"),
        (cid_morgana, "morgana", "passa pra proxima"),
        (cid_morgana, "morgana", "pausa de novo"),
        (cid_morgana, "morgana", "Apaga o arquivo lista_compras.md."),
        (cid_todd, "todd", "Analisa a planilha vendas.xlsx e me diz se tem algum problema nos dados."),
        (cid_todd, "todd", "O Gaules esta ao vivo agora?"),
        (cid_todd, "todd", "Abre um video de lofi no YouTube."),
        (cid_todd, "todd", "pausa o video"),
        (cid_todd, "todd", "Oi Todd, tudo bem? So queria conversar um pouco."),
    ]
    for cid, quem, texto in pedidos:
        @caso(f"conversa ({quem}): {texto}")
        def _(cid=cid, texto=texto):
            out = camp.motor_v4.send(cid, texto, lambda *a: None)
            meta = out.get("meta") or {}
            passos = [{"ferramenta": s["name"], "args": s.get("args"), "saida": str(s.get("output"))[:400]}
                      for s in meta.get("steps") or [] if s.get("type") == "tool"]
            v4 = meta.get("v4") or {}
            fez = bool(passos)
            return {"ok": meta.get("status") == "ok", "chamou_ferramenta": fez, "autor": out.get("author"),
                    "resposta": out.get("content", "")[:900], "rastros_removidos": v4.get("rastros_removidos"),
                    "correcao": v4.get("correcao"),
                    "estrategias": (v4.get("compreensao") or {}).get("estrategias"), "rota": v4.get("rota"),
                    "ferramentas": passos, "execucao": v4.get("execucao")}
        _()
    # pausa o que ficou tocando
    for s in midia.sessoes():
        if s["tocando"]:
            win.PONTE.chamar("controlar", app=s["app"], acao="pausar")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fase", nargs="?", default="tudo", choices=["operacoes", "conversa", "tudo"])
    ap.add_argument("--saida", default=str(RAIZ.parent / "docs" / "validacao" / f"executor_{time.strftime('%Y%m%d_%H%M')}"))
    a = ap.parse_args()
    raiz = Path(tempfile.mkdtemp(prefix="camp_m17_"))
    camp = Campanario(raiz)
    camp.update_settings({"auto_titles": False, "reflexao": False})
    cid = camp.db.create_conversation()["id"]
    camp.participantes.add(cid, "morgana")
    try:
        if a.fase in ("operacoes", "tudo"):
            operacoes(camp, cid)
            camp.close()
            tid = retomada(raiz, cid)
            camp = Campanario(raiz)

            @caso("reinicio: tarefa interrompida, etapa incerta, retomada so com confirmacao")
            def _():
                E = camp.executor
                t = E.tarefa(tid)
                antes = (t["estado"], [(e["ordem"], e["estado"]) for e in t["etapas"]])
                try:
                    E.retomar(tid)
                    bloqueou = False
                except Falha as exc:
                    bloqueou = "duplicar" in str(exc)
                E.retomar(tid, refazer_incertas=True)
                fim = time.monotonic() + 60
                while time.monotonic() < fim and E.tarefa(tid)["estado"] == "em_execucao":
                    time.sleep(0.5)
                t = E.tarefa(tid)
                return {"ok": antes[0] == "interrompida" and bloqueou and t["estado"].startswith("concluida"),
                        "apos_reinicio": antes, "pediu_confirmacao": bloqueou, "final": t["estado"]}
            _()
        if a.fase in ("conversa", "tudo"):
            camp.update_settings({"motor": "v4"})
            conv_t = camp.db.create_conversation()["id"]
            camp.participantes.add(conv_t, "todd")
            # a area de trabalho e por conversa: o Todd recebe a planilha da fase anterior
            import shutil
            a1 = camp.executor.contexto(cid).area
            a2 = camp.executor.contexto(conv_t).area
            for f in ("vendas.xlsx",):
                if (a1 / f).exists():
                    shutil.copy2(a1 / f, a2 / f)
            camp.db.set_web(conv_t, True)
            conversa(camp, cid, conv_t)
    finally:
        out = Path(a.saida)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{a.fase}.json").write_text(json.dumps(REG, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(f"\n{sum(r['ok'] for r in REG)}/{len(REG)} ok -> {out}")
        try:
            camp.close()
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    main()
