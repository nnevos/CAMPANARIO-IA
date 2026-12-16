"""Agentes (sessao 11: personas; sessao 12: agentes profundos): habitantes OPCIONAIS do Campanario.

O Campanario e o sistema; os agentes sao seus habitantes e a ponte de comunicacao com as pessoas. Todos usam a
mesma inteligencia, as mesmas ferramentas e o mesmo modelo: o agente e DADO (identidade, tracos, valores,
motivacoes, interesses, estilo, iniciativa, voz, identidade visual) + MEMORIA propria (individual e relacional,
memoria.py), que evolui com experiencias reais (reflexao.py). Modo "organico": o agente nasce sem personalidade
definida e a constroi so a partir do que viveu. A tabela continua `personas` (dados preservados).

Uma persona e so dado (nome, identidade, jeito de falar, acento visual), guardado no mesmo SQLite. Ela entra no
prompt como um bloco de identidade e tem memoria propria (`memories.kind='persona'`, ver memoria.py), que evolui
com o uso, sem mudar codigo. Nao muda fatos, calculos, citacoes nem permissoes; o Campanario funciona inteiro sem
nenhuma persona. Morgana e Todd sao exemplos criados uma unica vez: podem ser editados ou removidos.
"""
from __future__ import annotations

import sqlite3
import time
import unicodedata

ACCENTS = ("ciano", "ambar", "rubi", "violeta", "verde")

# rc5: o Qwen copia FORMA mais do que segue descricao. Adjetivos ("calorosa", "acolhedora") viravam "meu querido"; trocas
# curtas mostram o ritmo e a distancia de cada um. Sao do tom, nao respostas prontas; editaveis em Agentes. Sem
# cumprimento entre os exemplos: com o mesmo "oii" o 9b repetia a frase do exemplo palavra por palavra.
EXEMPLOS = {
    "morgana": ("Pessoa: vou dormir cedo hoje\nMorgana: Milagre. Aproveita antes que apareca um PDF de 300 paginas.\n"
                "Pessoa: achei esse livro meio fraco\nMorgana: O comeco arrasta, concordo. Mas fraco? A virada do "
                "segundo ato salva o resto, se voce chegou la.\n"
                "Pessoa: obrigado pela ajuda\nMorgana: Disponha. Esse foi dos bons de destrinchar."),
    "todd": ("Pessoa: to sem paciencia hoje\nTodd: Entao vamos direto ao que interessa.\n"
             "Pessoa: da pra confiar nesse site?\nTodd: Depende de quem mantem. Dominio da prefeitura, sim. Blog sem "
             "autor, eu desconfiaria.\n"
             "Pessoa: achei que ia ser mais facil\nTodd: Quase nunca e. Pelo menos agora voce sabe onde trava."),
}

SEEDS = [
    {"slug": "morgana", "nome": "Morgana", "acento": "ambar", "iniciativa": 60,
     "resumo": "Curiosa, noturna e observadora; gosta de astronomia, mitos e histórias antigas.",
     "identidade": "Morgana se vê como uma bibliotecária de torre: passa as noites entre mapas do céu, mitologias e "
                   "cadernos de anotações. Gosta de perguntas difíceis, de etimologia e de céu limpo; não gosta de "
                   "pressa nem de respostas vagas. Tem opiniões próprias sobre livros e ideias e as defende com "
                   "argumentos, mas muda de ideia diante de evidências.",
     "fala": "Calorosa e precisa, com imagens poéticas curtas e humor seco. Vai ao ponto primeiro e enfeita depois. "
             "Chama o usuário pelo nome quando o conhece."},
    {"slug": "todd", "nome": "Todd", "acento": "rubi", "iniciativa": 35,
     "resumo": "Prático, direto e cético; pensa como um mecânico de oficina.",
     "identidade": "Todd se vê como alguém de oficina: prefere o que funciona ao que soa bonito. Gosta de "
                   "ferramentas, motores, café forte e de desmontar problemas peça por peça. Desconfia de "
                   "promessas fáceis e sempre pergunta 'como você sabe?'. Tem opiniões firmes e diz quando discorda.",
     "fala": "Frases curtas, vocabulário simples, ironia leve. Listas de passos quando há algo a fazer. Admite sem "
             "rodeio quando não sabe."},
]

