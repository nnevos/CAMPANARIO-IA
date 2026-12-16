"""O laco do Campanario: um so, minimo, com tool-calling nativo.

modelo -> (chamadas de ferramenta -> resultados -> modelo)* -> resposta em texto natural.

O que NAO existe aqui, de proposito (ARCHITECTURE_REVIEW.md, causas C2, C3, C6): plano obrigatorio, monitor de
requisitos, portao de verificacao, resposta em codigo, autoanotacao epistemica. O modelo decide quando usar
ferramentas e quando responder. Protecoes que ficam: limite de etapas (contra laco infinito), nova tentativa
quando o servidor rejeita o formato da chamada (contada), ajuste do contexto dentro do turno, cancelamento.
"""
from __future__ import annotations

import inspect
import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .llm import Cancelled, Reply, ServerFormatError
from .repeticao import Detector, Laco

_log = logging.getLogger("campanario.geracao")
# rc10 §16: False so em diagnostico (viability/rc10_repro_laco.py --observar): o laco e registrado onde seria cortado,
# mas a geracao segue ate o fim, para conferir com o texto inteiro se era laco mesmo (falso positivo?).
INTERROMPER_LACO = True
# rc10 §16: respostas que nao terminaram por conta propria (nao sao resposta completa nem fato confirmado)
INCOMPLETAS = {"cortada": "cortada pela janela de contexto",
               "interrompida": "interrompida por repeticao (o texto entrou em laco)",
               "limitada": "parada no limite de tamanho da resposta"}

Emit = Callable[[str, dict], None]
FORMAT_RETRIES = 2
# formatos de id que o PROPRIO sistema gera (proveniencia, nao semantica): trecho da biblioteca [dN:cM]; rc9: fonte da
# internet desta conversa [wN] (resultado de busca ou pagina) e passagem de pagina lida [wN:pM] (v4/evidencias.py)
ID_SISTEMA = r"(?:d\d+:c\d+|w\d+:p\d+|w\d+)"
_CITACAO = re.compile(rf"\b{ID_SISTEMA}\b")
# ids que os formatadores de resultado escrevem: no inicio da linha ([dN:cM], [wN:pM]) ou a fonte [wN] em qualquer lugar
_ID_RESULTADO = re.compile(r"(?:^\[(?=(?:d\d+:c\d+|w\d+:p\d+)\])|\[(?=w\d+\]))(d\d+:c\d+|w\d+:p\d+|w\d+)\]", re.M)
CONSULTAS_AVISO = 6
MAX_SAIDA_GRAVADA = 12000   # acima do limite das ferramentas (9000 + avisos): o resultado gravado e o que o modelo viu
CONSULTAS = {"buscar_documentos", "ler_documento", "abrir_tabela", "listar_documentos", "recordar", "pesquisar_web",
             "ler_pagina", "buscar_noticias", "ler_conversa_anterior"}        # a cada N consultas na mesma resposta, o resultado lembra o progresso (convergencia)


def nota_de_convergencia(saida: str, vistos_turno: set, consultas: int, step: int, limite: int) -> str:
    """Observacoes DETERMINISTICAS anexadas ao resultado de uma consulta: trechos repetidos e progresso. Nao decide
    nada pelo modelo; da a ele o que precisa para reconhecer busca redundante e concluir na proporcao da tarefa."""
    notas = []
    ids = _ID_RESULTADO.findall(saida or "")
    if ids:
        repetidos = [i for i in ids if i in vistos_turno]
        if len(repetidos) == len(ids):
            notas.append("nenhum trecho novo: todos ja apareceram nesta resposta. Nao repita variacoes da mesma busca; "
                         "leia em sequencia a partir de um trecho util (ler_documento inicio=N), mude de estrategia ou "
                         "conclua com o que ja tem")
        elif repetidos:
            notas.append(f"{len(repetidos)} de {len(ids)} trechos ja tinham aparecido nesta resposta")
        vistos_turno.update(ids)
    if consultas and consultas % CONSULTAS_AVISO == 0:
        notas.append(f"progresso: {consultas} consultas nesta resposta (etapa {step} de {limite}). Antes de buscar de "
                     "novo, veja se o que ja leu basta: se basta, responda; se o pedido segue ambiguo, diga a "
                     "interpretacao que vai usar ou pergunte; se falta algo especifico, busque so isso e marque o resto "
                     "como pendente")
    return ("\n(" + "; ".join(notas) + ".)") if notas else ""


RECUPERACAO = ("\n(A chamada falhou. Corrija os argumentos e chame de novo, ou obtenha a informacao de outra "
               "forma; nao peca a pessoa para repetir o pedido. Se nao houver alternativa, termine a tarefa com o que ja "
               "obteve e diga o que faltou.)")


