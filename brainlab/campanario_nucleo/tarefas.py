"""Tarefas (sessao 15): um unico sistema de tarefas no mesmo SQLite das conversas, usado pela interface, pelas
rotinas e pelos agentes (ferramentas).

Estados distintos: aberta, em_andamento, aguardando, revisao (um agente diz que terminou e espera a confirmacao da
pessoa), concluida (so a pessoa conclui, ou um agente quando a pessoa pediu explicitamente na interface), cancelada.
Uma tarefa nunca vira concluida so porque um agente disse: o agente pode no maximo pedir revisao, com a evidencia.
Prioridade: baixa, normal, alta, urgente. Prazo em data local (AAAA-MM-DD). Subtarefas por `pai`. Projeto livre.
Delegacao: `responsavel` = '' (a pessoa) ou 'agente:slug'.
"""
from __future__ import annotations

import datetime as dt
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS tarefas(id INTEGER PRIMARY KEY AUTOINCREMENT, titulo TEXT NOT NULL, descricao TEXT DEFAULT '',
  projeto TEXT DEFAULT '', prioridade TEXT DEFAULT 'normal', prazo TEXT DEFAULT '', estado TEXT DEFAULT 'aberta',
  pai INTEGER, responsavel TEXT DEFAULT '', user_id INTEGER, origem TEXT DEFAULT '', evidencia TEXT DEFAULT '',
  criada REAL, atualizada REAL, concluida_em REAL, concluida_por TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS tarefas_historico(id INTEGER PRIMARY KEY AUTOINCREMENT, tarefa INTEGER, quando REAL,
  autor TEXT, mudanca TEXT);
"""
ESTADOS = ("aberta", "em_andamento", "aguardando", "revisao", "concluida", "cancelada")
PRIORIDADES = ("baixa", "normal", "alta", "urgente")
_ORD = {"urgente": 0, "alta": 1, "normal": 2, "baixa": 3}


def migrate(c) -> None:
    c.executescript(SCHEMA)
    c.commit()


class Tarefas:
    def __init__(self, db):
        self.dbo = db
        migrate(db.db)

    @property
    def c(self):
        return self.dbo.db

    def _log(self, tid: int, autor: str, mudanca: str) -> None:
        self.c.execute("INSERT INTO tarefas_historico(tarefa, quando, autor, mudanca) VALUES(?,?,?,?)",
                       (tid, time.time(), autor or "usuario", mudanca[:500]))

    def get(self, tid: int) -> dict | None:
        r = self.c.execute("SELECT * FROM tarefas WHERE id=?", (tid,)).fetchone()
        return dict(r) if r else None

    def criar(self, titulo: str, autor: str = "usuario", **campos) -> dict:
        titulo = " ".join(str(titulo or "").split())[:300]
        if not titulo:
            raise ValueError("a tarefa precisa de um titulo")
        v = self._validar(campos)
        if v.get("estado") == "concluida" and autor != "usuario":
            v["estado"] = "revisao"
        now = time.time()
        cur = self.c.execute(
            "INSERT INTO tarefas(titulo, descricao, projeto, prioridade, prazo, estado, pai, responsavel, user_id, origem, "
            "criada, atualizada) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (titulo, v.get("descricao", ""), v.get("projeto", ""), v.get("prioridade", "normal"), v.get("prazo", ""),
             v.get("estado", "aberta"), v.get("pai"), v.get("responsavel", ""), campos.get("user_id"),
             campos.get("origem") or autor, now, now))
        self._log(cur.lastrowid, autor, "criada")
        self.c.commit()
        return self.get(cur.lastrowid)

    def _validar(self, campos: dict) -> dict:
        v = {}
        for k in ("descricao", "projeto", "responsavel", "evidencia"):
            if campos.get(k) is not None:
                v[k] = str(campos[k]).strip()[:4000 if k in ("descricao", "evidencia") else 120]
        if campos.get("prioridade") is not None:
            if campos["prioridade"] not in PRIORIDADES:
                raise ValueError(f"prioridade invalida (use {', '.join(PRIORIDADES)})")
            v["prioridade"] = campos["prioridade"]
        if campos.get("estado") is not None:
            if campos["estado"] not in ESTADOS:
                raise ValueError(f"estado invalido (use {', '.join(ESTADOS)})")
            v["estado"] = campos["estado"]
        if campos.get("prazo") is not None:
            p = str(campos["prazo"]).strip()[:10]
            if p:
                try:
                    dt.date.fromisoformat(p)
                except ValueError:
                    raise ValueError("prazo deve ser uma data AAAA-MM-DD") from None
            v["prazo"] = p
        if campos.get("pai") not in (None, ""):
            pai = int(campos["pai"])
            if not self.get(pai):
                raise ValueError(f"tarefa-mae {pai} nao existe")
            v["pai"] = pai
        return v

    def atualizar(self, tid: int, autor: str = "usuario", **campos) -> dict:
        t = self.get(tid)
        if not t:
            raise KeyError(tid)
        if campos.get("titulo") is not None:
            titulo = " ".join(str(campos["titulo"]).split())[:300]
            if not titulo:
                raise ValueError("titulo vazio")
            campos["titulo_ok"] = titulo
        v = self._validar(campos)
        if v.get("pai") == tid:
            raise ValueError("uma tarefa nao pode ser subtarefa de si mesma")
        if v.get("estado") == "concluida" and autor != "usuario":
            v["estado"] = "revisao"               # o agente pede revisao; quem conclui e a pessoa
        if campos.get("titulo_ok"):
            v["titulo"] = campos["titulo_ok"]
        if not v:
            return t
        now = time.time()
        sets = ", ".join(f"{k}=?" for k in v) + ", atualizada=?"
        args = list(v.values()) + [now]
        if v.get("estado") == "concluida":
            sets += ", concluida_em=?, concluida_por=?"
            args += [now, autor]
        elif "estado" in v:
            sets += ", concluida_em=NULL, concluida_por=''"
        self.c.execute(f"UPDATE tarefas SET {sets} WHERE id=?", args + [tid])
        self._log(tid, autor, ", ".join(f"{k}: {str(x)[:80]}" for k, x in v.items()))
        self.c.commit()
        return self.get(tid)

    def apagar(self, tid: int) -> bool:
        ids = [tid] + [r[0] for r in self.c.execute("SELECT id FROM tarefas WHERE pai=?", (tid,))]
        for i in ids:
            self.c.execute("DELETE FROM tarefas WHERE id=?", (i,))
            self.c.execute("DELETE FROM tarefas_historico WHERE tarefa=?", (i,))
        self.c.commit()
        return bool(ids)

    def historico(self, tid: int) -> list[dict]:
        return [dict(r) for r in self.c.execute("SELECT * FROM tarefas_historico WHERE tarefa=? ORDER BY id", (tid,))]

    def listar(self, user_id: int | None = None, hoje: str | None = None, incluir_fechadas: bool = True) -> list[dict]:
        """Todas, com `grupo`: atrasada, hoje, futura, sem_prazo, revisao, concluida, cancelada."""
        hoje = hoje or dt.date.today().isoformat()
        sql, args = "SELECT * FROM tarefas", []
        if user_id is not None:
            sql += " WHERE user_id IS NULL OR user_id=?"
            args.append(user_id)
        out = []
        for r in self.c.execute(sql, args):
            t = dict(r)
            e = t["estado"]
            if e in ("concluida", "cancelada", "revisao"):
                t["grupo"] = e
            elif not t["prazo"]:
                t["grupo"] = "sem_prazo"
            else:
                t["grupo"] = "atrasada" if t["prazo"] < hoje else "hoje" if t["prazo"] == hoje else "futura"
            if incluir_fechadas or e not in ("concluida", "cancelada"):
                out.append(t)
        out.sort(key=lambda t: (t["prazo"] or "9999", _ORD.get(t["prioridade"], 2), t["id"]))
        return out

    def resumo(self, user_id: int | None = None, hoje: str | None = None) -> str:
        """Texto para rotinas e agentes: so o que esta aberto, por grupo, com prazos reais."""
        ts = [t for t in self.listar(user_id, hoje, incluir_fechadas=False)]
        if not ts:
            return "Nenhuma tarefa aberta registrada."
        nomes = {"atrasada": "Atrasadas", "hoje": "Para hoje", "revisao": "Aguardando sua confirmacao",
                 "futura": "Proximas", "sem_prazo": "Sem prazo"}
        linhas = []
        for g, rot in nomes.items():
            sel = [t for t in ts if t["grupo"] == g]
            if sel:
                linhas.append(f"{rot}:")
                linhas += [f"- [t{t['id']}] {t['titulo']}" + (f" (prazo {t['prazo']})" if t["prazo"] else "")
                           + (f" [{t['prioridade']}]" if t["prioridade"] != "normal" else "")
                           + (f" — projeto {t['projeto']}" if t["projeto"] else "")
                           + (f" — com {t['responsavel'].split(':', 1)[-1]}" if t["responsavel"] else "")
                           + f" ({t['estado']})" for t in sel[:15]]
        return "\n".join(linhas)

    def importar_legado(self, itens: list[dict], user_id: int | None = None) -> int:
        """Traz tarefas da ferramenta antiga (records kind='tasks'), uma vez, preservando titulo, estado e datas."""
        n = 0
        mapa = {"todo": "aberta", "doing": "em_andamento", "done": "concluida", "cancelled": "cancelada"}
        for it in itens:
            origem = f"legado:{it.get('id')}"
            if self.c.execute("SELECT 1 FROM tarefas WHERE origem=?", (origem,)).fetchone():
                continue
            titulo = str(it.get("title") or "").strip()
            if not titulo:
                continue
            prazo = str(it.get("due") or it.get("deadline") or "")[:10]
            try:
                dt.date.fromisoformat(prazo)
            except ValueError:
                prazo = ""
            pri = {"low": "baixa", "high": "alta", "urgent": "urgente"}.get(str(it.get("priority", "")).lower(), "normal")
            now = time.time()
            cur = self.c.execute(
                "INSERT INTO tarefas(titulo, descricao, prioridade, prazo, estado, user_id, origem, criada, atualizada) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (titulo[:300], str(it.get("description") or it.get("notes") or "")[:4000], pri, prazo,
                 mapa.get(it.get("status", "todo"), "aberta"), user_id, origem, now, now))
            self._log(cur.lastrowid, "importacao", "importada da ferramenta de tarefas anterior")
            n += 1
        self.c.commit()
        return n
