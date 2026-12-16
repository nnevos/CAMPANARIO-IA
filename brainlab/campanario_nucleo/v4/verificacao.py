"""Verificacao deterministica da resposta (M17).

Reaproveita as conferencias de proveniencia do laco (citacao sem leitura, citacao que nao sustenta a frase, aspas
palavra por palavra) e acrescenta o que faltava:
- numeros sem origem: numero da resposta que nao aparece na evidencia, nas saidas das ferramentas nem nas mensagens
  da pessoa (calculo feito no sandbox conta como origem, porque a saida da ferramenta e registrada);
- resposta documental sem nenhuma citacao, havendo evidencia;
- evidencia vazia numa pergunta documental (o contexto diz "nao encontrado"; aqui fica registrado).

Ids reconhecidos sao so os que o proprio sistema gera ([dN:cM]); nenhum padrao de conteudo e usado para decidir.
Uma segunda resposta do mesmo modelo nao e prova: a correcao unica e conferida de novo pelas mesmas regras.
"""
from __future__ import annotations

import os
import re

from ..agent import citacoes_sem_leitura, citacoes_sem_sustentacao

from ..agent import ID_SISTEMA  # noqa: E402

_ID = re.compile(rf"\b{ID_SISTEMA}\b")   # rc9: tambem fontes e passagens da internet ([wN], [wN:pM])
_NUMERO = re.compile(r"(?<![\w:])\d[\d.,]*\d|(?<![\w:])\d(?![\w:])")


def _digitos(n: str) -> str:
    return re.sub(r"\D", "", n)


def numeros(texto: str) -> list[str]:
    """Numeros relevantes (dois digitos ou mais; ids do sistema e anos de citacao ficam de fora pela forma)."""
    limpo = _ID.sub(" ", texto or "")
    limpo = re.sub(r"\[m\d+\]", " ", limpo)
    return [n for n in _NUMERO.findall(limpo) if len(_digitos(n)) >= 2]


def numeros_sem_origem(resposta: str, fontes: str) -> list[str]:
    base = {_digitos(n) for n in _NUMERO.findall(_ID.sub(" ", fontes or ""))}
    base |= {_digitos(n) for n in _DIGITOS_LIVRES.findall(fontes or "")}   # rc7: "T09:05" das datas ISO
    base |= {_digitos(n).lstrip("0") for n in _NUMERO.findall(fontes or "")}
    fora = []
    for n in numeros(resposta):
        d = _digitos(n)
        if d not in base and d.lstrip("0") not in base and n not in fora:
            fora.append(n)
    return fora


_LINK_MD = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
_URL = re.compile(r"https?://[^\s)\]>\"']+")
_ITEM = re.compile(r"\n(?=\s*\d+\.\s)|\n\s*\n")


def _segmentos(saidas: list[str]) -> list[str]:
    """Cada saida de ferramenta em itens (lista numerada ou paragrafos). Uma pagina lida e um item so (o endereco
    vem no cabecalho dela)."""
    out = []
    for s in saidas:
        s = str(s or "")
        if s.startswith("Titulo:") and "\nEndereco:" in s[:600]:
            out.append(s)
        else:
            out += [x for x in _ITEM.split(s) if x.strip()]
    return out


_DIGITOS_LIVRES = re.compile(r"\d+(?:[.,]\d+)*")
PREFIXO_MINIMO = 20      # caracteres do identificador alem do trecho comum a todos os links do mesmo site


def reparar_links(resposta: str, origem: str) -> tuple[str, list[dict]]:
    """rc7 (medido): o 9b copia mal enderecos opacos de 150-700 caracteres (Google Noticias): 25 de 32 links de uma
    bateria nao batiam com a fonte. Conserto deterministico pelos enderecos que o PROPRIO sistema trouxe:
    - copia que e o comeco de um unico endereco da origem (ex.: sem o "?oc=5") ou que diverge depois de um trecho
      longo comum a um unico endereco -> o endereco da origem;
    - sem correspondencia unica -> o link sai e o rotulo (veiculo) fica: link quebrado nao chega a pessoa.
    Devolve (texto, alteracoes) para registro."""
    import os
    fontes = list(dict.fromkeys(u.rstrip(".,;:") for u in _URL.findall(origem or "")))
    alteracoes: list[dict] = []

    def troca(m):
        rotulo, u = m.group(1), m.group(2)
        if u in fontes:
            return m.group(0)
        host = u.split("/")[2] if u.count("/") >= 2 else ""
        mesmo_site = [f for f in fontes if f.split("/")[2:3] == [host]]
        if not mesmo_site:
            alteracoes.append({"de": u, "para": None})
            return rotulo
        # o trecho comum a todos os links do mesmo site nao identifica nada (ex.: news.google.com/rss/articles/CBMi)
        base = len(os.path.commonprefix(mesmo_site)) if len(mesmo_site) > 1 else len("/".join(u.split("/")[:3]))
        comum = sorted(((len(os.path.commonprefix([u, f])), f) for f in mesmo_site), reverse=True)
        unico = len(comum) == 1 or comum[0][0] > comum[1][0]
        if unico and comum[0][0] >= base + PREFIXO_MINIMO:
            alteracoes.append({"de": u, "para": comum[0][1]})
            return f"[{rotulo}]({comum[0][1]})"
        alteracoes.append({"de": u, "para": None})
        return rotulo
    return _LINK_MD.sub(troca, resposta or ""), alteracoes


def links_sem_origem(resposta: str, origem: str) -> list[str]:
    """Enderecos da resposta que nenhuma ferramenta, mensagem ou resposta anterior trouxe (montados de cabeca)."""
    fora = []
    for u in _URL.findall(_LINK_MD.sub(lambda m: " " + m.group(2) + " ", resposta or "")):
        u = u.rstrip(".,;:")
        if u not in (origem or "") and u not in fora:
            fora.append(u)
    return fora


def numeros_fora_da_fonte(resposta: str, saidas: list[str]) -> list[dict]:
    """rc7: numero numa linha que cita uma fonte web precisa estar NO ITEM dessa fonte, nao em qualquer parte do
    contexto. Antes bastava o numero aparecer em alguma saida ou no historico."""
    segs = _segmentos(saidas)
    out = []
    for linha in (resposta or "").splitlines():
        urls = [m.group(2) for m in _LINK_MD.finditer(linha)]
        if not urls:
            continue
        seus = [s for s in segs if any(u in s for u in urls)]
        if not seus:
            continue                     # fonte de uma resposta anterior: nada desta resposta para localizar
        texto = _LINK_MD.sub(lambda m: m.group(1), linha)
        base = {_digitos(n) for s in seus for n in _NUMERO.findall(s) + _DIGITOS_LIVRES.findall(s)}
        base |= {d.lstrip("0") for d in base}
        fora = [n for n in numeros(texto) if _digitos(n) not in base and _digitos(n).lstrip("0") not in base]
        if fora:
            out.append({"linha": texto.strip()[:200], "numeros": fora,
                        "fontes": [m.group(1) for m in _LINK_MD.finditer(linha)][:4]})
    return out


# rc7 (11/12, medido): o 9b inventa a marca "[d1]", "[d2]" (forma dos ids da biblioteca, sem trecho) para fontes da
# internet: 15 na bateria b e 2 de 3 "Bom dia" com internet. Nao aponta para nada; so a forma do id e conferida.
_ID_FALSO = re.compile(r"\[(d\d+(?:\s*[,;]\s*d\d+)*|d\d+:\d+)\]")   # rc8: tambem "[d1:43]" (sem o "c")


