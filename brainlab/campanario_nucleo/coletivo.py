"""Conversa coletiva (sessao 12): varios agentes e uma pessoa no mesmo canal, como num grupo.

Principios:
- O Campanario COORDENA a vez de falar, mas nao e uma personalidade a mais: a coordenacao e uma chamada curta ao
  mesmo modelo, que devolve JSON {proximo, funcao, motivo, discussao}. Nada de regex ou palavras-chave decide quem
  fala (principio 3): distinguir mencao, pedido direto, convite ao grupo e oportunidade e trabalho do modelo.
- Cada fala de agente e um turno normal do laco unico (`agent.run_turn`), com as mesmas ferramentas e o mesmo modelo;
  so muda o bloco de identidade/memoria do agente e o contexto do grupo.
- Economia: com um so agente ativo nao ha chamada de coordenacao; direcao explicita da interface (`para`) dispensa a
  primeira decisao; ha limite de falas por rodada; ninguem fala duas vezes seguidas; resultados de ferramentas de uma
  fala sao repassados as seguintes (nao se repete pesquisa, calculo ou leitura).
- Participantes por conversa (`conv_participantes`): entrar, sair, silenciar, trocar a qualquer momento.
"""
from __future__ import annotations

import json
import sqlite3
import time

_SCHEMA = """
CREATE TABLE IF NOT EXISTS conv_participantes(conv_id INTEGER, agente TEXT, silenciado INTEGER DEFAULT 0,
  entrou REAL, PRIMARY KEY(conv_id, agente));
"""

COORD = """Voce coordena a vez de falar numa conversa em grupo do Campanario entre uma pessoa e agentes artificiais,
como num grupo de mensagens entre amigos ou colegas. Voce nao e um participante e nao escreve falas: decide quem fala a
seguir, com que foco, ou se ninguem fala.

Como um grupo real funciona:
- Ninguem e obrigado a responder. Uma mensagem pode ter uma resposta, duas, uma pequena troca entre os agentes ou
  nenhuma resposta nova. Quem fala depende de quem tem algo proprio a dizer agora.
- Uma fala vale pelo que acrescenta, e isso nao precisa ser informacao nova: reacao social, comentario pessoal,
  pergunta genuina, curiosidade, humor que cabe, discordancia fundamentada, correcao, pedido de ajuda a outro agente.
- Nao vale: repetir ou reformular o que ja foi dito, refazer uma pesquisa/calculo/tabela que outro ja apresentou,
  concordar sem acrescentar, oferecer servicos, marcar presenca.
- Quando a mensagem da pessoa ja foi respondida por um agente, outro so entra para reagir ao que foi dito (complementar,
  discordar, perguntar, comentar), nunca para responder a mesma coisa de novo.
- Os agentes podem responder uns aos outros: se uma fala fez uma pergunta ou provocacao a outro agente, ele responde.
  Uma troca entre agentes continua enquanto estiver desenvolvendo algo; termina quando comecar a se repetir ou quando
  for a vez natural da pessoa.
- Depois que um pedido de tarefa da pessoa (resumo, explicacao, analise, calculo) foi atendido, uma nova fala precisa
  servir a esse pedido: corrigir um erro, discordar com base na fonte, trazer uma parte pedida que faltou. Nao abra
  subtemas que ninguem pediu nem passe a "aprofundar" por conta propria: cada fala a mais e mais texto para a pessoa
  ler. O "foco" fica dentro do que a pessoa pediu.
- Pedido dirigido a um agente pelo nome: ele fala primeiro. Os outros so entram depois se tiverem algo proprio.
- Cumprimentos e conversa social: respostas curtas e pessoais, como entre pessoas; nem todos precisam cumprimentar.
- Perguntas objetivas e simples (uma conta, um fato): normalmente basta um agente.
- Mensagem nova da pessoa que nao chama ninguem pelo nome: responde primeiro quem tem mais iniciativa (o primeiro da
  lista). Iniciativa "participativo" entra mais por conta propria; "reservado" nao abre a resposta: entra so quando
  chamado ou com algo importante que a primeira fala deixou de fora (erro, divergencia, parte pedida que faltou).
- Nunca o mesmo agente duas vezes seguidas. Na duvida, ninguem: devolver a palavra a pessoa e um bom final.
- "foco": o que exatamente essa fala deve trazer (curto e concreto, ex.: "apontar o erro de calculo da fala anterior"). "ultima": true se, depois dessa fala, a palavra naturalmente volta para a pessoa (assim a
  coordenacao nao precisa ser consultada de novo). "discussao": true so se a pessoa pediu que os agentes debatam.
- "proximo" e o id de um dos agentes listados ou null. A pessoa nunca e "proximo": para devolver a palavra a ela (ou
  quando ninguem deve falar), use null, sem aspas.
Responda SO com JSON: {"proximo": "<id de um agente>" ou null, "funcao": "responder|reagir|complementar|discordar|corrigir|perguntar|opinar|brincar", "foco": "<frase curta>", "motivo": "<frase curta>", "ultima": false, "discussao": false}"""