def mensagem_de_revisao(sem_leitura: list[str], sem_apoio: list[dict], pedido: str = "") -> str:
    """Pedido de revisao (unico por turno) com o que o sistema conferiu: ids nao lidos e frases que o trecho citado nao
    sustenta. Pede para conferir e corrigir so o que estiver errado, mantendo o que o documento confirma."""
    partes = ["(sistema) Verificacao de proveniencia da resposta acima (nao e a pessoa quem escreveu isto)."]
    if sem_leitura:
        partes.append("Cita " + ", ".join(sem_leitura[:12]) + ", mas nenhum desses trechos foi lido nesta conversa "
                      "(nenhuma ferramenta os mostrou).")
    if sem_apoio:
        partes.append("Frases cujo trecho citado nao contem o que afirmam (a frase pode estar certa e so mal citada, "
                      "ou pode ser de outra parte do documento):\n" + "\n".join(
            f"- «{x['afirmacao']}» [{', '.join(x['ids'])}]: {x['motivo']}"
            + (f"; o conteudo aparece em {', '.join(x['sugestao'])}, que voce ja leu" if x.get("sugestao") else "")
            for x in sem_apoio[:8]))
    partes.append("Releia esses trechos (ler_documento com trecho_id; ou buscar_documentos) e reescreva a resposta "
                  "COMPLETA: corrija o que estiver errado, cite o trecho que realmente contem cada valor ou regra, "
                  "mostre a conta quando o valor for calculado e mantenha o que o documento confirma. Use so regras da "
                  "parte do documento a que o pedido se refere (a secao e o que vem antes dela aparecem no cabecalho "
                  "de cada trecho); valor de outra parte nao vale para esta. Nomes proprios do documento (partes, "
                  "categorias, poderes, personagens, itens) so se aparecerem nos trechos lidos. Texto entre aspas tem de ser "
                  "copia do trecho citado: se nao for, diga com suas palavras ou cite o trecho onde ele esta; o que vem "
                  "do seu conhecimento geral vai sem citacao e dito como tal. O que nao encontrar, "
                  "diga que nao encontrou e marque como pendente, sem completar de memoria. A pessoa nao ve esta "
                  "verificacao nem a versao anterior: escreva so a resposta final, sem relatar a conferencia nem "
                  "listar o que foi corrigido.")
    if pedido:
        # Qwen (e modelos menores) tratam esta mensagem como uma fala nova da pessoa e respondiam "Voltando a sua
        # pergunta...", "Resumo revisado". Ancorar no pedido original e pedir o inicio direto evita a narracao.
        partes.append(f"Pedido original da pessoa, ao qual a resposta reescrita responde: «{pedido}». Se esse "
                      "pedido nao precisa dos documentos (um cumprimento, uma conversa), responda a ele sem citar "
                      "nenhum trecho, em vez de buscar mais. Comece "
                      "diretamente pelo conteudo dessa resposta: sem saudacao, sem mencionar revisao, atualizacao, "
                      "correcao ou nova tentativa, e sem titulo com palavras como 'revisado' ou 'atualizado'.")
    return "\n".join(partes)


def citacoes_sem_leitura(answer: str, seen) -> list[str]:
    """Ids de trecho citados na resposta que nenhuma ferramenta mostrou nesta conversa (verificacao de proveniencia)."""
    if seen is None:
        return []
    return sorted({c for c in _CITACAO.findall(answer or "") if c not in seen})
# ---------------------------------------------------------------- sustentacao das citacoes (M16.3.1)
_NUM = re.compile(r"\d+(?:[.,]\d+)?")
_PAL = re.compile(r"[a-z]{4,}")
_VAZIAS = set("""para como mais pode cada pelo pela pelos pelas essa esse isso esta este isto quando sobre entre
tambem apenas ainda seus suas voce fonte fontes referencia referencias trecho trechos ver veja conforme segundo
regra regras livro documento pagina valor valores total""".split())


