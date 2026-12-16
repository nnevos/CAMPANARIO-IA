"""Compreensao da mensagem: uma chamada curta com saida estruturada (raciocinio baixo).

Substitui, no motor v4, a chamada do coordenador coletivo (que existia a cada fala) e a deteccao implicita de
"precisa consultar?" que ficava a cargo do laco. O modelo decide o que e semantico (referencias, intencao,
destinatarios, se a pessoa espera os documentos); o sistema valida contra o estado real (ids da biblioteca,
habitantes da conversa) e acrescenta sinais deterministicos no motor (documentos anexados, sondagem da busca).
Nenhuma regra de palavra-chave: se a chamada falhar, o padrao e conservador (pergunta original; a sondagem da busca
decide se ha evidencia).
"""
from __future__ import annotations

import re

from dataclasses import dataclass, field

from ..prompts import prompt
from . import estruturado

ESTRATEGIAS = ("conversa", "documento", "estudo", "investigacao", "dados", "tarefa", "atualidade")
DOCUMENTAIS = ("documento", "estudo", "investigacao", "dados")

SCHEMA = {
    "type": "object",
    "properties": {
        "pergunta_autonoma": {"type": "string"},
        "estrategias": {"type": "array", "items": {"type": "string", "enum": list(ESTRATEGIAS)}, "maxItems": 3},
        "consultas": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
        "documentos": {"type": "array", "items": {"type": "integer"}, "maxItems": 6},
        "papeis": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {
            "habitante": {"type": "string"}, "papel": {"type": "string", "enum": ["chamado", "assunto"]}},
            "required": ["habitante", "papel"]}},
        "destinatarios": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
        "somente": {"type": "boolean"},
        "debate": {"type": "boolean"},
        "fonte_pedida": {"type": "string", "enum": ["", "internet", "biblioteca", "offline"]},
        "continua_pesquisa": {"type": "boolean"},
        "fontes": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
        "assunto_novo": {"type": "boolean", "default": True},
    },
    "required": ["pergunta_autonoma", "estrategias", "consultas", "documentos", "papeis", "destinatarios", "somente", "debate",
                 "fonte_pedida", "continua_pesquisa", "fontes", "assunto_novo"],
}

SISTEMA = prompt("compreensao")   # texto em prompts/compreensao.md (versionado, editavel)


@dataclass
class Compreensao:
    pergunta_autonoma: str
    texto_original: str = ""             # as palavras da propria pessoa sempre entram na busca (M17-E1)
    estrategias: list[str] = field(default_factory=lambda: ["conversa"])
    consultas: list[str] = field(default_factory=list)
    documentos: list[int] = field(default_factory=list)
    destinatarios: list[str] = field(default_factory=list)
    somente: bool = False
    debate: bool = False
    fonte_pedida: str = ""               # rc8: onde a PESSOA mandou procurar ("internet" | "biblioteca" | "offline")
    continua_pesquisa: bool = False      # rc8: a mensagem usa o que uma busca anterior desta conversa trouxe
    fontes: list[int] = field(default_factory=list)   # rc9: fontes wN desta conversa de que a mensagem precisa
    assunto_novo: bool = False           # rc9: a mensagem deixa o assunto das respostas anteriores
    sobre_operacoes: bool = False        # M17 §36.3: a mensagem pergunta/comenta operacoes ja pedidas nesta conversa
    operacoes: list[dict] = field(default_factory=list)   # as operacoes recentes (do SISTEMA, nao do modelo)
    valida: bool = False                 # False = a chamada falhou e valem os padroes
    sinais: list[str] = field(default_factory=list)   # sinais deterministicos acrescentados pelo motor
    info: dict = field(default_factory=dict)

    def documental(self) -> bool:
        return any(e in DOCUMENTAIS for e in self.estrategias)

    def para_meta(self) -> dict:
        return {"pergunta_autonoma": self.pergunta_autonoma[:400], "estrategias": self.estrategias,
                "consultas": self.consultas, "documentos": self.documentos, "destinatarios": self.destinatarios,
                "somente": self.somente, "debate": self.debate, "fonte_pedida": self.fonte_pedida,
                "continua_pesquisa": self.continua_pesquisa, "fontes": [f"w{n}" for n in self.fontes],
                "assunto_novo": self.assunto_novo, "sobre_operacoes": self.sobre_operacoes,
                "valida": self.valida, "sinais": self.sinais,
                "segundos": self.info.get("segundos")}


_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_URL = re.compile(r"https?://\S+")


def _sem_links(t: str) -> str:
    """Links viram so o rotulo (o veiculo): enderecos de 300-700 caracteres ocupavam os 600 do historico e a
    compreensao via so lixo de URL de uma resposta de noticias (rc7). E formatacao, nao decisao de conteudo."""
    return _URL.sub("(link)", _LINK.sub(r"\1", t))


