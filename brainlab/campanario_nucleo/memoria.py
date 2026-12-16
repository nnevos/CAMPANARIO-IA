"""Memoria do Campanario (sessao 11): tipos, recuperacao por contexto, correcao com historico e memoria episodica.

Tudo no mesmo SQLite das conversas (sem banco paralelo). Recuperar = BUSCA (FTS5/BM25 e, se houver, embeddings):
nada aqui decide por palavras-chave o que o modelo deve fazer; o modelo decide o que guardar, corrigir ou esquecer.

Tipos (o modelo escolhe):
- usuario      preferencias, projetos, objetivos e dados pessoais autorizados (sempre no contexto, com limite)
- fato         conhecimento curto e duradouro (conceitos, relacoes); textos longos vao para a base de conhecimento
- procedimento metodos e estrategias que funcionaram, licoes de correcoes do usuario
- episodio     acontecimentos e experiencias marcantes (resumo de algo que aconteceu)
- persona      memoria individual de um agente (coluna `persona`): gostos, opinioes, experiencias; nunca vira fato
- relacao      memoria relacional de um agente sobre outro participante (`about` = usuario:N ou agente:slug)
- experiencia  (macrossessao 16) registro de uma experiencia REAL de trabalho: situacao, estrategia, resultado e
               licao, com a conversa de origem como evidencia. Global (compartilhada), com o agente autor; `dados` JSON.
- pendencia    (sessao 15) algo em aberto com a pessoa: pergunta sem resposta, compromisso ou proximo passo combinado.
               NAO e tarefa agendada nem trabalho feito; some quando for resolvida (esquecida) ou corrigida.

Sessao 15: `natureza` = declarada (a pessoa disse) | inferida (o agente deduziu; aparece como inferencia ate a pessoa
confirmar) e `topico` (rotulo livre e curto escolhido pelo modelo, ex. "musica"; organiza a tela Sobre voce e mostra
ao Reconhecimento o que ja foi explorado, sem checklist).

Escopos (sessao 12, ver `Escopo`): fato e procedimento sao globais; usuario e episodio pertencem a um perfil
(`user_id`); persona e relacao pertencem a um agente e, se forem sobre uma pessoa, so aparecem quando ela esta na
conversa. Toda memoria registra o autor (`author`: usuario, agente:slug, campanario, reflexao:slug, importado,
anterior) e a conversa de origem.
Memoria de trabalho = contexto da conversa (historico + resumo); memoria episodica tambem inclui as conversas
anteriores, pesquisaveis por `recordar` e legiveis por `ler_conversa_anterior`.
"""
from __future__ import annotations

import json
import math
import re
import time
import unicodedata

KINDS = ("usuario", "fato", "procedimento", "episodio", "persona", "relacao", "pendencia", "experiencia")
PESSOAIS = ("usuario", "episodio", "pendencia")             # tem dono (perfil)
DO_AGENTE = ("persona", "relacao")             # tem dono (agente)
USER_ALWAYS = 40          # memorias do usuario sempre presentes (as mais usadas/recentes)
RELEVANT = 8              # demais memorias, recuperadas pela mensagem atual
AGENT_ALWAYS = 30         # memoria individual e relacional do agente que fala (identidade em formacao)

