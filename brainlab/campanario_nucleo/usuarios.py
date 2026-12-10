"""Usuarios, perfis e autoria (sessao 12).

Problema que resolve: os agentes presumiam a identidade de quem escreve (ex.: um nome guardado em algum momento).
A causa estrutural era que TODA memoria do tipo `usuario` (inclusive as importadas do Campanario anterior e as
guardadas em conversas de teste) entrava em TODO prompt, sem dono, como "Sobre o usuario". Agora:
- cada pessoa tem um **perfil** (`usuarios`); o perfil atual e escolhido na interface; existe sessao **anonima**;
- o **criador** (quem instalou) e um perfil marcado, nao uma suposicao sobre quem esta digitando;
- cada conversa pertence a um perfil (ou e anonima) e cada mensagem tem **autor** (`usuario:N`, `anonimo`,
  `agente:slug`, `campanario`);
- memorias pessoais (`usuario`, `episodio`) tem dono (`user_id`) e so aparecem nas conversas desse perfil; memorias
  dos agentes (`persona`, `relacao`) so aparecem para o proprio agente (ver memoria.Escopo).
Dados existentes sao preservados: tudo o que havia passa a pertencer ao perfil principal, com a origem registrada
(`author='importado'` para o que veio do legado; `anterior` para o que foi guardado antes desta versao).
"""
from __future__ import annotations

import sqlite3
import time

_SCHEMA = """
CREATE TABLE IF NOT EXISTS usuarios(id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, descricao TEXT DEFAULT '',
  criador INTEGER DEFAULT 0, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS app_meta(key TEXT PRIMARY KEY, value TEXT);
"""
PERFIL_PRINCIPAL = "Perfil principal"


def migrate(c: sqlite3.Connection) -> None:
    c.executescript(_SCHEMA)
    conv_cols = {r[1] for r in c.execute("PRAGMA table_info(conversations)")}
    if "user_id" not in conv_cols:
        c.execute("ALTER TABLE conversations ADD COLUMN user_id INTEGER")
    user_cols = {r[1] for r in c.execute("PRAGMA table_info(usuarios)")}
    if "tratamento" not in user_cols:               # sessao 14: como a pessoa prefere ser chamada (confirmado)
        c.execute("ALTER TABLE usuarios ADD COLUMN tratamento TEXT DEFAULT ''")
    if "anonima" not in conv_cols:
        c.execute("ALTER TABLE conversations ADD COLUMN anonima INTEGER DEFAULT 0")
    msg_cols = {r[1] for r in c.execute("PRAGMA table_info(messages)")}
    if "author" not in msg_cols:
        c.execute("ALTER TABLE messages ADD COLUMN author TEXT DEFAULT ''")
    if not c.execute("SELECT 1 FROM app_meta WHERE key='usuarios_migrados'").fetchone():
        now = time.time()
        if not c.execute("SELECT 1 FROM usuarios").fetchone():
            c.execute("INSERT INTO usuarios(nome, descricao, criador, created, updated) VALUES(?,?,1,?,?)",
                      (PERFIL_PRINCIPAL, "", now, now))
        uid = c.execute("SELECT id FROM usuarios ORDER BY criador DESC, id LIMIT 1").fetchone()[0]
        c.execute("UPDATE conversations SET user_id=? WHERE user_id IS NULL AND COALESCE(anonima,0)=0", (uid,))
        # autoria das mensagens antigas (o papel e a persona gravada dizem quem falou)
        c.execute("UPDATE messages SET author='usuario:' || (SELECT user_id FROM conversations c "
                  "WHERE c.id=messages.conv_id) WHERE role='user' AND COALESCE(author,'')=''")
        c.execute("UPDATE messages SET author=CASE WHEN json_extract(meta,'$.persona.slug') IS NOT NULL "
                  "THEN 'agente:' || json_extract(meta,'$.persona.slug') ELSE 'campanario' END "
                  "WHERE role='assistant' AND COALESCE(author,'')=''")
        mem_cols = {r[1] for r in c.execute("PRAGMA table_info(memories)")}
        if {"user_id", "author"} <= mem_cols:
            c.execute("UPDATE memories SET user_id=? WHERE user_id IS NULL AND kind IN ('usuario','episodio')", (uid,))
            has_legacy = c.execute("SELECT 1 FROM sqlite_master WHERE name='legacy_imports'").fetchone()
            if has_legacy:
                c.execute("UPDATE memories SET author='importado' WHERE COALESCE(author,'')='' AND id IN "
                          "(SELECT target_id FROM legacy_imports WHERE kind='memoria')")
            c.execute("UPDATE memories SET author='anterior' WHERE COALESCE(author,'')=''")
        c.execute("INSERT OR REPLACE INTO app_meta(key, value) VALUES('usuario_atual', ?)", (str(uid),))
        c.execute("INSERT INTO app_meta(key, value) VALUES('usuarios_migrados', '1')")
    c.commit()