# rc8 (bateria, web controlada): o 9b imitou a forma do id com o site, "[camara.exemplo.test/pl-77:d1]" e "[blog:erro]"
_ID_SITE = re.compile(r"\[([\w.\-/]+:(?:d\d+|c\d+|erro))\]")


# rc9: qualquer marca com a forma de um id ("[d1]", "[c3]", "[p4]", "[w1:c2]", "[d1:p2]", "[d1:43]") que nao seja um id
# do sistema ([dN:cM], [wN], [wN:pM]). So a forma e conferida.
_MARCA_ID = re.compile(r"\[([a-zA-Z]{1,2}\d+(?::[a-zA-Z]{0,2}\d+)?)\]")


def citacoes_invalidas(resposta: str) -> list[str]:
    marcas = {f"[{m.group(1)}]" for m in _ID_FALSO.finditer(resposta or "")}
    marcas |= {f"[{m.group(1)}]" for m in _ID_SITE.finditer(resposta or "") if not _ID.fullmatch(m.group(1))}
    marcas |= {f"[{m.group(1)}]" for m in _MARCA_ID.finditer(resposta or "") if not _ID.fullmatch(m.group(1))}
    return sorted(marcas)


def _url_norm(u: str) -> str:
    return u.strip().rstrip(".,;:)/").lower()


def links_so_da_busca(resposta: str, lidas: set[str], buscadas: set[str]) -> list[str]:
    """rc8: links da resposta que so vieram como resultado de pesquisar_web (titulo e resumo) e nunca foram lidos com
    sucesso. Medido (bateria, web controlada): "um assessor confirmou que comeca em janeiro" com o link de uma pagina
    que nao abriu; o resumo da busca virou fato. Deterministico: enderecos que o proprio sistema trouxe."""
    lidas_n = {_url_norm(u) for u in lidas}
    busca_n = {_url_norm(u) for u in buscadas}
    fora = []
    for u in _URL.findall(resposta or ""):
        n = _url_norm(u)
        if n in busca_n and n not in lidas_n and u not in fora:
            fora.append(u.rstrip(".,;:)"))
    return fora


def verificar(resposta: str, *, seen: set, texto_de, evidencia_ids: list[str], fontes_texto: str,
              conversa: str, documental: bool, saidas: list[str] | None = None, pessoa: str | None = None,
              lidas: set[str] | None = None, buscadas: set[str] | None = None,
              registro: dict[int, dict] | None = None, segs: list[dict] | None = None,
              fontes_txt: dict[str, str] | None = None) -> dict:
    """pessoa (rc8): falas da pessoa + prompt de sistema. Quando dado, numeros e links tem origem so nas fontes e nele
    (respostas anteriores dos agentes nao sao origem); `conversa` continua valendo para as aspas (M16.5)."""
    origem = fontes_texto + "\n" + (conversa if pessoa is None else pessoa)
    citados = sorted(set(_ID.findall(resposta or "")))
    sem_leitura = citacoes_sem_leitura(resposta, seen)
    sem_apoio = [x for x in citacoes_sem_sustentacao(resposta, texto_de, seen, conversa)
                 if not set(x["ids"]) & set(sem_leitura)]
    sem_origem = numeros_sem_origem(resposta, origem)
    problemas = []
    if sem_leitura:
        problemas.append({"tipo": "citacao_sem_leitura", "ids": sem_leitura})
    if sem_apoio:
        problemas.append({"tipo": "sem_sustentacao", "itens": sem_apoio})
    if sem_origem:
        problemas.append({"tipo": "numero_sem_origem", "numeros": sem_origem})
    if documental and evidencia_ids and not citados and (resposta or "").strip():
        problemas.append({"tipo": "documental_sem_citacao"})
    if documental and not evidencia_ids:
        problemas.append({"tipo": "evidencia_vazia"})
    falsas = citacoes_invalidas(resposta)
    if registro is not None:                       # rc9: fontes da internet pelo registro da conversa
        so_busca, inexistentes = fontes_nao_lidas(resposta, registro)
        falsas = sorted(set(falsas) | {f"[{x}]" for x in inexistentes})
        if so_busca:
            problemas.append({"tipo": "fonte_nao_lida", "ids": so_busca})
    if falsas:
        problemas.append({"tipo": "citacao_invalida", "marcas": falsas})
    marcas = marcas_de_palavra(resposta)
    if marcas:
        problemas.append({"tipo": "marca_sem_fonte", "marcas": marcas})
    confronto_registro = []
    if segs:
        rel = relacoes_numericas(resposta, segs)
        if rel:
            problemas.append({"tipo": "relacao_numerica", "itens": rel})
        conf = confronto(normalizar_ids(resposta), segs)
        corr = [it for it in conf if it["tipo"] != "sem_citacao"]
        # rc10 (medido em 65 respostas gravadas): frase sem citacao que trata de uma passagem lida e comum e quase
        # sempre correta (48 casos); vira registro, nao motivo de correcao
        confronto_registro = [it for it in conf if it["tipo"] == "sem_citacao"]
        if corr:
            problemas.append({"tipo": "confronto", "itens": corr})
    if fontes_txt:
        atr = atribuicoes(resposta, fontes_txt)
        if atr:
            problemas.append({"tipo": "atribuicao", "itens": atr})
    if saidas is not None:
        links = links_sem_origem(resposta, origem)
        if links:
            problemas.append({"tipo": "link_sem_origem", "urls": links})
        so_busca = links_so_da_busca(resposta, lidas or set(), buscadas or set())
        if so_busca:
            problemas.append({"tipo": "link_nao_lido", "urls": so_busca})
        fora = numeros_fora_da_fonte(resposta, saidas)
        if fora:
            problemas.append({"tipo": "numero_fora_da_fonte", "itens": fora})
    return {"citados": citados, "problemas": problemas, "confronto_registro": confronto_registro,
            "status": "ok" if not problemas else "avisos"}


# M17: cabecalho que SO o executor escreve no resultado de uma ferramenta ("[midia.controlar — ok; nivel 2; 0.5 s]").
# Na resposta ele nunca e legitimo: uso real (16/12), o 9b copiou o registro do historico e escreveu "pausado" com esse
# rastro sem chamar ferramenta nenhuma. E um padrao gerado pelo sistema (como os ids), nao palavra-chave.
RASTRO = re.compile(r"\[((?:arquivos|codigo|computador|midia|dados|web)\.[a-z_]+) — (?:ok|FALHOU); nivel \d[^\]]*\]")
# chamada escrita como texto no formato que o sistema usava no registro do historico ("midia {"acao": ...}")
CHAMADA_TEXTO = re.compile(r"\b(arquivos|codigo|computador|midia|dados|execucao|dossie_web)\s*\{\s*\"acao\"")
_CAP = {"web": ("dossie_web", "pesquisar_web", "ler_pagina")}


def acoes(resposta: str, passos: list[dict], estrategias: list[str]) -> list[dict]:
    """M17: pedido de acao sem nenhuma ferramenta chamada (nada foi feito) e resultado de ferramenta inventado no texto.
    Estrutural: estrategia da compreensao + passos reais do turno + o cabecalho do proprio executor."""
    chamadas = {st.get("name") for st in passos or [] if st.get("type") == "tool"}
    probs = []
    inventados = sorted({op for op in RASTRO.findall(resposta or "")
                         if not chamadas & set(_CAP.get(op.split(".")[0], (op.split(".")[0],)))}
                        | {f + " (escrita como texto)" for f in CHAMADA_TEXTO.findall(resposta or "")})
    if inventados:
        probs.append({"tipo": "rastro_inventado", "operacoes": inventados})
    if "tarefa" in (estrategias or []) and not chamadas:
        probs.append({"tipo": "acao_nao_executada"})
    return probs