_MIGRATIONS = {
    "kind": "ALTER TABLE memories ADD COLUMN kind TEXT DEFAULT 'usuario'",
    "persona": "ALTER TABLE memories ADD COLUMN persona TEXT DEFAULT ''",
    "status": "ALTER TABLE memories ADD COLUMN status TEXT DEFAULT 'ativa'",
    "supersedes": "ALTER TABLE memories ADD COLUMN supersedes INTEGER",
    "updated": "ALTER TABLE memories ADD COLUMN updated REAL",
    "source_conv": "ALTER TABLE memories ADD COLUMN source_conv INTEGER",
    "uses": "ALTER TABLE memories ADD COLUMN uses INTEGER DEFAULT 0",
    "last_used": "ALTER TABLE memories ADD COLUMN last_used REAL",
    "vec": "ALTER TABLE memories ADD COLUMN vec TEXT",
    "user_id": "ALTER TABLE memories ADD COLUMN user_id INTEGER",
    "about": "ALTER TABLE memories ADD COLUMN about TEXT DEFAULT ''",
    "author": "ALTER TABLE memories ADD COLUMN author TEXT DEFAULT ''",
    "natureza": "ALTER TABLE memories ADD COLUMN natureza TEXT DEFAULT 'declarada'",
    "topico": "ALTER TABLE memories ADD COLUMN topico TEXT DEFAULT ''",
    "dados": "ALTER TABLE memories ADD COLUMN dados TEXT DEFAULT ''",
    "valido_ate": "ALTER TABLE memories ADD COLUMN valido_ate REAL",
    "projeto": "ALTER TABLE memories ADD COLUMN projeto INTEGER",
}
NATUREZAS = ("declarada", "inferida")
_FTS = """
CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(text, content='memories', content_rowid='id',
  tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
  INSERT INTO memories_fts(rowid, text) VALUES (new.id, new.text); END;
CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
  INSERT INTO memories_fts(memories_fts, rowid, text) VALUES('delete', old.id, old.text); END;
CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE OF text ON memories BEGIN
  INSERT INTO memories_fts(memories_fts, rowid, text) VALUES('delete', old.id, old.text);
  INSERT INTO memories_fts(rowid, text) VALUES (new.id, new.text); END;
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(content, content='messages', content_rowid='id',
  tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
  INSERT INTO messages_fts(rowid, content) VALUES (new.id, new.content); END;
CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
  INSERT INTO messages_fts(messages_fts, rowid, content) VALUES('delete', old.id, old.content); END;
CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE OF content ON messages BEGIN
  INSERT INTO messages_fts(messages_fts, rowid, content) VALUES('delete', old.id, old.content);
  INSERT INTO messages_fts(rowid, content) VALUES (new.id, new.content); END;
"""
_WORD = re.compile(r"\w+", re.UNICODE)


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def _tokens(text: str) -> list[str]:
    return [t for t in _WORD.findall(_fold(text)) if len(t) > 2]


def fts_query(text: str) -> str:
    """Consulta FTS5 segura (OR entre termos, cada termo entre aspas). Busca, nao decisao."""
    seen, out = set(), []
    for t in _tokens(text):
        if t not in seen:
            seen.add(t)
            out.append('"' + t.replace('"', "") + '"')
    return " OR ".join(out[:24])