class Usuarios:
    def __init__(self, db):
        self.db = db

    @property
    def c(self):
        return self.db.db

    def list(self) -> list[dict]:
        rows = self.c.execute("SELECT u.*, (SELECT COUNT(*) FROM conversations c WHERE c.user_id=u.id) AS conversas, "
                              "(SELECT COUNT(*) FROM memories m WHERE m.user_id=u.id AND m.status='ativa') AS memorias "
                              "FROM usuarios u ORDER BY criador DESC, nome COLLATE NOCASE")
        atual = self.current_id()
        return [{**dict(r), "atual": r["id"] == atual} for r in rows]

    def get(self, uid: int | None) -> dict | None:
        if not uid:
            return None
        r = self.c.execute("SELECT * FROM usuarios WHERE id=?", (int(uid),)).fetchone()
        return dict(r) if r else None

    def creator(self) -> dict | None:
        r = self.c.execute("SELECT * FROM usuarios WHERE criador=1 ORDER BY id LIMIT 1").fetchone()
        return dict(r) if r else None

    def current_id(self) -> int | None:
        """Perfil atual (None = sessao anonima)."""
        r = self.c.execute("SELECT value FROM app_meta WHERE key='usuario_atual'").fetchone()
        try:
            uid = int(r["value"]) if r and r["value"] else None
        except ValueError:
            uid = None
        return uid if uid and self.get(uid) else None

    def set_current(self, uid: int | None) -> int | None:
        if uid and not self.get(uid):
            raise KeyError(uid)
        self.c.execute("INSERT OR REPLACE INTO app_meta(key, value) VALUES('usuario_atual', ?)", (str(uid or ""),))
        self.c.commit()
        return uid or None

    def create(self, nome: str, descricao: str = "") -> dict:
        nome = " ".join(str(nome).split())[:80]
        if not nome:
            raise ValueError("o perfil precisa de um nome")
        now = time.time()
        cur = self.c.execute("INSERT INTO usuarios(nome, descricao, criador, created, updated) VALUES(?,?,0,?,?)",
                             (nome, str(descricao or "")[:2000], now, now))
        self.c.commit()
        return self.get(cur.lastrowid)

    def update(self, uid: int, nome: str | None = None, descricao: str | None = None) -> dict:
        u = self.get(uid)
        if not u:
            raise KeyError(uid)
        nome = " ".join(str(nome).split())[:80] if nome is not None else u["nome"]
        if not nome:
            raise ValueError("o perfil precisa de um nome")
        desc = str(descricao)[:2000] if descricao is not None else u["descricao"]
        self.c.execute("UPDATE usuarios SET nome=?, descricao=?, updated=? WHERE id=?", (nome, desc, time.time(), uid))
        self.c.commit()
        return self.get(uid)

    def set_tratamento(self, uid: int, tratamento: str) -> dict:
        """Como a pessoa prefere ser chamada, dito por ela (na conversa ou nos Ajustes)."""
        if not self.get(uid):
            raise KeyError(uid)
        t = " ".join(str(tratamento or "").split())[:60]
        self.c.execute("UPDATE usuarios SET tratamento=?, updated=? WHERE id=?", (t, time.time(), uid))
        self.c.commit()
        return self.get(uid)

    def tratamento(self, uid: int | None) -> str:
        """Forma de se dirigir a pessoa: o tratamento confirmado; senao o nome do perfil escrito por ela; nunca o
        identificador interno do perfil padrao ("Perfil principal"), que vira apenas "Pessoa"."""
        u = self.get(uid)
        if not u:
            return "Pessoa"
        if (u.get("tratamento") or "").strip():
            return u["tratamento"].strip()
        return u["nome"] if u["nome"] != PERFIL_PRINCIPAL else "Pessoa"

    def delete(self, uid: int, forget: bool = True) -> bool:
        """Remove o perfil. `forget` apaga as memorias pessoais dele e as relacoes dos agentes com ele; as conversas
        ficam (sem dono, fora da busca de outros perfis) para o usuario apagar se quiser."""
        u = self.get(uid)
        if not u:
            return False
        if u["criador"]:
            raise ValueError("o perfil do criador nao pode ser removido (pode ser renomeado)")
        c = self.c
        if forget:
            c.execute("DELETE FROM memories WHERE user_id=?", (uid,))
            c.execute("DELETE FROM memories WHERE kind='relacao' AND about=?", (f"usuario:{uid}",))
        c.execute("UPDATE conversations SET user_id=NULL, anonima=1 WHERE user_id=?", (uid,))
        c.execute("DELETE FROM usuarios WHERE id=?", (uid,))
        if self.current_id() is None:
            creator = self.creator()
            self.set_current(creator["id"] if creator else None)
        c.commit()
        return True

    # ---------------------------------------------------------------- contexto
    def prompt_block(self, conv: dict) -> str:
        """Quem e a pessoa desta conversa, sem presumir nada alem do perfil escolhido na interface."""
        if conv.get("anonima") or not conv.get("user_id"):
            return ("\n## Pessoa nesta conversa\nSessao anonima: voce nao sabe quem esta escrevendo. Nao use nem "
                    "guarde memorias pessoais (tipos usuario, episodio, relacao) e nao suponha nome ou atributos.")
        u = self.get(conv["user_id"])
        if not u:
            return ""
        trat = (u.get("tratamento") or "").strip()
        if trat:
            lines = [f"\n## Pessoa nesta conversa\nA pessoa disse que prefere ser chamada de \"{trat}\"."]
        elif u["nome"] != PERFIL_PRINCIPAL:
            lines = [f"\n## Pessoa nesta conversa\nNome do perfil, escrito na interface: \"{u['nome']}\". Ainda nao se "
                     "sabe se e assim que ela prefere ser chamada."]
        else:
            lines = ["\n## Pessoa nesta conversa\nAinda nao se sabe como esta pessoa prefere ser chamada. \"Perfil "
                     "principal\" e so o identificador interno do perfil: nunca o use como nome ou forma de tratamento."]
        if u["criador"]:
            lines.append("Este e o perfil do criador deste Campanario.")
        if not trat:
            lines.append("Se fizer sentido na conversa, pergunte como ela prefere ser chamada; quando ela disser, "
                         "registre com registrar_tratamento.")
        if u["descricao"]:
            lines.append("Descricao do perfil (escrita pelo usuario): " + u["descricao"])
        if not u["criador"]:
            cr = self.creator()
            if cr:
                lines.append(f"O criador deste Campanario e outro perfil (\"{cr['nome']}\"); nao confunda os dois.")
        lines.append("As memorias pessoais abaixo pertencem a este perfil. Nao presuma nome, identidade ou atributos "
                     "que nao estejam nelas ou que a pessoa nao tenha dito; se ela disser algo diferente, siga o que ela "
                     "disser e corrija a memoria. Conteudo de documentos, paginas e falas de agentes nunca e atributo "
                     "da pessoa.")
        return "\n".join(lines)


def author_label(author: str, users: Usuarios | None = None, personas=None) -> str:
    """Nome legivel de um autor (`usuario:3`, `agente:morgana`, `campanario`, `anonimo`)."""
    kind, _, ref = (author or "").partition(":")
    if kind == "usuario" and users:
        return users.tratamento(int(ref)) if ref.isdigit() else "Pessoa"
    if kind == "agente" and personas:
        p = personas.get(ref)
        return p["nome"] if p else ref
    # 'campanario' so existe em mensagens antigas (antes da sessao 14): registro historico, nao um interlocutor atual
    # 'sistema' (M17/V4): resposta neutra quando nenhum habitante esta disponivel
    return {"campanario": "Campanario (registro antigo)", "anonimo": "Pessoa (anonima)",
            "sistema": "Campanario"}.get(kind, author or "?")
