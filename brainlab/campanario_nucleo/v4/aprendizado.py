"""Aprendizado entre conversas (M16.11): experiencia -> procedimento reutilizavel -> recuperacao automatica.

Diagnostico (dados reais, 15/12/2026): o banco do nucleo tinha 0 procedimentos, 0 fatos e 0 experiencias. No V4 a
unica escrita automatica era a extracao pos-turno de dados PESSOAIS (autor `extraido`, fora do prompt ate a pessoa
confirmar); `aprender` e `lembrar` dependiam do modelo chamar a ferramenta (e `aprender` nem era oferecida em nenhuma
estrategia do V4). As instrucoes e correcoes que a pessoa deu ao pedir fichas de RPG nao tinham onde ficar; a
reflexao chegou a guardar "prefiro atributos de combate" como gosto do Todd.

Fluxo (tudo no modelo rapido, fora da trava do especialista):
1. RECONHECER (antes da resposta, so quando existe atividade aprendida candidata): pre-selecao por similaridade
   (embeddings, senao termos; a continuacao do assunto da resposta anterior tambem e candidata) e uma pergunta
   FOCADA por candidata: "o resultado que o pedido quer e exatamente o desta atividade?". Medido com o 4b real
   (15/12): 15 de 15; a mesma escolha feita dentro da compreensao acertou 11 de 15 (escolhia a unica atividade da
   lista para e-mail, conto e resumo), e a similaridade sozinha nao separa ("personagem para um livro" 0,77 x
   "personagem em D&D" 0,64 com o bge-m3). A compreensao nao muda.
2. BLOCO: so os procedimentos confirmados entram no prompt, com os itens visiveis para esta pessoa/projeto. Regras de
   um sistema so como regra quando o pedido cita esse sistema; senao aparece apenas que existem.
3. CAPTURAR (depois da resposta): a MESMA chamada da extracao de memorias devolve memorias da pessoa e aprendizados
   (citacao literal primeiro). Sem citacao literal da mensagem da pessoa, nada e gravado; o nome de sistema so vale se
   aparece no que a pessoa escreveu na conversa (senao o item vale para a atividade em geral).
4. REVISAR (so quando ha item novo): pergunta focada por lote: cada item e regra para as proximas vezes, excecao deste
   pedido ou so o proprio pedido? Substitui algum item conhecido (ids reais, enum)? Falhou -> vale o que a captura disse.
5. CONSOLIDAR (deterministico): item vai para a atividade reconhecida no turno (ou casada pelo nome, ou nova);
   repetido reforca (recorrente); correcao substitui com historico e versao; excecao fica so no episodio.

Tipos de memoria (sem banco novo): episodica = mensagens + `v4_estado` + `dados.episodios` (conversas em que a
atividade aconteceu, excecoes e correcoes de cada uma); semantica = `fato`/`usuario` + itens conceito/regra/
preferencia; procedural = itens passo/estrutura/criterio/erro. Cada item guarda origem (conversa, mensagem, citacao,
data), natureza (instrucao | correcao), recorrencia e estado (ativo | substituido | revogado), revisavel pela pessoa.
Nenhuma palavra-chave decide nada: o modelo classifica; o sistema confere citacao, sistema citado, ids e escopo.
"""
from __future__ import annotations

import json
import math
import time
import unicodedata

from ..memoria import _fold, _tokens
from ..prompts import prompt
from . import estruturado

TIPOS = ("passo", "estrutura", "criterio", "erro", "preferencia", "regra", "conceito")
VALE_PARA = ("sempre", "so_neste_pedido", "so_neste_sistema", "so_neste_projeto")
ALCANCE = {"sempre": "geral", "so_neste_sistema": "sistema", "so_neste_projeto": "projeto",
           "so_neste_pedido": "so_esta_vez"}
ROTULO_TIPO = {"passo": "passo", "estrutura": "estrutura", "criterio": "conferir", "erro": "evitar (correcao)",
               "preferencia": "preferencia", "regra": "regra", "conceito": "conceito"}
ORDEM_TIPO = {t: i for i, t in enumerate(("conceito", "passo", "estrutura", "preferencia", "regra", "erro",
                                          "criterio"))}
AUTOR = "aprendizado"            # quem consolidou: o sistema, a partir das falas citadas da pessoa
PRE_COS = 0.40                   # bge-m3, pedido x nome da atividade: positivos medidos 0,50-0,73 (pre-selecao)
PRE_LEX = 0.34                   # sem embeddings: fracao dos termos do nome presentes no pedido
LIMIAR_MESMA = 0.80              # nome x nome para juntar itens de um turno sem atividade reconhecida
MAX_CANDIDATAS = 2               # perguntas focadas por mensagem, no maximo
MAX_PROC_PROMPT = 2
MAX_ITENS_PROMPT = 28
MAX_CHARS_BLOCO = 5200           # ~1,3 mil tokens: o bloco nunca despeja a memoria toda
MAX_ITENS_PROC = 120
MAX_HIST = 60

SISTEMA = prompt("aprendizado")
JSON_SO = "\nResponda so com o objeto JSON."   # sem isto o 4b emitiu so espacos ate o teto em ~1 de 4 chamadas (0/72 com)

SCHEMA = {
    "type": "object",
    "properties": {
        "memorias": {"type": "array", "maxItems": 3, "items": {"type": "object", "properties": {
            "citacao": {"type": "string", "maxLength": 300},
            "texto": {"type": "string", "maxLength": 300},
            "tipo": {"type": "string", "enum": ["usuario", "pendencia"]}}}},
        "aprendizados": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {
            "citacao": {"type": "string", "maxLength": 300},
            "texto": {"type": "string", "maxLength": 300},
            "tipo": {"type": "string", "enum": list(TIPOS)},
            "vale_para": {"type": "string", "enum": list(VALE_PARA)},
            "sistema": {"type": "string", "maxLength": 60},
            "natureza": {"type": "string", "enum": ["instrucao", "correcao"]},
            "corrige": {"type": "string", "maxLength": 12},
            "atividade": {"type": "string", "maxLength": 80}},
            "required": ["citacao", "texto", "tipo", "vale_para", "sistema", "natureza", "corrige", "atividade"]}},
        "atividade_atual": {"type": "string", "maxLength": 80},
        "outras_formas": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 60}},
    },
    "required": ["memorias", "aprendizados", "atividade_atual", "outras_formas"],
}