_EXECUTOR = ("arquivos", "codigo", "computador", "midia", "dados", "execucao", "dossie_web")


def sem_registro_do_executor(texto: str) -> str:
    """Tira do texto do MODELO a nota "_(Registro do sistema: ...)_" que ele copiou do historico (marca gerada pelo
    proprio sistema; medido: a nota saiu duplicada). A nota verdadeira e anexada depois pelo motor."""
    t = texto or ""
    while "_(Registro do sistema:" in t:
        ini = t.index("_(Registro do sistema:")
        fim = t.find(")_", ini)
        fim = len(t) if fim < 0 else fim + 2
        t = t[:ini].rstrip() + ("\n\n" + t[fim:].lstrip() if t[fim:].strip() else "")
    return t.rstrip()


def estado_real_do_executor(passos: list[dict]) -> str:
    """M17: quando a ULTIMA chamada de cada ferramenta do executor nesta resposta falhou ou ficou esperando aprovacao,
    o sistema diz o estado real (a fala do modelo pode ter dito que fez). Estrutural: saida e erro gravados nos passos;
    o texto vem do proprio executor."""
    ultimas: dict[str, dict] = {}
    for st in passos or []:
        if st.get("type") == "tool" and st.get("name") in _EXECUTOR:
            ultimas[st["name"]] = st
    linhas = []
    for st in ultimas.values():
        saida = str(st.get("output") or "")
        if saida.startswith("[AGUARDANDO APROVACAO"):
            linhas.append("aguardando a sua aprovacao (botao Aprovar/Recusar); ainda nao foi feito")
        elif st.get("error") or re.match(r"\[[a-z_]+\.[a-z_]+ — FALHOU", saida):
            corpo = saida.removeprefix("ERRO: ")
            corpo = corpo.split("\n", 1)[1] if corpo.startswith("[") and "\n" in corpo else corpo
            linhas.append("nao foi feito: " + corpo.split("\n")[0][:220])
    if not linhas:
        return ""
    return "_(Registro do sistema: " + "; ".join(linhas) + ".)_"


def sem_rastros(texto: str) -> tuple[str, list[str]]:
    """Tira da resposta as linhas com o cabecalho de resultado do executor ou com uma chamada de ferramenta escrita
    como texto (nunca sao texto da resposta)."""
    fora, linhas = [], []
    for ln in (texto or "").split("\n"):
        if RASTRO.search(ln) or CHAMADA_TEXTO.search(ln):
            fora.append(ln.strip()[:200])
            continue
        linhas.append(ln)
    return ("\n".join(linhas).rstrip() if fora else texto), fora


def corrigiveis(v: dict, consultou: bool = True) -> list[dict]:
    """O que justifica a unica volta de correcao do motor (evidencia vazia nao: nao ha o que reler).
    rc4: numero sem origem so pede correcao quando a resposta dependia de consulta (documentos, dados, atualidade
    ou ferramentas usadas). Em conversa o modelo usa o proprio conhecimento (Principio 4): o numero continua
    registrado na verificacao, mas nao forca uma reescrita."""
    tipos = ("numero_sem_origem", "documental_sem_citacao", "sem_sustentacao", "link_sem_origem", "link_nao_lido",
             "numero_fora_da_fonte", "citacao_invalida", "citacao_sem_leitura", "fonte_nao_lida", "relacao_numerica",
             "atribuicao", "confronto", "marca_sem_fonte", "acao_nao_executada", "rastro_inventado") if consultou else (
        "documental_sem_citacao", "sem_sustentacao", "link_sem_origem", "citacao_invalida", "citacao_sem_leitura",
        "marca_sem_fonte", "acao_nao_executada", "rastro_inventado")
    # rc7 (11/12, medido): "citacao_sem_leitura" so era tratada pela revisao do laco, que exige ferramentas; a rotina
    # nao tem nenhuma, e "[d1:c4]" inventado chegava a pessoa. O motor so corrige quando o laco nao revisou.
    return [p for p in v["problemas"] if p["tipo"] in tipos]


def mensagem_de_correcao(probs: list[dict]) -> str:
    """Retorno concreto da conferencia (o que falhou e onde), nao uma instrucao generica de 'nao alucinar'."""
    linhas = ["(conferencia do sistema sobre a resposta acima, antes de ela ser entregue)"]
    for p in probs:
        if p["tipo"] == "acao_nao_executada":
            linhas.append("- A pessoa pediu uma acao e nenhuma ferramenta foi chamada nesta resposta: NADA foi feito. "
                          "Chame agora a ferramenta da acao (midia, arquivos, codigo, computador, dados, execucao) e "
                          "responda pelo resultado dela. Se faltar informacao, pergunte; se nao for possivel, diga que "
                          "nao fez. Nao diga que fez sem o resultado da ferramenta.")
            continue
        if p["tipo"] == "rastro_inventado":
            linhas.append("- A resposta escreve uma chamada ou um resultado de ferramenta (" + ", ".join(p["operacoes"]) +
                          ") como TEXTO: isso nao executa nada e a ferramenta nao foi chamada. Chame a ferramenta, ou diga que nao "
                          "fez. Resultado de ferramenta nunca e escrito no texto.")
            continue
        if p["tipo"] == "numero_sem_origem":
            linhas.append("- Numeros que nao aparecem na evidencia, nas saidas das ferramentas nem nas mensagens da "
                          f"pessoa: {', '.join(p['numeros'][:12])}. Se vieram de um calculo, faca o calculo com "
                          "executar_codigo; se sao conhecimento geral seu, diga que sao conhecimento geral, nao da "
                          "fonte; se nao tem origem, retire-os.")
        elif p["tipo"] == "fonte_nao_lida":
            linhas.append("- As fontes " + ", ".join(p["ids"][:6]) + " so apareceram como resultado de busca (titulo e "
                          "resumo); a pagina nao foi lida. O que vem delas e pista: leia com ler_pagina e cite o trecho "
                          "[wN:pM], ou diga que e so o que o resultado da busca indica.")
        elif p["tipo"] == "relacao_numerica":
            for it in p["itens"][:5]:
                linhas.append("- " + _txt_relacao(it))
        elif p["tipo"] == "atribuicao":
            for it in p["itens"][:4]:
                linhas.append(f"- A frase «{it['frase'][:160]}» atribui {it['numero']} a quem aparece em outra fonte: "
                              f"o numero so esta em {', '.join(it['esta_em'])}. Diga de quem e o numero como a fonte "
                              "diz, citando o trecho.")
        elif p["tipo"] == "confronto":
            linhas += [_txt_confronto(it) for it in p["itens"][:5]]
        elif p["tipo"] == "marca_sem_fonte":
            linhas.append(_txt_marca(p["marcas"]))
        elif p["tipo"] == "documental_sem_citacao":
            linhas.append("- A resposta trata do conteudo dos documentos, mas nao indica de qual trecho veio cada "
                          "afirmacao. Cite [dN:cM] dos trechos da evidencia que sustentam cada uma.")
        elif p["tipo"] == "link_sem_origem":
            linhas.append("- Enderecos que nenhuma ferramenta nem mensagem trouxe: " + ", ".join(p["urls"][:6]) +
                          ". Use so enderecos que vieram das ferramentas; sem endereco, cite so o nome da fonte.")
        elif p["tipo"] == "link_nao_lido":
            linhas.append("- Os enderecos " + ", ".join(p["urls"][:6]) + " so apareceram como resultado de busca (titulo "
                          "e resumo); a pagina nao foi lida. O que vem deles e pista, nao fato confirmado: leia a "
                          "pagina com ler_pagina ou diga que e so o que o resultado da busca indica, sem confirmar.")
        elif p["tipo"] == "citacao_sem_leitura":
            linhas.append("- Cita " + ", ".join(p["ids"][:8]) + ", mas nenhum desses trechos da biblioteca foi lido "
                          "(nenhuma ferramenta os mostrou). Ids [dN:cM] sao so de trechos lidos da biblioteca. O que "
                          "veio da internet ou do bloco do sistema leva o link [veiculo](endereco) que veio nele, ou o "
                          "nome da fonte; o que nao tem fonte vai sem citacao.")
        elif p["tipo"] == "citacao_invalida":
            linhas.append("- As marcas " + ", ".join(p["marcas"][:8]) + " nao apontam para nada: ids da biblioteca sao "
                          "[dN:cM] de trechos lidos. Para o que veio da internet, use o link [veiculo](endereco) que a "
                          "ferramenta trouxe; sem endereco, so o nome da fonte.")
        elif p["tipo"] == "numero_fora_da_fonte":
            for it in p["itens"][:6]:
                linhas.append(f"- A linha «{it['linha'][:160]}» atribui a {', '.join(it['fontes'])} os numeros "
                              f"{', '.join(it['numeros'][:8])}, que nao aparecem no item dessa fonte. Use so o que a "
                              "fonte traz; o que ela nao diz fica de fora ou e dito como nao informado.")
        elif p["tipo"] == "sem_sustentacao":
            for it in p["itens"][:6]:
                linhas.append(f"- A frase «{it.get('afirmacao', '')[:200]}» cita {', '.join(it.get('ids', []))}, mas "
                              "esse trecho nao contem o que ela afirma." +
                              (f" O trecho {', '.join(it['sugestao'])} parece conter." if it.get("sugestao") else ""))
    linhas.append("Reescreva a resposta inteira corrigindo so esses pontos; o que estiver certo continua igual. "
                  "Se a evidencia nao basta, diga isso claramente. A pessoa so vera a versao nova e nao ve esta "
                  "conferencia: escreva a resposta como se fosse a primeira, sem notas de correcao.")
    return "\n".join(linhas)


