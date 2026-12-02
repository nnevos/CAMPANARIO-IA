"""Capacidades do Cognition Brain sobre a base local, publicadas como ToolSpec (independentes do motor).

Todas sao de LEITURA (Risk.READ) e respeitam o escopo de fontes selecionado pelo usuario.
O conteudo devolvido e DADO: documentos podem conter instrucoes maliciosas; o motor e instruido a nunca
obedece-las, e nenhuma ferramenta aqui tem efeito externo, o que limita o dano de uma injecao.
"""
from __future__ import annotations

from ..core.contracts import Risk, ToolSpec
from ..core.evidence import EvidenceLedger
from .ingest import df_to_markdown
from .store import Hit, KnowledgeStore

__all__ = ["EvidenceLedger", "build_tools"]


def _see(ledger: EvidenceLedger, h: Hit) -> dict:
    meta = {"doc": h.doc, "page": h.page, "section": h.section, "kind": h.kind, "table_id": h.table_id}
    ledger.record(h.chunk_id, h.text, **meta)
    return {"chunk_id": h.chunk_id, **meta, "text": h.text}


def build_tools(store: KnowledgeStore, ledger: EvidenceLedger,
                allowed_docs: set[int] | None = None) -> list[ToolSpec]:
    """allowed_docs=None -> toda a base; caso contrario, so os documentos selecionados."""

    def ok_doc(doc_id: int | None) -> bool:
        return allowed_docs is None or doc_id in allowed_docs

    def doc_of(chunk_id: str) -> int:
        return int(chunk_id[1:].split(":c")[0])

    def list_documents():
        docs = [d for d in store.documents() if ok_doc(d["id"])]
        ledger.log("list_documents", {}, len(docs))
        return docs

    def search_documents(query: str, doc_id: int | None = None, k: int | None = None):
        if doc_id is not None and not ok_doc(doc_id):
            raise PermissionError(f"documento {doc_id} fora das fontes selecionadas")
        hits = [h for h in store.search(query, k=(k or 6) * (3 if allowed_docs else 1), doc_id=doc_id)
                if ok_doc(doc_of(h.chunk_id))][: k or 6]
        ledger.searches.append(query)
        ledger.log("search_documents", {"query": query, "doc_id": doc_id}, len(hits))
        return [_see(ledger, h) for h in hits]

    def read_context(chunk_id: str, before: int | None = None, after: int | None = None):
        if not ok_doc(doc_of(chunk_id)):
            raise PermissionError("trecho fora das fontes selecionadas")
        hits = store.neighbors(chunk_id, 1 if before is None else before, 2 if after is None else after)
        ledger.log("read_context", {"chunk_id": chunk_id}, len(hits))
        return [_see(ledger, h) for h in hits]

    def read_page(doc_id: int, page: int):
        if not ok_doc(doc_id):
            raise PermissionError(f"documento {doc_id} fora das fontes selecionadas")
        hits = store.page(doc_id, page)
        ledger.log("read_page", {"doc_id": doc_id, "page": page}, len(hits))
        return [_see(ledger, h) for h in hits]

    def list_tables(doc_id: int | None = None):
        ts = [t for t in store.tables(doc_id) if ok_doc(t["doc_id"])]
        ledger.log("list_tables", {"doc_id": doc_id}, len(ts))
        return [{k: t[k] for k in ("id", "doc", "page", "section", "title", "columns", "n_rows")} for t in ts]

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
        return df

    opt = {"nullable": True}
    return [
        ToolSpec("list_documents", "Lista os documentos disponiveis: id, nome, paginas, numero de trechos e de "
                 "tabelas.", {}, "array", list_documents),
        ToolSpec("search_documents",
                 "Busca hibrida (lexical + semantica, se configurada) nos documentos. Retorna lista de dicts "
                 "{chunk_id, doc, page, section, kind ('text'|'table'), table_id, text}. Use varias consultas curtas "
                 "com termos que provavelmente aparecem NO DOCUMENTO (nomes, sinonimos, cabecalhos). Reformule se "
                 "nao achar.",
                 {"query": {"type": "string", "description": "termos de busca"},
                  "doc_id": {"type": "integer", "description": "restringe a um documento (opcional)", **opt},
                  "k": {"type": "integer", "description": "numero de resultados (padrao 6)", **opt}},
                 "array", search_documents),
        ToolSpec("read_context", "Le um trecho pelo chunk_id junto com os vizinhos (antes/depois) para entender o "
                 "contexto (ex.: o texto que explica uma tabela).",
                 {"chunk_id": {"type": "string", "description": "id do trecho, ex. 'd1:c12'"},
                  "before": {"type": "integer", "description": "trechos anteriores (padrao 1)", **opt},
                  "after": {"type": "integer", "description": "trechos posteriores (padrao 2)", **opt}},
                 "array", read_context),
        ToolSpec("read_page", "Le todos os trechos de uma pagina (doc_id, page).",
                 {"doc_id": {"type": "integer", "description": "id do documento"},
                  "page": {"type": "integer", "description": "numero da pagina"}}, "array", read_page),
        ToolSpec("list_tables", "Lista tabelas estruturadas: id, doc, page, section, title, columns, n_rows.",
                 {"doc_id": {"type": "integer", "description": "filtra por documento (opcional)", **opt}},
                 "array", list_tables),
        ToolSpec("load_table", "Carrega uma tabela como pandas.DataFrame (celulas como texto, exatamente como no "
                 "documento). Converta e interprete os valores com codigo antes de comparar ou calcular.",
                 {"table_id": {"type": "string", "description": "id da tabela, ex. 't3'"}},
                 "object", load_table, Risk.READ),
    ]
