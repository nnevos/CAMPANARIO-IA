"""Capacidade 3 — Controle do Computador (M17; Windows).

Antes de agir: identifica o programa (apps do menu Iniciar, inclusive os da Microsoft Store) ou a janela (titulo,
processo, hwnd); com mais de uma janela possivel, devolve as opcoes em vez de escolher. Depois de agir: confere o
efeito que o sistema consegue ler (janela nova apareceu, janela sumiu, foco mudou, volume lido de volta, valor do
campo lido de volta). Clique e teclas em programas de terceiros nao tem como ser conferidos em geral: o resultado diz
isso (`verificado` False) e mostra o titulo da janela antes e depois.

Consequencia declarada (`consequencia`): clicar, digitar, acionar ou teclar em outro programa pode enviar mensagem,
publicar, comprar ou apagar. Quem chama declara: nenhuma | altera_local | envia_ou_publica | compra | apaga |
sistema. envia/compra/apaga -> nivel 4 (aprovacao imediatamente antes); sistema -> 3; o resto -> 2.
"""
from __future__ import annotations

import time
from pathlib import Path
import unicodedata

from . import win
from .arquivos import nivel_caminhos, resolver
from .registro import Ctx, Falha, arg, operacao, resultado

CONSEQUENCIAS = {"nenhuma": 2, "altera_local": 2, "sistema": 3, "envia_ou_publica": 4, "compra": 4, "apaga": 4}
_APPS_CACHE: dict = {"quando": 0, "apps": []}