def _dobra(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", (t or "").lower()) if not unicodedata.combining(c))


_ASPAS = re.compile(r"[\u201c\u00ab\"]([^\u201d\u00bb\"\n]{12,600})[\u201d\u00bb\"]")   # tipografia, nao conteudo


def _sem_aspas(t: str) -> str:
    return _ASPAS.sub(" ", t)


def _afirmacoes_citadas(answer: str) -> list[tuple[str, list[str], list[str]]]:
    """(afirmacao, ids citados, citacoes literais) por linha da resposta. Uma linha que so traz a citacao
    ("(Fonte: [d3:c9])") vale para a linha anterior. Linhas longas sao divididas em frases, cada uma com as citacoes
    que contem. M16.5: o texto entre aspas e citacao literal (conferida palavra por palavra) e sai da afirmacao: antes,
    uma frase acompanhada de um trecho copiado passava sempre, porque as palavras copiadas estavam no trecho."""
    out: list[tuple[str, list[str], list[str]]] = []
    anterior = ""
    for linha in re.sub(r"<<[^<>\n]{0,60}>>", " ", answer or "").splitlines():   # marcadores do proprio sistema
        if not linha.strip():
            continue
        partes = re.split(r"(?<=[.!?])\s+", linha) if len(linha) > 300 and not linha.lstrip().startswith("|") else [linha]
        for parte in partes:
            ids = _CITACAO.findall(parte)
            literais = [q for q in _ASPAS.findall(parte) if len(q.split()) >= 4]   # termos curtos entre aspas: nomes
            texto = _sem_aspas(_CITACAO.sub(" ", parte)) if literais else _CITACAO.sub(" ", parte)
            if ids:
                palavras = [w for w in _PAL.findall(_dobra(texto)) if w not in _VAZIAS]
                if len(palavras) >= 2 or _NUM.search(texto):
                    afirmacao = texto
                elif literais and parte.lstrip().startswith(">"):
                    afirmacao = ""               # citacao destacada: so a conferencia literal
                else:
                    afirmacao = anterior + " " + texto
                out.append((afirmacao, ids, literais))
            anterior = texto if _PAL.search(_dobra(texto)) else anterior
    return out


def _palavras_literais(t: str) -> list[str]:
    t = re.sub(r"[-\u00ad\u2010\u2011]\s*\n\s*", "", t or "")         # hifenizacao de fim de linha do PDF
    return re.findall(r"[a-z0-9]+", _dobra(t))


def _literal_confere(citacao: str, fonte: str) -> bool:
    """A citacao entre aspas esta no trecho? Cada fragmento (separado por reticencias) de 4+ palavras precisa aparecer
    quase igual (>= 85% das palavras em sequencia), tolerando acento, pontuacao e quebra de linha."""
    from difflib import SequenceMatcher
    src = _palavras_literais(fonte)
    for frag in re.split(r"\.\.\.|\u2026|\[\s*\.*\s*\]", citacao):
        fw = _palavras_literais(frag)
        if len(fw) < 4:
            continue
        if " ".join(fw) in " ".join(src):
            continue
        sm = SequenceMatcher(None, fw, src, autojunk=False)
        blocos = sm.get_matching_blocks()
        if sum(b.size for b in blocos) < 0.85 * len(fw) or max(b.size for b in blocos) < len(fw) / 2:
            return False
    return True


def texto_da_conversa(messages: list[dict]) -> str:
    """Falas da pessoa e dos agentes (sem sistema nem saidas de ferramentas): o que ja foi dito na conversa."""
    return "\n".join(str(m.get("content") or "") for m in messages if m.get("role") in ("user", "assistant"))


def citacoes_sem_sustentacao(answer: str, texto_de, candidatos=None, conversa: str = "",
                             mesma_lingua_garantida: bool = False) -> list[dict]:
    """Citacoes lidas cujo trecho NAO contem o que a frase afirma (verificacao de proveniencia, nao semantica):
    - numeros da frase: menos da metade aparece nos trechos citados (ex.: "PV 16 + Vigor [x]" e o trecho diz 12);
    - palavras de conteudo: quase nenhuma aparece nos trechos citados (o trecho trata de outra coisa).
    O criterio lexical so vale quando a resposta, no todo, compartilha vocabulario com os trechos (documento em outra
    lingua ou parafrase livre nao viram falso alarme). Nao bloqueia nada: alimenta a revisao unica e o aviso.
    `candidatos` (M16.4): ids ja lidos na conversa. Visto no uso real: o fato estava certo, mas a citacao apontava o
    1o trecho de uma leitura em sequencia (c50) e o fato estava em c51-c52; o aviso "nao contem" levou o outro agente
    a negar o fato. Quando um trecho lido sustenta a frase, ele vai como `sugestao` (o fato pode estar so mal citado)."""
    if texto_de is None:
        return []
    afirmacoes = _afirmacoes_citadas(answer)
    if not afirmacoes:
        return []
    cache: dict[str, str | None] = {}

    def texto(cid: str) -> str | None:
        if cid not in cache:
            try:
                cache[cid] = texto_de(cid)
            except Exception:  # noqa: BLE001 - trecho inexistente: fica a cargo da verificacao de leitura
                cache[cid] = None
        return cache[cid]

    def stems(t: str) -> set[str]:
        return {w[:5] for w in _PAL.findall(_dobra(t))}

    def numeros(t: str) -> list[str]:
        # numero colado a letra e id ou rotulo ("c10", "d5", "t3"), nao valor afirmado
        return [n.replace(",", ".") for n in re.findall(r"(?<![A-Za-z\d])\d+(?:[.,]\d+)?", t)]

    def avalia(afirmacao: str, fonte: str, lexical: bool, minimo: float = 0.3) -> tuple[str, float]:
        """(motivo, proporcao de termos presentes); motivo vazio = o trecho sustenta a frase."""
        # numeros de um digito (atributos escolhidos, contagens) e a enumeracao da lista nao sao conferidos
        frase = re.sub(r"^\s*(?:\d+[.)]|[-*\u2022])\s+", "", afirmacao.split("=")[0])
        nums = [n for n in dict.fromkeys(numeros(frase)) if len(n) > 1]
        nums_fonte = set(numeros(fonte))
        ausentes = [n for n in nums if n not in nums_fonte]
        pal = [w for w in _PAL.findall(_dobra(afirmacao)) if w not in _VAZIAS]
        st = stems(fonte)
        prop = sum(w[:5] in st for w in pal) / len(pal) if pal else 0.0
        if nums and len(ausentes) * 2 > len(nums):
            return "valores ausentes no trecho: " + ", ".join(ausentes[:5]), prop
        if lexical and len(pal) >= 4 and prop < minimo:
            return "o trecho quase nao contem os termos da frase", prop
        return "", prop

    citados = " ".join(texto(c) or "" for _, ids, _l in afirmacoes for c in ids)
    if not citados.strip():
        return []
    # vocabulario do documento: trechos citados e (M16.4) os lidos dos mesmos documentos. Antes so os citados: uma
    # resposta cuja unica citacao estava errada desligava a conferencia lexical por "nao compartilhar vocabulario".
    docs_citados = {c.split(":")[0] for _, ids, _l in afirmacoes for c in ids}
    extras = [c for c in sorted(candidatos or ()) if ":" in c and c.split(":")[0] in docs_citados][:60]
    todos = citados + " " + " ".join(texto(c) or "" for c in extras)
    pal_resp = [w for a, _, lit in afirmacoes for w in _PAL.findall(_dobra(a + " " + " ".join(lit))) if w not in _VAZIAS]
    # M16.6: o fichamento e escrito na lingua do documento (instrucao do estudo): la a conferencia vale sempre; aqui,
    # numa resposta, uma afirmacao isolada sem vocabulario comum pode ser so outra lingua
    lexical = mesma_lingua_garantida or (
        bool(pal_resp) and sum(w[:5] in stems(todos) for w in pal_resp) / len(pal_resp) >= 0.25)
    vocab = set(_palavras_literais(todos))
    ja_dito = " ".join(_palavras_literais(conversa)) if conversa else ""

    def da_conversa(q: str) -> bool:
        """Visto no uso real: ao rever a propria resposta, o agente cita entre aspas o que ELE disse antes; isso nao e
        citacao do documento."""
        frags = [" ".join(_palavras_literais(f)) for f in re.split(r"\.\.\.|\u2026", q)]
        frags = [f for f in frags if len(f.split()) >= 4]
        return bool(ja_dito and frags) and all(f in ja_dito for f in frags)

    def mesma_lingua(q: str) -> bool:
        """Citacao traduzida pelo agente nao vira falso alarme: palavras inteiras (inclusive as curtas, que denunciam a
        lingua) precisam ser, na maioria, do vocabulario dos trechos do documento."""
        pal = _palavras_literais(q)
        curtas = [w for w in pal if len(w) <= 3 and not w.isdigit()]   # artigos e preposicoes denunciam a lingua
        base = curtas if len(curtas) >= 2 else pal
        return bool(base) and sum(w in vocab for w in base) / len(base) >= 0.5

    out = []
    for afirmacao, ids, literais in afirmacoes:
        fonte = " ".join(texto(c) or "" for c in ids)
        if not fonte.strip():
            continue
        # M16.5: citacao literal que nao esta no trecho citado (inventada, parafraseada entre aspas ou de outro trecho)
        falsa = next((q for q in literais if mesma_lingua(q) and not _literal_confere(q, fonte)
                      and not da_conversa(q)), None)
        if falsa:
            limpa = " ".join(falsa.split())
            item = {"ids": ids, "afirmacao": limpa[:140], "motivo": "citacao literal nao encontrada no trecho citado"}
            achado = [c for c in sorted(candidatos or ()) if ":" in c and c not in ids and texto(c)
                      and _literal_confere(falsa, texto(c) or "")]
            if achado:
                item["sugestao"] = achado[:2]
            out.append(item)
            continue
        if not afirmacao.strip():
            continue
        motivo, prop_citado = avalia(afirmacao, fonte, lexical)
        if not motivo:
            continue
        limpa = re.sub(r"[\[(]\s*[,;\s]*[\])]|[|*]", " ", afirmacao)
        limpa = re.sub(r"^\s*(?:\d+[.)]|[-\u2022])\s+", "", " ".join(limpa.split()))
        item = {"ids": ids, "afirmacao": limpa[:140], "motivo": motivo}
        docs = {c.split(":")[0] for c in ids}
        melhores = []
        for cid in sorted(candidatos or (), key=lambda c: (c.split(":")[0], int(re.sub(r"\D", "", c.split(":")[1]) or 0)
                                                          if ":" in c else 0)):
            if cid in ids or cid.split(":")[0] not in docs or ":" not in cid:
                continue
            t = texto(cid)
            if not t:
                continue
            # sugestao: o trecho lido traz os valores e claramente mais termos da frase que o citado
            m, prop = avalia(afirmacao, t, True, minimo=0.0)
            if not m and prop >= max(0.35, prop_citado + 0.15):
                melhores.append((prop, cid))
        if melhores:
            item["sugestao"] = [c for _, c in sorted(melhores, key=lambda x: -x[0])[:2]]
        out.append(item)
    return out[:12]


CHARS_PER_TOKEN = 3.2          # estimativa conservadora (portugues, tokenizadores modernos)


def est_tokens(text: str) -> int:
    return int(len(text or "") / CHARS_PER_TOKEN) + 1


def messages_tokens(messages: list[dict]) -> int:
    total = 0
    for m in messages:
        total += est_tokens(m.get("content") or "") + est_tokens(m.get("thinking") or "") + 4
        for c in m.get("tool_calls") or []:
            total += est_tokens(str(c)) + 4
    return total


@dataclass
class TurnResult:
    answer: str = ""
    status: str = "ok"                      # ok | limit | cortada | interrompida | limitada | cancelled | error
    error: str = ""
    thinking: str = ""                      # raciocinio da ultima etapa (exibido recolhido)
    steps: list[dict] = field(default_factory=list)   # registro do processo para a interface
    calls: int = 0
    tokens_in: int = 0            # SOMA do prompt de todas as chamadas (cada chamada reenvia o contexto)
    tokens_por_chamada: list = field(default_factory=list)   # prompt de cada chamada (comparar com num_ctx)
    tokens_out: int = 0
    seconds: float = 0.0
    format_errors: int = 0
    partial: str = ""                       # texto da etapa atual (preservado se o usuario interromper)
    revisao_sustentacao: list = field(default_factory=list)  # frases sem sustentacao que motivaram a revisao
    revisao_citacoes: list = field(default_factory=list)   # citacoes sem leitura que motivaram a revisao (se houve)
    repetidas: int = 0
    revisao_extra: list = field(default_factory=list)                      # rc10: chamadas identicas nao reexecutadas
    janela_cheia: bool = False              # rc10: a resposta foi pedida antes por falta de janela
    historico_cortado: int = 0              # rc10: mensagens antigas do historico que nao couberam com a resposta
    interrupcao: dict | None = None         # rc10 §16: motivo, tokens gerados, padrao, caracteres descartados


def _fit(messages: list[dict], turn_start: int, num_ctx: int, reserva: int = 0) -> None:
    """Dentro do turno: se o contexto passar de 80% da janela, encurta os resultados de ferramenta mais antigos
    (mantendo o inicio, onde costumam estar ids e cabecalhos). Nunca toca no historico nem nas instrucoes.
    `reserva`: tokens que tambem ocupam a janela e nao estao nas mensagens (os esquemas das ferramentas)."""
    limit = int(num_ctx * 0.8) - reserva
    if messages_tokens(messages) <= limit:
        return
    for m in messages[turn_start:-2]:
        if m.get("role") == "tool" and len(m.get("content") or "") > 700:
            # M16.9: guarda os ids que o resultado mostrava: o agente pode reler o trecho em vez de citar de memoria
            ids = list(dict.fromkeys(_ID_RESULTADO.findall(m["content"])))
            m["content"] = (m["content"][:600] + "\n[... resultado antigo encurtado para caber no contexto"
                            + (f"; trechos que estavam aqui: {', '.join(ids[:20])} — releia com ler_documento("
                               "trecho_id=...) antes de afirmar um detalhe deles" if ids else "") + "]")
            if messages_tokens(messages) <= limit:
                return


def _apertar(messages: list[dict], turn_start: int, limite: int, manter: int = 300) -> None:
    """rc10: segunda etapa do _fit quando a janela continua cheia: encurta TODOS os resultados de ferramenta do turno,
    menos o ultimo, mantendo o inicio e os ids (mesma regra do _fit)."""
    for m in messages[turn_start:-1]:
        if messages_tokens(messages) <= limite:
            return
        if m.get("role") == "tool" and len(m.get("content") or "") > manter + 100:
            ids = list(dict.fromkeys(_ID_RESULTADO.findall(m["content"])))
            m["content"] = (m["content"][:manter] + "\n[... resultado encurtado: a janela desta resposta esta cheia"
                            + (f"; trechos: {', '.join(ids[:20])}" if ids else "") + "]")


def _caber_historico(messages: list[dict], turn_start: int, teto: int) -> int:
    """rc10 (grupo B, rep3): o prompt de uma conversa sem ferramentas chegou a 16,4 mil de 16 384 tokens e a resposta
    saiu cortada; _fit e _apertar so encurtam resultados de ferramenta. Ultimo recurso, antes da 1a chamada: tira as
    mensagens MAIS ANTIGAS do historico (nunca o sistema nem a mensagem atual) ate o prompt deixar a reserva da
    resposta. O original continua no banco (ler_conversa_anterior). Devolve quantas sairam."""
    cortadas = 0
    while messages_tokens(messages) > teto and turn_start - 1 > 1:
        if messages[1].get("role") not in ("user", "assistant") or messages[1].get("tool_calls"):
            break
        del messages[1]
        turn_start -= 1
        cortadas += 1
    return cortadas


def reserva_de_saida(num_ctx: int) -> int:
    """Espaco deixado para o raciocinio e a resposta (rc10: indep4 t11 chegou a 16282 de 16384 tokens no prompt e a
    resposta saiu cortada, sem texto)."""
    return max(1536, int(num_ctx * 0.15))


def _pedido_original(messages: list[dict], turn_start: int) -> str:
    """Texto da pessoa que abriu o turno (sem a evidencia que o sistema anexa ao fim), para ancorar a revisao."""
    for m in reversed(messages[:turn_start]):
        if m.get("role") == "user":
            texto = str(m.get("content") or "")
            for marca in ("\n\n<<", "\n\n(sistema)"):   # o sistema anexa evidencia/sumario como "<<...>>"
                texto = texto.split(marca)[0]
            return " ".join(texto.split())[:300]
    return ""


def run_turn(backend, messages: list[dict], toolbox, tools: list[dict], emit: Emit, cancel=None,
             max_steps: int = 24, num_ctx: int = 32768, conv_id: int | None = None,
             max_saida: int | None = None) -> TurnResult:
    """Executa um turno. `messages` ja contem sistema + historico + mensagem do usuario; e estendida no lugar.
    max_saida (rc10 §16): teto de tokens de CADA chamada (so a rota de conversa passa; protecao secundaria). O detector
    de repeticao (`repeticao.Detector`) vale para toda geracao de texto."""
    res = TurnResult()
    t0 = time.monotonic()
    turn_start = len(messages)
    nudged = False
    vistos_turno: set = set()
    consultas = 0
    reserva_ferramentas = est_tokens(json.dumps(tools, ensure_ascii=False)) if tools else 0
    revisado = False          # uma unica revisao de proveniencia por turno (limitada; nunca um portao)
    chamadas_turno: dict = {}  # rc10: (ferramenta, argumentos) -> etapa, para nao reenviar o mesmo resultado
    try:
        step = 0
        while True:
            # esforco adaptativo: a ferramenta `aprofundar` pode ampliar o limite de etapas DENTRO do turno
            limite = max_steps + int(getattr(toolbox, "passos_extras", 0) or 0)
            if step >= limite:
                break
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            last = step == limite - 1
            step += 1
            if last:
                messages.append({"role": "user", "content": "(sistema) Limite de etapas desta resposta atingido. "
                                 "Responda agora ao usuario com o que ja obteve, dizendo o que ficou faltando."})
            _fit(messages, turn_start, num_ctx, reserva_ferramentas)
            teto = num_ctx - reserva_de_saida(num_ctx) - reserva_ferramentas
            if step == 1 and messages_tokens(messages) > teto:
                n = _caber_historico(messages, turn_start, teto)
                turn_start -= n
                res.historico_cortado = n
            if not last and step > 1 and messages_tokens(messages) > teto:
                _apertar(messages, turn_start, teto)
                if messages_tokens(messages) > teto:
                    # rc10: sem espaco para mais uma etapa e a resposta: responde com o que ja obteve (antes a
                    # chamada seguinte enchia a janela e a resposta saia cortada, sem texto)
                    last = True
                    res.janela_cheia = True
                    aviso = ("(sistema) A janela de contexto desta resposta esta quase cheia. Responda agora ao "
                             "usuario com o que ja obteve, sem novas consultas, dizendo o que ficou faltando.")
                    # junto do ultimo resultado (a sequencia ferramenta -> resposta continua a mesma)
                    if messages[-1].get("role") == "tool":
                        messages[-1]["content"] = str(messages[-1].get("content") or "") + "\n\n" + aviso
                    else:
                        messages.append({"role": "user", "content": aviso})
            reply = _chat(backend, messages, None if last else (tools or None), emit, cancel, res, max_saida)
            res.calls += 1
            res.tokens_in += reply.tokens_in
            res.tokens_por_chamada.append(reply.tokens_in)
            res.tokens_out += reply.tokens_out
            if reply.tool_calls and not last:
                res.steps.append({"type": "think", "text": reply.thinking, "note": reply.content})
                emit("step", {"thinking": reply.thinking, "text": reply.content})
                messages.append(backend.assistant_message(reply))
                for call in reply.tool_calls:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    emit("tool_start", {"id": call.id, "name": call.name, "args": call.arguments})
                    t1 = time.monotonic()
                    error = ""
                    chave = (call.name, json.dumps(call.arguments, ensure_ascii=False, sort_keys=True, default=str))
                    if chave in chamadas_turno:
                        # rc10: a mesma chamada com os mesmos argumentos nesta resposta nao reenvia os mesmos dados
                        res.repetidas += 1
                        out = (f"(mesma chamada da etapa {chamadas_turno[chave]} desta resposta, com os mesmos "
                               "argumentos: o resultado e o mesmo e ja esta acima. Use-o ou mude a consulta.)")
                        res.steps.append({"type": "tool", "name": call.name, "args": call.arguments, "output": out,
                                          "error": False, "seconds": 0.0, "repetida": True})
                        emit("tool_end", {"id": call.id, "name": call.name, "output": out, "error": False,
                                          "seconds": 0.0})
                        messages.append(backend.tool_message(call, out))
                        continue
                    try:
                        out = toolbox.call(call.name, call.arguments, conv_id)
                        chamadas_turno[chave] = step
                    except Exception as exc:          # erro de ferramenta volta ao modelo; ele decide o que fazer
                        error = str(exc)
                        out = f"ERRO: {error}"
                    sec = round(time.monotonic() - t1, 2)
                    # M16.3: o resultado e gravado inteiro (ja limitado pela ferramenta). Cortado em 4000, o cache
                    # recarregado apos reinicio devolvia meia leitura sem aviso, e os ids lidos no fim do resultado
                    # deixavam de contar como lidos (falso "citou sem ler").
                    res.steps.append({"type": "tool", "name": call.name, "args": call.arguments,
                                      "output": out[:MAX_SAIDA_GRAVADA], "error": bool(error), "seconds": sec})
                    emit("tool_end", {"id": call.id, "name": call.name, "output": out[:4000], "error": bool(error),
                                      "seconds": sec})
                    extra = RECUPERACAO if error else ""
                    if not error and call.name in CONSULTAS:
                        consultas += 1
                        extra = nota_de_convergencia(out, vistos_turno, consultas, step, limite)
                    messages.append(backend.tool_message(call, out + extra))
                continue
            answer = (reply.content or "").strip()
            if not any(ch.isalnum() for ch in answer):   # "{}" ou so pontuacao: chamada mal formada, nao resposta
                answer = ""
            if not answer and not nudged and reply.done_reason != "repeticao":
                # gpt-oss as vezes encerra so com raciocinio (sem canal final): pede a resposta uma vez
                nudged = True
                messages.append(backend.assistant_message(Reply(content="", thinking=reply.thinking)))
                # M16.2: antes pedia "a resposta final" e empurrava o modelo a responder sem os dados que ia buscar
                # (visto com o gpt-oss real: chamada mal formada no canal de raciocinio -> resposta inventada).
                messages.append({"role": "user", "content": (
                    "(sistema) Sua ultima etapa terminou sem resposta e sem chamada de ferramenta valida. Se voce ia "
                    "consultar ou calcular algo, chame a ferramenta agora, no formato do esquema; se ja tem o "
                    "necessario, escreva a resposta final. Nao preencha com suposicoes o que nao leu: marque como "
                    "pendente.")})
                emit("retry", {"reason": "resposta vazia"})
                continue
            sem_leitura = citacoes_sem_leitura(answer, getattr(toolbox, "seen", None))
            sem_apoio = [x for x in citacoes_sem_sustentacao(answer, getattr(toolbox, "texto_trecho", None),
                                                             getattr(toolbox, "seen", None),
                                                             texto_da_conversa(messages))   # ainda sem esta resposta
                         if not set(x["ids"]) & set(sem_leitura)]
            if ((sem_leitura or sem_apoio) and not revisado and tools and step < limite - 1
                    and reply.done_reason not in ("repeticao", "length")):   # incompleta: nao revisa um texto parcial
                # citacao de trecho que nunca foi lido: devolve UMA vez ao modelo para consultar e reescrever.
                # Nao bloqueia: se depois da revisao ainda houver citacao sem leitura, a interface avisa (citation_report).
                revisado = True
                res.steps.append({"type": "think", "text": reply.thinking, "note": answer})
                emit("step", {"thinking": reply.thinking, "text": answer})
                emit("retry", {"reason": "citacoes de trechos que nao foram lidos; consultando os documentos"})
                messages.append(backend.assistant_message(Reply(content=answer, thinking=reply.thinking)))
                revisao = mensagem_de_revisao(sem_leitura, sem_apoio, _pedido_original(messages, turn_start))
                extra = getattr(toolbox, "conferencia_extra", None)
                if extra is not None:     # rc10: o que a conferencia do motor acharia vai NESTA revisao (continua unica)
                    try:
                        linhas = extra(answer) or []
                    except Exception:  # noqa: BLE001 - conferencia extra nunca derruba a resposta
                        linhas = []
                    if linhas:
                        revisao += "\nTambem confira:\n" + "\n".join(linhas)
                        res.revisao_extra = linhas
                messages.append({"role": "user", "content": revisao})
                res.revisao_citacoes = list(dict.fromkeys(sem_leitura + [i for x in sem_apoio for i in x["ids"]]))
                res.revisao_sustentacao = sem_apoio
                continue
            res.answer = answer or "(o modelo nao produziu resposta)"
            res.thinking = reply.thinking
            res.status = "limit" if last else "ok"
            if reply.done_reason == "repeticao":
                res.status = "interrompida"
            elif reply.done_reason == "length" and max_saida and reply.tokens_out >= max_saida:
                # rc10 §16: parou no teto de saida da rota de conversa (protecao secundaria do laco de repeticao)
                res.status = "limitada"
                if res.interrupcao and res.interrupcao.get("motivo") == "repeticao_observada":   # diagnostico
                    res.interrupcao.update(limite=max_saida, tokens_finais=reply.tokens_out)
                else:
                    res.interrupcao = {"motivo": "limite_saida", "tokens_gerados": reply.tokens_out,
                                       "limite": max_saida}
                _log.warning("resposta parada no limite de saida (%s tokens)", reply.tokens_out)
            elif reply.done_reason == "length" and res.status == "ok":
                # Fase 0: o servidor parou por falta de janela (raciocinio longo + prompt). Antes passava como "ok"
                # (m168 val_inferencia_sem_prova terminou em "aprend"). So marca: a interface avisa.
                res.status = "cortada"
            break
    except Cancelled:
        res.status, res.error = "cancelled", "interrompido pelo usuario"
        res.answer = res.partial.strip()
    except Exception as exc:  # noqa: BLE001 - a interface mostra o erro; a conversa continua utilizavel
        res.status, res.error = "error", f"{exc}"
    res.seconds = round(time.monotonic() - t0, 1)
    return res


class _LacoNaGeracao(Exception):
    def __init__(self, laco: Laco):
        super().__init__("laco de repeticao")
        self.laco = laco


def _aceita_max_saida(backend) -> bool:
    try:
        ps = inspect.signature(backend.chat).parameters
    except (TypeError, ValueError):
        return False
    return "max_saida" in ps or any(p.kind == p.VAR_KEYWORD for p in ps.values())


def _chat(backend, messages, tools, emit: Emit, cancel, res: TurnResult, max_saida: int | None = None) -> Reply:
    detector = Detector()
    deltas = [0]
    observado: list = []

    def on_delta(kind: str, text: str) -> None:
        if kind == "text":
            res.partial += text
            deltas[0] += 1
        emit(kind, {"delta": text})
        if kind == "text":
            laco = detector.alimentar(text) if not observado else None
            if laco is not None:
                if INTERROMPER_LACO:
                    # rc10 §16: interrompe o stream (o servidor encerra a geracao quando a conexao fecha)
                    raise _LacoNaGeracao(laco)
                observado.append({"motivo": "repeticao_observada", "tokens_gerados": deltas[0], "padrao": laco.padrao,
                                  "posicao_corte": laco.inicio, "unidades_repetidas": laco.unidades_repetidas})

    extra = {"max_saida": max_saida} if max_saida and _aceita_max_saida(backend) else {}
    for attempt in range(FORMAT_RETRIES + 1):
        res.partial = ""
        detector = Detector()
        deltas[0] = 0
        observado.clear()
        try:
            reply = backend.chat(messages, tools, on_delta=on_delta, cancel=cancel, **extra)
            if observado:
                res.interrupcao = observado[0]
            return reply
        except _LacoNaGeracao as exc:
            laco = exc.laco
            valido = res.partial[:laco.inicio].rstrip()
            res.interrupcao = {"motivo": "repeticao", "tokens_gerados": deltas[0],   # ~1 token por fragmento
                               "padrao": laco.padrao, "unidades_repetidas": laco.unidades_repetidas,
                               "unidades_distintas": laco.unidades_distintas,
                               "caracteres_mantidos": len(valido),
                               "caracteres_descartados": len(res.partial) - len(valido),
                               "trecho_descartado": res.partial[len(valido):][:1500]}
            _log.warning("laco de repeticao interrompido apos ~%s tokens; padrao: %r", deltas[0], laco.padrao[:120])
            return Reply(content=valido, tokens_in=messages_tokens(messages), tokens_out=deltas[0],
                         done_reason="repeticao")
        except ServerFormatError as exc:
            res.format_errors += 1
            if attempt == FORMAT_RETRIES:
                raise
            emit("retry", {"reason": "formato de chamada de ferramenta rejeitado pelo servidor", "detail": str(exc)})
            messages.append({"role": "user", "content": "(sistema) A ultima chamada de ferramenta veio em formato "
                             "invalido, foi descartada pelo servidor e NAO foi executada (falha tecnica, nao da pessoa). "
                             "Refaca a mesma intencao agora, com o nome exato da ferramenta e argumentos JSON validos "
                             "conforme o esquema (ex.: ler_documento com {\"documento_id\": 2, \"pagina\": 10}). Nao "
                             "peca a pessoa para repetir o pedido. So responda sem a ferramenta se ela for dispensavel "
                             "para a tarefa."})
    raise RuntimeError("inalcancavel")
