"""Ferramentas do Cerebro Executor para o laco unico (M17).

Uma ferramenta por capacidade, com `acao` (como as cognitivas): arquivos, codigo, computador, midia, dados,
execucao (tarefas) e, com a internet ligada, dossie_web (as buscas e leituras simples continuam em pesquisar_web e
ler_pagina). Morgana, Todd e qualquer outro habitante recebem as MESMAS ferramentas; a personalidade so muda como
eles conduzem a conversa. O texto devolvido ao modelo sempre diz se o resultado foi CONFERIDO e, quando a operacao
precisa da pessoa, que nada foi feito ainda.
"""
from __future__ import annotations

from .autorizacao import PrecisaAprovacao
from .registro import NIVEIS, REGISTRO, Falha

S, I, B, A, O, N = ({"type": "string"}, {"type": "integer"}, {"type": "boolean"}, {"type": "array"},
                    {"type": "object"}, {"type": "number"})


def _fn(name, desc, props, req):
    return {"type": "function", "function": {"name": name, "description": desc,
                                             "parameters": {"type": "object", "properties": props, "required": req}}}


def _acoes(cap: str) -> list[str]:
    return sorted(k.split(".", 1)[1] for k in REGISTRO if k.startswith(cap + "."))


CONSEQ = {**S, "enum": ["nenhuma", "altera_local", "envia_ou_publica", "compra", "apaga", "sistema"],
          "description": "O que esta acao causa no programa. envia_ou_publica, compra e apaga pedem aprovacao."}