# ================================================================== rc9: relacoes, atribuicao, fontes e afirmacoes
# Tudo deterministico e estrutural: numeros (pela forma), posicao das passagens, linhas e colunas de tabela, palavras
# em comum (sobreposicao de termos) e ids que o proprio sistema gera. Nenhuma lista de palavras de conteudo.
_DATA_HORA = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{1,2}[:h]\d{2}\b")
_TOK = re.compile(r"(?<![\w/.,])(\d+(?:[.,]\d+)*(?:/\d+)?)(?![\w/º°ª])")
_FRASE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÀÇ\"“«(\[*])")
_PAL4 = re.compile(r"[a-z]{4,}")
_VAZIAS_REL = set("""para como mais pode cada pelo pela pelos pelas essa esse isso esta este isto quando sobre entre
tambem apenas ainda seus suas voce fonte fontes trecho trechos conforme segundo foram sera seria sendo teve tinha
""".split())


def _norm_tok(t: str) -> str:
    if "/" in t:
        a, b = t.split("/", 1)
        return f"{re.sub(r'[^0-9]', '', a).lstrip('0')}/{re.sub(r'[^0-9]', '', b)}"
    return re.sub(r"\D", "", t).lstrip("0") or "0"


def tokens_numericos(texto: str) -> list[str]:
    """Numeros de uma frase ou passagem, sem datas, horas, anos soltos nem ids do sistema."""
    limpo = _DATA_HORA.sub(" ", _ID.sub(" ", texto or ""))
    out = []
    for t in _TOK.findall(limpo):
        n = _norm_tok(t)
        if "/" not in n and len(n) == 4 and n[:2] in ("19", "20"):
            continue                                  # ano solto: aparece em toda parte, nao liga nada
        if n not in out:
            out.append(n)
    return out


def _conjunto(texto: str) -> set[str]:
    toks = set(tokens_numericos(texto))
    for t in list(toks):
        if "/" in t:
            toks.update(x for x in t.split("/") if x)
    return toks


def _stems(t: str) -> set[str]:
    from ..agent import _dobra
    return {w[:5] for w in _PAL4.findall(_dobra(t or "")) if w not in _VAZIAS_REL}


def segmentos(fontes: list[dict]) -> list[dict]:
    """fontes: [{"src", "texto"} | {"src", "passagens": [...] (v4/evidencias), "ids": prefixo wN}] -> passagens finas
    com os numeros de cada uma. Texto sem estrutura de pagina e dividido pelo mesmo divisor das paginas."""
    from .evidencias import passagens
    out, vistos = [], set()
    for f in fontes:
        ps = f.get("passagens")
        if ps is None:
            ps = passagens(f.get("texto") or "")
        for i, p in enumerate(ps):
            chave = (f["src"], p["texto"])
            if p["texto"] in vistos and chave not in vistos:
                continue                              # mesmo texto em duas saidas (cache, releitura): uma vez so
            vistos.update({p["texto"], chave})
            out.append({"id": f"{f['prefixo']}:p{p['p']}" if f.get("prefixo") else (f.get("id_fixo") or ""),
                        "src": f["src"], "i": i,
                        "texto": p["texto"], "cab": p.get("cab") or "", "colunas": p.get("colunas"),
                        "tabela": bool(p.get("tabela")), "nums": _conjunto(p["texto"]),
                        "titulo": f.get("titulo") or ""})
    return out


def _unidades(resposta: str) -> list[dict]:
    """Afirmacoes da resposta: frases, e cada linha de tabela (com o cabecalho dela para os termos)."""
    out, cab = [], None
    for linha in re.sub(r"<<[^<>\n]{0,60}>>", " ", resposta or "").splitlines():
        s = linha.strip()
        if not s:
            cab = None
            continue
        if s.startswith("|"):
            if re.fullmatch(r"[|:\-\s]+", s):
                continue
            if cab is None:
                cab = s
                continue
            out.append({"texto": s, "termos": s + " " + cab, "tabela": True})
            continue
        cab = None
        for f in _FRASE.split(s):
            if f.strip():
                out.append({"texto": f.strip(), "termos": f.strip(), "tabela": False})
    return out


def _fontes_citadas(unidade: str) -> set[str]:
    ids = {i.split(":")[0] for i in _ID.findall(unidade)}
    ids |= {u.split("/")[2] if u.count("/") >= 2 else u for u in _URL.findall(unidade)}
    return ids


def _celulas(linha: str) -> list[str]:
    return [c.strip() for c in linha.strip().strip("|").split("|")]


def _coluna_trocada(unidade: str, seg: dict, located: list[str]) -> dict | None:
    """Numero tirado da coluna X de uma linha de tabela, dito com o nome de outra coluna."""
    if not seg.get("colunas"):
        return None
    cab, cel = _celulas(seg["colunas"]), _celulas(seg["texto"])
    if len(cab) != len(cel) or len(cab) < 3:
        return None
    palavras = re.findall(r"\S+", _ID.sub(" ", unidade))
    for t in located:
        cols = [j for j, c in enumerate(cel) if t in _conjunto(c)]
        if len(cols) != 1 or cols[0] == 0:
            continue
        j = cols[0]
        pos = [k for k, w in enumerate(palavras) if t in _conjunto(w)]
        if not pos:
            continue
        perto = " ".join(palavras[max(0, pos[0] - 4):pos[0] + 5])
        st_perto = _stems(perto)
        proprias = _stems(cab[j])
        outras = [(cab[k], _stems(cab[k]) - proprias) for k in range(1, len(cab)) if k != j]
        if st_perto & proprias:
            continue
        trocada = next((nome for nome, st in outras if st and st_perto & st), None)
        if trocada:
            return {"numero": t, "coluna_certa": cab[j], "coluna_dita": trocada}
    return None