SISTEMA_RECONHECER = """Voce confere se um pedido e para fazer uma atividade especifica. Responda com cuidado: muitos
pedidos sao parecidos mas pedem outro tipo de resultado. Primeiro descreva o resultado que o pedido quer (que coisa
sera entregue), em poucas palavras. Depois responda se essa coisa e exatamente o resultado da atividade dada (sim) ou
outra coisa (nao). Outro tema, outro sistema ou outras palavras nao mudam a atividade; outro tipo de resultado muda: se o pedido quer
uma coisa de outra forma (um paragrafo, um conto, um e-mail, um resumo, um plano) e a atividade produz outra (uma
ficha, uma tabela, um relatorio), responda nao, mesmo que o assunto seja parecido.
Um pedido para refazer, ajustar ou continuar o resultado anterior dessa atividade tambem e a atividade.""" + JSON_SO

# chaves com prefixo a_/b_: o Ollama devolveu as chaves em ordem alfabetica ("e_essa_atividade" antes de
# "resultado_do_pedido"), e a decisao saia antes da descricao que deveria embasa-la (r5, 16/12)
SCHEMA_RECONHECER = {"type": "object", "properties": {
    "a_resultado_do_pedido": {"type": "string", "maxLength": 100},
    "b_e_essa_atividade": {"type": "string", "enum": ["nao", "sim"]}},
    "required": ["a_resultado_do_pedido", "b_e_essa_atividade"]}

# Revisao de cada item novo: perguntas FOCADAS, uma decisao por chamada, no perfil ESPECIALISTA (9b) com temperatura 0
# (extracao estruturada; roda depois da resposta). Medido (16/12): com o 4b, tudo numa chamada errou 8 de 24 e "regra x
# pedido" ficou em 10-11/15 mesmo com temperatura 0; com o 9b: mensagem 13/14, tipo 13/15, pedido 14/15 (juntas 15/15),
# comparacao 21/21 e reescrita 12/12 (estas duas medidas com o 4b).

SISTEMA_TIPO = """Voce confere UMA instrucao tirada da mensagem da pessoa. Escolha o tipo:
- "como_fazer_sempre": diz COMO o resultado deve ser feito (formato, partes, quantidades, cuidados, regras de um
  sistema) e vale para as proximas vezes ("toda", "sempre", "nunca", "a partir de agora", "outra regra minha");
- "como_fazer_so_agora": diz como fazer, mas so para o pedido de agora ("so nesta", "desta vez");
- "o_que_fazer_agora": so diz O QUE a pessoa quer agora (qual personagem, qual tema, qual sistema, para quem), sem
  dizer como o resultado deve ser.""" + JSON_SO
SCHEMA_TIPO = {"type": "object", "properties": {"tipo": {"type": "string", "enum": [
    "como_fazer_sempre", "como_fazer_so_agora", "o_que_fazer_agora"]}}, "required": ["tipo"]}

SISTEMA_MENSAGEM = """Leia a mensagem da pessoa. Ela ENSINA algo para as proximas vezes (como quer que um tipo de
trabalho seja feito daqui pra frente: uma regra, um formato, uma preferencia, uma correcao que vale de novo), ou so
PEDE algo agora (o que fazer desta vez, ajustes so deste resultado, agradecimentos)? Uma mensagem que pede e tambem
ensina, ensina.""" + JSON_SO
SCHEMA_MENSAGEM = {"type": "object", "properties": {
    "a_o_que_a_mensagem_faz": {"type": "string", "maxLength": 120},
    "b_resposta": {"type": "string", "enum": ["ensina", "so_pede"]}}, "required": ["a_o_que_a_mensagem_faz", "b_resposta"]}

SISTEMA_NOME = """Voce da nome a um TIPO de trabalho que a pessoa pede ao assistente, para reconhecer o mesmo tipo de
trabalho em pedidos futuros com outros detalhes. O nome e geral: verbo + o tipo de resultado + o dominio (ex.: "criar
ficha de personagem de RPG", "escrever e-mail profissional", "montar planilha de gastos"), SEM os detalhes deste pedido
(sem o personagem, a classe, o tema, o sistema, o destinatario, sem "refazer" ou "ajustar"). Diga tambem ate 3 outros
jeitos curtos de chamar esse trabalho.""" + JSON_SO
SCHEMA_NOME = {"type": "object", "properties": {
    "a_trabalho_pedido": {"type": "string", "maxLength": 120},
    "b_nome_geral": {"type": "string", "maxLength": 60},
    "c_outras_formas": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 50}}},
    "required": ["a_trabalho_pedido", "b_nome_geral", "c_outras_formas"]}

SISTEMA_PEDIDO = """Uma frase foi tirada da mensagem da pessoa. Responda se ela e uma REGRA sobre como o resultado deve
ser feito (formato, partes, quantidade, cuidado, regra de um jogo) ou se e so o PEDIDO de agora (que personagem, tema
ou coisa a pessoa quer desta vez, sem dizer como deve ser feito).""" + JSON_SO
SCHEMA_PEDIDO = {"type": "object", "properties": {"e": {"type": "string", "enum": ["regra", "pedido"]}},
                 "required": ["e"]}

SISTEMA_COMPARAR = """Voce compara UMA instrucao nova com instrucoes ja guardadas. Diga primeiro de que parte do
resultado a instrucao nova fala (uma secao, um campo, uma quantidade, um formato, uma regra). Depois:
- b_mesmo_ponto_que: a instrucao guardada que fala dessa MESMA parte; "nenhuma" se nenhuma fala dela;
- c_relacao: "repete" se a nova diz o mesmo que ela; "muda" se a nova muda o que ela diz (outro valor, outra regra).""" \
    + JSON_SO