def _fold(t: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", (t or "").lower()) if not unicodedata.combining(ch))


def _nivel_consequencia(c: Ctx, a: dict) -> int:
    return CONSEQUENCIAS.get(a.get("consequencia") or "altera_local", 2)


def apps() -> list[dict]:
    if time.time() - _APPS_CACHE["quando"] > 600 or not _APPS_CACHE["apps"]:
        _APPS_CACHE["apps"] = win.lista(win.PONTE.chamar("apps", tempo=30))
        _APPS_CACHE["quando"] = time.time()
    return _APPS_CACHE["apps"]


def achar_app(nome: str) -> dict:
    n = _fold(nome).strip()
    if not n:
        raise Falha("diga o nome do programa")
    todos = apps()
    exatos = [x for x in todos if _fold(x["nome"]) == n]
    comeca = [x for x in todos if _fold(x["nome"]).startswith(n)]
    contem = [x for x in todos if n in _fold(x["nome"])]
    cands = exatos or comeca or contem
    if not cands:
        raise Falha(f"nenhum programa chamado '{nome}' no menu Iniciar")
    if len(cands) > 1 and not exatos:
        curtos = sorted(cands, key=lambda x: len(x["nome"]))
        if len(curtos[0]["nome"]) < len(curtos[1]["nome"]) and _fold(curtos[0]["nome"]).startswith(n):
            return curtos[0]
        raise Falha("mais de um programa corresponde: " + "; ".join(x["nome"] for x in cands[:10]))
    return cands[0]


def _proprias(ctx: Ctx) -> dict:
    return (ctx.executor.estado_get("janelas_proprias") if ctx.executor else None) or {}


def _propria(ctx: Ctx, j: dict) -> bool:
    """Janela que o Campanario abriu para um arquivo DELE (abrir_arquivo) e que ainda mostra esse arquivo."""
    nome = _proprias(ctx).get(str(j["hwnd"]))
    return bool(nome) and _fold(Path(nome).stem) in _fold(j["titulo"])


def _nivel_janela(ctx: Ctx, a: dict) -> int:
    """M17 (uso real, 16/12): o Bloco de Notas reabriu documentos da pessoa e o texto de teste foi digitado no meio de
    um deles. Escrever, mandar atalhos ou clicar em janela de OUTRO programa pode alterar um documento da pessoa:
    nivel 3 (aprovacao, mostrando o titulo da janela). Na janela de um arquivo que o proprio Campanario abriu, vale a
    consequencia declarada (2 por padrao)."""
    base = _nivel_consequencia(ctx, a)
    if not a.get("janela"):
        a["_alvo"] = "janela que estiver na frente (nao indicada)"
        return max(3, base)
    try:
        j = win.achar_janela(a["janela"])
    except LookupError as exc:
        raise Falha(str(exc)) from None
    a["_alvo"] = f"janela \"{j['titulo']}\" ({j['processo']})"
    return base if _propria(ctx, j) else max(3, base)


def _abas(hwnd: int) -> list[str]:
    try:
        els = win.lista(win.PONTE.chamar("elementos", hwnd=hwnd, tipos=["TabItem"], busca="", max=60, depois=""))
    except Exception:  # noqa: BLE001
        return []
    return [e["nome"] for e in els]


def _janela(a: dict) -> dict:
    try:
        return win.achar_janela(arg(a, "janela", obrigatorio=True))
    except LookupError as exc:
        raise Falha(str(exc)) from None


@operacao("computador.programas", "Lista programas instalados (menu Iniciar) que contem um texto.", nivel=0)
def programas(ctx: Ctx, a: dict) -> dict:
    n = _fold(a.get("busca") or "")
    lst = [x for x in apps() if n in _fold(x["nome"])][:60]
    return resultado(True, f"{len(lst)} programas" + (f" com '{a.get('busca')}'" if n else "") + ":\n" +
                     "\n".join(x["nome"] for x in lst), True, "lista do menu Iniciar", {"programas": lst})


@operacao("computador.abrir_programa", "Abre um programa instalado pelo nome (como no menu Iniciar).", nivel=2,
          idempotente=False, efeitos="abre um programa")
def abrir_programa(ctx: Ctx, a: dict) -> dict:
    app = achar_app(str(arg(a, "nome", obrigatorio=True)))
    antes = {j["hwnd"] for j in win.janelas()}
    win.abrir(f"shell:AppsFolder\\{app['id']}")
    nova = None
    for _ in range(40):
        time.sleep(0.25)
        js = win.janelas()
        novas = [j for j in js if j["hwnd"] not in antes]
        alvo = _fold(app["nome"]).split()[0]
        nova = next((j for j in novas if alvo in _fold(j["titulo"]) or alvo in _fold(j["processo"])), None) or \
            (novas[0] if novas else None)
        if nova:
            break
    if not nova:      # ja estava aberto: o Windows so traz a janela existente para a frente
        js = win.janelas()
        alvo = _fold(app["nome"]).split()[0]
        ja = next((j for j in js if alvo in _fold(j["titulo"]) or alvo in _fold(j["processo"])), None)
        if ja:
            return resultado(True, f"{app['nome']} ja estava aberto: janela \"{ja['titulo']}\"", True,
                             "janela do programa encontrada", {"janela": ja})
        return resultado(False, f"pedi ao Windows para abrir {app['nome']}, mas nenhuma janela apareceu em 10 s", False,
                         "nenhuma janela nova", {"app": app})
    time.sleep(0.8)
    abas = _abas(nova["hwnd"])
    titulo = win.titulo(nova["hwnd"]) or nova["titulo"]
    aviso = ""
    if len(abas) > 1:
        aviso = (f"\nATENCAO: a janela reabriu {len(abas)} abas/documentos da pessoa ({'; '.join(abas[:8])}). Nao "
                 "digite nela: para escrever algo novo, crie o arquivo com arquivos.criar e abra com "
                 "computador.abrir_arquivo.")
    return resultado(True, f"{app['nome']} aberto: janela \"{titulo}\" ({nova['processo']}){aviso}", True,
                     "janela nova apareceu", {"janela": {**nova, "titulo": titulo}, "abas": abas})


@operacao("computador.abrir_arquivo", "Abre um arquivo no programa padrao dele (ex.: um .txt criado pelo Campanario "
          "abre no Bloco de Notas). E o jeito seguro de escrever num programa: crie o arquivo e abra.",
          nivel=lambda c, a: nivel_caminhos(c, 2, a.get("caminho")), idempotente=False,
          efeitos="abre o arquivo num programa")
def abrir_arquivo(ctx: Ctx, a: dict) -> dict:
    import os
    p = resolver(ctx, arg(a, "caminho", obrigatorio=True))
    if not p.exists():
        raise Falha(f"arquivo nao encontrado: {p}")
    antes = {j["hwnd"] for j in win.janelas()}
    os.startfile(str(p))  # noqa: S606 - arquivo resolvido e dentro das pastas permitidas (nivel acima disso)
    alvo = _fold(p.stem)
    j = None
    for _ in range(40):
        time.sleep(0.25)
        j = next((x for x in win.janelas() if alvo in _fold(x["titulo"])), None)
        if j:
            break
    if not j:
        return resultado(True, f"pedi ao Windows para abrir {p}, mas nao vi uma janela com o nome do arquivo", False,
                         "nenhuma janela com o nome do arquivo em 10 s")
    if ctx.executor and str(p).startswith(str(ctx.area)):
        ctx.executor.estado_set("janelas_proprias", {**_proprias(ctx), str(j["hwnd"]): str(p)})
    return resultado(True, f"aberto: \"{j['titulo']}\" ({j['processo']})" +
                     (" (janela que ja existia)" if j["hwnd"] in antes else ""), True,
                     "janela com o nome do arquivo encontrada", {"janela": j, "caminho": str(p)})


@operacao("computador.fechar", "Fecha uma janela ou programa pedindo para fechar (o programa pode perguntar se salva).",
          nivel=2, idempotente=True, efeitos="fecha a janela", riscos="trabalho nao salvo depende do proprio programa")
def fechar(ctx: Ctx, a: dict) -> dict:
    j = _janela(a)
    win.fechar_janela(j["hwnd"])
    for _ in range(20):
        time.sleep(0.25)
        if not win.existe(j["hwnd"]):
            return resultado(True, f"fechada: \"{j['titulo']}\" ({j['processo']})", True, "a janela nao existe mais")
    return resultado(False, f"pedi para fechar \"{j['titulo']}\", mas ela continua aberta (talvez perguntando se "
                     "salva)", False, "a janela ainda existe", {"janela": j})


@operacao("computador.encerrar_processo", "Encerra a forca um processo (perde o que nao foi salvo).", nivel=3,
          idempotente=True, efeitos="mata o processo", riscos="perde dados nao salvos daquele programa")
def encerrar_processo(ctx: Ctx, a: dict) -> dict:
    import psutil
    nome = str(arg(a, "processo", obrigatorio=True)).lower()
    procs = [p for p in psutil.process_iter(["name", "pid"]) if (p.info["name"] or "").lower() in (nome, nome + ".exe")]
    if not procs:
        raise Falha(f"nenhum processo {nome}")
    for p in procs:
        try:
            p.kill()
        except psutil.Error:
            pass
    time.sleep(1)
    vivos = [p.pid for p in procs if p.is_running()]
    return resultado(not vivos, f"{len(procs) - len(vivos)} de {len(procs)} processos {nome} encerrados", not vivos,
                     "processos conferidos")


@operacao("computador.janelas", "Lista as janelas abertas (titulo, programa, qual esta na frente).", nivel=0)
def janelas(ctx: Ctx, a: dict) -> dict:
    js = win.janelas()
    return resultado(True, "\n".join(f"[{j['hwnd']}] {'* ' if j['frente'] else ''}{j['titulo'][:80]} ({j['processo']})"
                                     + (" [minimizada]" if j["minimizada"] else "") for j in js), True,
                     "lido do Windows", {"janelas": js})


@operacao("computador.focar", "Traz uma janela para a frente.", nivel=2)
def focar(ctx: Ctx, a: dict) -> dict:
    j = _janela(a)
    ok = win.focar(j["hwnd"])
    return resultado(ok, f"{'na frente' if ok else 'nao consegui trazer para a frente'}: \"{j['titulo']}\"", ok,
                     "janela da frente conferida", {"janela": j})


@operacao("computador.elementos", "Lista os elementos de interface de uma janela (botoes, campos, links...), com "
          "busca opcional por nome.", nivel=0)
def elementos(ctx: Ctx, a: dict) -> dict:
    j = _janela(a)
    tipos = a.get("tipos") or []
    if isinstance(tipos, str):
        tipos = [t.strip() for t in tipos.split(",") if t.strip()]
    els = win.lista(win.PONTE.chamar("elementos", hwnd=j["hwnd"], tipos=tipos, busca=a.get("busca") or "",
                                     max=int(a.get("max") or 120), depois=""))
    if not els:      # apps Chromium/Electron ligam a acessibilidade so depois da primeira consulta
        time.sleep(1.0)
        els = win.lista(win.PONTE.chamar("elementos", hwnd=j["hwnd"], tipos=tipos, busca=a.get("busca") or "",
                                         max=int(a.get("max") or 120), depois=""))
    return resultado(True, f"\"{j['titulo']}\": {len(els)} elementos\n" +
                     "\n".join(f"- {e['tipo']}: {e['nome'][:90]}" + ("" if e["ativo"] else " (desativado)")
                               for e in els), True, "arvore de acessibilidade do Windows", {"elementos": els})


@operacao("computador.acionar", "Aciona (clica) um elemento de interface pelo nome exato numa janela. Declare a "
          "consequencia.", nivel=_nivel_consequencia, idempotente=False,
          efeitos="aciona o elemento como um clique", riscos="depende do que o botao faz no programa")
def acionar(ctx: Ctx, a: dict) -> dict:
    j = _janela(a)
    antes = j["titulo"]
    como = win.PONTE.chamar("acionar", hwnd=j["hwnd"], nome=str(arg(a, "elemento", obrigatorio=True)),
                            tipo=a.get("tipo") or "", indice=int(a.get("indice") or 0))
    time.sleep(0.6)
    depois = win.titulo(j["hwnd"]) if win.existe(j["hwnd"]) else "(janela fechada)"
    return resultado(True, f"acionado ({como}): \"{a['elemento']}\" em \"{antes}\". Titulo depois: \"{depois}\"", False,
                     "o Windows aceitou o acionamento; o efeito dentro do programa nao e conferido em geral",
                     {"antes": antes, "depois": depois})


@operacao("computador.preencher", "Preenche um campo de texto (pelo nome do elemento) numa janela; o valor e relido.",
          nivel=_nivel_consequencia, idempotente=True, efeitos="escreve no campo")
def preencher(ctx: Ctx, a: dict) -> dict:
    j = _janela(a)
    valor = str(arg(a, "valor", ""))
    lido = win.PONTE.chamar("valor", hwnd=j["hwnd"], nome=str(arg(a, "campo", obrigatorio=True)),
                            tipo=a.get("tipo") or "", indice=int(a.get("indice") or 0), valor=valor)
    ok = (lido or "") == valor
    return resultado(ok, f"campo \"{a['campo']}\" = \"{lido}\"", ok, "valor relido do campo" if ok else
                     "o campo mostra outro valor", {"lido": lido})


@operacao("computador.digitar", "Digita um texto numa janela (indique a janela). Em janela de outro programa pede "
          "aprovacao (pode alterar um documento da pessoa); na janela de um arquivo aberto por abrir_arquivo, nao.",
          nivel=_nivel_janela,
          idempotente=False, efeitos="digita no programa")
def digitar(ctx: Ctx, a: dict) -> dict:
    if a.get("janela"):
        j = _janela(a)
        if not win.focar(j["hwnd"]):
            raise Falha(f"nao consegui trazer \"{j['titulo']}\" para a frente; nada foi digitado")
    texto = str(arg(a, "texto", obrigatorio=True))
    frente = next((x for x in win.janelas() if x["frente"]), None)
    win.digitar(texto)
    return resultado(True, f"digitados {len(texto)} caracteres em \"{(frente or {}).get('titulo', '?')}\"", False,
                     "o Windows recebeu as teclas; o conteudo do programa nao e lido de volta")


@operacao("computador.teclas", "Envia um atalho de teclado (ex.: ctrl+s, alt+tab, f5) para a janela da frente ou a "
          "indicada.", nivel=_nivel_janela, idempotente=False, efeitos="aciona o atalho no programa")
def teclas(ctx: Ctx, a: dict) -> dict:
    antes = ""
    if a.get("janela"):
        j = _janela(a)
        if not win.focar(j["hwnd"]):
            raise Falha(f"nao consegui trazer \"{j['titulo']}\" para a frente; nenhuma tecla enviada")
        antes = j["titulo"]
    try:
        win.combinacao(str(arg(a, "combinacao", obrigatorio=True)))
    except ValueError as exc:
        raise Falha(str(exc)) from None
    time.sleep(0.4)
    frente = next((j for j in win.janelas() if j["frente"]), None)
    return resultado(True, f"atalho {a['combinacao']} enviado" + (f" para \"{antes}\"" if antes else "") +
                     f". Janela da frente agora: \"{(frente or {}).get('titulo', '?')}\"", False,
                     "o efeito dentro do programa nao e conferido em geral")


@operacao("computador.clicar", "Clica numa posicao da tela (x, y em pixels).", nivel=lambda c, a: max(3, _nivel_consequencia(c, a)),
          idempotente=False, efeitos="clique do mouse")
def clicar(ctx: Ctx, a: dict) -> dict:
    win.clicar(int(arg(a, "x", obrigatorio=True)), int(arg(a, "y", obrigatorio=True)), a.get("botao") or "esquerdo",
               bool(a.get("duplo")))
    return resultado(True, f"clique em ({a['x']}, {a['y']})", False, "posicao clicada; efeito nao conferido")


@operacao("computador.abrir_endereco", "Abre um endereco (site) no navegador padrao da pessoa.", nivel=2,
          idempotente=False, efeitos="abre uma aba no navegador")
def abrir_endereco(ctx: Ctx, a: dict) -> dict:
    url = str(arg(a, "url", obrigatorio=True)).strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    antes = {j["hwnd"]: j["titulo"] for j in win.janelas()}
    win.abrir(url)
    time.sleep(2.0)
    depois = win.janelas()
    mudou = [j for j in depois if antes.get(j["hwnd"]) != j["titulo"]]
    return resultado(True, f"aberto no navegador: {url}" + (f" (janela: \"{mudou[0]['titulo']}\")" if mudou else ""),
                     bool(mudou), "o titulo de uma janela do navegador mudou" if mudou else
                     "o navegador recebeu o endereco; nao vi a janela mudar", {"url": url})


def _nivel_volume(c: Ctx, a: dict) -> int:
    return 0 if (a.get("acao") or "ler") == "ler" else 2


@operacao("computador.volume", "Volume geral do Windows: ler, definir (0-100), aumentar/diminuir (passo), mudo, som.",
          nivel=_nivel_volume)
def volume(ctx: Ctx, a: dict) -> dict:
    acao = a.get("acao") or "ler"
    v = win.PONTE.chamar("volume")
    if acao == "ler":
        return resultado(True, f"volume {v['nivel']}%{' (mudo)' if v['mudo'] else ''}", True, "lido do Windows", v)
    if acao in ("mudo", "som"):
        r = win.PONTE.chamar("mudo", mudo=acao == "mudo")
        ok = bool(r) == (acao == "mudo")
        return resultado(ok, f"{'sem som' if r else 'som ligado'} (volume {v['nivel']}%)", ok, "relido do Windows")
    if acao == "definir":
        alvo = int(arg(a, "valor", obrigatorio=True))
    else:
        passo = int(a.get("valor") or 10)
        alvo = v["nivel"] + (passo if acao == "aumentar" else -passo)
    alvo = max(0, min(100, alvo))
    if v["mudo"] and acao in ("aumentar", "definir") and alvo > 0:
        win.PONTE.chamar("mudo", mudo=False)
    novo = win.PONTE.chamar("definir_volume", nivel=alvo)
    ok = abs(int(novo) - alvo) <= 1
    return resultado(ok, f"volume {v['nivel']}% -> {novo}%", ok, "relido do Windows", {"antes": v["nivel"], "depois": novo})


@operacao("computador.audio", "Dispositivos de saida de audio: listar, ou trocar o padrao (dispositivo = parte do "
          "nome).", nivel=lambda c, a: 3 if a.get("dispositivo") else 0, idempotente=True,
          efeitos="muda a saida de som padrao do Windows", riscos="o som passa a sair em outro aparelho")
def audio(ctx: Ctx, a: dict) -> dict:
    ds = win.lista(win.PONTE.chamar("dispositivos"))
    alvo = a.get("dispositivo")
    if not alvo:
        return resultado(True, "\n".join(f"{'* ' if d['padrao'] else '- '}{d['nome']}" for d in ds), True,
                         "lido do Windows (* = padrao)", {"dispositivos": ds})
    cands = [d for d in ds if _fold(alvo) in _fold(d["nome"])]
    if len(cands) != 1:
        raise Falha(("nenhum" if not cands else "mais de um") + f" dispositivo com '{alvo}': " +
                    "; ".join(d["nome"] for d in (cands or ds)))
    win.PONTE.chamar("definir_dispositivo", id=cands[0]["id"])
    ds2 = win.lista(win.PONTE.chamar("dispositivos"))
    ok = any(d["padrao"] and d["id"] == cands[0]["id"] for d in ds2)
    return resultado(ok, f"saida padrao: {cands[0]['nome']}" if ok else "o Windows nao trocou a saida", ok,
                     "relido do Windows")


@operacao("computador.processos", "Lista processos em execucao (por uso de memoria), com filtro opcional.", nivel=0)
def processos(ctx: Ctx, a: dict) -> dict:
    import psutil
    f = (a.get("busca") or "").lower()
    ps = []
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        n = p.info["name"] or ""
        if f and f not in n.lower():
            continue
        ps.append((p.info["memory_info"].rss if p.info["memory_info"] else 0, p.info["pid"], n))
    ps.sort(reverse=True)
    return resultado(True, "\n".join(f"{n} (pid {pid}) {m / 1e6:.0f} MB" for m, pid, n in ps[:40]), True,
                     "lido do sistema")
