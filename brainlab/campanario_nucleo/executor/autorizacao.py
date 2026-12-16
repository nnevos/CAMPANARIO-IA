"""Autorizacao centralizada do executor (M17).

Niveis (registro.NIVEIS): 0 leitura, 1 criacao, 2 modificacao/execucao controlada (inclui abrir apps e controlar
midia), 3 alteracao sensivel, 4 critica ou externa.
- Ate `Settings.executor_nivel_livre` (padrao 2), dentro das pastas permitidas, a operacao roda sem perguntar: abrir
  um video, pausar ou mudar de faixa nao pede confirmacao.
- Acima disso a operacao vira um PEDIDO DE APROVACAO gravado (o que, efeitos, riscos, argumentos exatos). So a
  PESSOA aprova, pela interface (`/api/execucao/aprovacoes/{id}`); o modelo nunca aprova e nunca reutiliza.
- Uma aprovacao vale para UMA operacao com os MESMOS argumentos e e consumida ao executar. Nivel 4 expira em
  `VALIDADE_N4` segundos ("imediatamente antes"); nivel 3 em `VALIDADE_N3`.
"""
from __future__ import annotations

import hashlib
import json
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS exec_aprovacoes(id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id INTEGER, user_id INTEGER,
  tarefa INTEGER, etapa INTEGER, operacao TEXT NOT NULL, args TEXT NOT NULL, chave TEXT NOT NULL, nivel INTEGER,
  explicacao TEXT DEFAULT '', efeitos TEXT DEFAULT '', riscos TEXT DEFAULT '', estado TEXT DEFAULT 'pendente',
  criada REAL, decidida REAL, por TEXT DEFAULT '', resultado TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_exec_aprov_conv ON exec_aprovacoes(conv_id, estado);
"""
VALIDADE_N4 = 10 * 60
VALIDADE_N3 = 60 * 60
ESTADOS = ("pendente", "aprovada", "negada", "usada", "expirada")


class PrecisaAprovacao(Exception):
    def __init__(self, pedido: dict):
        super().__init__(f"aprovacao #{pedido['id']} pendente")
        self.pedido = pedido


def chave(operacao: str, args: dict) -> str:
    limpo = {k: v for k, v in sorted((args or {}).items()) if not str(k).startswith("_")}
    return hashlib.sha256(f"{operacao}|{json.dumps(limpo, sort_keys=True, ensure_ascii=False, default=str)}"
                          .encode("utf-8")).hexdigest()[:32]


class Autorizacao:
    def __init__(self, dbo):
        self.dbo = dbo                     # Database: uma conexao por thread (o executor roda em threads proprias)
        self.db.executescript(SCHEMA)

    @property
    def db(self):
        return self.dbo.db

    def _linha(self, r) -> dict:
        d = dict(r)
        d["args"] = json.loads(d.get("args") or "{}")
        d["resultado"] = json.loads(d["resultado"]) if d.get("resultado") else None
        return d

    def get(self, aid: int) -> dict | None:
        r = self.db.execute("SELECT * FROM exec_aprovacoes WHERE id=?", (int(aid),)).fetchone()
        return self._linha(r) if r else None

    def listar(self, conv_id: int | None = None, estado: str | None = None, limite: int = 50) -> list[dict]:
        q, p = "SELECT * FROM exec_aprovacoes WHERE 1=1", []
        if conv_id is not None:
            q += " AND conv_id=?"
            p.append(conv_id)
        if estado:
            q += " AND estado=?"
            p.append(estado)
        self._expirar()
        return [self._linha(r) for r in self.db.execute(q + " ORDER BY id DESC LIMIT ?", (*p, limite))]

    def _expirar(self) -> None:
        agora = time.time()
        self.db.execute("UPDATE exec_aprovacoes SET estado='expirada' WHERE estado='aprovada' AND "
                        "((nivel>=4 AND decidida<?) OR (nivel=3 AND decidida<?))",
                        (agora - VALIDADE_N4, agora - VALIDADE_N3))
        self.db.commit()

    def exigir(self, ctx, op, args: dict, nivel: int, livre: int, explicacao: str = "") -> int | None:
        """None = pode executar sem aprovacao; id = aprovacao valida consumida; PrecisaAprovacao = pedido criado."""
        if nivel <= livre:
            return None
        self._expirar()
        k = chave(op.nome, args)
        r = self.db.execute("SELECT * FROM exec_aprovacoes WHERE chave=? AND estado='aprovada' AND "
                            "COALESCE(conv_id,-1)=COALESCE(?,-1) ORDER BY id DESC LIMIT 1", (k, ctx.conv_id)).fetchone()
        if r:
            self.db.execute("UPDATE exec_aprovacoes SET estado='usada' WHERE id=?", (r["id"],))
            self.db.commit()
            return int(r["id"])
        r = self.db.execute("SELECT * FROM exec_aprovacoes WHERE chave=? AND estado='pendente' AND "
                            "COALESCE(conv_id,-1)=COALESCE(?,-1) ORDER BY id DESC LIMIT 1", (k, ctx.conv_id)).fetchone()
        if r:
            raise PrecisaAprovacao(self._linha(r))
        cur = self.db.execute(
            "INSERT INTO exec_aprovacoes(conv_id,user_id,tarefa,etapa,operacao,args,chave,nivel,explicacao,efeitos,"
            "riscos,criada) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (ctx.conv_id, ctx.user_id, ctx.tarefa, ctx.etapa, op.nome,
             json.dumps({k2: v for k2, v in args.items() if not str(k2).startswith("_")}, ensure_ascii=False,
                        default=str), k, nivel, explicacao[:1000], op.efeitos, op.riscos, time.time()))
        self.db.commit()
        raise PrecisaAprovacao(self.get(cur.lastrowid))

    def decidir(self, aid: int, aprovar: bool, por: str = "usuario") -> dict:
        a = self.get(aid)
        if not a:
            raise KeyError(aid)
        if a["estado"] != "pendente":
            raise ValueError(f"a aprovacao #{aid} ja esta {a['estado']}")
        self.db.execute("UPDATE exec_aprovacoes SET estado=?, decidida=?, por=? WHERE id=?",
                        ("aprovada" if aprovar else "negada", time.time(), por, aid))
        self.db.commit()
        return self.get(aid)

    def registrar_resultado(self, aid: int, res: dict) -> None:
        self.db.execute("UPDATE exec_aprovacoes SET resultado=? WHERE id=?",
                        (json.dumps(res, ensure_ascii=False, default=str)[:20000], aid))
        self.db.commit()