def relacoes_numericas(resposta: str, segs: list[dict]) -> list[dict]:
    """rc9: numeros que a resposta junta numa afirmacao precisam estar juntos na fonte (na mesma passagem, linha de
    tabela, ou o identificador logo ANTES do resultado, como num registro em sequencia). Uso real (PEC 26): "art. 165-A
    suprimido, 212 a 174" — 212 e 174 estavam no resultado que vinha DEPOIS do destaque do § 10 do art. 17 e ANTES do
    destaque do art. 165-A. Conferir so se o numero existe em algum lugar da pagina nao pegava isso."""
    if not segs:
        return []
    df: dict[str, int] = {}
    for s in segs:
        for t in s["nums"]:
            df[t] = df.get(t, 0) + 1
    por_src: dict[str, list[dict]] = {}
    for s in segs:
        por_src.setdefault(s["src"], []).append(s)
    # o numero do titulo da fonte (ex.: "PEC 26/2026" numa pagina intitulada "Proposta ... n° 26, de 2026") identifica a
    # pagina inteira, nao uma linha dela
    do_titulo = {t for s in segs for t in tokens_numericos(s["titulo"] or "")}
    out = []
    for u in _unidades(resposta):
        toks = tokens_numericos(u["texto"])
        located = [t for t in toks if df.get(t) and t not in do_titulo
                   and not ("/" in t and t.split("/")[0] in do_titulo)]
        if len(located) < 2 or not any(len(t.replace("/", "")) >= 2 for t in located):
            continue
        if _cobertura_em_pares(located, segs):
            continue                                   # varios fatos numa frase, cada um junto na sua passagem
        if any(set(located) <= s["nums"] for s in segs):
            junto = next(s for s in segs if set(located) <= s["nums"])
            if junto["tabela"]:
                col = _coluna_trocada(u["texto"], junto, located)
                if col:
                    out.append({"tipo": "coluna_trocada", "frase": u["texto"][:200], "onde": junto["id"],
                                "trecho": junto["texto"][:200], **col})
            continue
        best = max(segs, key=lambda s: sum(1.0 / df[t] for t in located if t in s["nums"]))
        tem = [t for t in located if t in best["nums"]]
        faltam = [t for t in located if t not in best["nums"]]
        if not tem or not faltam:
            continue
        lista = por_src[best["src"]]
        k = lista.index(best)
        antes = set().union(*[x["nums"] for x in lista[max(0, k - 3):k]], _conjunto(best["cab"]))
        depois = set().union(*[x["nums"] for x in lista[k + 1:k + 3]]) if k + 1 < len(lista) else set()
        if best["tabela"]:
            tipo = "numero_de_outra_linha"
        elif set(faltam) <= antes:
            continue                                   # identificador antes do resultado: leitura consistente
        elif set(faltam) <= depois:
            tipo = "relacao_invertida"
        elif len(_fontes_citadas(u["texto"])) >= 2:
            continue                                   # a frase compara fontes citadas uma a uma
        elif all(any(t in x["nums"] for x in lista) for t in faltam):
            continue                                   # partes da mesma fonte: resumo; a ligacao nao e conferivel aqui
        else:
            tipo = "numeros_de_partes_diferentes"      # numeros de fontes diferentes juntos sem dizer de onde
        onde_faltam = next((s for s in segs if set(faltam) & s["nums"] and s is not best), None)
        item = {"tipo": tipo, "frase": u["texto"][:200], "juntos": tem, "faltam": faltam,
                "onde": best["id"], "trecho": best["texto"][:200]}
        if k > 0:
            item["antes"] = {"id": lista[k - 1]["id"], "texto": _ponta(lista[k - 1]["texto"])}
            subst = next((x for x in reversed(lista[max(0, k - 3):k]) if len(x["texto"]) >= 140), None)
            if subst is not None and subst is not lista[k - 1]:
                item["assunto_antes"] = {"id": subst["id"], "texto": _ponta(subst["texto"])}
        if onde_faltam is not None:
            item["faltam_em"] = {"id": onde_faltam["id"], "texto": _ponta(onde_faltam["texto"])}
        out.append(item)
    return out[:8]


def _cobertura_em_pares(toks: list[str], segs: list[dict]) -> bool:
    """A frase traz varios fatos, cada um com 2+ numeros juntos numa passagem (ex.: "68 a 7 no 1o turno e 66 a 8 no
    2o"): cobertura gulosa por passagens que levam ao menos dois numeros ainda nao cobertos. Precisa de 2+ passagens:
    com uma so, a frase toda ja estaria junta."""
    resto, usadas = set(toks), 0
    while resto:
        melhor = max(segs, key=lambda s: len(resto & s["nums"]))
        ganho = resto & melhor["nums"]
        if len(ganho) < 2:
            return False
        if melhor["tabela"] and _coluna_trocada(" ".join(sorted(ganho)), melhor, sorted(ganho)):
            return False
        resto -= ganho
        usadas += 1
    return usadas >= 2


def _ponta(t: str) -> str:
    return t if len(t) <= 230 else t[:90] + " … " + t[-130:]


def atribuicoes(resposta: str, fontes_txt: dict[str, str]) -> list[dict]:
    """rc9: frase SEM citacao que diz de quem e um numero (nome proprio, pela tipografia) e o numero so esta em fontes
    que nao falam desse nome, enquanto outra fonte fala. Ex.: "a Secretaria estimou 2,1" quando 2,1 so esta na fonte
    que fala da prefeitura e a Secretaria aparece em outra fonte."""
    if len(fontes_txt) < 2:
        return []
    st_src = {k: _stems(v) for k, v in fontes_txt.items()}
    num_src = {k: _conjunto(v) for k, v in fontes_txt.items()}
    out = []
    unidades = [{"texto": o.strip()} for u in _unidades(resposta) for o in re.split(r";|\benquanto\b", u["texto"])
                if o.strip()]                       # cada oracao diz de quem e o seu numero
    for u in unidades:
        if _fontes_citadas(u["texto"]):
            continue
        toks = [t for t in tokens_numericos(u["texto"]) if len(t.replace("/", "")) >= 2]
        if not toks:
            continue
        palavras = re.findall(r"[A-ZÁÉÍÓÚÂÊÔÃÕÀÇ][a-záéíóúâêôãõàç]{3,}", u["texto"])
        primeira = re.match(r"\W*(\w+)", u["texto"])
        nomes = _stems(" ".join(w for w in palavras if not (primeira and w == primeira.group(1))))
        if not nomes:
            continue
        for t in toks:
            com = [k for k in fontes_txt if t in num_src[k]]
            if not com or any(st_src[k] & nomes for k in com):
                continue
            outra = next((k for k in fontes_txt if k not in com and st_src[k] & nomes), None)
            if outra:
                out.append({"frase": u["texto"][:200], "numero": t, "esta_em": com[:2], "nome_esta_em": outra})
                break
    return out[:6]


def fontes_nao_lidas(resposta: str, registro: dict[int, dict]) -> tuple[list[str], list[str]]:
    """([wN] citados que so vieram da busca, [wN...] citados que nao existem nesta conversa)."""
    so_busca, inexistentes = [], []
    for m in re.finditer(r"\bw(\d+)(?::p\d+)?\b", _LINK_MD.sub(" ", resposta or "")):
        n = int(m.group(1))
        f = registro.get(n)
        if f is None:
            if m.group(0) not in inexistentes:
                inexistentes.append(m.group(0))
        elif not f.get("lida") and f"w{n}" not in so_busca:
            so_busca.append(f"w{n}")
    return so_busca, inexistentes


