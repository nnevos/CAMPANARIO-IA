"""Capacidades do Cognition Brain sobre a base local, publicadas como ToolSpec (independentes do motor).

Todas sao de LEITURA (Risk.READ) e respeitam o escopo de fontes selecionado pelo usuario.
O conteudo devolvido e DADO: documentos podem conter instrucoes maliciosas; o motor e instruido a nunca
obedece-las, e nenhuma ferramenta aqui tem efeito externo, o que limita o dano de uma injecao.
"""
from __future__ import annotations

from ..shared.numbers import numeric_columns
from ..core.contracts import Risk, ToolSpec
from ..core.evidence import EvidenceLedger
from .ingest import df_to_markdown
from .store import Hit, KnowledgeStore

__all__ = ["EvidenceLedger", "build_tools"]


SNIPPET_SEEN = 160      # trecho ja devolvido nesta investigacao: so o inicio (o id continua citavel)


class _Seen:
    """Memoria de trabalho das ferramentas: o que ja foi mostrado ao modelo nesta investigacao."""

    def __init__(self):
        self.shown: set[str] = set()


def _see(ledger: EvidenceLedger, h: Hit, seen: _Seen | None = None, docs_many: bool = True,
         table_summary: dict | None = None) -> dict:
    """Registra a evidencia COMPLETA no ledger (verificacao) e devolve ao modelo uma forma compacta:
    sem repetir o nome do documento em cada item, sem campos vazios, sem repetir trechos ja mostrados."""
    meta = {"doc": h.doc, "page": h.page, "section": h.section, "kind": h.kind, "table_id": h.table_id}
    ledger.record(h.chunk_id, h.text, **meta)
    seen = seen if seen is not None else _Seen()
    out: dict = {"chunk_id": h.chunk_id, "page": h.page}
    if docs_many:
        out["doc"] = h.doc
    if h.section:
        out["section"] = h.section
    if h.kind == "table" and h.table_id:
        out["table_id"] = h.table_id
        if table_summary:   # a tabela inteira chega por load_table; aqui so o que ela contem
            out["text"] = (f"[tabela {h.table_id}: {table_summary.get('title') or ''} | colunas "
                           f"{table_summary.get('columns')} | {table_summary.get('n_rows')} linhas — use "
                           f"load_table('{h.table_id}')]")
            # sessao 7b: o resumo e o que o modelo VIU; fica citavel junto com o trecho original (quotes do resumo
            # eram rejeitadas no experimento real porque o registro so tinha o texto do trecho)
            ledger.record(h.chunk_id, h.text + "\n" + out["text"], **meta)
            seen.shown.add(h.chunk_id)
            return out
    if h.chunk_id in seen.shown:
        out["text"] = h.text[:SNIPPET_SEEN] + ("…" if len(h.text) > SNIPPET_SEEN else "")
        out["already_seen"] = True
    else:
        out["text"] = h.text
        seen.shown.add(h.chunk_id)
    return out