def schemas(web: bool) -> list[dict]:
    out = [
        _fn("arquivos",
            "Arquivos e pastas do computador da pessoa. acao: listar (caminho, padrao, recursivo), ler (caminho, "
            "inicio; txt/md/pdf/docx/xlsx/csv), info, procurar (pasta + nome/extensao/conteudo), duplicados (pasta), "
            "criar (caminho, conteudo, sobrescrever), criar_pasta, editar (caminho + trocar/por ou acrescentar), "
            "renomear (caminho, novo_nome), mover/copiar (origem, destino), organizar (pasta, criterio tipo|extensao|"
            "data; sem aplicar=true so mostra o plano), converter (origem, formato), documento (caminho .docx/.pdf/.md, "
            "conteudo em markdown, titulo), excluir (vai para a lixeira do Campanario; pede aprovacao), restaurar. "
            "Caminho relativo = pasta de trabalho desta conversa; ~ = pasta pessoal. Nunca sobrescreve sem pedido.",
            {"acao": {**S, "enum": _acoes("arquivos")}, "caminho": S, "origem": S, "destino": S, "pasta": S,
             "conteudo": S, "trocar": S, "por": S, "acrescentar": S, "todas": B, "novo_nome": S, "padrao": S,
             "recursivo": B, "nome": S, "extensao": S, "max": I, "criterio": S, "aplicar": B, "formato": S, "titulo": S,
             "sobrescrever": B, "inicio": I}, ["acao"]),
        _fn("codigo",
            "Executar e diagnosticar codigo local em processo separado (saida, erros, codigo de retorno, duracao; "
            "cancelavel). acao: rodar_python (arquivo, args, pasta, tempo), testes (pasta, alvo), criar_venv (pasta), "
            "instalar (pasta, pacotes; pede aprovacao), comando (pasta, comando; sempre pede aprovacao), git (pasta, "
            "acao_git: status|diff|diff_completo|diff_preparado|log|branch|show|add|commit|push, arquivos, mensagem; "
            "commit pede aprovacao, push e critico), ver_no_navegador (arquivo .html). Para escrever o codigo use "
            "arquivos.criar/editar. Calculo rapido e analise de dados continuam em executar_codigo.",
            {"acao": {**S, "enum": _acoes("codigo")}, "arquivo": S, "pasta": S, "args": {**A, "items": S},
             "tempo": I, "alvo": S, "pacotes": {**A, "items": S}, "comando": S, "acao_git": S,
             "arquivos": {**A, "items": S}, "mensagem": S, "nome": S}, ["acao"]),
        _fn("computador",
            "Controlar o Windows. acao: programas (busca), abrir_programa (nome), fechar (janela), encerrar_processo "
            "(processo; pede aprovacao), janelas, focar (janela), elementos (janela, busca: botoes/campos da janela), "
            "acionar (janela, elemento, consequencia), preencher (janela, campo, valor, consequencia), digitar (texto, "
            "janela), teclas (combinacao ex. ctrl+s, janela), clicar (x, y), abrir_endereco (url no navegador), volume "
            "(acao_volume: ler|definir|aumentar|diminuir|mudo|som, valor), audio (lista saidas; dispositivo troca, pede "
            "aprovacao), processos (busca). janela = parte do titulo ou nome do programa. Identifique a janela antes "
            "de interagir e confira o resultado.",
            {"acao": {**S, "enum": _acoes("computador")}, "nome": S, "busca": S, "janela": S, "elemento": S, "campo": S,
             "valor": S, "texto": S, "combinacao": S, "x": I, "y": I, "url": S, "acao_volume": S, "dispositivo": S,
             "processo": S, "tipo": S, "indice": I, "consequencia": CONSEQ}, ["acao"]),
        _fn("midia",
            "Musica, videos e lives no computador da pessoa. Para saber se alguem esta AO VIVO use acao=live (le a "
            "pagina do canal na Twitch e no YouTube; pesquisar_web e ler_pagina nao conseguem esse estado; abrir=true so quando a pessoa pede para abrir ou assistir). acao: tocar (servico spotify|youtube, busca = o que a "
            "pessoa pediu, tipo musica|artista|playlist|album|video, indice para outra opcao da busca, inicio em "
            "segundos), controlar (acao_midia: pausar|continuar|alternar|proxima|anterior|avancar|voltar|posicao|"
            "tela_cheia|sair_tela_cheia|fechar|aumentar_volume|diminuir_volume|volume, segundos, valor, alvo opcional "
            "spotify|youtube|twitch), live (nome do criador, plataforma twitch|youtube opcional; abrir=false so "
            "verifica; abrir_canal=true abre o canal se nao houver live), abrir (servico youtube|spotify|twitch ou url), "
            "estado (o que toca agora). Comandos curtos como 'pausa', 'passa', 'volta 30 segundos' sao controlar sobre "
            "a midia atual: nao pergunte qual app se so uma estiver tocando. So diga que esta tocando se o resultado "
            "estiver conferido.",
            {"acao": {**S, "enum": _acoes("midia")}, "servico": S, "busca": S, "tipo": S, "indice": I, "inicio": I,
             "acao_midia": S, "segundos": N, "valor": N, "alvo": S, "nome": S, "plataforma": S, "abrir": B,
             "abrir_canal": B, "canal": S, "url": S}, ["acao"]),
        _fn("dados",
            "Analise de tabelas e bancos locais, sem alterar o original. acao: perfil (arquivo csv/xlsx, aba: tipos, "
            "ausentes, duplicadas, atipicos, estatisticas), carregar (arquivo, nome: poe a tabela no sandbox para "
            "executar_codigo), comparar (arquivo, outro, chave), sqlite (arquivo .db/.sqlite, sql somente leitura; sem "
            "sql lista as tabelas), grafico (arquivo, tipo barras|linha|dispersao|histograma|pizza, x, y, titulo), "
            "exportar (arquivo, formato csv|xlsx|json|md, colunas, filtro, ordenar).",
            {"acao": {**S, "enum": _acoes("dados")}, "arquivo": S, "outro": S, "aba": S, "aba_outro": S, "chave": S,
             "nome": S, "sql": S, "tipo": S, "x": S, "y": S, "titulo": S, "saida": S, "formato": S,
             "colunas": {**A, "items": S}, "filtro": S, "ordenar": S, "decrescente": B, "bins": I}, ["acao"]),
        _fn("execucao",
            "Tarefas de varias etapas que rodam em segundo plano (a conversa continua), com acompanhamento, pausa, "
            "cancelamento e retomada, mesmo depois de reiniciar. acao: criar (objetivo, etapas: lista de {titulo, "
            "operacao 'capacidade.acao' + args, ou instrucao em texto para uma etapa que depende do resultado "
            "anterior, depende: [numeros das etapas]}), ver (tarefa), listar, pausar, cancelar, retomar (tarefa, "
            "refazer_incertas), operacoes (catalogo com niveis de permissao). Use para trabalho longo ou com varias "
            "capacidades; comando simples (tocar, pausar, abrir, ler um arquivo) use direto a ferramenta da capacidade.",
            {"acao": {**S, "enum": ["criar", "ver", "listar", "pausar", "cancelar", "retomar", "operacoes"]},
             "objetivo": S, "etapas": {**A, "items": O}, "tarefa": I, "refazer_incertas": B}, ["acao"]),
    ]
    if web:
        out.append(_fn("dossie_web",
                       "Pesquisa varias consultas na internet, le ate max_paginas paginas e grava um dossie (markdown) "
                       "com o que cada fonte trouxe, as fontes que nao abriram e um espaco separado para conclusoes. "
                       "Para uma busca ou leitura simples use pesquisar_web e ler_pagina.",
                       {"tema": S, "consultas": {**A, "items": S}, "max_paginas": I, "saida": S, "conclusoes": S},
                       ["tema"]))
    return out