SISTEMA_REESCREVER = """Voce edita uma instrucao guardada. Reescreva a instrucao guardada INTEIRA ja com a mudanca:
mantenha tudo o que ela dizia e nao mudou e troque so o que a mudanca diz. Uma frase curta, para valer toda vez.""" \
    + JSON_SO
SCHEMA_REESCREVER = {"type": "object", "properties": {"texto": {"type": "string", "maxLength": 400}},
                     "required": ["texto"]}


def _cos(a, b) -> float:
    if not a or not b:
        return 0.0
    num = sum(x * y for x, y in zip(a, b))
    den = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return num / den if den else 0.0


def _termos(t: str) -> set[str]:
    return {w for w in _tokens(t) if len(w) >= 4}


def sobreposicao(nome: str, texto: str) -> float:
    """Fracao dos termos (>= 4 letras) de `nome` presentes em `texto` (mesma sondagem lexical do V4)."""
    n = _termos(nome)
    return len(n & _termos(texto)) / len(n) if n else 0.0


def _norm(t: str) -> str:
    return " ".join(_fold(t).split())


def _so_texto(t: str) -> str:
    """O 4b as vezes devolve "pN.M: antes -> depois": fica so o depois, sem id."""
    t = " ".join((t or "").split())
    for seta in ("→", "->", "=>"):
        if seta in t:
            t = t.rsplit(seta, 1)[1]
    t = t.strip()
    if t[:1] in ("p", "P") and ":" in t[:10] and t[1:t.index(":")].replace(".", "").isdigit():
        t = t[t.index(":") + 1:]
    return t.strip(" \"'")


def _sem_pontuacao(t: str) -> str:
    """Hifen some (o 4b copiou "Paran-ormal" e "orç-amento"; "e-mail" vira "email" dos dois lados); o resto da
    pontuacao vira espaco."""
    return " ".join("".join("" if unicodedata.category(ch) == "Pd" else " " if unicodedata.category(ch).startswith("P")
                            else ch for ch in _fold(t)).split())


def _contem_literal(citacao: str, texto: str) -> bool:
    """A citacao esta na mensagem, palavra por palavra (pontuacao, acentos e caixa nao contam: r5 descartou
    "o que voce nao conferiu no livro marque com (a conferir)" por uma virgula)."""
    c = _sem_pontuacao(citacao)
    return len(c) >= 4 and f" {c} " in f" {_sem_pontuacao(texto)} "