def _overlap(a: str, b: str) -> float:
    ta, tb = set(_tokens(a)), set(_tokens(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def _cos(a, b) -> float:
    num = sum(x * y for x, y in zip(a, b))
    den = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return num / den if den else 0.0


class Escopo:
    """Quem esta vendo: o perfil da conversa (None = anonimo) e o agente que fala ('' = Campanario neutro).
    `todos=True` e a visao administrativa (tela Memoria): ve tudo."""

    def __init__(self, user_id: int | None = None, agent: str = "", todos: bool = False):
        self.user_id, self.agent, self.todos = user_id, agent or "", todos

    @property
    def anonimo(self) -> bool:
        return not self.user_id

    def ve(self, m: dict) -> bool:
        if self.todos:
            return True
        k = m["kind"]
        if k in PESSOAIS:
            return bool(self.user_id) and m.get("user_id") == self.user_id
        if k == "persona":
            return bool(self.agent) and m["persona"] == self.agent
        if k == "relacao":
            if not self.agent or m["persona"] != self.agent:
                return False
            about = m.get("about") or ""
            return not about.startswith("usuario:") or about == f"usuario:{self.user_id}"
        return True


TODOS = Escopo(todos=True)


NAO_CONFIRMADAS = ("importado", "anterior", "extraido")   # M17: extraido = proposto pelo motor v4


def confirmada(m: dict) -> bool:
    """Memoria pessoal confirmada: nao veio do legado nem de antes dos perfis (ou ja foi confirmada pela pessoa)."""
    return (m.get("author") or "") not in NAO_CONFIRMADAS


def _origem(m: dict) -> str:
    a = m.get("author") or ""
    if (m.get("natureza") or "declarada") == "inferida" and a not in NAO_CONFIRMADAS:
        return " (inferencia de um agente, nao dita pela pessoa; nao afirme como fato)"
    return {"importado": " (importada do Campanario anterior; confirme antes de afirmar)",
            "anterior": " (registrada antes dos perfis; confirme antes de afirmar)",
            "extraido": " (proposta pelo sistema a partir de uma mensagem da pessoa; confirme antes de afirmar)"}.get(a, "")


def _extra(m: dict, agente: str = "") -> str:
    """Rotulos que mudam como a memoria deve ser usada: validade, historico de uso de procedimento, autoria."""
    out = []
    if m.get("valido_ate") and m["valido_ate"] < time.time():
        out.append("validade vencida em " + time.strftime("%d/%m/%Y", time.localtime(m["valido_ate"]))
                   + ": pode estar desatualizada")
    d = m.get("dados") or {}
    if m["kind"] == "procedimento" and d.get("usos"):
        out.append(f"usado {d['usos']}x: {d.get('sucessos', 0)} sucesso(s), {d.get('falhas', 0)} falha(s)"
                   + (f"; ultimo: {d['ultimo_resultado'][:80]}" if d.get("ultimo_resultado") else ""))
    if m["kind"] in ("experiencia", "procedimento") and (m.get("author") or "").startswith("agente:"):
        out.append("sua" if agente and m["author"] == f"agente:{agente}" else f"de {m['author'][7:]}")
    if d.get("correcao"):
        out.append(f"corrigida ({d['correcao']})")
    if d.get("parecidas"):
        out.append("registrada depois de " + ", ".join(f"[m{i}]" for i in d["parecidas"])
                   + ": se divergem, pode ser atualizacao ou conflito; nao trate as duas como igualmente validas")
    return f" ({'; '.join(out)})" if out else ""


def migrate(c) -> None:
    """Colunas novas da memoria e indices FTS5 (memorias e mensagens). Idempotente; chamado ao abrir o banco."""
    cols = {r[1] for r in c.execute("PRAGMA table_info(memories)")}
    for col, sql in _MIGRATIONS.items():
        if col not in cols:
            c.execute(sql)
    c.execute("UPDATE memories SET updated=created WHERE updated IS NULL")
    new_fts = not c.execute("SELECT 1 FROM sqlite_master WHERE name='memories_fts'").fetchone()
    c.executescript(_FTS)
    if new_fts:                                # bases antigas: indexa o que ja existia
        c.execute("INSERT INTO memories_fts(memories_fts) VALUES('rebuild')")
        c.execute("INSERT INTO messages_fts(messages_fts) VALUES('rebuild')")
    c.commit()


class Memoria:
    def __init__(self, db, embedder=None):
        self.dbo = db
        self.embedder = embedder              # funcao(lista de textos) -> vetores, ou None (so FTS)

    @property
    def db(self):
        return self.dbo.db

    # ---------------------------------------------------------------- escrita
    def add(self, text: str, kind: str = "usuario", persona: str = "", source_conv: int | None = None,
            supersedes: int | None = None, user_id: int | None = -1, about: str = "", author: str = "",
            natureza: str = "declarada", topico: str = "", dados: dict | None = None,
            valido_ate: float | None = None, projeto: int | None = None) -> dict:
        """Guarda. Duplicata exata (mesmo texto normalizado, mesmo tipo/persona) nao e repetida.
        Devolve {id, status: novo|ja_existia, similares: [...]} - o modelo decide se algo similar deve ser corrigido."""
        text = " ".join(str(text).split())[:1000]
        if not text:
            raise ValueError("informacao vazia")
        kind = kind if kind in KINDS else "usuario"
        if kind not in DO_AGENTE:
            persona = ""
        elif kind == "relacao" and not persona:
            raise ValueError("memoria de relacao sem agente")
        if kind != "relacao":
            about = ""
        natureza = natureza if natureza in NATUREZAS else "declarada"
        topico = " ".join(str(topico or "").lower().split())[:40]
        if user_id == -1:                       # padrao (tela Memoria, API): o perfil atual escolhido na interface
            user_id = self.current_user()
        if kind in PESSOAIS and not user_id:
            raise ValueError("sessao anonima ou sem perfil: memorias pessoais nao sao guardadas")
        if kind not in PESSOAIS and not (kind == "relacao" and about.startswith("usuario:")):
            user_id = None
        norm = _fold(text)
        similar = []
        scope = Escopo(user_id, persona)
        for m in self.search(text, limit=6, kinds=None, escopo=scope, touch=False):
            if _fold(m["text"]) == norm and m["kind"] == kind:
                return {"id": m["id"], "status": "ja_existia", "similares": []}
            if _overlap(text, m["text"]) >= 0.5 and m["id"] != supersedes:
                similar.append(m)
        if similar and not supersedes:     # nova memoria parecida com outra ativa: pode ser atualizacao ou conflito
            dados = {**(dados or {}), "parecidas": [m["id"] for m in similar[:4]]}
        now = time.time()
        cur = self.db.execute(
            "INSERT INTO memories(text, created, updated, kind, persona, status, supersedes, source_conv, user_id, about, "
            "author, natureza, topico, dados, valido_ate, projeto) VALUES(?,?,?,?,?,'ativa',?,?,?,?,?,?,?,?,?,?)",
            (text, now, now, kind, persona, supersedes, source_conv, user_id, about, author or "usuario", natureza, topico,
             json.dumps(dados, ensure_ascii=False) if dados else "", valido_ate, projeto))
        mid = cur.lastrowid
        if supersedes:
            self.db.execute("UPDATE memories SET status='substituida', updated=? WHERE id=?", (now, supersedes))
        self.db.commit()
        self._embed([(mid, text)])
        return {"id": mid, "status": "novo", "similares": similar[:4]}

    def current_user(self) -> int | None:
        r = self.db.execute("SELECT value FROM app_meta WHERE key='usuario_atual'").fetchone()
        return int(r[0]) if r and str(r[0]).isdigit() else None

    def correct(self, mem_id: int, new_text: str, source_conv: int | None = None, author: str = "",
                tipo_correcao: str = "", dados: dict | None = None) -> dict:
        """Nova versao (a antiga fica no historico como 'substituida'). `tipo_correcao` registra a natureza da mudanca:
        factual (estava errado), preferencia/requisito (mudou com o tempo), procedimento, opiniao (divergencia)."""
        old = self.get(mem_id)
        if not old or old["status"] != "ativa":
            raise ValueError(f"memoria {mem_id} nao existe ou ja foi substituida")
        nat = "declarada" if author == "usuario" else (old.get("natureza") or "declarada")
        d = dict(dados if dados is not None else (old.get("dados") or {}))
        d.pop("parecidas", None)               # a correcao explicita resolve o possivel conflito
        if tipo_correcao:
            d["correcao"] = tipo_correcao
            d["corrigido_em"] = time.time()
        return self.add(new_text, old["kind"], old["persona"], source_conv, supersedes=mem_id, user_id=old["user_id"],
                        about=old["about"] or "", author=author or old["author"] or "", natureza=nat,
                        topico=old.get("topico") or "", dados=d or None, valido_ate=old.get("valido_ate"),
                        projeto=old.get("projeto"))

    def set_status(self, mem_id: int, status: str) -> dict:
        """Ciclo de vida reversivel: ativa <-> arquivada | desatualizada (nunca apaga; apagar e `delete`)."""
        if status not in ("ativa", "arquivada", "desatualizada"):
            raise ValueError("status: ativa, arquivada ou desatualizada")
        m = self.get(mem_id)
        if not m or m["status"] == "substituida":
            raise ValueError(f"memoria {mem_id} nao existe ou foi substituida por outra versao")
        self.db.execute("UPDATE memories SET status=?, updated=? WHERE id=?", (status, time.time(), mem_id))
        self.db.commit()
        return self.get(mem_id)

    def set_dados(self, mem_id: int, dados: dict) -> None:
        self.db.execute("UPDATE memories SET dados=?, updated=? WHERE id=?",
                        (json.dumps(dados, ensure_ascii=False), time.time(), mem_id))
        self.db.commit()

    def confirm(self, mem_id: int) -> dict:
        """A pessoa confirmou na interface uma memoria importada/antiga: passa a autor 'usuario' (volta ao contexto)."""
        m = self.get(mem_id)
        if not m or m["status"] != "ativa":
            raise ValueError(f"memoria {mem_id} nao existe ou ja foi substituida")
        self.db.execute("UPDATE memories SET author='usuario', natureza='declarada', updated=? WHERE id=?",
                        (time.time(), mem_id))
        self.db.commit()
        return self.get(mem_id)

    def delete(self, mem_id: int) -> bool:
        """Apaga de verdade (privacidade), inclusive versoes anteriores dessa memoria."""
        ids, cur = [], mem_id
        while cur:
            r = self.db.execute("SELECT id, supersedes FROM memories WHERE id=?", (cur,)).fetchone()
            if not r:
                break
            ids.append(r["id"])
            cur = r["supersedes"]
        for i in ids:
            self.db.execute("DELETE FROM memories WHERE id=?", (i,))
        self.db.commit()
        return bool(ids)

    # ---------------------------------------------------------------- leitura
    def get(self, mem_id: int) -> dict | None:
        r = self.db.execute("SELECT * FROM memories WHERE id=?", (mem_id,)).fetchone()
        return self._row(r) if r else None

    @staticmethod
    def _row(r) -> dict:
        d = dict(r)
        d.pop("vec", None)
        try:
            d["dados"] = json.loads(d.get("dados") or "{}") or {}
        except ValueError:
            d["dados"] = {}
        return d

    def active(self, kind: str | None = None, persona: str | None = None, escopo: Escopo | None = None,
               user_id: int | None = None) -> list[dict]:
        sql, args = "SELECT * FROM memories WHERE status='ativa'", []
        if user_id is not None:
            sql += " AND user_id=?"
            args.append(user_id)
        if kind:
            sql += " AND kind=?"
            args.append(kind)
        if persona is not None:
            sql += " AND persona=?"
            args.append(persona)
        rows = [self._row(r) for r in self.db.execute(sql + " ORDER BY id", args)]
        return [m for m in rows if escopo.ve(m)] if escopo else rows

    def topicos(self, user_id: int | None) -> list[dict]:
        """O que ja se sabe da pessoa, por topico (para o Reconhecimento aprofundar em vez de repetir)."""
        if not user_id:
            return []
        rows = self.db.execute(
            "SELECT COALESCE(NULLIF(topico,''),'(sem topico)') t, COUNT(*) n, SUM(natureza='inferida') i, MAX(updated) u "
            "FROM memories WHERE status='ativa' AND kind='usuario' AND user_id=? GROUP BY t ORDER BY n DESC", (user_id,))
        return [{"topico": r["t"], "memorias": r["n"], "inferidas": r["i"] or 0, "atualizado": r["u"]} for r in rows]

    def history(self, mem_id: int) -> list[dict]:
        out, cur = [], mem_id
        while cur:
            m = self.get(cur)
            if not m:
                break
            out.append(m)
            cur = m["supersedes"]
        return out

    def search(self, query: str, limit: int = 8, kinds=None, persona: str | None = None,
               touch: bool = True, escopo: Escopo | None = None) -> list[dict]:
        """Memorias ativas mais relevantes para `query` (BM25 + similaridade de embeddings, se disponivel)."""
        q = fts_query(query)
        scores: dict[int, float] = {}
        if q:
            for rank, r in enumerate(self.db.execute(
                    "SELECT rowid FROM memories_fts WHERE memories_fts MATCH ? ORDER BY bm25(memories_fts) LIMIT 60",
                    (q,))):
                scores[r[0]] = scores.get(r[0], 0) + 1.0 / (rank + 1)
        if self.embedder:
            try:
                qv = self.embedder([query])[0]
                rows = self.db.execute("SELECT id, vec FROM memories WHERE status='ativa' AND vec IS NOT NULL")
                sims = sorted(((_cos(qv, json.loads(v)), i) for i, v in rows), reverse=True)[:30]
                for rank, (sim, i) in enumerate(sims):
                    if sim > 0.3:
                        scores[i] = scores.get(i, 0) + 1.0 / (rank + 1)
            except Exception:  # noqa: BLE001 - embeddings sao opcionais
                pass
        out = []
        for i, _s in sorted(scores.items(), key=lambda x: -x[1]):
            m = self.get(i)
            if not m or m["status"] != "ativa":
                continue
            if kinds and m["kind"] not in kinds:
                continue
            if persona is not None and m["kind"] in DO_AGENTE and m["persona"] != persona:
                continue
            if escopo and not escopo.ve(m):
                continue
            out.append(m)
            if len(out) >= limit:
                break
        if touch:
            self._touch([m["id"] for m in out])
        return out

    def _touch(self, ids: list[int]) -> None:
        if ids:
            now = time.time()
            self.db.executemany("UPDATE memories SET uses=uses+1, last_used=? WHERE id=?", [(now, i) for i in ids])
            self.db.commit()

    def _embed(self, items: list[tuple[int, str]]) -> None:
        if not self.embedder or not items:
            return
        try:
            vecs = self.embedder([t for _, t in items])
            self.db.executemany("UPDATE memories SET vec=? WHERE id=?",
                                [(json.dumps(v), i) for (i, _), v in zip(items, vecs)])
            self.db.commit()
        except Exception:  # noqa: BLE001
            pass

    # ---------------------------------------------------------------- contexto
    def context_block(self, query: str, persona: str = "", escopo: Escopo | None = None,
                      presentes: list[str] | None = None, procedimentos: bool = True) -> tuple[str, list[int]]:
        """Bloco para o prompt, so com o que o `escopo` pode ver:
        - memorias pessoais do perfil da conversa (limitadas a USER_ALWAYS);
        - do agente que fala: a memoria individual (gostos, opinioes, experiencias) e as relacoes com quem esta
          presente (`presentes`: 'usuario:N' e 'agente:slug');
        - as demais (fatos, procedimentos, episodios) recuperadas pela mensagem atual."""
        esc = escopo or Escopo(self.current_user(), persona)
        # Sessao 13: memorias pessoais NAO CONFIRMADAS (importadas do legado ou anteriores aos perfis) nao entram mais
        # sozinhas no contexto: eram a origem de tratamentos nunca estabelecidos na conversa (ex.: um nome ou apelido
        # vindo de outro tempo/pessoa). Continuam guardadas, visiveis em Memoria e encontraveis por `recordar`
        # (com o rotulo de origem); ao confirmar na interface, passam a autor 'usuario' e voltam ao contexto.
        all_users = [m for m in self.active("usuario") if esc.ve(m)] if esc.user_id else []
        pendentes = [m for m in all_users if not confirmada(m)]
        users = [m for m in all_users if confirmada(m)]
        users.sort(key=lambda m: (m["uses"] or 0, m["updated"] or 0), reverse=True)
        shown_users = users[:USER_ALWAYS]
        if len(users) > USER_ALWAYS:          # muitas: completa com as relevantes para a mensagem
            extra = [m for m in self.search(query, 10, kinds=("usuario",), touch=False, escopo=esc)
                     if m not in shown_users and confirmada(m)]
            shown_users = shown_users[: USER_ALWAYS - len(extra)] + extra
        own, rel = [], []
        if esc.agent:
            own = sorted(self.active("persona", esc.agent), key=lambda m: (m["uses"] or 0, m["updated"] or 0),
                         reverse=True)[:AGENT_ALWAYS]
            pres = set(presentes or [])
            rel = [m for m in self.active("relacao", esc.agent) if esc.ve(m) and (m["about"] in pres or not pres)]
            rel = rel[-AGENT_ALWAYS:]
        abertas = [m for m in self.active("pendencia") if esc.ve(m)] if esc.user_id else []
        # M16.11: com o aprendizado ligado (`procedimentos=False`), procedimento so entra pelo bloco do aprendizado
        # (itens com dono, atividade reconhecida). Um procedimento gravado pela ferramenta `lembrar` e global e sem
        # dono: entrava em qualquer pedido parecido e de qualquer perfil (medido: "Sistema:" num e-mail e num texto
        # de livro, e na ficha de outra pessoa). Continua guardado e acessivel por `recordar`.
        kinds = ("fato", "procedimento", "episodio", "experiencia") if procedimentos else ("fato", "episodio",
                                                                                           "experiencia")
        relevant = self.search(query, RELEVANT + 4, kinds=kinds, escopo=esc) if query.strip() else []
        # M16.11: procedimentos aprendidos tem bloco proprio (itens com dono, selecionados pelo pedido); aqui ficariam
        # duplicados e sem o filtro de perfil
        relevant = [m for m in relevant if not (m.get("dados") or {}).get("aprendido")][:RELEVANT]
        total = self.db.execute("SELECT COUNT(*) FROM memories WHERE status='ativa'").fetchone()[0]
        lines = []
        if shown_users:
            lines.append("Sobre a pessoa desta conversa (perfil ativo):")
            lines += [f"- [m{m['id']}] {m['text']}{_origem(m)}{_extra(m)}" for m in sorted(shown_users, key=lambda m: m["id"])]
        if abertas:
            lines.append("Pendencias em aberto com esta pessoa (perguntas, compromissos e proximos passos combinados; "
                         "nada disso foi feito automaticamente; resolvida, use esquecer_memoria; mudou, corrigir_memoria):")
            lines += [f"- [m{m['id']} desde {time.strftime('%d/%m', time.localtime(m['created']))}] {m['text']}"
                      for m in abertas[-15:]]
        if own:
            lines.append("Memoria sua (gostos, opinioes e experiencias que VOCE formou; nao sao fatos sobre a pessoa):")
            lines += [f"- [m{m['id']}] {m['text']}" for m in sorted(own, key=lambda m: m["id"])]
        if rel:
            lines.append("Suas relacoes com quem esta aqui (baseadas em conversas reais):")
            lines += [f"- [m{m['id']} sobre {m['about']}] {m['text']}" for m in rel]
        if relevant:
            lines.append("Lembrancas relacionadas a esta mensagem:")
            lines += [f"- [m{m['id']} {m['kind']}] {m['text']}{_origem(m)}{_extra(m, esc.agent)}" for m in relevant]
        shown = [m["id"] for m in shown_users + abertas[-15:] + own + rel + relevant]
        if pendentes:
            lines.append(f"(Ha {len(pendentes)} memoria(s) antiga(s) sobre a pessoa ainda nao confirmada(s) por ela; nao "
                         "as use para presumir nome, apelido ou fatos pessoais. Se o assunto pedir, use recordar e "
                         "pergunte antes de afirmar.)")
        if not lines and not total:
            return "", []
        lines.append("(Use recordar para buscar outras memorias e conversas anteriores quando o assunto pedir.)")
        return "\n".join(lines), shown

    # ---------------------------------------------------------------- memoria episodica: conversas anteriores
    def search_conversations(self, query: str, exclude_conv: int | None = None, limit: int = 6,
                             escopo: Escopo | None = None) -> list[dict]:
        """Conversas anteriores em que o termo aparece. Com escopo: so as do mesmo perfil (nunca as anonimas nem as
        de outras pessoas)."""
        q = fts_query(query)
        if not q:
            return []
        rows = self.db.execute(
            "SELECT m.id, m.conv_id, m.role, m.author, m.created, snippet(messages_fts, 0, '«', '»', ' … ', 18) AS snip "
            "FROM messages_fts JOIN messages m ON m.id = messages_fts.rowid "
            "WHERE messages_fts MATCH ? ORDER BY bm25(messages_fts) LIMIT 80", (q,)).fetchall()
        out, seen = [], set()
        for r in rows:
            if r["conv_id"] == exclude_conv or r["conv_id"] in seen:
                continue
            conv = self.dbo.conversation(r["conv_id"])
            if not conv:
                continue
            if escopo and not escopo.todos and (not escopo.user_id or conv.get("user_id") != escopo.user_id):
                continue
            seen.add(r["conv_id"])
            out.append({"conversa": r["conv_id"], "titulo": conv["title"], "data": r["created"],
                        "papel": r["role"], "autor": r["author"] if "author" in r.keys() else "",
                        "trecho": r["snip"]})
            if len(out) >= limit:
                break
        return out