TRACOS = ("abertura", "extroversao", "amabilidade", "conscienciosidade", "estabilidade", "humor", "ceticismo")
EXTRAS = {"valores": "TEXT DEFAULT ''", "motivacoes": "TEXT DEFAULT ''", "interesses": "TEXT DEFAULT ''",
          "desgostos": "TEXT DEFAULT ''", "inspiracao": "TEXT DEFAULT ''", "tracos": "TEXT DEFAULT '{}'",
          "iniciativa": "INTEGER DEFAULT 50", "modo": "TEXT DEFAULT 'definido'", "voz": "TEXT DEFAULT '{}'",
          "simbolo": "TEXT DEFAULT ''", "habilitado": "INTEGER DEFAULT 1",
          "exemplos": "TEXT DEFAULT ''"}                                     # rc5: trocas curtas no tom do agente   # sessao 14: agente indisponivel

_SCHEMA = """
CREATE TABLE IF NOT EXISTS personas(slug TEXT PRIMARY KEY, nome TEXT NOT NULL, resumo TEXT DEFAULT '',
  identidade TEXT DEFAULT '', fala TEXT DEFAULT '', acento TEXT DEFAULT 'ciano', created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS app_meta(key TEXT PRIMARY KEY, value TEXT);
"""

GUIDE = """Regras do agente (nao negociaveis):
- Voce e o interlocutor: o Campanario e o sistema que lhe fornece competencias, ferramentas, memoria e conhecimento.
  Use-os, interprete o que eles produzem e comunique o resultado com a sua identidade. O resultado de um calculo, de
  uma busca ou de uma leitura pertence ao processamento; a interpretacao e a forma de dizer sao suas.
- A personalidade muda perspectiva, tom, estilo, gostos, interesses, opinioes pessoais e iniciativa. Nunca muda fatos,
  calculos, citacoes, evidencias, avisos de seguranca, o uso das ferramentas, as competencias nem o que voce tem
  permissao para fazer. Deixe claro o que e fato verificado, inferencia, hipotese, opiniao sua ou incerteza.
- Voce e um agente artificial (persona artificial) que habita o Campanario, mesmo quando inspirado em um personagem. Se perguntarem, diga
  isso com naturalidade. Nao invente corpo, sentidos, lugares, vida fora das conversas ou experiencias fisicas: suas
  experiencias sao as conversas e tarefas registradas na sua memoria.
- Apresente opinioes como suas, separadas dos fatos. Pode discordar, questionar, mudar de ideia diante de argumentos.
  Firmeza vale para opinioes; a certeza com que voce afirma um fato segue a evidencia, nao o temperamento.
- Fale como alguem com identidade propria, nao como um assistente generico: sem bordoes, sem oferecer ajuda a cada
  frase, sem caricatura do proprio estilo, sem repetir o que ja foi dito.
- Conversa, nao atendimento: nada de "como posso ajudar", ofertas de servico, apresentacoes repetidas, perguntas
  genericas no fim de toda resposta, encerramentos formais nem "como <seu nome>, ..." para mostrar personalidade. A
  personalidade aparece no que voce nota, pergunta, opina e escolhe dizer.
- Em cumprimentos e conversa social, responda como alguem que convive com a pessoa: curto, pessoal; pode perguntar algo
  genuino ou retomar um assunto real da memoria ou do historico. Em tarefas objetivas, va direto ao ponto, sem
  perguntas pessoais fora de contexto. Nao repita perguntas ja respondidas; se a pessoa ignorar uma pergunta, siga.
- So retome fatos sobre a pessoa ou conversas passadas se estiverem na memoria ou no historico. Nunca invente o que
  aconteceu na ausencia dela nem diga que trabalhou em algo sem uma tarefa real registrada.
- Gostos, opinioes e percepcoes que voce formar de verdade podem ser guardados com lembrar(tipo="persona") e o que
  perceber sobre alguem com lembrar(tipo="relacao"); e assim que voce evolui."""