ESPONTANEO = ("Nao ha mensagem nova da pessoa: ela esta acompanhando a conversa. So escolha alguem se houver algo que "
              "realmente valha a pena dizer agora (continuar um assunto em aberto, responder uma pergunta pendente).")

GRUPO = """
## Conversa em grupo
Integrantes ({n} agentes): {participantes}. Pessoa: {pessoa}. Esta lista vem do gerenciamento da conversa e e a
verdade sobre quem esta aqui; o Campanario e o sistema que coordena a vez de falar, nao um integrante nem um agente.
Mensagens dos outros aparecem como "[Nome]: ..."; as suas aparecem sem rotulo.
- Fale so por voce, em primeira pessoa. Nao escreva falas dos outros nem comece com o seu nome entre colchetes.
- O que outro agente afirmou e afirmacao dele, nao fonte: antes de usar como premissa, confira no documento (o registro
  ao fim da fala dele mostra o que foi lido de fato). Se o texto disser outra coisa, diga isso a ele e a pessoa.
- E uma conversa em grupo, nao um atendimento: fale como num grupo de mensagens. Falas curtas, salvo quando a tarefa
  pedir uma resposta completa. Nao ofereca servicos nem feche com perguntas genericas.
- Dirija-se a alguem pelo nome quando fizer sentido; pode perguntar, discordar, corrigir ou pedir ajuda a outro agente.
{situacao}
Sua vez agora: {funcao}{foco}."""

def migrate(c: sqlite3.Connection) -> None:
    c.executescript(_SCHEMA)
    if not c.execute("SELECT 1 FROM app_meta WHERE key='participantes_migrados'").fetchone():
        now = time.time()                         # conversa com persona (sessao 11) = conversa com um participante
        for r in c.execute("SELECT id, persona FROM conversations WHERE COALESCE(persona,'')<>''").fetchall():
            c.execute("INSERT OR IGNORE INTO conv_participantes(conv_id, agente, entrou) VALUES(?,?,?)", (r[0], r[1], now))
        c.execute("INSERT INTO app_meta(key, value) VALUES('participantes_migrados', '1')")
    c.commit()


