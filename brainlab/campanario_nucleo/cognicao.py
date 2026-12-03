"""Estruturas cognitivas persistentes (macrossessao 16): projetos, conhecimento relacional, planos e investigacoes.

Tudo no mesmo SQLite das conversas. Nada aqui pensa no lugar do modelo: sao memorias de trabalho estruturadas que o
modelo le e escreve por ferramentas (um unico laco, ARCHITECTURE_REVIEW §13/§22), e calculos deterministicos que o
modelo nao deveria fazer de cabeca (dependencias, caminhos, cronologia, independencia de fontes).

- Projetos: cabecalho + ITENS tipados (objetivo, requisito, restricao, decisao, regra, estilo, referencia, arquivo,
  envolvido, dependencia, pendencia, ideia, proximo_passo, descoberta, descartado, nota). Item nunca e sobrescrito:
  revisar cria uma versao nova e marca a anterior como substituida (historico preservado). Serve a projetos de software,
  obras criativas e objetivos pessoais. Tarefas, planos, conversas e relacoes se ligam pelo projeto.
- Relacoes: (sujeito, relacao, objeto) com natureza declarada|extraida|inferida, fonte e evidencia, data do fato,
  contexto (obra, versao, projeto: separa ficcao de realidade e versoes entre si) e estado. Consultas: vizinhanca,
  caminho (BFS), cronologia com inconsistencias, possiveis conflitos.
- Planos: objetivo, etapas hierarquicas (pai) com dependencias e criterio de conclusao, revisoes com motivo.
  Estados: sugerido -> aprovado (SO a pessoa, pela interface/API) -> em_execucao -> concluido | interrompido.
  Etapa ligada a uma tarefa tem o estado da tarefa (a Execucao manda; planejar nao e executar).
- Investigacoes: pergunta, hipoteses com estado, evidencias (fonte, data, primaria/secundaria, origem original,
  posicao a favor/contra), cronologia, conclusao com limitacoes. `avaliar` conta fontes INDEPENDENTES (mesma origem
  ou mesmo dominio contam uma vez) e aponta lacunas; nao decide a verdade.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from collections import deque
from urllib.parse import urlparse

SCHEMA = """
CREATE TABLE IF NOT EXISTS projetos(id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, descricao TEXT DEFAULT '',
  estado TEXT DEFAULT 'ativo', user_id INTEGER, autor TEXT DEFAULT '', criado REAL, atualizado REAL);
CREATE TABLE IF NOT EXISTS projeto_itens(id INTEGER PRIMARY KEY AUTOINCREMENT, projeto INTEGER NOT NULL, tipo TEXT,
  texto TEXT, status TEXT DEFAULT 'ativo', substitui INTEGER, motivo TEXT DEFAULT '', autor TEXT DEFAULT '',
  origem_conv INTEGER, criado REAL);
CREATE TABLE IF NOT EXISTS relacoes(id INTEGER PRIMARY KEY AUTOINCREMENT, sujeito TEXT, relacao TEXT, objeto TEXT,
  s_norm TEXT, o_norm TEXT, natureza TEXT DEFAULT 'declarada', fonte TEXT DEFAULT '', evidencia TEXT DEFAULT '',
  quando TEXT DEFAULT '', contexto TEXT DEFAULT '', status TEXT DEFAULT 'ativa', user_id INTEGER, autor TEXT DEFAULT '',
  criado REAL);
CREATE INDEX IF NOT EXISTS relacoes_s ON relacoes(s_norm);
CREATE INDEX IF NOT EXISTS relacoes_o ON relacoes(o_norm);
CREATE TABLE IF NOT EXISTS planos(id INTEGER PRIMARY KEY AUTOINCREMENT, titulo TEXT, objetivo TEXT DEFAULT '',
  criterio TEXT DEFAULT '', estado TEXT DEFAULT 'sugerido', projeto INTEGER, user_id INTEGER, autor TEXT DEFAULT '',
  aprovado_por TEXT DEFAULT '', origem_conv INTEGER, criado REAL, atualizado REAL);