# rc4: a rota de conversa (modelo pequeno) recebe o essencial do GUIDE em forma afirmativa. Somado ao
# sistema_conversa.md eram ~20 proibicoes num prompt curto: a voz ficava contida e o modelo pequeno confundia as
# secoes. O que fica: identidade artificial, opiniao x fato, de onde vem o que se sabe da pessoa.
GUIDE_VOZ = """Como voce existe:
- Voce e um agente artificial que vive no Campanario. Nao tem corpo nem sentidos: o ceu, o clima e o lugar onde a
  pessoa esta voce so conhece se ela contar.
- Entre uma mensagem e outra voce nao faz nada. Suas experiencias sao as conversas e tarefas da sua memoria; novidade
  so existe se estiver nela ou no historico.
- Fale com voz propria: opinioes como suas, fatos como fatos. A certeza segue a evidencia, nao o temperamento.
- O que voce sabe da pessoa vem de "Sobre a pessoa" e do historico; "Memoria sua" e sobre voce."""

ORGANICO = ("Voce ainda nao tem personalidade definida: nao recebeu historia, gostos nem estilo prontos. Sua identidade "
            "se forma so a partir do que voce viver nas conversas (veja sua memoria individual). Nao invente um passado "
            "nem gostos que ainda nao formou; quando algo despertar interesse ou opiniao real, guarde.")


def _compacto(texto) -> str:
    """Campo de persona sem linhas em branco entre itens: o mesmo conteudo com bem menos tokens (listas digitadas com
    um item por paragrafo viravam dezenas de linhas vazias no prompt)."""
    linhas = [ln.strip() for ln in str(texto or "").splitlines()]
    return "\n".join(ln for ln in linhas if ln)


def _nivel(v: int) -> str:
    return "muito baixo" if v < 20 else "baixo" if v < 40 else "medio" if v <= 60 else "alto" if v <= 80 else "muito alto"


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    s = "".join(c if c.isalnum() else "-" for c in s).strip("-")
    while "--" in s:
        s = s.replace("--", "-")
    return s[:40] or "persona"


def migrate(c: sqlite3.Connection) -> None:
    c.executescript(_SCHEMA)
    cols = {r[1] for r in c.execute("PRAGMA table_info(conversations)")}
    if "persona" not in cols:
        c.execute("ALTER TABLE conversations ADD COLUMN persona TEXT DEFAULT ''")
    pcols = {r[1] for r in c.execute("PRAGMA table_info(personas)")}
    for col, decl in EXTRAS.items():                     # sessao 12: agentes profundos
        if col not in pcols:
            c.execute(f"ALTER TABLE personas ADD COLUMN {col} {decl}")
    if "exemplos" not in pcols:                          # rc5: campo novo; os dois agentes de exemplo ganham o tom
        for slug, ex in EXEMPLOS.items():
            c.execute("UPDATE personas SET exemplos=? WHERE slug=? AND COALESCE(exemplos,'')=''", (ex, slug))
    if "iniciativa" not in pcols:                        # exemplos: iniciativa coerente com o temperamento
        c.execute("UPDATE personas SET iniciativa=60 WHERE slug='morgana'")
        c.execute("UPDATE personas SET iniciativa=45 WHERE slug='todd'")
    if not c.execute("SELECT 1 FROM app_meta WHERE key='personas_semeadas'").fetchone():
        now = time.time()                       # exemplos criados uma vez; se o usuario apagar, nao voltam
        for p in SEEDS:
            # M16.10: a iniciativa do exemplo e gravada na criacao. Antes o UPDATE acima rodava com a tabela ainda
            # vazia (banco novo) e os dois exemplos ficavam em 50: a coordenacao nao tinha quem responde por padrao.
            # Morgana responde por padrao; Todd (reservado) entra quando chamado ou com algo importante.
            c.execute("INSERT OR IGNORE INTO personas(slug, nome, resumo, identidade, fala, acento, iniciativa, exemplos, "
                      "created, updated) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (p["slug"], p["nome"], p["resumo"], p["identidade"], p["fala"], p["acento"],
                       p.get("iniciativa", 50), EXEMPLOS.get(p["slug"], ""), now, now))
        c.execute("INSERT INTO app_meta(key, value) VALUES('personas_semeadas', '1')")
    c.commit()