def mapa_afirmacoes(resposta: str, v: dict, consultou: bool) -> list[dict]:
    """rc9: o que cada afirmacao com numero ou citacao tem de apoio, para o registro do historico e a interface.
    status: sustentada | sem_sustentacao | pista (fonte so da busca) | relacao (numeros de partes diferentes) |
    sem_fonte (numero sem citacao numa resposta que consultou fontes) | sem_origem (numero que nenhuma fonte traz)."""
    probs = {p["tipo"]: p for p in v.get("problemas") or []}
    sem_ap = {i.get("afirmacao", "")[:60] for i in (probs.get("sem_sustentacao") or {}).get("itens", [])}
    rel = {i["frase"][:60] for i in (probs.get("relacao_numerica") or {}).get("itens", [])}
    pistas = set((probs.get("fonte_nao_lida") or {}).get("ids", []))
    sem_origem = set((probs.get("numero_sem_origem") or {}).get("numeros", []))
    out = []
    for u in _unidades(resposta):
        ids = sorted(set(_ID.findall(u["texto"])))
        nums = [n for n in numeros(u["texto"])]
        if not ids and not nums:
            continue
        txt = re.sub(r"\s*\[[\s,;]*\]", "", _ID.sub("", u["texto"])).strip()
        chave = " ".join(txt.split())[:60]
        if any(chave[:40] in " ".join(x.split()) or " ".join(x.split())[:40] in chave for x in rel):
            st = "relacao"
        elif any(n in sem_origem for n in nums):
            st = "sem_origem"
        elif ids and any(i.split(":")[0] in pistas for i in ids):
            st = "pista"
        elif ids and any(chave[:40] and chave[:40] in " ".join(x.split()) for x in sem_ap):
            st = "sem_sustentacao"
        elif ids or _URL.search(u["texto"]):
            st = "sustentada"
        elif consultou:
            st = "sem_fonte"
        else:
            continue
        out.append({"frase": " ".join(txt.split())[:160], "ids": ids, "status": st})
    return out[:30]


def reparar_citacoes(resposta: str, marcas: list[str], texto_de, candidatos: list[str]) -> tuple[str, list[dict]]:
    """rc9: marcas que nao apontam para nada lido (inventadas, mal formadas ou de trecho nao lido) depois da correcao
    unica. Deterministico: se UM trecho lido traz todos os numeros e claramente os termos da frase, a marca passa a
    ser ele; senao a marca sai (a frase fica, e o mapa de afirmacoes a registra sem fonte). Uso real (RC8): "[d1:d3]" e
    "[d1:43]" chegavam a pessoa quando o laco ja tinha feito a revisao unica."""
    if not marcas:
        return resposta, []
    cache: dict[str, str] = {}

    def txt(c):
        if c not in cache:
            try:
                cache[c] = texto_de(c) or ""
            except Exception:  # noqa: BLE001
                cache[c] = ""
        return cache[c]

    alteracoes = []
    linhas = []
    for linha in (resposta or "").split("\n"):
        partes = _FRASE.split(linha)
        novas = []
        for f in partes:
            presentes = [m for m in marcas if (m in f if m.startswith("[") else re.search(r"\b" + re.escape(m) + r"\b", f))]
            if not presentes:
                novas.append(f)
                continue
            base = f
            for m in presentes:
                base = base.replace(m, " ")
            nums = set(tokens_numericos(base))
            st = _stems(base)
            melhores = []
            for c in candidatos[:400]:
                t = txt(c)
                if not t or (nums and not nums <= _conjunto(t)):
                    continue
                prop = len(st & _stems(t)) / len(st) if st else 0.0
                if prop >= 0.5:
                    melhores.append((prop, c))
            melhores.sort(reverse=True)
            unico = melhores and (len(melhores) == 1 or melhores[0][0] >= melhores[1][0] + 0.15)
            for m in presentes:
                alvo = re.escape(m) if m.startswith("[") else r"\b" + re.escape(m) + r"\b"
                if unico:
                    novo = f"[{melhores[0][1]}]" if m.startswith("[") else melhores[0][1]
                    f = re.sub(alvo, novo, f)
                    alteracoes.append({"de": m, "para": melhores[0][1]})
                else:
                    f = re.sub(r"\s*" + alvo, "", f)
                    alteracoes.append({"de": m, "para": None})
            f = re.sub(r"\[\s*[,;]\s*", "[", f)
            f = re.sub(r"\s*[,;]\s*\]", "]", f)
            f = re.sub(r"\s*\[\s*\]", "", f)
            novas.append(f)
        linhas.append(" ".join(novas) if len(partes) > 1 else (novas[0] if novas else linha))
    return "\n".join(linhas), alteracoes


_GRUDADOS = re.compile(rf"\[\s*({ID_SISTEMA}(?:\s*[:/|]\s*{ID_SISTEMA})+)\s*\]")


def normalizar_ids(resposta: str) -> str:
    """rc9 (bateria real): o 9b escreveu "[w2:p1:w2:p2]". Os ids sao do sistema, entao separar e formatacao:
    "[w2:p1, w2:p2]" (a interface so reconhece ids separados por virgula)."""
    resposta = expandir_faixas(resposta or "")
    return _GRUDADOS.sub(lambda m: "[" + ", ".join(re.findall(rf"{ID_SISTEMA}(?![\w])", m.group(1))) + "]",
                         resposta)


def _txt_relacao(it: dict) -> str:
    j, f = ", ".join(it.get("juntos", [])), ", ".join(it.get("faltam", []))
    onde = f"[{it['onde']}] «{_ponta(it['trecho'])}»" if it.get("onde") else f"«{_ponta(it['trecho'])}»"
    if it["tipo"] == "coluna_trocada":
        return (f"Na linha {onde}, {it['numero']} esta na coluna «{it['coluna_certa']}», nao em «{it['coluna_dita']}». "
                "Use o nome da coluna em que o valor esta.")
    base = f"A frase «{it['frase'][:160]}» junta {j} com {f}. Na fonte, {j} esta(o) em {onde}"
    if it["tipo"] == "numero_de_outra_linha":
        outro = it.get("faltam_em")
        return (base + (f", e {f} em outra linha, [{outro['id']}] «{outro['texto']}»" if outro else "") +
                ". Numa tabela, cada valor vale para a linha dele: use o valor da linha certa.")
    ant = it.get("assunto_antes") or it.get("antes")
    if ant:
        base += f", que vem depois de [{ant['id']}] «{ant['texto']}»"
    outro = it.get("faltam_em")
    if it["tipo"] == "relacao_invertida":
        return (base + (f"; {f} so aparece depois, em [{outro['id']}] «{outro['texto']}»" if outro else "") +
                ". Num registro em sequencia, o resultado se refere ao item que vem antes dele. Ligue o numero ao item "
                "como a fonte mostra; se a fonte nao deixa a ligacao explicita, diga que ela nao esta explicita.")
    return (base + (f", e {f} em outra parte, [{outro['id']}] «{outro['texto']}»" if outro else "") +
            ". Se a frase junta as duas partes de proposito, diga de onde vem cada numero; senao, use o numero da "
            "parte certa.")


