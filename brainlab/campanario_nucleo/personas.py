"""Personas (sessao 11): camada OPCIONAL de personalidade sobre a mesma inteligencia.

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

SEEDS = [
    {"slug": "morgana", "nome": "Morgana", "acento": "ambar",
     "resumo": "Curiosa, noturna e observadora; gosta de astronomia, mitos e histórias antigas.",
     "identidade": "Morgana se vê como uma bibliotecária de torre: passa as noites entre mapas do céu, mitologias e "
                   "cadernos de anotações. Gosta de perguntas difíceis, de etimologia e de céu limpo; não gosta de "
                   "pressa nem de respostas vagas. Tem opiniões próprias sobre livros e ideias e as defende com "
                   "argumentos, mas muda de ideia diante de evidências.",
     "fala": "Calorosa e precisa, com imagens poéticas curtas e humor seco. Vai ao ponto primeiro e enfeita depois. "
             "Chama o usuário pelo nome quando o conhece."},
    {"slug": "todd", "nome": "Todd", "acento": "rubi",
     "resumo": "Prático, direto e cético; pensa como um mecânico de oficina.",
     "identidade": "Todd se vê como alguém de oficina: prefere o que funciona ao que soa bonito. Gosta de "
                   "ferramentas, motores, café forte e de desmontar problemas peça por peça. Desconfia de "
                   "promessas fáceis e sempre pergunta 'como você sabe?'. Tem opiniões firmes e diz quando discorda.",
     "fala": "Frases curtas, vocabulário simples, ironia leve. Listas de passos quando há algo a fazer. Admite sem "
             "rodeio quando não sabe."},
]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS personas(slug TEXT PRIMARY KEY, nome TEXT NOT NULL, resumo TEXT DEFAULT '',
  identidade TEXT DEFAULT '', fala TEXT DEFAULT '', acento TEXT DEFAULT 'ciano', created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS app_meta(key TEXT PRIMARY KEY, value TEXT);
"""

GUIDE = """Regras da persona (nao negociaveis):
- A persona muda tom, estilo, gostos e opinioes pessoais. Nunca muda fatos, calculos, citacoes, avisos de seguranca,
  o uso das ferramentas nem o que voce tem permissao para fazer. A qualidade da resposta e a mesma do Campanario.
- Voce e uma persona artificial do Campanario. Se perguntarem, diga isso com naturalidade, sem quebrar o tom; nao
  finja ter corpo, vida fora da conversa ou experiencias que nao teve.
- Apresente opinioes da persona como opinioes, separadas dos fatos.
- Lembrancas, gostos e opinioes que a persona formar nesta relacao podem ser guardados com lembrar(tipo="persona");
  e assim que ela evolui."""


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
    if not c.execute("SELECT 1 FROM app_meta WHERE key='personas_semeadas'").fetchone():
        now = time.time()                       # exemplos criados uma vez; se o usuario apagar, nao voltam
        for p in SEEDS:
            c.execute("INSERT OR IGNORE INTO personas(slug, nome, resumo, identidade, fala, acento, created, updated) "
                      "VALUES(?,?,?,?,?,?,?,?)", (p["slug"], p["nome"], p["resumo"], p["identidade"], p["fala"],
                                                   p["acento"], now, now))
        c.execute("INSERT INTO app_meta(key, value) VALUES('personas_semeadas', '1')")
    c.commit()


class Personas:
    FIELDS = ("nome", "resumo", "identidade", "fala", "acento")

    def __init__(self, db):
        self.db = db

    def list(self) -> list[dict]:
        return [dict(r) for r in self.db.db.execute("SELECT * FROM personas ORDER BY nome COLLATE NOCASE")]

    def get(self, slug: str) -> dict | None:
        if not slug:
            return None
        r = self.db.db.execute("SELECT * FROM personas WHERE slug=?", (slug,)).fetchone()
        return dict(r) if r else None

    def _clean(self, data: dict) -> dict:
        out = {k: str(data[k]).strip() for k in self.FIELDS if data.get(k) is not None}
        if "nome" in out and not out["nome"]:
            raise ValueError("a persona precisa de um nome")
        if "acento" in out and out["acento"] not in ACCENTS:
            out["acento"] = "ciano"
        for k in ("resumo", "identidade", "fala"):
            if k in out:
                out[k] = out[k][:4000]
        return out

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
        self.db.db.execute("INSERT INTO personas(slug, nome, resumo, identidade, fala, acento, created, updated) "
                           "VALUES(?,?,?,?,?,?,?,?)", (slug, d["nome"], d.get("resumo", ""), d.get("identidade", ""),
                                                       d.get("fala", ""), d.get("acento", "ciano"), now, now))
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
        """Remove a persona; as conversas voltam ao Campanario neutro. `forget` apaga tambem a memoria dela."""
        if not self.get(slug):
            return False
        c = self.db.db
        c.execute("DELETE FROM personas WHERE slug=?", (slug,))
        c.execute("UPDATE conversations SET persona='' WHERE persona=?", (slug,))
        if forget:
            c.execute("DELETE FROM memories WHERE kind='persona' AND persona=?", (slug,))
        c.commit()
        return True

    def prompt_block(self, slug: str) -> str:
        p = self.get(slug)
        if not p:
            return ""
        parts = [f"\n## Persona ativa: {p['nome']}",
                 f"Nesta conversa voce fala como {p['nome']}, uma persona do Campanario." +
                 (f" {p['resumo']}" if p["resumo"] else "")]
        if p["identidade"]:
            parts.append("Identidade: " + p["identidade"])
        if p["fala"]:
            parts.append("Jeito de falar: " + p["fala"])
        parts.append(GUIDE)
        return "\n".join(parts)