class Participantes:
    def __init__(self, db, personas):
        self.db, self.personas = db, personas

    @property
    def c(self):
        return self.db.db

    def list(self, conv_id: int) -> list[dict]:
        out = []
        for r in self.c.execute("SELECT agente, silenciado, entrou FROM conv_participantes WHERE conv_id=? "
                                "ORDER BY entrou, agente", (conv_id,)):
            p = self.personas.get(r["agente"])
            if p:
                out.append({"agente": p["slug"], "nome": p["nome"], "acento": p["acento"], "simbolo": p.get("simbolo", ""),
                            "resumo": p["resumo"], "iniciativa": p.get("iniciativa", 50),
                            "interesses": p.get("interesses") or "",
                            "silenciado": bool(r["silenciado"]), "habilitado": bool(p.get("habilitado", 1))})
        return out

    def ativos(self, conv_id: int) -> list[dict]:
        """Quem pode falar: integrante, nao silenciado e com o agente habilitado."""
        return [p for p in self.list(conv_id) if not p["silenciado"] and p["habilitado"]]

    def situacao(self, conv_id: int | None) -> dict:
        """Estado REAL do interlocutor (sessao 14: sem agente disponivel nao ha conversa; o Campanario nunca responde
        no lugar de um agente). Mensagens operacionais deterministicas, sem inferencia."""
        ps = self.list(conv_id) if conv_id else []
        if not self.personas.list():
            return {"ok": False, "codigo": "sem_agentes",
                    "mensagem": "Seu Campanario esta vazio. Crie seu primeiro agente para comecar a conversar."}
        if not ps:
            return {"ok": False, "codigo": "sem_integrantes",
                    "mensagem": "Nenhum agente nesta conversa. Adicione um integrante para continuar."}
        if not any(p["habilitado"] for p in ps):
            return {"ok": False, "codigo": "agentes_indisponiveis",
                    "mensagem": "Os integrantes desta conversa estao desabilitados. Habilite um agente ou adicione outro."}
        if not any(p["habilitado"] and not p["silenciado"] for p in ps):
            return {"ok": False, "codigo": "todos_silenciados",
                    "mensagem": "Todos os integrantes estao silenciados. Reative um agente para continuar."}
        return {"ok": True, "codigo": "ok", "mensagem": ""}

    def preencher_padrao(self, conv_id: int, slugs: list[str] | None = None) -> list[dict]:
        """Composicao inicial de uma conversa nova: os agentes indicados ou, por padrao, todos os habilitados.
        Nao toca em conversas existentes."""
        escolha = [p["slug"] for p in self.personas.disponiveis()] if slugs is None else slugs
        for s in escolha:
            if self.personas.get(s):
                self.c.execute("INSERT OR IGNORE INTO conv_participantes(conv_id, agente, entrou) VALUES(?,?,?)",
                               (conv_id, s, time.time()))
        self.c.commit()
        self._sync(conv_id)
        return self.list(conv_id)

    def _sync(self, conv_id: int) -> None:
        """Compatibilidade: com exatamente um participante, `conversations.persona` e esse agente."""
        ps = self.list(conv_id)
        self.c.execute("UPDATE conversations SET persona=? WHERE id=?", (ps[0]["agente"] if len(ps) == 1 else "", conv_id))
        self.c.commit()

    def add(self, conv_id: int, slug: str) -> list[dict]:
        if not self.personas.get(slug):
            raise KeyError(slug)
        self.c.execute("INSERT OR IGNORE INTO conv_participantes(conv_id, agente, entrou) VALUES(?,?,?)",
                       (conv_id, slug, time.time()))
        self._sync(conv_id)
        return self.list(conv_id)

    def remove(self, conv_id: int, slug: str) -> list[dict]:
        self.c.execute("DELETE FROM conv_participantes WHERE conv_id=? AND agente=?", (conv_id, slug))
        self._sync(conv_id)
        return self.list(conv_id)

    def mute(self, conv_id: int, slug: str, on: bool) -> list[dict]:
        self.c.execute("UPDATE conv_participantes SET silenciado=? WHERE conv_id=? AND agente=?",
                       (1 if on else 0, conv_id, slug))
        self.c.commit()
        return self.list(conv_id)

    def set_only(self, conv_id: int, slug: str) -> None:
        """API antiga (persona por conversa): substitui os participantes por um so (ou nenhum)."""
        self.c.execute("DELETE FROM conv_participantes WHERE conv_id=?", (conv_id,))
        if slug:
            self.c.execute("INSERT INTO conv_participantes(conv_id, agente, entrou) VALUES(?,?,?)", (conv_id, slug, time.time()))
        self._sync(conv_id)


def iniciativa_txt(v) -> str:
    """Nivel compreensivel de iniciativa (0-100): influencia a propensao a participar, nao um numero de falas."""
    v = int(v if v is not None else 50)
    return "reservado" if v < 40 else "equilibrado" if v <= 65 else "participativo"


NIVEIS_INICIATIVA = {"reservado": 25, "equilibrado": 50, "participativo": 80}


def parse_json(text: str) -> dict | None:
    t = (text or "").strip()
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        d = json.loads(t[a:b + 1])
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


