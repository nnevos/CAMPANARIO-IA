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

from ..agent import CHARS_PER_TOKEN as CHARS, est_tokens, messages_tokens
from ..memoria import _fold
from . import estruturado

from ..agent import ID_SISTEMA  # noqa: E402

_ID = re.compile(rf"\b{ID_SISTEMA}\b")   # rc9: tambem fontes e passagens da internet ([wN], [wN:pM])

ITEM_MAX = 300                 # caracteres por item do estado (rc10: um item tinha 4,5 mil, a conversa inteira)
IDS_MAX = 6                    # ids por fato (rc10 §14: sem limite, o 4b saiu contando "1203, 1204, ...")


def _txt(n: int = ITEM_MAX) -> dict:
    return {"type": "string", "maxLength": n}


def _lista(n: int) -> dict:
    return {"type": "array", "items": _txt(), "maxItems": n}


# rc10 §14 (medido): sem maxLength/maxItems o 4b copiava respostas inteiras para um campo ou enumerava ids sem fim
# (6 de 9 chamadas paravam no teto). Os limites vao na decodificacao estruturada do Ollama (gramatica).
SCHEMA_ESTADO = {
    "type": "object",
    "properties": {
        "objetivos": _lista(8),
        "decisoes": _lista(12),
        "afirmado_pela_pessoa": _lista(15),
        "fatos_com_fonte": {"type": "array", "maxItems": 20, "items": {
            "type": "object", "properties": {"texto": _txt(),
                                             "ids": {"type": "array", "items": _txt(24), "maxItems": IDS_MAX}},
            "required": ["texto", "ids"]}},
        "hipoteses": _lista(10),
        "pendencias": _lista(10),
        "perguntas_abertas": _lista(10),
        "resumo": _txt(ITEM_MAX * 4),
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


# ordem em que os blocos perdem itens quando o estado passa do orcamento (o que a pessoa disse e as decisoes por ultimo)
_CORTE = ("perguntas_abertas", "pendencias", "hipoteses", "objetivos", "fatos_com_fonte", "decisoes",
          "afirmado_pela_pessoa")


def limpar_estado(dados: dict, orcamento_tokens: int) -> dict:
    """rc10 (grupo B, rep3): o 4b pos a conversa inteira em fatos_com_fonte 6 vezes, com ids inventados; o
    filtrar_estado as rebaixou para hipoteses sem limite e o estado renderizado chegou a ~10 mil tokens no prompt de
    sistema (janela 16 384: tres respostas cortadas). Aqui: itens repetidos saem, cada item tem no maximo ITEM_MAX
    caracteres, cada lista volta ao maxItems do esquema e o total cabe no orcamento (cortando do fim dos blocos menos
    importantes). Estrutural: tamanho, repeticao e posicao; nada de conteudo."""
    out = dict(dados)
    props = SCHEMA_ESTADO["properties"]

    def curto(t: str) -> str:
        t = " ".join(str(t or "").split())
        return t if len(t) <= ITEM_MAX else t[:ITEM_MAX].rsplit(" ", 1)[0] + " [...]"
    for k, sch in props.items():
        if sch.get("type") != "array":
            continue
        vistos, lista = set(), []
        for it in out.get(k) or []:
            if isinstance(it, dict):
                it = dict(it, texto=curto(it.get("texto")))
                chave = _fold(it["texto"])
            else:
                it = curto(it)
                chave = _fold(it)
            if not chave or chave in vistos:
                continue
            vistos.add(chave)
            lista.append(it)
        out[k] = lista[: sch.get("maxItems") or len(lista)]
    resumo = " ".join(str(out.get("resumo") or "").split())
    teto_resumo = ITEM_MAX * 4
    out["resumo"] = resumo if len(resumo) <= teto_resumo else resumo[:teto_resumo].rsplit(" ", 1)[0] + " [...]"
    for k in _CORTE:
        while out.get(k) and est_tokens(render_estado(out)) > orcamento_tokens:
            out[k] = out[k][:-1]
    return out


def orcamento_compactacao(janela: int | None, orcamento_historico: int, fixos: int) -> tuple[int, int]:
    """(teto de saida em tokens, limite da transcricao em caracteres) da chamada de compactacao.
    rc10 §14 (medido): a transcricao era medida pela janela da CONVERSA (16k: ate ~31 mil caracteres) e ia ao modelo
    rapido (8k): entrada de 10 700 tokens recusada pelo Ollama, e entrada + saida passando da janela (o servidor
    descarta o inicio e a geracao perde o fio). Aqui entrada + saida cabem na janela de quem compacta."""
    saida = max(1024, int(orcamento_historico))
    if not janela:
        return saida, int(orcamento_historico * 2 * CHARS)
    saida = min(saida, max(1024, int(janela * 0.40)))
    sobra = janela - saida - fixos - 256                       # 256: mensagens, papeis e margem da estimativa
    return saida, max(2000, int(min(sobra, orcamento_historico * 2) * CHARS))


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


MARCA_HISTORICO = "<<historico da conversa: registro, nao fonte de fatos>>"
FIM_HISTORICO = "<<fim do historico da conversa>>"


def registro_de_falas(msgs: list[dict], rotulo, orcamento_tokens: int = 1200) -> str:
    """rc10: quem disse o que na parte da conversa que ja foi resumida, tirado das mensagens gravadas (sem modelo).
    O estado estruturado separa fatos, hipoteses e o que a pessoa disse, mas nao guarda o AUTOR de cada fala dos
    habitantes: no indep4 ("o que o Todd disse quando eu perguntei se ele concordava?") falhou nas 4 execucoes
    depois da compactacao. Cada mensagem da pessoa abre um numero; as respostas levam o mesmo numero.
    E registro da conversa, nao evidencia: o motor tira este bloco da origem de numeros (ver motor._verificar)."""
    linhas, n = [], 0
    for m in msgs:
        if m.get("role") == "user":
            n += 1
        elif m.get("role") != "assistant" or not (m.get("content") or "").strip():
            continue
        txt = " ".join(str(m.get("content") or "").split())
        st = (m.get("meta") or {}).get("status")
        if st in ("cortada", "interrompida", "limitada"):   # rc10 §16: incompleta nao vira fala concluida
            txt = f"(resposta {st}, incompleta) " + txt
        linhas.append((n, rotulo(m), txt))
    if not linhas:
        return ""
    for corte in (320, 180, 90):
        corpo = [f"- [{k}] {quem}: {txt[:corte]}{'...' if len(txt) > corte else ''}" for k, quem, txt in linhas]
        if est_tokens("\n".join(corpo)) <= orcamento_tokens:
            break
    else:
        corpo = corpo[-max(4, int(len(corpo) * orcamento_tokens / max(1, est_tokens("\n".join(corpo))))):]
    return ("\n## Falas da parte resumida (quem disse o que; [N] = mensagem N da pessoa e as respostas a ela)\n"
            "Registro da conversa, nao fonte: o que um habitante disse antes pode ser lembrado e atribuido a ele, "
            "mas nao confirma um fato.\n" + "\n".join(corpo))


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
        previo = (("Estado anterior:\n" + json.dumps(anterior["dados"], ensure_ascii=False) + "\n\n") if anterior else "")
        max_saida, limite = orcamento_compactacao(getattr(backend, "num_ctx", None), orcamento_historico,
                                                  est_tokens(SISTEMA_ESTADO) + est_tokens(previo))
        entrada = previo + "Conversa:\n" + transcr[-limite:]
        dados, info = estruturado.chamar(backend, SISTEMA_ESTADO, entrada, SCHEMA_ESTADO, max_saida=max_saida)
        if not info["ok"]:
            return conv                                      # sem estado novo: o laco ainda corta o que precisar
        dados = limpar_estado(filtrar_estado(dados, lidos), max(600, int(orcamento_historico * 0.5)))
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
        return self.gravar_memorias(conv, texto_pessoa, dados["memorias"])

    def gravar_memorias(self, conv: dict, texto_pessoa: str, memorias: list[dict]) -> list[dict]:
        """Grava as memorias propostas que tem citacao literal da pessoa (autor 'extraido', a confirmar). Usada pela
        extracao acima e pela captura do aprendizado (M16.11), que devolve memorias e aprendizados na mesma chamada."""
        uid = None if conv.get("anonima") else conv.get("user_id")
        if not uid:
            return []
        base = _fold(texto_pessoa)
        gravadas = []
        for m in memorias:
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
