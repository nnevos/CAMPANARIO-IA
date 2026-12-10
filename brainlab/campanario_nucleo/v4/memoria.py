"""Memoria do motor v4: estado estruturado da conversa (compactacao) e extracao de memorias depois da resposta.

M16.12 (CR6): o resumo livre gravava erros e premissas como fatos; a memoria dependia do modelo chamar `lembrar`
(zero chamadas em uso real). Aqui:
- o resumo vira ESTADO com categorias separadas; "fato com fonte" so permanece se os ids citados foram realmente
  lidos (conferencia deterministica); o que a pessoa afirmou fica como "afirmado pela pessoa (nao verificado)";
  inferencias do modelo ficam como hipoteses. O historico original continua inteiro no banco (derivado, nao destroi);
- a extracao pos-turno propoe memorias da PROPRIA pessoa, cada uma com a citacao literal da mensagem dela; sem
  citacao literal, nada e gravado. Gravadas com autor 'extraido' (nao confirmadas): nao entram sozinhas no prompt
  ate a pessoa confirmar (mesma regra das memorias importadas, sessao 13).
"""
from __future__ import annotations

import json
import re
import time

from ..agent import est_tokens, messages_tokens
from ..memoria import _fold
from . import estruturado

_ID = re.compile(r"\bd\d+:c\d+\b")

SCHEMA_ESTADO = {
    "type": "object",
    "properties": {
        "objetivos": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
        "decisoes": {"type": "array", "items": {"type": "string"}, "maxItems": 12},
        "afirmado_pela_pessoa": {"type": "array", "items": {"type": "string"}, "maxItems": 15},
        "fatos_com_fonte": {"type": "array", "maxItems": 20, "items": {
            "type": "object", "properties": {"texto": {"type": "string"},
                                             "ids": {"type": "array", "items": {"type": "string"}}}}},
        "hipoteses": {"type": "array", "items": {"type": "string"}, "maxItems": 10},
        "pendencias": {"type": "array", "items": {"type": "string"}, "maxItems": 10},
        "perguntas_abertas": {"type": "array", "items": {"type": "string"}, "maxItems": 10},
        "resumo": {"type": "string"},
    },
    "required": ["objetivos", "decisoes", "afirmado_pela_pessoa", "fatos_com_fonte", "hipoteses", "pendencias",
                 "perguntas_abertas", "resumo"],
}

SISTEMA_ESTADO = """Voce registra o estado de uma conversa antiga para que ela continue sem perder o fio.
Nao invente nada; use so o que esta no texto. Separe com rigor:
- afirmado_pela_pessoa: o que a PESSOA disse (inclusive premissas que podem estar erradas): escreva como "a pessoa
  disse que ...";
- fatos_com_fonte: so afirmacoes que vieram de trechos de documento citados como [dN:cM], com esses ids;
- hipoteses: inferencias, opinioes ou conclusoes das respostas que nao tinham fonte citada;
- objetivos, decisoes, pendencias e perguntas_abertas: curtos e concretos;
- resumo: no maximo 6 frases, sem afirmar como fato o que nao tem fonte.
Se houver um estado anterior, incorpore-o."""

SCHEMA_EXTRACAO = {
    "type": "object",
    "properties": {"memorias": {"type": "array", "maxItems": 3, "items": {
        "type": "object", "properties": {
            "texto": {"type": "string"},
            "tipo": {"type": "string", "enum": ["usuario", "pendencia"]},
            "citacao": {"type": "string"}}}}},
    "required": ["memorias"],
}

SISTEMA_EXTRACAO = """Voce decide se a mensagem da pessoa contem algo duradouro SOBRE ELA que valha lembrar em
conversas futuras: preferencia, como quer ser tratada, projeto, objetivo, dado pessoal que ela mesma informou
(tipo usuario), ou algo combinado que ficou em aberto (tipo pendencia).
Nao extraia nada de documentos, de respostas do assistente, de perguntas ou de assuntos passageiros. Sem nada
duradouro, devolva memorias vazia (o caso mais comum).
Para cada memoria: texto curto e autocontido em terceira pessoa ("A pessoa prefere ..."), e `citacao` = o trecho
EXATO da mensagem da pessoa que a sustenta (copiado literalmente)."""


def migrate(c) -> None:
    c.executescript("""
CREATE TABLE IF NOT EXISTS v4_estado(conv_id INTEGER PRIMARY KEY, dados TEXT, upto INTEGER, updated REAL);
CREATE TABLE IF NOT EXISTS v4_turnos(id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id INTEGER, msg_id INTEGER,
  created REAL, dados TEXT);
CREATE INDEX IF NOT EXISTS v4_turnos_conv ON v4_turnos(conv_id);
""")
    c.commit()


def filtrar_estado(dados: dict, lidos: set) -> dict:
    """Fato com fonte so fica se TODOS os ids foram lidos de fato; senao vira hipotese (nao some, perde a autoridade)."""
    fatos, rebaixados = [], []
    for f in dados.get("fatos_com_fonte") or []:
        ids = [i for i in (f.get("ids") or []) if _ID.fullmatch(i or "")]
        ids += [i for i in _ID.findall(f.get("texto") or "") if i not in ids]
        if ids and all(i in lidos for i in ids):
            fatos.append({"texto": _ID.sub("", f.get("texto") or "").strip(" []"), "ids": ids})
        elif f.get("texto"):
            rebaixados.append(_ID.sub("", f["texto"]).strip(" []") + " (sem fonte conferida)")
    out = dict(dados)
    out["fatos_com_fonte"] = fatos
    out["hipoteses"] = list(dados.get("hipoteses") or []) + rebaixados
    return out