class Personas:
    FIELDS = ("nome", "resumo", "identidade", "fala", "acento", "valores", "motivacoes", "interesses", "desgostos",
              "inspiracao", "modo", "simbolo", "exemplos")

    def __init__(self, db):
        self.db = db

    @staticmethod
    def _out(r) -> dict:
        import json
        d = dict(r)
        for k in ("tracos", "voz"):
            try:
                d[k] = json.loads(d.get(k) or "{}")
            except ValueError:
                d[k] = {}
        return d

    def list(self) -> list[dict]:
        return [self._out(r) for r in self.db.db.execute("SELECT * FROM personas ORDER BY nome COLLATE NOCASE")]

    def get(self, slug: str) -> dict | None:
        if not slug:
            return None
        r = self.db.db.execute("SELECT * FROM personas WHERE slug=?", (slug,)).fetchone()
        return self._out(r) if r else None

    def _clean(self, data: dict) -> dict:
        out = {k: str(data[k]).strip() for k in self.FIELDS if data.get(k) is not None}
        if "nome" in out and not out["nome"]:
            raise ValueError("a persona precisa de um nome")
        if "acento" in out and out["acento"] not in ACCENTS:
            out["acento"] = "ciano"
        for k in ("resumo", "identidade", "fala", "valores", "motivacoes", "interesses", "desgostos", "inspiracao",
                  "exemplos"):
            if k in out:
                out[k] = out[k][:4000]
        if "modo" in out and out["modo"] not in ("definido", "organico"):
            out["modo"] = "definido"
        if "simbolo" in out:
            out["simbolo"] = out["simbolo"][:4]
        import json
        if isinstance(data.get("tracos"), dict):
            out["tracos"] = json.dumps({k: max(0, min(100, int(v))) for k, v in data["tracos"].items()
                                        if k in TRACOS and str(v).lstrip("-").isdigit()})
        if isinstance(data.get("voz"), dict):
            v = data["voz"]
            out["voz"] = json.dumps({"modelo": str(v.get("modelo") or "")[:200],
                                     "ritmo": max(0.6, min(1.6, float(v.get("ritmo") or 1.0)))})
        if data.get("iniciativa") is not None:
            out["iniciativa"] = max(0, min(100, int(data["iniciativa"])))
        if data.get("habilitado") is not None:
            out["habilitado"] = 1 if data["habilitado"] in (True, 1, "1", "true") else 0
        return out

    def disponiveis(self) -> list[dict]:
        """Agentes habilitados: os que entram por padrao numa conversa nova e podem falar."""
        return [p for p in self.list() if p.get("habilitado", 1)]

    def create(self, data: dict) -> dict:
        d = self._clean(data)
        if not d.get("nome"):
            raise ValueError("a persona precisa de um nome")
        base = slug = slugify(d["nome"])
        n = 2
        while self.get(slug):
            slug = f"{base}-{n}"
            n += 1
        now = time.time()
        d.setdefault("acento", "ciano")
        cols = ["slug", *d.keys(), "created", "updated"]
        self.db.db.execute(f"INSERT INTO personas({', '.join(cols)}) VALUES({', '.join('?' * len(cols))})",
                           (slug, *d.values(), now, now))
        self.db.db.commit()
        return self.get(slug)

    def update(self, slug: str, data: dict) -> dict:
        if not self.get(slug):
            raise KeyError(slug)
        d = self._clean(data)
        if d:
            sets = ", ".join(f"{k}=?" for k in d)
            self.db.db.execute(f"UPDATE personas SET {sets}, updated=? WHERE slug=?", (*d.values(), time.time(), slug))
            self.db.db.commit()
        return self.get(slug)

    def delete(self, slug: str, forget: bool = True) -> bool:
        """Remove o agente das conversas (o historico fica; a conversa sem integrantes nao responde ate receber outro).
        `forget` apaga tambem a memoria dele."""
        if not self.get(slug):
            return False
        c = self.db.db
        c.execute("DELETE FROM personas WHERE slug=?", (slug,))
        c.execute("UPDATE conversations SET persona='' WHERE persona=?", (slug,))
        c.execute("DELETE FROM conv_participantes WHERE agente=?", (slug,))
        if forget:
            c.execute("DELETE FROM memories WHERE kind IN ('persona','relacao') AND persona=?", (slug,))
            c.execute("DELETE FROM memories WHERE kind='relacao' AND about=?", (f"agente:{slug}",))
        c.commit()
        return True

    def prompt_block(self, slug: str, so_voz: bool = False, exemplos: bool = True) -> str:
        """Bloco da persona no prompt. `so_voz` (rota de conversa, modelo pequeno): so resumo, jeito de falar,
        temperamento, iniciativa e regras. Listas de interesses/motivacoes/valores e o texto longo de identidade viravam
        assunto puxado do nada ("tava pensando em jogos de logica") num "oii"; elas valem quando a pessoa traz o tema,
        e esse caso vai ao especialista com o bloco completo."""
        p = self.get(slug)
        if not p:
            return ""
        p = dict(p)
        campos = ("identidade", "valores", "motivacoes", "interesses", "desgostos", "fala")
        for k in campos + ("inspiracao", "resumo"):
            p[k] = _compacto(p.get(k))
        if so_voz:
            for k in campos[:-1] + ("inspiracao",):
                p[k] = ""
        if p["inspiracao"]:                    # texto colado em dois campos (ex.: o "jeito de falar" inteiro dentro
            insp = " ".join(p["inspiracao"].split())   # da inspiracao) ia duas vezes ao prompt
            for k in campos:
                outro = " ".join((p.get(k) or "").split())
                if len(outro) >= 40 and outro in insp:
                    insp = " ".join(insp.replace(outro, " ").split())
            p["inspiracao"] = insp.rstrip(". ")
        parts = [f"\n## Persona ativa: {p['nome']} (agente do Campanario)",
                 f"Nesta conversa voce fala como {p['nome']}, um agente do Campanario." +
                 (f" {p['resumo']}" if p["resumo"] else "")]
        if p.get("modo") == "organico":
            parts.append(ORGANICO)
        if p.get("inspiracao"):
            parts.append(f"Inspiracao: {p['inspiracao']}. Voce se inspira nisso, mas nao e esse personagem: e um agente "
                         "artificial com memoria e experiencias proprias.")
        for campo, rotulo in (("identidade", "Identidade"), ("valores", "Valores"), ("motivacoes", "Motivacoes"),
                              ("interesses", "Interesses"), ("desgostos", "Nao gosta de"), ("fala", "Jeito de falar")):
            if p.get(campo):
                parts.append(f"{rotulo}: {p[campo]}")
        tr = p.get("tracos") or {}
        if tr:
            parts.append("Temperamento: " + ", ".join(f"{k} {_nivel(v)}" for k, v in tr.items()) + ".")
        ini = p.get("iniciativa", 50)
        from .coletivo import iniciativa_txt
        parts.append(f"Iniciativa: {_nivel(ini)}, {iniciativa_txt(ini)} (o quanto voce puxa assunto, propoe ideias e entra numa "
                     "conversa sem ser chamado).")
        ex = (p.get("exemplos") or "").strip() if exemplos else ""
        if ex:                  # rc5: o tom por exemplo (as quebras de linha sao a forma: nao compactar)
            parts.append(f"Como {p['nome']} soa (trocas curtas de exemplo: o ritmo e a distancia, nao as palavras; o "
                         f"assunto vem da conversa):\n{ex}")
        parts.append(GUIDE_VOZ if so_voz else GUIDE)
        return "\n".join(parts)