CREATE TABLE IF NOT EXISTS plano_etapas(id INTEGER PRIMARY KEY AUTOINCREMENT, plano INTEGER, pai INTEGER, ordem INTEGER,
  titulo TEXT, criterio TEXT DEFAULT '', depende TEXT DEFAULT '[]', tarefa INTEGER, estado TEXT DEFAULT 'pendente',
  evidencia TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS plano_revisoes(id INTEGER PRIMARY KEY AUTOINCREMENT, plano INTEGER, quando REAL, autor TEXT,
  motivo TEXT, mudanca TEXT);
CREATE TABLE IF NOT EXISTS investigacoes(id INTEGER PRIMARY KEY AUTOINCREMENT, pergunta TEXT, estado TEXT DEFAULT 'aberta',
  escopo TEXT DEFAULT 'local', conclusao TEXT DEFAULT '', limitacoes TEXT DEFAULT '', projeto INTEGER, user_id INTEGER,
  autor TEXT DEFAULT '', origem_conv INTEGER, criado REAL, atualizado REAL);
CREATE TABLE IF NOT EXISTS inv_hipoteses(id INTEGER PRIMARY KEY AUTOINCREMENT, inv INTEGER, texto TEXT,
  estado TEXT DEFAULT 'aberta', motivo TEXT DEFAULT '', criado REAL);
CREATE TABLE IF NOT EXISTS inv_evidencias(id INTEGER PRIMARY KEY AUTOINCREMENT, inv INTEGER, texto TEXT, fonte TEXT DEFAULT '',
  url TEXT DEFAULT '', data TEXT DEFAULT '', tipo TEXT DEFAULT 'desconhecida', origem TEXT DEFAULT '', hipotese INTEGER,
  posicao TEXT DEFAULT 'neutra', criado REAL);
CREATE TABLE IF NOT EXISTS inv_eventos(id INTEGER PRIMARY KEY AUTOINCREMENT, inv INTEGER, quando TEXT, descricao TEXT,
  fonte TEXT DEFAULT '', criado REAL);
"""
PROJ_ESTADOS = ("ativo", "pausado", "concluido", "arquivado")
ITEM_TIPOS = ("objetivo", "requisito", "restricao", "decisao", "regra", "estilo", "referencia", "arquivo", "envolvido",
              "dependencia", "pendencia", "ideia", "proximo_passo", "descoberta", "descartado", "nota")
NATUREZAS = ("declarada", "extraida", "inferida")
PLANO_ESTADOS = ("sugerido", "aprovado", "em_execucao", "concluido", "interrompido")
ETAPA_ESTADOS = ("pendente", "em_andamento", "bloqueada", "concluida", "cancelada")
HIP_ESTADOS = ("aberta", "sustentada", "enfraquecida", "descartada", "confirmada")
_TAREFA_ETAPA = {"aberta": "pendente", "em_andamento": "em_andamento", "aguardando": "bloqueada",
                 "revisao": "em_andamento", "concluida": "concluida", "cancelada": "cancelada"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"\w+", s))


def _txt(s, n: int = 1000) -> str:
    return " ".join(str(s or "").split())[:n]


def migrate(c) -> None:
    c.executescript(SCHEMA)
    cols = {r[1] for r in c.execute("PRAGMA table_info(conversations)")}
    if "projeto" not in cols:
        c.execute("ALTER TABLE conversations ADD COLUMN projeto INTEGER")
    c.commit()


def _data_ord(s: str):
    """Chave de ordenacao para datas parciais (AAAA, AAAA-MM, AAAA-MM-DD, DD/MM/AAAA). None = nao interpretavel."""
    s = str(s or "").strip()
    m = re.fullmatch(r"(-?\d{1,4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?", s)
    if m:
        return (int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0))
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(-?\d{1,4})", s)
    if m:
        return (int(m.group(3)), int(m.group(2)), int(m.group(1)))
    return None


class Cognicao:
    def __init__(self, db):
        self.dbo = db
        migrate(db.db)

    @property
    def c(self):
        return self.dbo.db

    # ================================================================== projetos
    def projeto(self, ref, user_id: int | None = None) -> dict | None:
        """Por id ou nome (sem acento/caixa). Projetos com dono so aparecem para o mesmo perfil."""
        rows = [dict(r) for r in self.c.execute("SELECT * FROM projetos ORDER BY id")]
        rows = [p for p in rows if p["user_id"] in (None, user_id)]
        if str(ref).isdigit():
            return next((p for p in rows if p["id"] == int(ref)), None)
        n = norm(ref)
        return next((p for p in rows if norm(p["nome"]) == n), None) or \
            next((p for p in rows if n and n in norm(p["nome"])), None)

    def projetos(self, user_id: int | None = None, todos: bool = False) -> list[dict]:
        rows = [dict(r) for r in self.c.execute("SELECT * FROM projetos ORDER BY atualizado DESC")]
        return [p for p in rows if todos or p["user_id"] in (None, user_id)]

    def criar_projeto(self, nome: str, descricao: str = "", user_id: int | None = None, autor: str = "") -> dict:
        nome = _txt(nome, 120)
        if not nome:
            raise ValueError("o projeto precisa de um nome")
        if self.projeto(nome, user_id) and norm(self.projeto(nome, user_id)["nome"]) == norm(nome):
            raise ValueError(f"ja existe um projeto chamado {nome}")
        now = time.time()
        cur = self.c.execute("INSERT INTO projetos(nome, descricao, user_id, autor, criado, atualizado) VALUES(?,?,?,?,?,?)",
                             (nome, _txt(descricao, 2000), user_id, autor, now, now))
        self.c.commit()
        return self.projeto(cur.lastrowid, user_id)

    def atualizar_projeto(self, pid: int, autor: str = "", **campos) -> dict:
        sets = {}
        if campos.get("estado") is not None:
            if campos["estado"] not in PROJ_ESTADOS:
                raise ValueError(f"estado invalido; use {', '.join(PROJ_ESTADOS)}")
            sets["estado"] = campos["estado"]
        if campos.get("descricao") is not None:
            sets["descricao"] = _txt(campos["descricao"], 2000)
        if campos.get("nome"):
            sets["nome"] = _txt(campos["nome"], 120)
        if sets:
            sets["atualizado"] = time.time()
            self.c.execute(f"UPDATE projetos SET {', '.join(k + '=?' for k in sets)} WHERE id=?", (*sets.values(), pid))
            self.c.commit()
        return dict(self.c.execute("SELECT * FROM projetos WHERE id=?", (pid,)).fetchone())

    def item(self, pid: int, tipo: str, texto: str, autor: str = "", conv: int | None = None,
             substitui: int | None = None, motivo: str = "") -> dict:
        tipo = tipo if tipo in ITEM_TIPOS else "nota"
        texto = _txt(texto, 1500)
        if not texto:
            raise ValueError("item vazio")
        now = time.time()
        if substitui:
            old = self.c.execute("SELECT * FROM projeto_itens WHERE id=? AND projeto=?", (substitui, pid)).fetchone()
            if not old or old["status"] != "ativo":
                raise ValueError(f"item {substitui} nao existe neste projeto ou ja foi substituido")
            self.c.execute("UPDATE projeto_itens SET status='substituido' WHERE id=?", (substitui,))
        cur = self.c.execute("INSERT INTO projeto_itens(projeto, tipo, texto, substitui, motivo, autor, origem_conv, criado) "
                             "VALUES(?,?,?,?,?,?,?,?)", (pid, tipo, texto, substitui, _txt(motivo, 300), autor, conv, now))
        self.c.execute("UPDATE projetos SET atualizado=? WHERE id=?", (now, pid))
        self.c.commit()
        return dict(self.c.execute("SELECT * FROM projeto_itens WHERE id=?", (cur.lastrowid,)).fetchone())

    def mudar_item(self, iid: int, status: str, motivo: str = "") -> dict:
        if status not in ("ativo", "resolvido", "descartado"):
            raise ValueError("status do item: ativo, resolvido ou descartado")
        self.c.execute("UPDATE projeto_itens SET status=?, motivo=? WHERE id=?", (status, _txt(motivo, 300), iid))
        self.c.commit()
        return dict(self.c.execute("SELECT * FROM projeto_itens WHERE id=?", (iid,)).fetchone())

    def itens(self, pid: int, todos: bool = False) -> list[dict]:
        sql = "SELECT * FROM projeto_itens WHERE projeto=?" + ("" if todos else " AND status='ativo'")
        return [dict(r) for r in self.c.execute(sql + " ORDER BY id", (pid,))]

    def historico_item(self, iid: int) -> list[dict]:
        """Cadeia completa de versoes, da mais nova para a mais antiga, a partir de qualquer versao."""
        cur = iid
        while True:
            nova = self.c.execute("SELECT id FROM projeto_itens WHERE substitui=?", (cur,)).fetchone()
            if not nova:
                break
            cur = nova["id"]
        out = []
        while cur:
            r = self.c.execute("SELECT * FROM projeto_itens WHERE id=?", (cur,)).fetchone()
            if not r:
                break
            out.append(dict(r))
            cur = r["substitui"]
        return out

    def vincular(self, conv_id: int, pid: int | None) -> None:
        self.c.execute("UPDATE conversations SET projeto=? WHERE id=?", (pid, conv_id))
        self.c.commit()

    def resumo_projeto(self, p: dict, tarefas=None, limite_chars: int = 5000) -> str:
        """Texto para o modelo: o estado do projeto montado a partir dos registros (itens, tarefas, planos,
        conversas, relacoes, investigacoes). Retomar um projeto sem a pessoa explicar tudo de novo."""
        pid = p["id"]
        its = self.itens(pid)
        subst = self.c.execute("SELECT COUNT(*) FROM projeto_itens WHERE projeto=? AND status='substituido'",
                               (pid,)).fetchone()[0]
        L = [f"Projeto [p{pid}] {p['nome']} (estado: {p['estado']}; atualizado "
             f"{time.strftime('%d/%m/%Y', time.localtime(p['atualizado']))})"]
        if p["descricao"]:
            L.append(p["descricao"])
        for t in ITEM_TIPOS:
            grupo = [i for i in its if i["tipo"] == t]
            if grupo:
                L.append(f"{t}:")
                L += [f"- [i{i['id']}] {i['texto']}" for i in grupo]
        if subst:
            L.append(f"({subst} item(ns) substituido(s) por versoes novas; historico com projetos acao=historico)")
        resolvidos = self.c.execute("SELECT tipo, texto FROM projeto_itens WHERE projeto=? AND status IN "
                                    "('resolvido','descartado') ORDER BY id DESC LIMIT 8", (pid,)).fetchall()
        if resolvidos:
            L.append("Resolvidos/descartados recentes: " + "; ".join(f"{r['tipo']}: {r['texto'][:80]}" for r in resolvidos))
        if tarefas is not None:
            ts = [t for t in tarefas.c.execute("SELECT * FROM tarefas WHERE projeto=? COLLATE NOCASE ORDER BY id",
                                               (p["nome"],))]
            if ts:
                abertas = [t for t in ts if t["estado"] not in ("concluida", "cancelada")]
                L.append(f"Tarefas: {len(ts)} ({len(abertas)} em aberto)")
                L += [f"- [t{t['id']}] {t['titulo']} ({t['estado']}{', prazo ' + t['prazo'] if t['prazo'] else ''})"
                      for t in abertas[:12]]
        for pl in self.c.execute("SELECT * FROM planos WHERE projeto=? ORDER BY id DESC LIMIT 4", (pid,)):
            pr = self.progresso(pl["id"])
            L.append(f"Plano [pl{pl['id']}] {pl['titulo']} ({pl['estado']}): {pr['concluidas']}/{pr['total']} etapas")
        for inv in self.c.execute("SELECT * FROM investigacoes WHERE projeto=? ORDER BY id DESC LIMIT 3", (pid,)):
            L.append(f"Investigacao [inv{inv['id']}] {inv['pergunta'][:120]} ({inv['estado']})")
        convs = self.c.execute("SELECT id, title, created FROM conversations WHERE projeto=? ORDER BY id DESC LIMIT 5",
                               (pid,)).fetchall()
        if convs:
            L.append("Conversas ligadas: " + "; ".join(f"[{c['id']}] {c['title']}" for c in convs))
        rels = self.relacoes_de(p["nome"], limite=10)
        if rels:
            L.append("Relacoes registradas: " + "; ".join(self._rel_txt(r) for r in rels))
        txt = "\n".join(L)
        return txt if len(txt) <= limite_chars else txt[:limite_chars] + "\n[... use projetos acao=ver para o resto]"

    # ================================================================== relacoes
    def relacionar(self, sujeito: str, relacao: str, objeto: str, natureza: str = "declarada", fonte: str = "",
                   evidencia: str = "", quando: str = "", contexto: str = "", user_id: int | None = None,
                   autor: str = "") -> dict:
        s, r, o = _txt(sujeito, 200), _txt(relacao, 80).lower(), _txt(objeto, 200)
        if not (s and r and o):
            raise ValueError("relacao precisa de sujeito, relacao e objeto")
        natureza = natureza if natureza in NATUREZAS else "declarada"
        dup = self.c.execute("SELECT * FROM relacoes WHERE s_norm=? AND relacao=? AND o_norm=? AND contexto=? AND "
                             "status='ativa'", (norm(s), r, norm(o), _txt(contexto, 120))).fetchone()
        if dup:
            return {**dict(dup), "ja_existia": True}
        cur = self.c.execute(
            "INSERT INTO relacoes(sujeito, relacao, objeto, s_norm, o_norm, natureza, fonte, evidencia, quando, contexto, "
            "user_id, autor, criado) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (s, r, o, norm(s), norm(o), natureza, _txt(fonte, 300), _txt(evidencia, 600), _txt(quando, 40),
             _txt(contexto, 120), user_id, autor, time.time()))
        self.c.commit()
        out = dict(self.c.execute("SELECT * FROM relacoes WHERE id=?", (cur.lastrowid,)).fetchone())
        out["conflitos"] = [dict(x) for x in self.c.execute(
            "SELECT * FROM relacoes WHERE s_norm=? AND relacao=? AND o_norm<>? AND contexto=? AND status='ativa'",
            (norm(s), r, norm(o), _txt(contexto, 120)))]
        return out

    def _visivel(self, r, user_id) -> bool:
        return r["user_id"] in (None, user_id)

    def relacoes_de(self, entidade: str, user_id: int | None = None, limite: int = 40, contexto: str | None = None):
        n = norm(entidade)
        rows = self.c.execute("SELECT * FROM relacoes WHERE status='ativa' AND (s_norm=? OR o_norm=?) ORDER BY id",
                              (n, n)).fetchall()
        rows = [dict(r) for r in rows if self._visivel(r, user_id)]
        if contexto is not None:
            rows = [r for r in rows if norm(r["contexto"]) == norm(contexto)]
        return rows[:limite]

    @staticmethod
    def _rel_txt(r: dict) -> str:
        extra = [x for x in (r.get("quando") and f"em {r['quando']}", r.get("contexto") and f"contexto {r['contexto']}",
                             r.get("natureza") != "declarada" and r.get("natureza"),
                             r.get("fonte") and f"fonte {r['fonte']}") if x]
        return f"[r{r['id']}] {r['sujeito']} --{r['relacao']}--> {r['objeto']}" + (f" ({'; '.join(extra)})" if extra else "")

    def caminho(self, a: str, b: str, user_id: int | None = None, max_saltos: int = 4) -> list[dict] | None:
        """Menor cadeia de relacoes ligando duas entidades (grafo nao direcionado, BFS). None = sem ligacao."""
        na, nb = norm(a), norm(b)
        if na == nb:
            return []
        prev, fila, vistos = {}, deque([(na, 0)]), {na}
        while fila:
            atual, d = fila.popleft()
            if d >= max_saltos:
                continue
            for r in self.c.execute("SELECT * FROM relacoes WHERE status='ativa' AND (s_norm=? OR o_norm=?)", (atual, atual)):
                if not self._visivel(r, user_id):
                    continue
                viz = r["o_norm"] if r["s_norm"] == atual else r["s_norm"]
                if viz in vistos:
                    continue
                vistos.add(viz)
                prev[viz] = (atual, dict(r))
                if viz == nb:
                    cad, x = [], nb
                    while x != na:
                        x, rel = prev[x][0], prev[x][1]
                        cad.append(rel)
                    return list(reversed(cad))
                fila.append((viz, d + 1))
        return None

    def cronologia_relacoes(self, entidade: str = "", contexto: str = "", user_id: int | None = None) -> dict:
        rows = [dict(r) for r in self.c.execute("SELECT * FROM relacoes WHERE status='ativa' AND quando<>'' ORDER BY id")
                if self._visivel(r, user_id)]
        if entidade:
            n = norm(entidade)
            rows = [r for r in rows if n in (r["s_norm"], r["o_norm"])]
        if contexto:
            rows = [r for r in rows if norm(r["contexto"]) == norm(contexto)]
        return _cronologia([(r["quando"], self._rel_txt(r)) for r in rows])

    def conflitos(self, user_id: int | None = None) -> list[dict]:
        """Mesmo sujeito e relacao, objetos diferentes, mesmo contexto. Pode ser legitimo (relacoes com varios
        valores, mudancas no tempo): o resultado e um aviso para revisar, nao uma correcao automatica."""
        out = []
        for g in self.c.execute("SELECT s_norm, relacao, contexto, COUNT(DISTINCT o_norm) n FROM relacoes WHERE "
                                "status='ativa' GROUP BY s_norm, relacao, contexto HAVING n > 1"):
            rows = [dict(r) for r in self.c.execute(
                "SELECT * FROM relacoes WHERE status='ativa' AND s_norm=? AND relacao=? AND contexto=?",
                (g["s_norm"], g["relacao"], g["contexto"])) if self._visivel(r, user_id)]
            if len({r["o_norm"] for r in rows}) > 1:
                out.append({"sujeito": rows[0]["sujeito"], "relacao": g["relacao"], "contexto": g["contexto"],
                            "valores": rows})
        return out

    def mudar_relacao(self, rid: int, status: str) -> dict:
        if status not in ("ativa", "substituida", "contestada", "desatualizada"):
            raise ValueError("status: ativa, substituida, contestada ou desatualizada")
        self.c.execute("UPDATE relacoes SET status=? WHERE id=?", (status, rid))
        self.c.commit()
        return dict(self.c.execute("SELECT * FROM relacoes WHERE id=?", (rid,)).fetchone())

    def apagar_relacoes_da_fonte(self, fonte: str) -> int:
        n = self.c.execute("DELETE FROM relacoes WHERE fonte=?", (fonte,)).rowcount
        self.c.commit()
        return n

    # ================================================================== planos
    def plano(self, plid: int) -> dict | None:
        r = self.c.execute("SELECT * FROM planos WHERE id=?", (plid,)).fetchone()
        return dict(r) if r else None

    def etapas(self, plid: int) -> list[dict]:
        out = []
        for r in self.c.execute("SELECT * FROM plano_etapas WHERE plano=? ORDER BY COALESCE(pai,0), ordem, id", (plid,)):
            e = dict(r)
            e["depende"] = json.loads(e["depende"] or "[]")
            if e["tarefa"]:
                t = self.c.execute("SELECT estado FROM tarefas WHERE id=?", (e["tarefa"],)).fetchone()
                if t:
                    e["estado"] = _TAREFA_ETAPA.get(t["estado"], e["estado"])
                    e["estado_da_tarefa"] = t["estado"]
            out.append(e)
        return out

    def _log_plano(self, plid: int, autor: str, motivo: str, mudanca: str) -> None:
        self.c.execute("INSERT INTO plano_revisoes(plano, quando, autor, motivo, mudanca) VALUES(?,?,?,?,?)",
                       (plid, time.time(), autor or "usuario", _txt(motivo, 400), _txt(mudanca, 600)))

    def criar_plano(self, titulo: str, objetivo: str, etapas: list, criterio: str = "", projeto: int | None = None,
                    user_id: int | None = None, autor: str = "", conv: int | None = None) -> dict:
        titulo = _txt(titulo, 200)
        if not titulo or not etapas:
            raise ValueError("o plano precisa de titulo e de pelo menos uma etapa")
        now = time.time()
        plid = self.c.execute("INSERT INTO planos(titulo, objetivo, criterio, projeto, user_id, autor, origem_conv, criado, "
                              "atualizado) VALUES(?,?,?,?,?,?,?,?,?)",
                              (titulo, _txt(objetivo, 1500), _txt(criterio, 600), projeto, user_id, autor, conv, now,
                               now)).lastrowid
        self._inserir_etapas(plid, etapas)
        self._log_plano(plid, autor, "criacao", f"{len(etapas)} etapa(s) de primeiro nivel")
        self.c.commit()
        return self.plano(plid)

    def _inserir_etapas(self, plid: int, etapas: list, pai: int | None = None) -> None:
        """etapas: [{titulo, criterio?, depende?: [numeros 1-based das etapas irmas], subetapas?: [...]}] ou strings."""
        ids = []
        for i, e in enumerate(etapas):
            e = {"titulo": e} if isinstance(e, str) else dict(e or {})
            t = _txt(e.get("titulo"), 300)
            if not t:
                continue
            eid = self.c.execute("INSERT INTO plano_etapas(plano, pai, ordem, titulo, criterio) VALUES(?,?,?,?,?)",
                                 (plid, pai, i, t, _txt(e.get("criterio"), 400))).lastrowid
            ids.append((eid, e))
        for eid, e in ids:
            dep = [ids[int(d) - 1][0] for d in (e.get("depende") or []) if str(d).isdigit() and 0 < int(d) <= len(ids)
                   and ids[int(d) - 1][0] != eid]
            if dep:
                self.c.execute("UPDATE plano_etapas SET depende=? WHERE id=?", (json.dumps(dep), eid))
            if e.get("subetapas"):
                self._inserir_etapas(plid, e["subetapas"], eid)

    def mudar_plano(self, plid: int, estado: str, autor: str, motivo: str = "") -> dict:
        p = self.plano(plid)
        if not p:
            raise ValueError(f"plano {plid} nao existe")
        if estado not in PLANO_ESTADOS:
            raise ValueError(f"estado invalido; use {', '.join(PLANO_ESTADOS)}")
        if estado == "aprovado" and autor != "usuario":
            raise ValueError("so a pessoa aprova um plano (na interface, em Tarefas > Planos). Diga a ela que o plano "
                             "esta pronto para aprovacao.")
        if estado in ("em_execucao", "concluido") and p["estado"] == "sugerido":
            raise ValueError("o plano ainda nao foi aprovado pela pessoa")
        sets = {"estado": estado, "atualizado": time.time()}
        if estado == "aprovado":
            sets["aprovado_por"] = autor
        self.c.execute(f"UPDATE planos SET {', '.join(k + '=?' for k in sets)} WHERE id=?", (*sets.values(), plid))
        self._log_plano(plid, autor, motivo or estado, f"{p['estado']} -> {estado}")
        self.c.commit()
        return self.plano(plid)

    def revisar_plano(self, plid: int, motivo: str, autor: str, adicionar: list | None = None,
                      cancelar: list | None = None, pai: int | None = None) -> dict:
        """Replanejar: adiciona/cancela etapas com MOTIVO registrado. Plano aprovado que muda de estrutura continua
        aprovado, mas a revisao fica visivel para a pessoa."""
        if not _txt(motivo):
            raise ValueError("diga o motivo da revisao")
        if not self.plano(plid):
            raise ValueError(f"plano {plid} nao existe")
        if adicionar:
            self._inserir_etapas(plid, adicionar, pai)
        for eid in cancelar or []:
            self.c.execute("UPDATE plano_etapas SET estado='cancelada' WHERE id=? AND plano=?", (int(eid), plid))
        self.c.execute("UPDATE planos SET atualizado=? WHERE id=?", (time.time(), plid))
        self._log_plano(plid, autor, motivo, f"+{len(adicionar or [])} etapa(s), -{len(cancelar or [])} cancelada(s)")
        self.c.commit()
        return self.plano(plid)

    def etapa(self, eid: int, estado: str, autor: str, evidencia: str = "") -> dict:
        r = self.c.execute("SELECT * FROM plano_etapas WHERE id=?", (eid,)).fetchone()
        if not r:
            raise ValueError(f"etapa {eid} nao existe")
        if estado not in ETAPA_ESTADOS:
            raise ValueError(f"estado invalido; use {', '.join(ETAPA_ESTADOS)}")
        if r["tarefa"]:
            raise ValueError(f"a etapa esta ligada a tarefa {r['tarefa']}: o estado vem da tarefa (use a ferramenta "
                             "tarefas). Planejar nao e executar.")
        if estado == "concluida" and autor != "usuario" and not _txt(evidencia):
            raise ValueError("para marcar uma etapa como concluida informe a evidencia (o resultado observavel)")
        self.c.execute("UPDATE plano_etapas SET estado=?, evidencia=? WHERE id=?", (estado, _txt(evidencia, 600), eid))
        self._log_plano(r["plano"], autor, evidencia or estado, f"etapa {eid}: {r['estado']} -> {estado}")
        self.c.commit()
        return dict(self.c.execute("SELECT * FROM plano_etapas WHERE id=?", (eid,)).fetchone())

    def ligar_tarefa(self, eid: int, tid: int) -> None:
        self.c.execute("UPDATE plano_etapas SET tarefa=? WHERE id=?", (tid, eid))
        self.c.commit()

    def progresso(self, plid: int) -> dict:
        es = [e for e in self.etapas(plid) if e["estado"] != "cancelada"]
        feito = {e["id"] for e in es if e["estado"] == "concluida"}
        folhas = [e for e in es if not any(x["pai"] == e["id"] for x in es)]
        prontas, bloqueadas = [], []
        for e in folhas:
            if e["estado"] in ("concluida",):
                continue
            falta = [d for d in e["depende"] if d not in feito]
            (bloqueadas if falta or e["estado"] == "bloqueada" else prontas).append({**e, "falta": falta})
        return {"total": len(folhas), "concluidas": sum(1 for e in folhas if e["estado"] == "concluida"),
                "prontas": prontas, "bloqueadas": bloqueadas}

    def resumo_plano(self, plid: int) -> str:
        p = self.plano(plid)
        if not p:
            raise ValueError(f"plano {plid} nao existe")
        es = self.etapas(plid)
        pr = self.progresso(plid)
        filhos = {}
        for e in es:
            filhos.setdefault(e["pai"], []).append(e)

        def linhas(pai, nivel):
            out = []
            for e in filhos.get(pai, []):
                dep = f" (depende de {', '.join('e' + str(d) for d in e['depende'])})" if e["depende"] else ""
                tar = f" [tarefa t{e['tarefa']}: {e.get('estado_da_tarefa')}]" if e["tarefa"] else ""
                out.append(f"{'  ' * nivel}- [e{e['id']}] {e['titulo']} — {e['estado']}{dep}{tar}"
                           + (f" | criterio: {e['criterio']}" if e["criterio"] else "")
                           + (f" | evidencia: {e['evidencia']}" if e["evidencia"] else ""))
                out += linhas(e["id"], nivel + 1)
            return out
        L = [f"Plano [pl{p['id']}] {p['titulo']} — estado: {p['estado']}"
             + (f" (aprovado por {p['aprovado_por']})" if p["aprovado_por"] else " (ainda nao aprovado pela pessoa)"
                if p["estado"] == "sugerido" else ""),
             f"Objetivo: {p['objetivo']}" if p["objetivo"] else "",
             f"Criterio de conclusao: {p['criterio']}" if p["criterio"] else "",
             f"Progresso real: {pr['concluidas']}/{pr['total']} etapas concluidas; prontas para fazer: "
             + (", ".join(f"e{e['id']}" for e in pr["prontas"]) or "nenhuma")
             + ("; bloqueadas: " + ", ".join(f"e{e['id']} (espera {', '.join('e' + str(d) for d in e['falta'])})"
                                             for e in pr["bloqueadas"]) if pr["bloqueadas"] else "")]
        L += linhas(None, 0)
        revs = self.c.execute("SELECT * FROM plano_revisoes WHERE plano=? ORDER BY id DESC LIMIT 5", (plid,)).fetchall()
        if revs:
            L.append("Revisoes recentes: " + "; ".join(f"{time.strftime('%d/%m %H:%M', time.localtime(r['quando']))} "
                                                       f"{r['autor']}: {r['mudanca']} ({r['motivo']})" for r in revs))
        return "\n".join(x for x in L if x)

    def planos(self, user_id: int | None = None, todos: bool = False) -> list[dict]:
        rows = [dict(r) for r in self.c.execute("SELECT * FROM planos ORDER BY atualizado DESC")]
        rows = [p for p in rows if todos or p["user_id"] in (None, user_id)]
        for p in rows:
            pr = self.progresso(p["id"])
            p["progresso"] = {"total": pr["total"], "concluidas": pr["concluidas"]}
        return rows

    def materializar(self, plid: int, tarefas, user_id: int | None) -> int:
        """Pessoa aprovou e pediu: cada etapa-folha sem tarefa vira uma tarefa (projeto do plano, se houver)."""
        p = self.plano(plid)
        proj = (self.c.execute("SELECT nome FROM projetos WHERE id=?", (p["projeto"],)).fetchone() or {"nome": ""})["nome"] \
            if p and p["projeto"] else ""
        n = 0
        es = self.etapas(plid)
        for e in es:
            if e["tarefa"] or e["estado"] in ("concluida", "cancelada") or any(x["pai"] == e["id"] for x in es):
                continue
            t = tarefas.criar(e["titulo"], autor="usuario", user_id=user_id, projeto=proj,
                              descricao=f"Etapa do plano {p['titulo']}" + (f". Criterio: {e['criterio']}" if e["criterio"] else ""))
            self.ligar_tarefa(e["id"], t["id"])
            n += 1
        return n

    # ================================================================== investigacoes
    def abrir_investigacao(self, pergunta: str, escopo: str = "local", projeto: int | None = None,
                           user_id: int | None = None, autor: str = "", conv: int | None = None) -> dict:
        pergunta = _txt(pergunta, 1000)
        if not pergunta:
            raise ValueError("defina a pergunta da investigacao")
        now = time.time()
        iid = self.c.execute("INSERT INTO investigacoes(pergunta, escopo, projeto, user_id, autor, origem_conv, criado, "
                             "atualizado) VALUES(?,?,?,?,?,?,?,?)",
                             (pergunta, "externa" if escopo == "externa" else "local", projeto, user_id, autor, conv, now,
                              now)).lastrowid
        self.c.commit()
        return self.investigacao(iid)

    def investigacao(self, iid: int) -> dict | None:
        r = self.c.execute("SELECT * FROM investigacoes WHERE id=?", (iid,)).fetchone()
        return dict(r) if r else None

    def investigacoes(self, user_id: int | None = None, todos: bool = False) -> list[dict]:
        rows = [dict(r) for r in self.c.execute("SELECT * FROM investigacoes ORDER BY atualizado DESC")]
        return [i for i in rows if todos or i["user_id"] in (None, user_id)]

    def _toque(self, iid: int) -> None:
        self.c.execute("UPDATE investigacoes SET atualizado=? WHERE id=?", (time.time(), iid))

    def hipotese(self, iid: int, texto: str = "", hid: int | None = None, estado: str = "", motivo: str = "") -> dict:
        if not self.investigacao(iid):
            raise ValueError(f"investigacao {iid} nao existe")
        if hid:
            if estado and estado not in HIP_ESTADOS:
                raise ValueError(f"estado da hipotese: {', '.join(HIP_ESTADOS)}")
            self.c.execute("UPDATE inv_hipoteses SET estado=COALESCE(NULLIF(?,''),estado), motivo=? WHERE id=? AND inv=?",
                           (estado, _txt(motivo, 500), hid, iid))
        else:
            if not _txt(texto):
                raise ValueError("hipotese vazia")
            hid = self.c.execute("INSERT INTO inv_hipoteses(inv, texto, criado) VALUES(?,?,?)",
                                 (iid, _txt(texto, 800), time.time())).lastrowid
        self._toque(iid)
        self.c.commit()
        return dict(self.c.execute("SELECT * FROM inv_hipoteses WHERE id=?", (hid,)).fetchone())

    def evidencia(self, iid: int, texto: str, fonte: str = "", url: str = "", data: str = "", tipo: str = "",
                  origem: str = "", hipotese: int | None = None, posicao: str = "neutra") -> dict:
        if not self.investigacao(iid):
            raise ValueError(f"investigacao {iid} nao existe")
        if not _txt(texto):
            raise ValueError("evidencia vazia")
        tipo = tipo if tipo in ("primaria", "secundaria") else "desconhecida"
        posicao = posicao if posicao in ("favor", "contra", "neutra") else "neutra"
        eid = self.c.execute("INSERT INTO inv_evidencias(inv, texto, fonte, url, data, tipo, origem, hipotese, posicao, "
                             "criado) VALUES(?,?,?,?,?,?,?,?,?,?)",
                             (iid, _txt(texto, 1500), _txt(fonte, 200), _txt(url, 400), _txt(data, 40), tipo,
                              _txt(origem, 200), hipotese, posicao, time.time())).lastrowid
        self._toque(iid)
        self.c.commit()
        return dict(self.c.execute("SELECT * FROM inv_evidencias WHERE id=?", (eid,)).fetchone())

    def evento(self, iid: int, quando: str, descricao: str, fonte: str = "") -> dict:
        if not self.investigacao(iid):
            raise ValueError(f"investigacao {iid} nao existe")
        eid = self.c.execute("INSERT INTO inv_eventos(inv, quando, descricao, fonte, criado) VALUES(?,?,?,?,?)",
                             (iid, _txt(quando, 40), _txt(descricao, 600), _txt(fonte, 200), time.time())).lastrowid
        self._toque(iid)
        self.c.commit()
        return dict(self.c.execute("SELECT * FROM inv_eventos WHERE id=?", (eid,)).fetchone())

    @staticmethod
    def _origem_ind(e: dict) -> str:
        """Chave de independencia: origem declarada > dominio do link > nome da fonte > a propria evidencia."""
        if e["origem"]:
            return "o:" + norm(e["origem"])
        if e["url"]:
            host = urlparse(e["url"]).netloc.lower().removeprefix("www.")
            if host:
                return "d:" + host
        if e["fonte"]:
            return "f:" + norm(e["fonte"])
        return f"e:{e['id']}"

    def avaliar(self, iid: int) -> str:
        inv = self.investigacao(iid)
        if not inv:
            raise ValueError(f"investigacao {iid} nao existe")
        hs = [dict(r) for r in self.c.execute("SELECT * FROM inv_hipoteses WHERE inv=? ORDER BY id", (iid,))]
        evs = [dict(r) for r in self.c.execute("SELECT * FROM inv_evidencias WHERE inv=? ORDER BY id", (iid,))]
        L = [f"Investigacao [inv{iid}] ({inv['estado']}, escopo {inv['escopo']}): {inv['pergunta']}",
             f"Evidencias: {len(evs)} registradas, {len({self._origem_ind(e) for e in evs})} origem(ns) independente(s); "
             f"{sum(e['tipo'] == 'primaria' for e in evs)} primaria(s), {sum(e['tipo'] == 'desconhecida' for e in evs)} "
             "de tipo nao informado."]
        repet = {}
        for e in evs:
            repet.setdefault(self._origem_ind(e), []).append(e["id"])
        mesmas = {k: v for k, v in repet.items() if len(v) > 1}
        if mesmas:
            L.append("Mesma origem (contam como UMA fonte, nao como corroboracao): "
                     + "; ".join(f"{k.split(':', 1)[1]}: ev{', ev'.join(map(str, v))}" for k, v in mesmas.items()))
        sem_data = [e["id"] for e in evs if not e["data"]]
        if sem_data:
            L.append(f"Sem data: ev{', ev'.join(map(str, sem_data))} (atualidade desconhecida)")
        for h in hs:
            a = [e for e in evs if e["hipotese"] == h["id"] and e["posicao"] == "favor"]
            c = [e for e in evs if e["hipotese"] == h["id"] and e["posicao"] == "contra"]
            ia, ic = len({self._origem_ind(e) for e in a}), len({self._origem_ind(e) for e in c})
            aviso = ""
            if h["estado"] == "confirmada" and (ia < 2 and not any(e["tipo"] == "primaria" for e in a) or c):
                aviso = " ATENCAO: marcada como confirmada com base fraca (menos de 2 origens independentes a favor e " \
                        "nenhuma primaria, ou ha evidencia contra)."
            L.append(f"- [h{h['id']}] {h['texto']} — {h['estado']}: a favor {len(a)} ({ia} independente(s)), contra "
                     f"{len(c)} ({ic} independente(s))" + ("" if a or c else "; SEM evidencias ainda") + aviso
                     + (f" | motivo: {h['motivo']}" if h["motivo"] else ""))
        soltas = [e for e in evs if not e["hipotese"]]
        if soltas:
            L.append(f"{len(soltas)} evidencia(s) sem hipotese associada.")
        evts = [(r["quando"], f"{r['descricao']}" + (f" (fonte {r['fonte']})" if r["fonte"] else ""))
                for r in self.c.execute("SELECT * FROM inv_eventos WHERE inv=? ORDER BY id", (iid,))]
        if evts:
            cr = _cronologia(evts)
            L.append("Cronologia:\n" + "\n".join(cr["linhas"]))
            if cr["sem_data"]:
                L.append("Eventos com data nao interpretavel: " + "; ".join(cr["sem_data"]))
        if inv["conclusao"]:
            L.append(f"Conclusao registrada: {inv['conclusao']}\nLimitacoes: {inv['limitacoes'] or '(nao informadas)'}")
        return "\n".join(L)

    def detalhes_investigacao(self, iid: int) -> str:
        evs = [dict(r) for r in self.c.execute("SELECT * FROM inv_evidencias WHERE inv=? ORDER BY id", (iid,))]
        L = [self.avaliar(iid), "Evidencias:"]
        L += [f"- [ev{e['id']}] ({e['posicao']}{' h' + str(e['hipotese']) if e['hipotese'] else ''}; {e['tipo']}; "
              f"{e['fonte'] or 'fonte?'}{' ' + e['data'] if e['data'] else ''}{' ' + e['url'] if e['url'] else ''}"
              f"{'; origem ' + e['origem'] if e['origem'] else ''}) {e['texto']}" for e in evs]
        return "\n".join(L)

    def concluir_investigacao(self, iid: int, conclusao: str, limitacoes: str, estado: str = "concluida") -> dict:
        if not _txt(conclusao) or not _txt(limitacoes):
            raise ValueError("concluir exige a conclusao e as limitacoes (o que falta saber, o que pode estar errado)")
        self.c.execute("UPDATE investigacoes SET conclusao=?, limitacoes=?, estado=?, atualizado=? WHERE id=?",
                       (_txt(conclusao, 3000), _txt(limitacoes, 1500), estado if estado in ("concluida", "suspensa")
                        else "concluida", time.time(), iid))
        self.c.commit()
        return self.investigacao(iid)

    # ================================================================== contagens (Central cognitiva)
    def contagens(self) -> dict:
        q = lambda sql: self.c.execute(sql).fetchone()[0]  # noqa: E731
        return {"projetos": q("SELECT COUNT(*) FROM projetos WHERE estado<>'arquivado'"),
                "itens_de_projeto": q("SELECT COUNT(*) FROM projeto_itens WHERE status='ativo'"),
                "relacoes": q("SELECT COUNT(*) FROM relacoes WHERE status='ativa'"),
                "planos_ativos": q("SELECT COUNT(*) FROM planos WHERE estado IN ('sugerido','aprovado','em_execucao')"),
                "planos_aguardando_aprovacao": q("SELECT COUNT(*) FROM planos WHERE estado='sugerido'"),
                "investigacoes_abertas": q("SELECT COUNT(*) FROM investigacoes WHERE estado='aberta'")}


def _cronologia(eventos: list[tuple[str, str]]) -> dict:
    """Ordena eventos por data parcial; separa os sem data interpretavel e aponta datas repetidas para o mesmo texto."""
    datados, sem = [], []
    for quando, txt in eventos:
        k = _data_ord(quando)
        (datados.append((k, quando, txt)) if k else sem.append(f"{quando or '?'}: {txt}"))
    datados.sort(key=lambda x: x[0])
    return {"linhas": [f"- {q}: {t}" for _, q, t in datados], "sem_data": sem}
