"""Compreensao da mensagem: uma chamada curta com saida estruturada (raciocinio baixo).

Substitui, no motor v4, a chamada do coordenador coletivo (que existia a cada fala) e a deteccao implicita de
"precisa consultar?" que ficava a cargo do laco. O modelo decide o que e semantico (referencias, intencao,
destinatarios, se a pessoa espera os documentos); o sistema valida contra o estado real (ids da biblioteca,
habitantes da conversa) e acrescenta sinais deterministicos no motor (documentos anexados, sondagem da busca).
Nenhuma regra de palavra-chave: se a chamada falhar, o padrao e conservador (pergunta original; a sondagem da busca
decide se ha evidencia).
"""
from __future__ import annotations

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
        "destinatarios": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
        "somente": {"type": "boolean"},
        "debate": {"type": "boolean"},
    },
    "required": ["pergunta_autonoma", "estrategias", "consultas", "documentos", "destinatarios", "somente", "debate"],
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
    valida: bool = False                 # False = a chamada falhou e valem os padroes
    sinais: list[str] = field(default_factory=list)   # sinais deterministicos acrescentados pelo motor
    info: dict = field(default_factory=dict)

    def documental(self) -> bool:
        return any(e in DOCUMENTAIS for e in self.estrategias)

    def para_meta(self) -> dict:
        return {"pergunta_autonoma": self.pergunta_autonoma[:400], "estrategias": self.estrategias,
                "consultas": self.consultas, "documentos": self.documentos, "destinatarios": self.destinatarios,
                "somente": self.somente, "debate": self.debate, "valida": self.valida, "sinais": self.sinais,
                "segundos": self.info.get("segundos")}


def _entrada(texto: str, historico: list[dict], biblioteca: list[dict], habitantes: list[dict]) -> str:
    linhas = ["Biblioteca:"]
    linhas += [f"- [{d['id']}] {d['name']}" for d in biblioteca[:40]] or ["- (vazia)"]
    if len(biblioteca) > 40:
        linhas.append(f"- ... e mais {len(biblioteca) - 40} documentos")
    linhas.append("Habitantes desta conversa:")
    linhas += [f"- {h['agente']}: {h['nome']}" for h in habitantes] or ["- (nenhum)"]
    linhas.append("Historico recente:")
    for m in historico[-6:]:
        quem = m.get("rotulo") or ("PESSOA" if m["role"] == "user" else "RESPOSTA")
        t = " ".join(str(m.get("content") or "").split())
        linhas.append(f"{quem}: {t[:600]}{'...' if len(t) > 600 else ''}")
    linhas.append("Mensagem nova:")
    linhas.append(texto)
    return "\n".join(linhas)


def compreender(backend, texto: str, historico: list[dict], biblioteca: list[dict], habitantes: list[dict],
                cancel=None) -> Compreensao:
    dados, info = estruturado.chamar(backend, SISTEMA, _entrada(texto, historico, biblioteca, habitantes), SCHEMA,
                                     cancel=cancel)
    if not info["ok"]:
        return Compreensao(pergunta_autonoma=texto, texto_original=texto, info=info)
    ids = {d["id"] for d in biblioteca}
    slugs = {h["agente"] for h in habitantes}
    nomes = {h["nome"].lower(): h["agente"] for h in habitantes}
    dest = []
    for d in dados["destinatarios"]:          # o modelo pode devolver o nome em vez do slug: valida contra o real
        s = d if d in slugs else nomes.get(d.lower())
        if s and s not in dest:
            dest.append(s)
    estr = [e for e in dict.fromkeys(dados["estrategias"]) if e in ESTRATEGIAS] or ["conversa"]
    return Compreensao(
        pergunta_autonoma=dados["pergunta_autonoma"] or texto, texto_original=texto,
        estrategias=estr,
        consultas=[c for c in dict.fromkeys(c.strip() for c in dados["consultas"]) if c][:4],
        documentos=[d for d in dados["documentos"] if d in ids],
        destinatarios=dest, somente=bool(dados["somente"] and dest), debate=bool(dados["debate"]),
        valida=True, info=info)