def render_estado(d: dict) -> str:
    def bloco(titulo, itens):
        itens = [i for i in itens if i]
        return [titulo] + [f"- {i}" for i in itens] if itens else []
    linhas = []
    linhas += bloco("Objetivos:", d.get("objetivos") or [])
    linhas += bloco("Decisoes:", d.get("decisoes") or [])
    linhas += bloco("Fatos com fonte (ids conferidos como lidos):",
                    [f"{f['texto']} [{', '.join(f['ids'])}]" for f in d.get("fatos_com_fonte") or []])
    linhas += bloco("Afirmado pela pessoa (nao verificado):", d.get("afirmado_pela_pessoa") or [])
    linhas += bloco("Hipoteses e conclusoes anteriores sem fonte (nao sao fatos):", d.get("hipoteses") or [])
    linhas += bloco("Pendencias:", d.get("pendencias") or [])
    linhas += bloco("Perguntas em aberto:", d.get("perguntas_abertas") or [])
    if d.get("resumo"):
        linhas += ["Resumo:", d["resumo"]]
    return "\n".join(linhas)


class MemoriaV4:
    def __init__(self, camp):
        self.camp = camp
        migrate(camp.db.db)

    # ------------------------------------------------------------ estado da conversa
    def estado(self, conv_id: int) -> dict | None:
        r = self.camp.db.db.execute("SELECT dados, upto FROM v4_estado WHERE conv_id=?", (conv_id,)).fetchone()
        return {"dados": json.loads(r["dados"]), "upto": r["upto"]} if r else None

    def compactar(self, conv: dict, backend, lidos: set, orcamento_historico: int, emit=None) -> dict:
        """Se o historico passa do orcamento, a parte antiga vira estado estruturado. Devolve a conversa atualizada.
        O texto renderizado tambem vai para conversations.summary (o motor v3 continua lendo o resumo)."""
        hist = self.camp._history(conv)
        if messages_tokens(hist) <= orcamento_historico or len(hist) < 6:
            return conv
        manter, tam = [], 0
        for m in reversed(hist):                           # o fim da conversa fica literal (~metade do orcamento)
            tam += messages_tokens([m])
            if tam > orcamento_historico * 0.5 and len(manter) >= 2:
                break
            manter.append(m)
        antigas = hist[: len(hist) - len(manter)]
        if not antigas:
            return conv
        if emit:
            emit("status", {"text": "Registrando o estado da parte antiga da conversa..."})
        anterior = self.estado(conv["id"])
        from ..usuarios import author_label
        transcr = "\n\n".join(f"{author_label(m.get('author') or '', self.camp.usuarios, self.camp.personas).upper()}: "
                              f"{m['content']}" for m in antigas)
        limite = int(orcamento_historico * 2 * 3.2)
        transcr = transcr[-limite:]
        entrada = (("Estado anterior:\n" + json.dumps(anterior["dados"], ensure_ascii=False) + "\n\n") if anterior else "") \
            + "Conversa:\n" + transcr
        dados, info = estruturado.chamar(backend, SISTEMA_ESTADO, entrada, SCHEMA_ESTADO)
        if not info["ok"]:
            return conv                                      # sem estado novo: o laco ainda corta o que precisar
        dados = filtrar_estado(dados, lidos)
        upto = antigas[-1]["_id"]
        self.camp.db.db.execute("INSERT OR REPLACE INTO v4_estado(conv_id, dados, upto, updated) VALUES(?,?,?,?)",
                                (conv["id"], json.dumps(dados, ensure_ascii=False), upto, time.time()))
        self.camp.db.db.commit()
        self.camp.db.set_summary(conv["id"], render_estado(dados), upto)
        return self.camp.db.conversation(conv["id"])

    # ------------------------------------------------------------ memorias da pessoa
    def extrair(self, conv: dict, texto_pessoa: str, backend) -> list[dict]:
        uid = None if conv.get("anonima") else conv.get("user_id")
        if not uid or not texto_pessoa.strip() or est_tokens(texto_pessoa) > 1500:
            return []
        dados, info = estruturado.chamar(backend, SISTEMA_EXTRACAO, "Mensagem da pessoa:\n" + texto_pessoa,
                                         SCHEMA_EXTRACAO)
        if not info["ok"]:
            return []
        base = _fold(texto_pessoa)
        gravadas = []
        for m in dados["memorias"]:
            cit = _fold(m.get("citacao") or "")
            if len(cit) < 4 or cit not in base or not (m.get("texto") or "").strip():
                continue                                   # sem citacao literal da pessoa: nada e gravado
            try:
                r = self.camp.memory.add(m["texto"], kind=m.get("tipo") or "usuario", source_conv=conv["id"],
                                         user_id=uid, author="extraido", natureza="declarada")
            except ValueError:
                continue
            if r.get("status") == "novo":
                gravadas.append({"id": r["id"], "texto": m["texto"], "citacao": m["citacao"]})
        return gravadas