def build_tools(store: KnowledgeStore, ledger: EvidenceLedger,
                allowed_docs: set[int] | None = None) -> list[ToolSpec]:
    """allowed_docs=None -> toda a base; caso contrario, so os documentos selecionados."""
    seen = _Seen()
    tables_by_id = {t["id"]: t for t in store.tables()}

    def ok_doc(doc_id: int | None) -> bool:
        return allowed_docs is None or doc_id in allowed_docs

    def doc_of(chunk_id: str) -> int:
        return int(chunk_id[1:].split(":c")[0])

    def many() -> bool:
        return len([d for d in store.documents() if ok_doc(d["id"])]) > 1

    def show(hits: list[Hit]) -> list[dict]:
        m = many()
        return [_see(ledger, h, seen, m, tables_by_id.get(h.table_id) if h.table_id else None) for h in hits]

    def list_documents():
        docs = [{"id": d["id"], "name": d["name"], "pages": d["pages"], "n_chunks": d["n_chunks"],
                 "n_tables": d["n_tables"], **({"warnings": d["warnings"]} if d["warnings"] else {})}
                for d in store.documents() if ok_doc(d["id"])]
        ledger.log("list_documents", {}, len(docs))
        return docs

    def search_documents(query: str, doc_id: int | None = None, k: int | None = None):
        if doc_id is not None and not ok_doc(doc_id):
            raise PermissionError(f"documento {doc_id} fora das fontes selecionadas")
        k = max(1, min(k or 5, 12))
        hits = [h for h in store.search(query, k=k * (3 if allowed_docs else 1), doc_id=doc_id)
                if ok_doc(doc_of(h.chunk_id))][:k]
        ledger.searches.append(query)
        ledger.log("search_documents", {"query": query, "doc_id": doc_id}, len(hits))
        return show(hits)

    def read_context(chunk_id: str, before: int | None = None, after: int | None = None):
        if not ok_doc(doc_of(chunk_id)):
            raise PermissionError("trecho fora das fontes selecionadas")
        hits = store.neighbors(chunk_id, 1 if before is None else min(before, 5), 2 if after is None else min(after, 8))
        ledger.log("read_context", {"chunk_id": chunk_id}, len(hits))
        return show(hits)

    def read_page(doc_id: int, page: int):
        if not ok_doc(doc_id):
            raise PermissionError(f"documento {doc_id} fora das fontes selecionadas")
        hits = store.page(doc_id, page)
        ledger.log("read_page", {"doc_id": doc_id, "page": page}, len(hits))
        return show(hits)

    def outline(doc_id: int | None = None, query: str | None = None):
        if doc_id is not None and not ok_doc(doc_id):
            raise PermissionError(f"documento {doc_id} fora das fontes selecionadas")
        out = [o for o in store.outline(doc_id, query) if ok_doc(o["doc_id"])]
        ledger.log("outline", {"doc_id": doc_id, "query": query}, len(out))
        return out

    def list_tables(doc_id: int | None = None):
        ts = [t for t in store.tables(doc_id) if ok_doc(t["doc_id"])]
        ledger.log("list_tables", {"doc_id": doc_id}, len(ts))
        return [{"id": t["id"], "doc": t["doc"], "page": t["page"], "title": t["title"],
                 **({"section": t["section"]} if t["section"] and t["section"] != t["title"] else {}),
                 "columns": t["columns"], "n_rows": t["n_rows"]} for t in ts]

    def load_table(table_id: str):
        info = next((t for t in store.tables() if t["id"] == table_id), None)
        if info is None:
            raise KeyError(f"tabela inexistente: {table_id}")
        if not ok_doc(info["doc_id"]):
            raise PermissionError("tabela fora das fontes selecionadas")
        df = store.load_table(table_id)
        ledger.record(table_id, df_to_markdown(df, max_rows=10_000) + "\n" + df.to_csv(index=False),
                      doc=info["doc"], page=info["page"], section=info["section"], kind="table", table_id=table_id)
        ledger.log("load_table", {"table_id": table_id}, len(df))
        # sessao 7: colunas inteiramente numericas ja chegam como numero ("1,0" -> 1.0); o texto original fica no
        # registro de evidencias (citacoes e referencias tN:rK usam o original). Colunas mistas ficam como texto.
        return numeric_columns(df)

    opt = {"nullable": True}
    return [
        ToolSpec("list_documents", "Lista os documentos disponiveis: id, nome, paginas, numero de trechos e de "
                 "tabelas.", {}, "array", list_documents),
        ToolSpec("outline", "Sumario: secoes/titulos na ordem do documento, com pagina inicial e first_chunk "
                 "(use read_context(first_chunk, after=N) para ler a secao). query: devolve as secoes cujo titulo, "
                 "tabelas ou texto contem os termos, das mais relevantes para as menos (match='titulo'|'conteudo'). "
                 "Bom para listas, capitulos, categorias e para achar onde um assunto e definido.",
                 {"doc_id": {"type": "integer", "description": "documento (opcional)", "nullable": True},
                  "query": {"type": "string", "description": "termos para filtrar titulos (opcional)",
                            "nullable": True}}, "array", outline),
        ToolSpec("search_documents",
                 "Busca hibrida (lexical + semantica, se configurada) nos documentos. Retorna lista de dicts "
                 "{chunk_id, page, section, text} (+ table_id se for tabela; already_seen=True se o trecho ja foi "
                 "mostrado: o texto vem abreviado, mas o id continua citavel). Use consultas curtas com termos "
                 "que provavelmente aparecem NO DOCUMENTO (nomes, sinonimos, cabecalhos). Reformule se nao achar.",
                 {"query": {"type": "string", "description": "termos de busca"},
                  "doc_id": {"type": "integer", "description": "restringe a um documento (opcional)", **opt},
                  "k": {"type": "integer", "description": "numero de resultados (padrao 5, max 12)", **opt}},
                 "array", search_documents),
        ToolSpec("read_context", "Le um trecho pelo chunk_id junto com os vizinhos (antes/depois) para entender o "
                 "contexto (ex.: o texto que explica uma tabela).",
                 {"chunk_id": {"type": "string", "description": "id do trecho, ex. 'd1:c12'"},
                  "before": {"type": "integer", "description": "trechos anteriores (padrao 1)", **opt},
                  "after": {"type": "integer", "description": "trechos posteriores (padrao 2)", **opt}},
                 "array", read_context),
        ToolSpec("read_page", "Le todos os trechos de uma pagina (doc_id, page). Documentos sem paginas (DOCX, MD, "
                 "planilhas): page=1 devolve o inicio do documento; para o resto use search_documents/read_context.",
                 {"doc_id": {"type": "integer", "description": "id do documento"},
                  "page": {"type": "integer", "description": "numero da pagina"}}, "array", read_page),
        ToolSpec("list_tables", "Lista tabelas estruturadas: id, doc, page, title, columns, n_rows.",
                 {"doc_id": {"type": "integer", "description": "filtra por documento (opcional)", **opt}},
                 "array", list_tables),
        ToolSpec("load_table", "Carrega uma tabela como pandas.DataFrame. Colunas inteiramente numericas ja vem como "
                 "numero; as demais como texto (use to_number). Para citar uma linha: sources=['tN:rK'], K = indice "
                 "do DataFrame (comeca em 0).",
                 {"table_id": {"type": "string", "description": "id da tabela, ex. 't3'"}},
                 "object", load_table, Risk.READ),
    ]