NOMES = {"arquivos", "codigo", "computador", "midia", "dados", "execucao", "dossie_web"}
RENOMEAR = {"acao_git": "acao", "acao_volume": "acao", "acao_midia": "acao"}


def texto_resultado(res: dict) -> str:
    conf = ("CONFERIDO: " + res["verificacao"]) if res.get("verificado") else \
        ("NAO CONFERIDO: " + (res.get("verificacao") or "sem conferencia possivel") +
         ". Diga isso a pessoa; nao afirme o efeito como certo.")
    estado = "ok" if res.get("ok") else "FALHOU"
    return f"[{res.get('operacao')} — {estado}; nivel {res.get('nivel')}; {res.get('segundos')} s]\n{res['resumo']}\n[{conf}]"


def texto_aprovacao(p: dict) -> str:
    return (f"[AGUARDANDO APROVACAO #{p['id']} — nada foi feito] {p['explicacao']}\nA pessoa aprova ou recusa pelo botao "
            "que apareceu na conversa. Explique o que sera feito, os efeitos e os riscos, e diga que depende da "
            "aprovacao dela. Nao diga que foi feito.")


def chamar(toolbox, cap: str, kw: dict) -> str:
    from ..tools import ToolError
    camp = toolbox.camp
    if camp is None or not hasattr(camp, "executor"):
        raise ToolError("o executor nao esta disponivel")
    ex = camp.executor
    ctx = ex.contexto(toolbox.conv_id, toolbox=toolbox, web=toolbox.web)
    kw = dict(kw or {})
    try:
        if cap == "execucao":
            return _execucao(ex, ctx, toolbox, kw)
        if cap == "dossie_web":
            nome = "web.dossie"
        else:
            acao = kw.pop("acao", None)
            if not acao:
                raise Falha("diga a acao")
            nome = f"{cap}.{acao}"
            sub = {k: kw.pop(k) for k in list(kw) if k in RENOMEAR}
            for k, v in sub.items():
                kw["acao"] = v
        res = ex.operar(ctx, nome, kw)
        return texto_resultado(res)
    except PrecisaAprovacao as p:
        toolbox.aprovacoes_turno = getattr(toolbox, "aprovacoes_turno", []) + [p.pedido["id"]]
        return texto_aprovacao(p.pedido)
    except Falha as exc:
        raise ToolError(str(exc)) from None


def _execucao(ex, ctx, toolbox, kw: dict) -> str:
    acao = kw.get("acao") or "listar"
    if acao == "operacoes":
        linhas = []
        for k, op in sorted(REGISTRO.items()):
            n = op.nivel if not callable(op.nivel) else "conforme o alvo"
            linhas.append(f"- {k} (nivel {n}): {op.descricao}")
        return "Operacoes do executor (niveis: " + "; ".join(f"{k} {v}" for k, v in NIVEIS.items()) + ")\n" + \
            "\n".join(linhas)
    if acao == "listar":
        ts = ex.tarefas(ctx.conv_id, limite=10)
        return "\n\n".join(ex.resumo_tarefa(t) for t in ts) or "nenhuma tarefa nesta conversa"
    if acao == "criar":
        t = ex.criar_tarefa(ctx, str(kw.get("objetivo") or ""), kw.get("etapas") or [],
                            autor=f"agente:{toolbox.persona}" if toolbox.persona else "")
        toolbox.tarefas_turno = getattr(toolbox, "tarefas_turno", []) + [t["id"]]
        return (ex.resumo_tarefa(t) + "\nA tarefa roda em segundo plano; a pessoa acompanha na conversa. Diga que "
                "comecou e o que vai acontecer, sem dizer que terminou.")
    tid = kw.get("tarefa")
    if not tid:
        raise Falha("diga o numero da tarefa")
    t = ex.tarefa(int(tid))
    if not t or (ctx.conv_id is not None and t["conv_id"] != ctx.conv_id):
        raise Falha(f"tarefa #{tid} nao existe nesta conversa")
    if acao == "ver":
        return ex.resumo_tarefa(t)
    if acao == "pausar":
        return ex.resumo_tarefa(ex.pausar(t["id"]))
    if acao == "cancelar":
        return ex.resumo_tarefa(ex.cancelar(t["id"]))
    if acao == "retomar":
        return ex.resumo_tarefa(ex.retomar(t["id"], bool(kw.get("refazer_incertas"))))
    raise Falha(f"acao desconhecida: {acao}")