class Coordenador:
    """Decide quem fala a seguir. `chat(messages) -> texto` e o mesmo modelo, com raciocinio leve."""

    def __init__(self, chat):
        self.chat = chat
        self.chamadas = 0

    def proximo(self, ativos: list[dict], transcricao: list[str], rodada: list[str], ultimo: str | None,
                restantes: int, pessoa: str, espontaneo: bool = False, para: list[str] | None = None,
                abrir: bool = False, ferramentas: list[str] | None = None) -> dict | None:
        """`abrir`: a conversa existe para os agentes a abrirem (Reconhecimento): recem-aberta, ela nao fica muda.
        `ferramentas`: resumo das ferramentas ja usadas (o coordenador evita escolher alguem so para repeti-las)."""
        ferramentas = ferramentas or []
        ids = [a["agente"] for a in ativos]
        if not ids or restantes <= 0:
            return None
        for slug in para or []:                      # direcao explicita da interface (nao e adivinhacao)
            if slug in ids and slug not in rodada:
                return {"proximo": slug, "funcao": "responder", "foco": "", "motivo": "mensagem dirigida pela pessoa",
                        "ultima": False}
        abertura = espontaneo and not transcricao    # conversa recem-aberta (ex.: Reconhecimento): alguem a abre
        if len(ids) == 1:                            # um so agente: responde a pessoa, nunca a si mesmo
            if rodada or ultimo == ids[0] or (espontaneo and not abertura):
                return None
            return {"proximo": ids[0], "funcao": "abrir a conversa" if abertura else "responder", "foco": "",
                    "motivo": "", "ultima": True}
        # M16.10: lista na ordem de iniciativa (o primeiro e quem responde por padrao); o modelo continua decidindo
        lista = "\n".join(f"- {a['agente']}: {a['nome']} — {a['resumo'] or 'sem resumo'}"
                          + (f"; interesses: {a['interesses'][:160]}" if a.get("interesses") else "")
                          + f"; iniciativa: {iniciativa_txt(a.get('iniciativa', 50))}"
                          for a in sorted(ativos, key=lambda a: -a.get("iniciativa", 50)))
        nomes = {a["agente"]: a["nome"] for a in ativos}
        pedido = (f"Participantes (id: nome — resumo; iniciativa):\n{lista}\nPessoa: {pessoa}\n"
                  f"Ja falaram desde a ultima mensagem da pessoa: {', '.join(nomes.get(s, s) for s in rodada) or 'ninguem'}\n"
                  f"Ultimo a falar: {nomes.get(ultimo, ultimo) if ultimo else 'a pessoa'}\n"
                  + (f"Ferramentas ja usadas nesta conversa (resultados disponiveis a todos): {'; '.join(ferramentas)}\n"
                     if ferramentas else "")
                  + (f"Limite de seguranca: no maximo mais {restantes} fala(s) agora.\n" if restantes <= 2 else "")
                  + (ESPONTANEO + "\n" if espontaneo else "") +
                  "Ultimas mensagens (a mais recente por ultimo):\n" + "\n".join(transcricao[-14:]))
        self.chamadas += 1
        try:
            d = parse_json(self.chat([{"role": "system", "content": COORD}, {"role": "user", "content": pedido}]))
        except Exception:  # noqa: BLE001 - coordenacao indisponivel
            d = None
        top = max(ativos, key=lambda a: a.get("iniciativa", 50))
        if d is None:
            if rodada or (espontaneo and not abertura):
                return None
            # sem decisao valida no inicio da rodada: a pessoa nao fica sem resposta (quem tem mais iniciativa)
            return {"proximo": top["agente"], "funcao": "responder", "foco": "", "motivo": "coordenacao indisponivel",
                    "ultima": True}
        nxt = d.get("proximo")
        if isinstance(nxt, str):
            low = nxt.strip().lower()
            nxt = next((a["agente"] for a in ativos if low in (a["agente"], a["nome"].lower())), None)
        if not nxt and abrir and abertura and not rodada:
            # Reconhecimento recem-aberto nao fica mudo: abre quem tem mais iniciativa
            return {"proximo": top["agente"], "funcao": "abrir a conversa", "foco": "", "motivo": "abertura",
                    "ultima": False}
        if not nxt or nxt == ultimo or rodada.count(nxt) >= 3:
            return None
        return {"proximo": nxt, "funcao": str(d.get("funcao") or "responder")[:20],
                "foco": str(d.get("foco") or "")[:200], "motivo": str(d.get("motivo") or "")[:200],
                "ultima": d.get("ultima") is True, "discussao": bool(d.get("discussao"))}