def _entrada(texto: str, historico: list[dict], biblioteca: list[dict], habitantes: list[dict],
             catalogo: str = "", operacoes: str = "") -> str:
    linhas = ["Biblioteca:"]
    linhas += [f"- [{d['id']}] {d['name']}" for d in biblioteca[:40]] or ["- (vazia)"]
    if len(biblioteca) > 40:
        linhas.append(f"- ... e mais {len(biblioteca) - 40} documentos")
    linhas.append("Habitantes desta conversa:")
    linhas += [f"- {h['agente']}: {h['nome']}" for h in habitantes] or ["- (nenhum)"]
    if catalogo:                   # rc9: fontes da internet desta conversa (ids e titulos, sem conteudo)
        linhas.append(catalogo)
    if operacoes:                  # M17 §36.3: operacoes ja pedidas nesta conversa (so quais; o estado e do sistema)
        linhas.append(operacoes)
    linhas.append("Historico recente:")
    for m in historico[-6:]:
        quem = m.get("rotulo") or ("PESSOA" if m["role"] == "user" else "RESPOSTA")
        t = " ".join(_sem_links(str(m.get("content") or "")).split())
        linhas.append(f"{quem}: {t[:600]}{'...' if len(t) > 600 else ''}")
        if m.get("registro"):      # rc7: o que essa resposta REALMENTE fez (ferramentas, falhas) — dado do sistema
            linhas.append(f"  [registro do sistema: {m['registro']}]")
    linhas.append("Mensagem nova:")
    linhas.append(texto)
    return "\n".join(linhas)


OPERACOES = {"type": "boolean", "default": False}


def schema_para(habitantes: list[dict], operacoes: bool = False) -> dict:
    """O esquema desta chamada: habitante e destinatarios so podem ser os slugs reais da conversa (enum aplicado pela
    decodificacao estruturada). rc10: o 4b escrevia "tod" em 2 de 10 chamadas (indep4 t4); o nome era descartado na
    validacao, o destinatario ficava vazio e a conversa ia para os dois habitantes."""
    slugs = [h["agente"] for h in habitantes if h.get("agente")]
    if operacoes:                  # o campo so existe quando ha operacoes: sem elas, a chamada fica igual
        base = dict(SCHEMA, properties=dict(SCHEMA["properties"], sobre_operacoes=OPERACOES),
                    required=SCHEMA["required"] + ["sobre_operacoes"])
    else:
        base = SCHEMA
    if not slugs:
        return base
    props = dict(base["properties"])
    item = dict(props["papeis"]["items"])
    item["properties"] = dict(item["properties"], habitante={"type": "string", "enum": slugs})
    props["papeis"] = dict(props["papeis"], items=item)
    props["destinatarios"] = dict(props["destinatarios"], items={"type": "string", "enum": slugs})
    return dict(base, properties=props)


def compreender(backend, texto: str, historico: list[dict], biblioteca: list[dict], habitantes: list[dict],
                cancel=None, catalogo: str = "", fontes_ids: set[int] | None = None,
                operacoes: str = "") -> Compreensao:
    dados, info = estruturado.chamar(backend, SISTEMA, _entrada(texto, historico, biblioteca, habitantes, catalogo,
                                                                operacoes),
                                     schema_para(habitantes, bool(operacoes)), cancel=cancel,
                                     ajuste=schema_para([], bool(operacoes)))
    if not info["ok"]:
        return Compreensao(pergunta_autonoma=texto, texto_original=texto, info=info)
    ids = {d["id"] for d in biblioteca}
    slugs = {h["agente"] for h in habitantes}
    nomes = {h["nome"].lower(): h["agente"] for h in habitantes}
    dest = []
    def _slug(d):
        return d if d in slugs else nomes.get(str(d).lower())
    # rc10: cada habitante citado tem UM papel nesta mensagem (chamado ou assunto). Medido com o historico real:
    # "Morgana, o que o Todd disse...?" saia com destinatarios=[todd] (indep4 t14, 3 de 3); um campo separado de
    # "assunto" nao resolveu (o 4b punha o mesmo habitante nas duas listas, inclusive em "Todd, escolhe um...").
    # Uma escolha por habitante: o papel prevalece sobre a lista de destinatarios.
    papel = {}
    for p in dados.get("papeis") or []:
        s = _slug(p.get("habitante") if isinstance(p, dict) else None)
        if s and s not in papel:
            papel[s] = p.get("papel")
    for d in dados["destinatarios"]:          # o modelo pode devolver o nome em vez do slug: valida contra o real
        s = _slug(d)
        if s and s not in dest and (papel.get(s) != "assunto" or dados["debate"]):
            dest.append(s)
    for s, pp in papel.items():
        if pp == "chamado" and s not in dest:
            dest.append(s)
    estr = [e for e in dict.fromkeys(dados["estrategias"]) if e in ESTRATEGIAS] or ["conversa"]
    return Compreensao(
        pergunta_autonoma=dados["pergunta_autonoma"] or texto, texto_original=texto,
        estrategias=estr,
        consultas=[c for c in dict.fromkeys(c.strip() for c in dados["consultas"]) if c][:4],
        documentos=[d for d in dados["documentos"] if d in ids],
        destinatarios=dest, somente=bool(dados["somente"] and dest), debate=bool(dados["debate"]),
        fonte_pedida=dados.get("fonte_pedida") or "", continua_pesquisa=bool(dados.get("continua_pesquisa")),
        fontes=_fontes_validas(dados.get("fontes") or [], fontes_ids or set()),
        assunto_novo=bool(dados["assunto_novo"]),   # sem o campo (formato antigo): True, nao supoe continuidade
        sobre_operacoes=bool(operacoes and dados.get("sobre_operacoes")),
        valida=True, info=info)


def _fontes_validas(brutos: list, existentes: set[int]) -> list[int]:
    """"w3", "3" ou 3 -> 3, so se a fonte existe nesta conversa (o modelo nao cria fonte)."""
    out = []
    for b in brutos:
        m = re.fullmatch(r"\s*w?(\d+)\s*", str(b))
        if m and int(m.group(1)) in existentes and int(m.group(1)) not in out:
            out.append(int(m.group(1)))
    return out