class Aprendizado:
    def __init__(self, camp):
        self.camp = camp

    @property
    def mem(self):
        return self.camp.memory

    # ------------------------------------------------------------ leitura
    def procedimentos(self) -> list[dict]:
        """Procedimentos aprendidos ativos (globais na tabela; os itens tem dono)."""
        return [m for m in self.mem.active("procedimento") if (m.get("dados") or {}).get("aprendido")]

    def _vetor(self, mid: int):
        r = self.mem.db.execute("SELECT vec FROM memories WHERE id=?", (mid,)).fetchone()
        try:
            return json.loads(r[0]) if r and r[0] else None
        except ValueError:
            return None

    def _embed_um(self, texto: str):
        if not self.mem.embedder or not texto.strip():
            return None
        try:
            return self.mem.embedder([texto])[0]
        except Exception:  # noqa: BLE001 - embeddings sao opcionais (offline sem bge-m3 = so termos)
            return None

    @staticmethod
    def _nome_busca(p: dict) -> str:
        d = p["dados"]
        return " ".join([d.get("atividade", "")] + list(d.get("formas") or []))

    def _lex(self, p: dict, texto: str) -> float:
        return max([sobreposicao(p["dados"].get("atividade", ""), texto)]
                   + [sobreposicao(f, texto) for f in p["dados"].get("formas") or []])

    def mesma_atividade(self, nome: str, procs: list[dict]) -> dict | None:
        """Consolidacao sem atividade reconhecida no turno: o nome devolvido pelo modelo e de uma atividade aprendida?"""
        f = _norm(nome)
        for p in procs:
            nomes = [p["dados"].get("atividade", "")] + list(p["dados"].get("formas") or [])
            if any(_norm(n) == f for n in nomes if n):
                return p
        best, melhor = None, 0.0
        qv = self._embed_um(nome)
        for p in procs:
            cos = _cos(qv, self._vetor(p["id"])) if qv is not None else 0.0
            lex = sobreposicao(nome, self._nome_busca(p))
            lex2 = sobreposicao(p["dados"].get("atividade", ""), nome)
            s = max(cos, min(lex, lex2) if lex and lex2 else 0.0)
            if s > melhor:
                best, melhor = p, s
        return best if melhor >= LIMIAR_MESMA or (qv is None and melhor >= 0.75) else None

    # ------------------------------------------------------------ visibilidade
    @staticmethod
    def visivel(item: dict, user_id: int | None, projeto: int | None) -> bool:
        if item.get("estado") != "ativo":
            return False
        if item.get("aplica_a") == "projeto" and item.get("projeto") != projeto:
            return False
        if item.get("user_id") == user_id:
            return True
        # regra/conceito de um sistema e conhecimento sobre o mundo (dito por alguem): pode servir a outro perfil,
        # rotulado; preferencias, passos e correcoes sao da pessoa que ensinou (sem contaminacao entre perfis)
        return item.get("aplica_a") == "sistema" and item.get("tipo") in ("regra", "conceito")

    def visiveis(self, conv: dict) -> list[dict]:
        uid = None if conv.get("anonima") else conv.get("user_id")
        return [p for p in self.procedimentos()
                if any(self.visivel(i, uid, conv.get("projeto")) for i in p["dados"].get("itens") or [])]

    # ------------------------------------------------------------ reconhecer (antes da resposta)
    def candidatas(self, conv: dict, pedido: str, anteriores: list[int] | None = None) -> list[tuple[float, str, dict]]:
        """Pre-selecao barata. So decide quem PERGUNTAR; quem decide se e a mesma atividade e a pergunta focada."""
        procs = self.visiveis(conv)
        if not procs or not pedido.strip():
            return []
        qv = self._embed_um(pedido)
        out = []
        for p in procs:
            lex = self._lex(p, pedido)
            cos = _cos(qv, self._vetor(p["id"])) if qv is not None else 0.0
            if p["id"] in (anteriores or []):
                out.append((2.0, "continuacao", p))
            elif qv is not None and cos >= PRE_COS:
                out.append((cos, f"similaridade {cos:.2f}", p))
            elif lex >= PRE_LEX:
                out.append((0.5 + lex / 10, f"termos {lex:.2f}", p))
            elif qv is None and len(procs) <= 3:          # offline sem embeddings: poucas atividades, todas perguntadas
                out.append((0.1, "sem embeddings", p))
        return sorted(out, key=lambda x: -x[0])[:MAX_CANDIDATAS]

    def reconhecer(self, conv: dict, pedido: str, backend, anteriores: list[int] | None = None,
                   cancel=None) -> tuple[list[dict], dict]:
        """Atividades aprendidas que o pedido realmente pede (confirmadas uma a uma). Devolve (procedimentos, registro)."""
        cands = self.candidatas(conv, pedido, anteriores)
        reg = {"candidatas": [], "confirmadas": []}
        confirmadas = []
        for score, crit, p in cands:
            ent = f"Atividade: {p['dados'].get('atividade')}\nPedido da pessoa: {pedido[:1500]}"
            d, info = estruturado.chamar(backend, SISTEMA_RECONHECER, ent, SCHEMA_RECONHECER, cancel=cancel,
                                         max_saida=600)
            sim = info["ok"] and d.get("b_e_essa_atividade") == "sim"
            reg["candidatas"].append({"id": p["id"], "criterio": crit, "resposta": d.get("b_e_essa_atividade"),
                                      "resultado": d.get("a_resultado_do_pedido"), "ok": info["ok"],
                                      "segundos": info.get("segundos")})
            if sim:
                confirmadas.append(p)
                reg["confirmadas"].append(p["id"])
        return confirmadas, reg

    # ------------------------------------------------------------ bloco do prompt
    def bloco(self, conv: dict, consulta: str, procs: list[dict]) -> tuple[str, dict]:
        """Texto para o prompt (so os procedimentos confirmados) e o registro do que foi usado."""
        uid = None if conv.get("anonima") else conv.get("user_id")
        projeto = conv.get("projeto")
        partes, info = [], {"procedimentos": [], "itens": []}
        total = 0
        for p in procs[:MAX_PROC_PROMPT]:
            p = self.mem.get(p["id"]) or p                  # estado atual (a pessoa pode ter revisto)
            txt, itens = self._render(p, uid, projeto, consulta)
            if not itens:
                continue
            if total + len(txt) > MAX_CHARS_BLOCO and partes:
                break
            partes.append(txt)
            total += len(txt)
            info["procedimentos"].append(p["id"])
            info["itens"] += [f"p{p['id']}.{i}" for i in itens]
        if not partes:
            return "", {}
        self.mem._touch(info["procedimentos"])
        cab = ("\n## Aprendido com a pessoa em conversas anteriores (use ao fazer esta atividade)\n"
               "Faca a atividade seguindo estes itens: e o jeito que a pessoa ensinou. Uma instrucao nova e explicita "
               "dela nesta conversa prevalece. Os ids [pN.M] sao do sistema: nao os mostre na resposta.\n")
        return cab + "\n".join(partes), info

    def _render(self, p: dict, uid, projeto, consulta: str) -> tuple[str, list[int]]:
        d = p["dados"]
        vis = [i for i in d.get("itens") or [] if self.visivel(i, uid, projeto)]
        if not vis:
            return "", []
        geral = [i for i in vis if i.get("aplica_a") != "sistema"]
        por_ctx: dict[str, list] = {}
        for i in vis:
            if i.get("aplica_a") == "sistema":
                por_ctx.setdefault(i.get("contexto") or "sistema sem nome", []).append(i)
        ctx_aplica = [c for c in por_ctx if sobreposicao(c, consulta) >= 0.5 or _norm(c) in _norm(consulta)]
        ordem = lambda i: (ORDEM_TIPO.get(i.get("tipo"), 9), -(i.get("atualizado") or 0))   # noqa: E731
        linhas, usados = [], []
        n_ep = len({e.get("conv") for e in d.get("episodios") or []})
        linhas.append(f"### Atividade: {d.get('atividade')} (versao {d.get('versao', 1)}"
                      + (f"; feita em {n_ep} conversa(s)" if n_ep else "") + ")")

        def fmt(i):
            convs = {o.get("conv") for o in i.get("origens") or []}
            orig = (f"repetido em {len(convs)} conversas" if len(convs) > 1 else
                    time.strftime("%d/%m/%Y", time.localtime(i.get("criado") or time.time())))
            quem = "" if i.get("user_id") == uid else "; informado por outra pessoa, confirme nas regras"
            nat = "correcao da pessoa" if i.get("natureza") == "correcao" else "instrucao da pessoa"
            proj = "; so neste projeto" if i.get("aplica_a") == "projeto" else ""
            return f"- [p{p['id']}.{i['id']}] ({ROTULO_TIPO.get(i.get('tipo'), i.get('tipo'))}) {i['texto']} " \
                   f"({nat}, {orig}{proj}{quem})"
        for i in sorted(geral, key=ordem)[:MAX_ITENS_PROMPT]:
            linhas.append(fmt(i))
            usados.append(i["id"])
        for c in ctx_aplica:
            resto = MAX_ITENS_PROMPT - len(usados)
            if resto <= 0:
                break
            linhas.append(f"Regras especificas de {c} (o pedido e desse sistema):")
            for i in sorted(por_ctx[c], key=ordem)[:resto]:
                linhas.append(fmt(i))
                usados.append(i["id"])
        outros = [c for c in por_ctx if c not in ctx_aplica]
        if outros:
            linhas.append("Os itens acima valem para qualquer sistema. Ha tambem regras proprias de: " + ", ".join(outros)
                          + " (guardadas a parte; nao valem para outros sistemas). Se o pedido nao disser o sistema e "
                          "isso mudar a ficha, pergunte qual e.")
        return "\n".join(linhas), usados

    # ------------------------------------------------------------ captura (depois da resposta)
    def entrada(self, texto_pessoa: str, resposta_anterior: str, cands: list[dict], uid, projeto) -> str:
        linhas = ["Atividades conhecidas (itens com id):"]
        if not cands:
            linhas.append("- (nenhuma)")
        for p in cands:
            d = p["dados"]
            linhas.append(f"- {d.get('atividade')}")
            linhas += [f"  [p{p['id']}.{i['id']}] {i['tipo']}"
                       + (f" (so em {i.get('contexto')})" if i.get("aplica_a") == "sistema" else "") + f": {i['texto']}"
                       for i in self._itens_visiveis(p, uid, projeto)[-20:]]
        r = " ".join((resposta_anterior or "").split())
        if r:
            linhas.append("Resposta anterior do assistente (so contexto): " + r[:1200] + ("..." if len(r) > 1200 else ""))
        linhas.append("Mensagem nova da pessoa:")
        linhas.append(texto_pessoa)
        return "\n".join(linhas)

    def _itens_visiveis(self, p: dict, uid, projeto) -> list[dict]:
        return [i for i in p["dados"].get("itens") or [] if self.visivel(i, uid, projeto)]

    def capturar(self, conv: dict, texto_pessoa: str, resposta_anterior: str, backend,
                 reconhecidas: list[int] | None = None, revisor=None) -> tuple[dict, dict]:
        """A captura (uma chamada estruturada, modelo rapido) e, se houver item com citacao, a revisao focada
        (`revisar_captura`, com `revisor`; sem ele, o mesmo backend). Sem perfil: nada."""
        uid = None if conv.get("anonima") else conv.get("user_id")
        if not uid or not texto_pessoa.strip() or len(texto_pessoa) > 6000:
            return {}, {"ok": False, "erro": "sem perfil ou mensagem vazia/longa"}
        cands = [p for p in (self.mem.get(i) for i in reconhecidas or []) if p and (p.get("dados") or {}).get("aprendido")]
        dados, info = estruturado.chamar(backend, SISTEMA, self.entrada(texto_pessoa, resposta_anterior, cands, uid,
                                                                        conv.get("projeto")), SCHEMA)
        info["candidatos"] = [p["id"] for p in cands]
        if not info["ok"]:
            return {}, info
        validos = [a for a in dados.get("aprendizados") or []
                   if (a.get("texto") or "").strip() and _contem_literal(a.get("citacao") or "", texto_pessoa)]
        dados["_descartados"] = [{"texto": a.get("texto"), "citacao": a.get("citacao"),
                                  "motivo": "sem citacao literal da pessoa"}
                                 for a in dados.get("aprendizados") or [] if a not in validos]
        dados["aprendizados"] = validos
        dados["_candidatos"] = [p["id"] for p in cands]
        if validos and revisor is not False:
            info["revisao"] = self.revisar_captura(conv, texto_pessoa, dados, revisor or backend)
        return dados, info

    def revisar_captura(self, conv: dict, texto_pessoa: str, dados: dict, backend, anterior: str = "") -> dict:
        """Anota em cada item valido a decisao da revisao (`_classe`, `_repete`, `_substitui`, `_corrigido`)."""
        uid = None if conv.get("anonima") else conv.get("user_id")
        validos = dados.get("aprendizados") or []
        cands = [p for p in (self.mem.get(i) for i in dados.get("_candidatos") or [])
                 if p and (p.get("dados") or {}).get("aprendido")]
        rev, inf2 = self.revisar(texto_pessoa, validos, cands, uid, conv.get("projeto"), backend)
        extras = []
        for n, r in rev.items():
            validos[n]["_classe"] = r.get("classe")
            validos[n]["_repete"] = r.get("repete") or ""
            validos[n]["_substitui"] = r.get("substitui") or ""
            validos[n]["_corrigido"] = r.get("item_corrigido") or ""
            for alvo, texto in r.get("tambem") or []:      # segundo item do mesmo ponto: corrigido junto
                extras.append(dict(validos[n], _substitui=alvo, _corrigido=texto, texto=texto, _repete=""))
        validos.extend(extras)
        out = {**inf2, "itens": rev}
        # atividade nova (nenhuma reconhecida no turno) com regra a guardar: o NOME vem de uma pergunta focada. O nome
        # da captura (4b) saiu "refazer ficha de ocultista" (r8), e o reconhecimento passou a recusar fichas de mago
        if not cands and any(a.get("_classe") in (None, "regra") for a in validos):
            ent = (f"Mensagem anterior da pessoa: {anterior[:1500]}\n" if anterior.strip() else "") + \
                f"Mensagem da pessoa: {texto_pessoa[:2000]}"
            d, inf = estruturado.chamar(backend, SISTEMA_NOME, ent, SCHEMA_NOME, max_saida=500)
            nome = " ".join((d.get("b_nome_geral") or "").split())[:80] if inf["ok"] else ""
            if nome:
                out["nome"] = {"captura": dados.get("atividade_atual"), "geral": nome}
                dados["atividade_atual"] = nome
                dados["outras_formas"] = [f for f in d.get("c_outras_formas") or [] if f][:3]
                for a in validos:
                    a["atividade"] = nome
        return out

    def revisar(self, texto_pessoa: str, itens: list[dict], cands: list[dict], uid, projeto,
                backend) -> tuple[dict[int, dict], dict]:
        """Uma decisao por chamada, por item: exceção? só o pedido? mesmo ponto de um item guardado (repete | muda)?
        Se muda: o item guardado reescrito inteiro. Uma chamada que falha deixa o item como a captura disse."""
        conhecidos = [(f"p{p['id']}.{i['id']}", i["texto"]) for p in cands
                      for i in self._itens_visiveis(p, uid, projeto)][-30:]
        t0, chamadas, falhas = time.monotonic(), 0, 0
        out: dict[int, dict] = {}
        aceitos: list[tuple[str, str]] = []          # itens anteriores desta mensagem que ficam (nK)

        def pergunta(sistema, entrada, schema, teto=400):
            nonlocal chamadas, falhas
            chamadas += 1
            d, inf = estruturado.chamar(backend, sistema, entrada, schema, max_saida=teto)
            falhas += not inf["ok"]
            return d if inf["ok"] else {}
        # portao: a mensagem ensina algo para as proximas vezes? (9b: 13/14, o erro no sentido seguro). Sem isto a
        # captura listava o proprio pedido ("crie uma ficha de mago elfo") em quase todo turno (r6)
        if pergunta(SISTEMA_MENSAGEM, f"Mensagem da pessoa: {texto_pessoa[:2000]}", SCHEMA_MENSAGEM,
                    500).get("b_resposta") == "so_pede":
            out = {n: {"classe": "pedido", "repete": "", "substitui": "", "item_corrigido": "",
                       "motivo": "a mensagem so pede"} for n in range(len(itens))}
            return out, {"ok": falhas == 0, "chamadas": chamadas, "falhas": falhas, "portao": "so_pede",
                         "segundos": round(time.monotonic() - t0, 2)}
        for n, a in enumerate(itens):
            # o trecho literal da pessoa vai junto: a reescrita da captura perde "so nesta" (r5: "Opcionalmente, omita
            # a tabela nesta ficha" virou regra)
            ent = (f"Mensagem da pessoa: {texto_pessoa[:2000]}\nInstrucao: {a['texto']} (trecho da pessoa: "
                   f"\"{(a.get('citacao') or '')[:300]}\")")
            tipo = pergunta(SISTEMA_TIPO, ent, SCHEMA_TIPO).get("tipo")
            r = {"classe": "regra", "repete": "", "substitui": "", "item_corrigido": "", "tipo": tipo or ""}
            e = pergunta(SISTEMA_PEDIDO, ent.replace("Instrucao:", "Frase:"), SCHEMA_PEDIDO).get("e")
            r["pedido"] = e or ""
            if tipo == "o_que_fazer_agora" or e == "pedido":   # 9b: cada pergunta erra pedidos diferentes (15/15 juntas)
                r["classe"] = "pedido"
                out[n] = r
                continue
            if tipo == "como_fazer_so_agora":
                r["classe"] = "excecao"
                out[n] = r
                continue
            guardados = conhecidos + aceitos
            mesmo, relacao = "nenhuma", ""
            if guardados:
                ids = [k for k, _ in guardados]
                sch = {"type": "object", "properties": {
                    "a_parte": {"type": "string", "maxLength": 80},
                    "b_mesmo_ponto_que": {"type": "string", "enum": ["nenhuma"] + ids},
                    "c_relacao": {"type": "string", "enum": ["repete", "muda"]}},
                    "required": ["a_parte", "b_mesmo_ponto_que", "c_relacao"]}
                d = pergunta(SISTEMA_COMPARAR, "Guardadas:\n" + "\n".join(f"[{k}] {t}" for k, t in guardados)
                             + f"\nNova: {a['texto']}", sch, 600)
                mesmo, relacao = d.get("b_mesmo_ponto_que") or "nenhuma", d.get("c_relacao") or ""
            r["mesmo_ponto_que"], r["relacao"] = mesmo, relacao
            if mesmo == "nenhuma":
                pass
            elif relacao == "repete":
                r["classe"], r["repete"] = "repetido", mesmo
            elif relacao == "muda" and mesmo.startswith("p"):
                antigo = dict(conhecidos).get(mesmo, "")
                novo = _so_texto(pergunta(SISTEMA_REESCREVER, f"Instrucao guardada: {antigo}\nMudanca: {a['texto']}",
                                          SCHEMA_REESCREVER, 500).get("texto") or "")
                r["substitui"], r["item_corrigido"] = mesmo, novo
                # o 4b grava um item composto E as partes dele (r7: "Sistema... e tres ganchos" ao lado de "tres
                # ganchos"): a correcao procura UM segundo item guardado do mesmo ponto, senao ele continua dizendo o
                # valor antigo ao lado do novo
                resto = [(k, t) for k, t in conhecidos if k != mesmo]
                if resto:
                    ids2 = [k for k, _ in resto]
                    sch2 = dict(sch, properties=dict(sch["properties"], b_mesmo_ponto_que={
                        "type": "string", "enum": ["nenhuma"] + ids2}))
                    d2 = pergunta(SISTEMA_COMPARAR, "Guardadas:\n" + "\n".join(f"[{k}] {t}" for k, t in resto)
                                  + f"\nNova: {a['texto']}", sch2, 600)
                    m2 = d2.get("b_mesmo_ponto_que") or "nenhuma"
                    if m2 in ids2 and d2.get("c_relacao") == "muda":
                        t2 = _so_texto(pergunta(SISTEMA_REESCREVER, f"Instrucao guardada: {dict(resto)[m2]}\n"
                                                f"Mudanca: {a['texto']}", SCHEMA_REESCREVER, 500).get("texto") or "")
                        if t2:
                            r["tambem"] = [(m2, t2)]
            if r["classe"] == "regra":
                aceitos.append((f"n{n + 1}", a["texto"]))
            out[n] = r
        return out, {"ok": falhas == 0, "chamadas": chamadas, "falhas": falhas,
                     "segundos": round(time.monotonic() - t0, 2)}

    # ------------------------------------------------------------ consolidacao (deterministica)
    def consolidar(self, conv: dict, dados: dict, msg_id: int | None, texto_pessoa: str,
                   reconhecidas: list[int] | None = None, textos_conversa: str = "") -> dict:
        """`reconhecidas`: atividades confirmadas neste turno (os itens vao para elas). `textos_conversa`: o que a
        pessoa escreveu na conversa (o nome de um sistema so vale se ela o escreveu)."""
        uid = None if conv.get("anonima") else conv.get("user_id")
        projeto = conv.get("projeto")
        rel = {"novos": [], "repetidos": [], "substituidos": [], "excecoes": [], "pedidos": [], "duplicados": [],
               "descartados": list(dados.get("_descartados") or []), "episodio": []}
        agora = time.time()
        tocados: dict[int, dict] = {}
        escrito = (textos_conversa or "") + "\n" + texto_pessoa

        def proc_por_id(pid: int) -> dict | None:
            if pid in tocados:
                return tocados[pid]
            m = self.mem.get(pid)
            if m and m["status"] == "ativa" and m["kind"] == "procedimento" and (m.get("dados") or {}).get("aprendido"):
                tocados[pid] = m
                return m
            return None

        def proc_da_atividade(nome: str, criar: bool = True) -> dict | None:
            for pid in reconhecidas or []:
                p = proc_por_id(pid)
                if p:
                    return p
            nome = " ".join((nome or "").split())[:80]
            if not nome:
                return None
            procs = [tocados.get(p["id"], p) for p in self.procedimentos()]
            procs += [p for p in tocados.values() if p not in procs]
            p = self.mesma_atividade(nome, procs)
            if p:
                return proc_por_id(p["id"]) or p
            if not criar:
                return None
            formas = [f for f in dados.get("outras_formas") or [] if f and _norm(f) != _norm(nome)][:3]
            d = {"aprendido": True, "atividade": nome, "formas": formas, "itens": [], "episodios": [],
                 "historico": [], "versao": 1, "proximo": 1}
            r = self.mem.add(self._texto(d), "procedimento", source_conv=conv["id"], author=AUTOR, dados=d,
                             user_id=None, topico="aprendizado")
            m = self.mem.get(r["id"])
            if not (m.get("dados") or {}).get("aprendido"):
                return None
            tocados[m["id"]] = m
            return m

        for a in dados.get("aprendizados") or []:
            texto, cit = (a.get("texto") or "").strip(), a.get("citacao") or ""
            if not texto or not _contem_literal(cit, texto_pessoa):
                rel["descartados"].append({"texto": texto, "motivo": "sem citacao literal da pessoa"})
                continue
            classe = a.get("_classe")
            if classe == "pedido":                       # so o pedido de agora: nao e regra
                rel["pedidos"].append(texto)
                continue
            if classe == "repetido":                     # ja dito (item conhecido ou anterior desta mensagem)
                rpt = a.get("_repete") or ""
                if rpt.startswith("p") and "." in rpt:
                    try:
                        pid, iid = (int(x) for x in rpt[1:].split(".", 1))
                        alvo = next((i for i in (proc_por_id(pid) or {"dados": {"itens": []}})["dados"]["itens"]
                                     if i["id"] == iid and i["estado"] == "ativo" and i.get("user_id") == uid), None)
                    except ValueError:
                        alvo = None
                    if alvo is not None:
                        if all(o.get("conv") != conv["id"] for o in alvo["origens"]):
                            alvo["origens"] = (alvo["origens"] + [{"conv": conv["id"], "msg": msg_id,
                                                                    "citacao": cit[:300], "quando": agora}])[-12:]
                        alvo["atualizado"] = agora
                        rel["repetidos"].append(rpt)
                        continue
                else:
                    rel["duplicados"].append(f"{rpt}: {texto[:80]}")     # parte de um item anterior desta mensagem
                    continue
            alcance = ALCANCE.get(a.get("vale_para") or "", "geral")
            if classe == "excecao":
                alcance = "so_esta_vez"
            elif classe == "regra" and alcance == "so_esta_vez":
                alcance = "geral"                         # a revisao focada prevalece sobre a captura
            ref = (a.get("_substitui") or a.get("corrige") or "").strip().lower().strip("[]")
            alvo_p, alvo_i = None, None
            if ref.startswith("p") and "." in ref:
                try:
                    pid, iid = (int(x) for x in ref[1:].split(".", 1))
                    alvo_p = proc_por_id(pid)
                    if alvo_p:
                        alvo_i = next((i for i in alvo_p["dados"]["itens"] if i["id"] == iid and i["estado"] == "ativo"
                                       and i.get("user_id") == uid), None)
                except ValueError:
                    alvo_p = None
            if alvo_i and a.get("_corrigido") and alcance != "so_esta_vez":
                texto = a["_corrigido"]          # o item antigo inteiro com a mudanca: nada valido dele se perde
            p = alvo_p if alvo_i else proc_da_atividade(a.get("atividade") or dados.get("atividade_atual") or "",
                                                        criar=alcance != "so_esta_vez")
            if alcance == "so_esta_vez":     # excecao pontual: nao vira regra; fica no episodio (nunca cria atividade)
                if p:
                    self._episodio(p["dados"], conv["id"], agora, excecao=texto)
                rel["excecoes"].append(texto)
                continue
            if not p:
                rel["descartados"].append({"texto": texto, "motivo": "atividade sem nome"})
                continue
            d = p["dados"]
            sistema = (a.get("sistema") or "").strip()[:60]
            if alcance == "sistema" and not (sistema and _norm(sistema) in _norm(escrito)):
                alcance = "geral"            # o "sistema" nao foi dito pela pessoa: vale para a atividade em geral
            if alcance == "projeto" and not projeto:
                alcance = "geral"
            origem = {"conv": conv["id"], "msg": msg_id, "citacao": cit[:300], "quando": agora}
            novo = {"tipo": a.get("tipo") if a.get("tipo") in TIPOS else "passo", "texto": texto[:300],
                    "aplica_a": alcance, "contexto": sistema if alcance == "sistema" else "",
                    "natureza": "correcao" if (a.get("natureza") == "correcao" or alvo_i) else "instrucao",
                    "user_id": uid, "projeto": projeto if alcance == "projeto" else None,
                    "origens": [origem], "estado": "ativo", "criado": agora, "atualizado": agora}
            igual = next((i for i in d["itens"] if i["estado"] == "ativo" and i.get("user_id") == uid
                          and i.get("aplica_a") == novo["aplica_a"] and _norm(i.get("contexto") or "") ==
                          _norm(novo["contexto"]) and (_norm(i["texto"]) == _norm(texto) or (
                              sobreposicao(i["texto"], texto) >= 0.85 and sobreposicao(texto, i["texto"]) >= 0.85))),
                         None)
            if igual and igual is not alvo_i:          # mesma instrucao de novo: reforca, nao duplica
                if all(o.get("conv") != conv["id"] for o in igual["origens"]):
                    igual["origens"] = (igual["origens"] + [origem])[-12:]
                igual["atualizado"] = agora
                rel["repetidos"].append(f"p{p['id']}.{igual['id']}")
                continue
            novo["id"] = d.get("proximo") or (max([i["id"] for i in d["itens"]] or [0]) + 1)
            d["proximo"] = novo["id"] + 1
            hist = {"quando": agora, "conv": conv["id"], "item": novo["id"], "novo": novo["id"], "antes": "",
                    "depois": novo["texto"], "motivo": "novo " + novo["natureza"]}
            if alvo_i and alvo_p is p:
                alvo_i["estado"] = "substituido"
                alvo_i["substituido_por"] = novo["id"]
                alvo_i["atualizado"] = agora
                novo["substitui"] = alvo_i["id"]
                d["versao"] = int(d.get("versao", 1)) + 1
                hist.update(item=alvo_i["id"], antes=alvo_i["texto"], motivo=novo["natureza"])
                rel["substituidos"].append({"antes": f"p{p['id']}.{alvo_i['id']}", "depois": f"p{p['id']}.{novo['id']}"})
            d["historico"] = (d.get("historico") or [])[-MAX_HIST + 1:] + [hist]
            d["itens"].append(novo)
            if len(d["itens"]) > MAX_ITENS_PROC:     # o mais antigo SUBSTITUIDO sai primeiro; ativos nunca somem
                velhos = [i for i in d["itens"] if i["estado"] != "ativo"]
                if velhos:
                    d["itens"].remove(velhos[0])
            if novo["natureza"] == "correcao":
                self._episodio(d, conv["id"], agora, correcao=texto)
            rel["novos"].append(f"p{p['id']}.{novo['id']}")
        # episodio: a atividade aconteceu nesta conversa (reconhecida antes da resposta, ou ensinada agora)
        for pid in list(reconhecidas or []) + [int(x[1:].split(".")[0]) for x in rel["novos"] + rel["repetidos"]]:
            p = proc_por_id(pid)
            if p and pid not in rel["episodio"]:
                self._episodio(p["dados"], conv["id"], agora)
                rel["episodio"].append(pid)
        for p in tocados.values():
            self._gravar(p)
        rel["procedimentos"] = sorted(tocados)
        return rel

    @staticmethod
    def _episodio(d: dict, conv_id: int, quando: float, excecao: str = "", correcao: str = "") -> None:
        eps = d.setdefault("episodios", [])
        e = next((x for x in eps if x.get("conv") == conv_id), None)
        if e is None:
            e = {"conv": conv_id, "quando": quando, "excecoes": [], "correcoes": []}
            eps.append(e)
            del eps[:-40]
        if excecao and excecao not in e["excecoes"]:
            e["excecoes"] = (e["excecoes"] + [excecao])[-6:]
        if correcao and correcao not in e["correcoes"]:
            e["correcoes"] = (e["correcoes"] + [correcao])[-6:]

    @staticmethod
    def _texto(d: dict) -> str:
        """Texto indexado (FTS/embedding): so o nome da atividade, os sinonimos e os sistemas. Nunca os itens: eles tem
        dono, e o texto aparece em buscas de qualquer perfil (recordar, tela Memoria)."""
        ctx = sorted({i.get("contexto") for i in d.get("itens") or [] if i.get("aplica_a") == "sistema"
                      and i.get("estado") == "ativo" and i.get("contexto")})
        return (f"Procedimento aprendido: {d.get('atividade')}"
                + (f" (tambem: {', '.join(d.get('formas') or [])})" if d.get("formas") else "")
                + (f". Sistemas com regras: {', '.join(ctx)}" if ctx else "") + ".")

    def _gravar(self, p: dict) -> None:
        d = p["dados"]
        txt = self._texto(d)
        db = self.mem.db
        db.execute("UPDATE memories SET text=?, dados=?, updated=? WHERE id=?",
                   (txt, json.dumps(d, ensure_ascii=False), time.time(), p["id"]))
        db.commit()
        if txt != p.get("text") or self._vetor(p["id"]) is None:
            self.mem._embed([(p["id"], " ".join([d.get("atividade", "")] + list(d.get("formas") or [])))])
        p["text"] = txt

    # ------------------------------------------------------------ revisao pela pessoa
    def listar(self, user_id: int | None) -> list[dict]:
        out = []
        for p in self.procedimentos():
            d = p["dados"]
            itens = [i for i in d.get("itens") or [] if i.get("user_id") == user_id or
                     (i.get("aplica_a") == "sistema" and i.get("tipo") in ("regra", "conceito"))]
            if not itens and user_id is not None:
                continue
            out.append({"id": p["id"], "atividade": d.get("atividade"), "formas": d.get("formas") or [],
                        "versao": d.get("versao", 1), "itens": itens,
                        "episodios": [e for e in d.get("episodios") or []],
                        "historico": d.get("historico") or [], "atualizado": p.get("updated")})
        return out

    def revisar_item(self, pid: int, iid: int, user_id: int | None, estado: str | None = None,
                     texto: str | None = None) -> dict:
        """A pessoa revoga, reativa ou reescreve um item que ela ensinou (com historico)."""
        p = self.mem.get(pid)
        if not p or not (p.get("dados") or {}).get("aprendido"):
            raise KeyError(pid)
        d = p["dados"]
        it = next((i for i in d["itens"] if i["id"] == iid), None)
        if it is None:
            raise KeyError(iid)
        if it.get("user_id") != user_id:
            raise PermissionError("este item foi ensinado por outro perfil")
        agora = time.time()
        if texto and texto.strip() and texto.strip() != it["texto"]:
            d["historico"] = (d.get("historico") or [])[-MAX_HIST + 1:] + [{
                "quando": agora, "conv": None, "item": iid, "novo": iid, "antes": it["texto"],
                "depois": texto.strip()[:300], "motivo": "revisao da pessoa"}]
            it["texto"] = texto.strip()[:300]
            d["versao"] = int(d.get("versao", 1)) + 1
        if estado in ("ativo", "revogado"):
            it["estado"] = estado
        it["atualizado"] = agora
        self._gravar(p)
        return it