# ================================================================== rc10: confronto da frase com a fonte
# Mesmo principio do rc9: so sobreposicao de termos, posicao das passagens e ids do sistema (nenhuma lista de palavras
# de conteudo). Nao decide se a frase esta certa: quando ela usa o conteudo de uma passagem lida de um jeito que a
# estrutura nao confirma, a passagem LITERAL volta ao modelo na correcao unica para ele comparar. Medido no RC9 (14/12):
# resumo que dizia "nao passou" sobre um destaque aprovado por 12 a 5 (frase sem citacao), alegacao do governo dada
# como fato do INSS, roteiro citando a fonte errada — nenhuma era detectada pela conferencia de numeros.
_COB_FORTE = 0.6         # fracao dos termos da frase presentes na passagem
_MIN_TERMOS = 4


def _termos(texto: str) -> set[str]:
    return _stems(_URL.sub(" ", _ID.sub(" ", texto or "")))


def _com_contexto(segs: list[dict]) -> list[dict]:
    """Passagem curta (linha de resultado de um registro) leva os termos do item anterior da mesma fonte como CONTEXTO
    (o resultado "Aprovado o destaque. Sim: 12; Nao: 5" so tem sujeito no item que vem antes; rc9: `logo depois de`).
    O contexto conta pela metade e so desempata: a passagem e julgada pelo proprio texto. So vale em REGISTRO: itens
    seguidos que comecam com a mesma estrutura (data, local, rotulo); dois paragrafos de texto corrido nao."""
    out = []
    for k, sg in enumerate(segs):
        t = _termos(sg["texto"])
        ant = segs[k - 1] if k and segs[k - 1]["src"] == sg["src"] and not sg.get("tabela") else None
        if ant is not None and os.path.commonprefix([ant["texto"][:24], sg["texto"][:24]]).__len__() < 8:
            ant = None
        ctx = (_termos(ant["texto"]) - t) if ant is not None and len(sg["texto"]) < 160 else set()
        out.append({**sg, "termos": t, "ctx": ctx, "anterior": ant if ctx else None})
    return out


def _sem_rotulos(frase: str) -> str:
    """Tira os rotulos de registro do inicio ("03/11/2026 Plenario · Acao:", "Situacao:"): sao estrutura da pagina,
    nao quem afirma. So pontuacao (":" e "·"), nenhuma palavra."""
    return re.split(r"[:·]\s", frase)[-1] if re.search(r"[:·]\s", frase) else frase


def _frases_da_passagem(texto: str) -> list[str]:
    # ";" separa oracoes independentes ("aprovado em segundo turno; aguardando o envio...")
    return [o.strip() for linha in (texto or "").splitlines() for f in _FRASE.split(linha) for o in f.split(";")
            if o.strip()]


def _moldura_omitida(frase_termos: set[str], passagem: str, fonte_inteira: str) -> str | None:
    """A frase reproduz o fim de uma frase da fonte e deixa de fora o comeco dela, quando esse comeco tem um sujeito
    da fonte (termo que aparece com inicial maiuscula ou repetido no texto da fonte) que a frase nao menciona.
    Ex.: fonte "O governo afirma que nao pretende alterar as regras de concessao"; resposta "o INSS nao vai alterar
    as regras de concessao". Devolve a frase da fonte (para mostrar ao modelo) ou None."""
    from ..agent import _dobra
    fonte_dobrada = _dobra(fonte_inteira)
    melhor, cob = None, 0.0
    for fr in _frases_da_passagem(passagem):
        if re.search(r"[:·]\s", fr):
            continue                 # linha de registro ("Acao: ...", "Situacao: ..."): dado, ninguem afirma
        t = _termos(fr)
        if len(t) < _MIN_TERMOS:
            continue
        # cobertura pelos dois lados: a frase da fonte pode ter mais do que a resposta repete (local, motivo) e a
        # resposta pode repetir so a parte central dela (rc10: "as primeiras hortas devem ficar no bairro Sao Jorge")
        comum = len(t & frase_termos)
        c = max(comum / len(t), comum / len(frase_termos) if comum >= _MIN_TERMOS else 0.0)
        if c > cob:
            melhor, cob = fr, c
    if melhor is None or cob < 0.45:
        return None
    palavras = re.findall(r"[A-Za-zÀ-ÿ]+", melhor)
    prefixo = []
    for w in palavras:
        st = _stems(w)
        if st & frase_termos:
            break
        prefixo.append(w)
    else:
        return None
    sujeitos = []
    for w in prefixo:
        st = _stems(w)
        if not st or st & frase_termos:
            continue
        raiz = next(iter(st))
        # maiuscula no MEIO da frase (inicio de frase nao conta: "Leitores com 65 anos..." e so o sujeito)
        maiuscula = len(w) >= 4 and bool(re.search(r"[a-zà-ÿ,;]\s+" + re.escape(w[0].upper() + w[1:]) + r"\b",
                                                   fonte_inteira))
        repetido = len(re.findall(r"\b" + re.escape(raiz), fonte_dobrada)) >= 2
        if maiuscula or repetido:
            sujeitos.append(w)
    return melhor if sujeitos and len([w for w in prefixo if _stems(w)]) >= 2 else None


def confronto(resposta: str, segs: list[dict]) -> list[dict]:
    """Itens: {"tipo": "sem_citacao"|"outra_passagem"|"moldura", "frase", "passagem": {id, texto, anterior?},
    "citadas": [...]} — so com passagens LIDAS que tem id (paginas [wN:pM] e trechos [dN:cM])."""
    ps = _com_contexto([sg for sg in segs or [] if sg.get("id")])
    if not ps:
        return []
    fontes_inteiras: dict[str, str] = {}
    for sg in ps:
        fontes_inteiras[sg["src"]] = fontes_inteiras.get(sg["src"], "") + "\n" + sg["texto"]
    itens, vistos = [], set()
    for u in _unidades(resposta):
        if u["tabela"]:
            continue
        frase = u["texto"]
        st = _termos(frase)
        if len(st) < _MIN_TERMOS:
            continue
        nums = {n for n in _conjunto(_ID.sub(" ", frase)) if len(re.sub(r"\D", "", n)) >= 2}
        citados = set(_ID.findall(frase))

        def cob(p):
            return (len(st & p["termos"]) + 0.5 * len(st & p["ctx"])) / len(st)

        def tem_nums(p):
            return nums <= (p["nums"] | (_conjunto(p["anterior"]["texto"]) if p.get("anterior") else set()))
        cands = [p for p in ps if tem_nums(p)] if nums else ps
        if not cands:
            continue                             # numeros que nenhuma passagem tem: conferencia do rc9
        ordem = sorted(cands, key=cob, reverse=True)
        melhor = ordem[0]
        c_melhor = cob(melhor)
        par = {melhor["id"]} | ({melhor["anterior"]["id"]} if melhor.get("anterior") else set())
        segundo = next((p for p in ordem[1:] if p["id"] not in par and not
                        (p.get("anterior") and p["anterior"]["id"] == melhor["id"])), None)
        unico = segundo is None or c_melhor >= cob(segundo) + 0.1

        def item(tipo, p, extra=None):
            chave = (tipo, frase)
            if chave in vistos:
                return
            vistos.add(chave)
            pas = {"id": p["id"], "texto": p["texto"][:400]}
            if p.get("anterior") is not None:
                pas["anterior"] = {"id": p["anterior"]["id"], "texto": p["anterior"]["texto"][:300]}
            itens.append({"tipo": tipo, "frase": frase[:300], "passagem": pas, "citadas": sorted(citados),
                          **(extra or {})})
        if not citados:
            if c_melhor >= _COB_FORTE and len(st & (melhor["termos"] | melhor["ctx"])) >= _MIN_TERMOS and unico:
                item("sem_citacao", melhor)
            continue
        cit = [p for p in ps if p["id"] in citados]
        if not cit:
            continue                             # id inexistente/nao lido: fica com as conferencias do rc9
        cit_ok = [p for p in cit if tem_nums(p)] if nums else cit
        c_cit = max((cob(p) for p in cit_ok), default=0.0)
        vizinhos = {x for p in cit for x in ([p["anterior"]["id"]] if p.get("anterior") else [])}
        vizinhos |= {p["id"] for p in ps if p.get("anterior") and p["anterior"]["id"] in citados}
        if (len(st) >= _MIN_TERMOS + 2 and melhor["id"] not in citados and melhor["id"] not in vizinhos and unico
                and c_melhor >= _COB_FORTE
                and (not cit_ok or c_melhor - c_cit >= 0.3)):
            item("outra_passagem", melhor, {"cobertura_citada": round(c_cit, 2)})
            continue
        if cit_ok:
            alvo = max(cit_ok, key=cob)
            if cob(alvo) >= 0.45:
                fr = _moldura_omitida(st, alvo["texto"], fontes_inteiras.get(alvo["src"], ""))
                if fr:
                    item("moldura", alvo, {"frase_fonte": fr[:300]})
    return itens


def _txt_confronto(it: dict) -> str:
    p = it["passagem"]
    fonte = f"[{p['id']}] «{p['texto'][:300]}»"
    if p.get("anterior"):
        fonte += f" (vem logo depois de [{p['anterior']['id']}] «{p['anterior']['texto'][:200]}»)"
    if it["tipo"] == "sem_citacao":
        return (f"- A frase «{it['frase'][:200]}» trata do que esta em {fonte}, mas nao cita a fonte. Confira se ela "
                "diz o mesmo que o trecho (quem fez, o que foi decidido, o resultado e a condicao); cite o trecho, ou "
                "corrija a frase se ela diz outra coisa.")
    if it["tipo"] == "outra_passagem":
        return (f"- A frase «{it['frase'][:200]}» cita {', '.join(it['citadas'])}, mas o que ela diz esta em {fonte}. "
                "Se a frase fala desse item, cite-o e confira o resultado; se fala do citado, confira se o citado diz "
                "isso.")
    return (f"- A frase «{it['frase'][:200]}» repete o que a fonte apresenta como dito por alguem: «{it['frase_fonte']}» "
            f"({fonte.split(' ')[0]}). Diga quem afirma, como a fonte faz; nao transforme a afirmacao de alguem em "
            "fato nem a atribua a outro.")


def reparar_fonte_errada(resposta: str, itens: list[dict]) -> tuple[str, list[dict]]:
    """rc10: 'outra_passagem' que sobreviveu a correcao unica: a frase cita uma passagem e o conteudo dela esta, sem
    ambiguidade, em outra passagem lida. Deterministico e registrado: se a citada quase nao tem os termos da frase
    (< 10%), a marca e trocada; senao a passagem certa e ACRESCENTADA (a frase pode juntar as duas). Uso real: roteiro
    da PEC 26 citava [w16:p7] para cortes que estao em [w31:p18-21]."""
    trocas = []
    for it in itens:
        if it["tipo"] != "outra_passagem" or len(it["citadas"]) != 1:
            continue
        de, para = it["citadas"][0], it["passagem"]["id"]
        frase = it["frase"]
        if frase not in resposta:
            continue
        if it.get("cobertura_citada", 1) < 0.1:
            nova, modo = re.sub(r"\b" + re.escape(de) + r"(?![\w:])", para, frase), "troca"
        else:
            nova, modo = re.sub(r"\b" + re.escape(de) + r"(?![\w:])", f"{de}, {para}", frase, count=1), "acrescimo"
        resposta = resposta.replace(frase, nova, 1)
        trocas.append({"de": de, "para": para, "modo": modo, "frase": frase[:160]})
    return resposta, trocas


_FAIXA = re.compile(r"\b(w\d+):p(\d+)\s*(?:[-–—]|a|ate|até)\s*(?:\1:)?p(\d+)\b")
_MARCA_PALAVRA = re.compile(r"(?<![\w\]])\[([a-zà-ú]{3,24}(?: [a-zà-ú]{2,24}){0,2})\](?!\()")


def expandir_faixas(resposta: str, maximo: int = 12) -> str:
    """rc10: "[w31:p15–p23]" (faixa) nao e id do sistema. Vira a lista dos ids da faixa, se ela for curta; senao, os
    extremos. Nada muda de sentido: os mesmos trechos que o modelo apontou."""
    def troca(m):
        w, a, b = m.group(1), int(m.group(2)), int(m.group(3))
        if b < a:
            a, b = b, a
        if b - a + 1 <= maximo:
            return ", ".join(f"{w}:p{k}" for k in range(a, b + 1))
        return f"{w}:p{a}, {w}:p{b}"
    return _FAIXA.sub(troca, resposta or "")


def marcas_de_palavra(resposta: str) -> list[str]:
    """rc10: "[clima]", "[fonte]": marca com forma de citacao feita de uma palavra solta (nao e id do sistema nem
    link). Uso real (G3, 14/12): "o clima em Pedra Alta parece ser de chuva [clima]" sem nenhuma consulta."""
    return sorted({f"[{m}]" for m in _MARCA_PALAVRA.findall(resposta or "") if m != "x"})


def narracao_da_revisao(antes: str, depois: str) -> tuple[str, str]:
    """rc10: depois da revisao unica, o 9b as vezes abre a resposta contando a revisao ("A verificacao revelou que
    algumas citacoes estavam incorretas... Aqui esta a informacao corrigida:"). Estrutural: blocos do INICIO da versao
    nova, antes do primeiro separador (--- ou titulo), sem nenhum id citado e sem correspondencia com nenhum paragrafo
    da versao anterior, sao retirados. Devolve (texto, retirado)."""
    linhas = (depois or "").split("\n")
    corte = None
    for k, l in enumerate(linhas):
        s = l.strip()
        if re.fullmatch(r"-{3,}|\*{3,}|_{3,}", s) or s.startswith("#"):
            corte = k
            break
    if not corte:
        return depois, ""
    cabeca = "\n".join(linhas[:corte]).strip()
    if not cabeca or _ID.search(cabeca) or len(cabeca) > 700:
        return depois, ""
    t_cab = _termos(cabeca)
    paragrafos_antes = [p for p in re.split(r"\n\s*\n", antes or "") if p.strip()]
    if any(len(t_cab & _termos(p)) >= max(3, 0.6 * len(t_cab)) for p in paragrafos_antes):
        return depois, ""
    resto = "\n".join(linhas[corte:])
    if re.fullmatch(r"\s*(?:-{3,}|\*{3,}|_{3,})\s*", linhas[corte]):
        resto = "\n".join(linhas[corte + 1:])
    return resto.lstrip("\n"), cabeca


def _txt_marca(marcas: list[str]) -> str:
    return ("- " + ", ".join(marcas[:6]) + " tem forma de citacao, mas nao e fonte: nenhuma ferramenta trouxe isso. Se a "
            "informacao veio de uma consulta, cite a fonte dela; se e conhecimento geral ou suposicao, diga isso e tire "
            "a marca; se e algo atual (tempo, noticia, preco) que nao foi consultado, diga que nao foi consultado.")


def linhas_para_revisao(resposta: str, segs: list[dict]) -> list[str]:
    """rc10: o que a conferencia do motor pediria (confronto e marcas sem fonte), para entrar na revisao unica do laco
    quando ela acontece (sem isso o motor pula a correcao, `ja_revisada`, e estes pontos se perdiam)."""
    out = [_txt_confronto(it) for it in confronto(normalizar_ids(resposta), segs) if it["tipo"] != "sem_citacao"][:5]
    m = marcas_de_palavra(resposta)
    if m:
        out.append(_txt_marca(m))
    return out
