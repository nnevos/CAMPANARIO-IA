"""Ferramentas do Cognition Brain expostas ao agente + registro de evidencias (ledger).

O ledger registra tudo o que o agente REALMENTE leu. A validacao da resposta final so aceita
citacoes de trechos/tabelas presentes no ledger: o modelo nao consegue citar o que nao viu.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
from smolagents import Tool

from .ingest import df_to_markdown
from .store import Hit, KnowledgeStore


@dataclass
class EvidenceLedger:
    texts: dict[str, str] = field(default_factory=dict)      # id -> texto lido (chunk ou tabela)
    meta: dict[str, dict] = field(default_factory=dict)      # id -> doc/pagina/secao
    searches: list[str] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)

    def tool_calls_of(self, name: str) -> list[dict]:
        return [c for c in self.tool_calls if c["tool"] == name]

    def see(self, h: Hit) -> dict:
        self.texts[h.chunk_id] = h.text
        m = {"doc": h.doc, "page": h.page, "section": h.section, "kind": h.kind, "table_id": h.table_id}
        self.meta[h.chunk_id] = m
        return {"chunk_id": h.chunk_id, **m, "text": h.text}

    def see_table(self, table_id: str, info: dict, df: pd.DataFrame) -> None:
        self.texts[table_id] = df_to_markdown(df, max_rows=10_000) + "\n" + df.to_csv(index=False)
        self.meta[table_id] = {"doc": info.get("doc"), "page": info.get("page"),
                               "section": info.get("section"), "kind": "table", "table_id": table_id}


def _log(ledger: EvidenceLedger, name: str, args: dict, n: int) -> None:
    ledger.tool_calls.append({"tool": name, "args": args, "results": n})


class ListDocuments(Tool):
    name = "list_documents"
    description = "Lista os documentos da base local: id, nome, paginas, numero de trechos e de tabelas."
    inputs: dict = {}
    output_type = "array"

    def __init__(self, store: KnowledgeStore, ledger: EvidenceLedger):
        super().__init__()
        self.store, self.ledger = store, ledger

    def forward(self):
        docs = self.store.documents()
        _log(self.ledger, self.name, {}, len(docs))
        return docs


class SearchDocuments(Tool):
    name = "search_documents"
    description = ("Busca hibrida (lexical + semantica, se configurada) nos documentos locais. Retorna lista de "
                   "dicts {chunk_id, doc, page, section, kind ('text'|'table'), table_id, text}. "
                   "Use varias consultas curtas com termos que provavelmente aparecem NO DOCUMENTO "
                   "(nomes, sinonimos, cabecalhos de tabela). Se nao achar, reformule.")
    inputs = {
        "query": {"type": "string", "description": "termos de busca"},
        "doc_id": {"type": "integer", "description": "restringe a um documento (opcional)", "nullable": True},
        "k": {"type": "integer", "description": "numero de resultados (padrao 6)", "nullable": True},
    }
    output_type = "array"

    def __init__(self, store: KnowledgeStore, ledger: EvidenceLedger):
        super().__init__()
        self.store, self.ledger = store, ledger

    def forward(self, query: str, doc_id: int | None = None, k: int | None = None):
        hits = self.store.search(query, k=k or 6, doc_id=doc_id)
        self.ledger.searches.append(query)
        _log(self.ledger, self.name, {"query": query, "doc_id": doc_id}, len(hits))
        return [self.ledger.see(h) for h in hits]


class ReadContext(Tool):
    name = "read_context"
    description = ("Le um trecho pelo chunk_id junto com os trechos vizinhos (antes/depois), para entender o "
                   "contexto completo (ex.: a descricao que acompanha uma tabela). Retorna lista de trechos.")
    inputs = {
        "chunk_id": {"type": "string", "description": "id do trecho, ex. 'd1:c12'"},
        "before": {"type": "integer", "description": "trechos anteriores (padrao 1)", "nullable": True},
        "after": {"type": "integer", "description": "trechos posteriores (padrao 2)", "nullable": True},
    }
    output_type = "array"

    def __init__(self, store: KnowledgeStore, ledger: EvidenceLedger):
        super().__init__()
        self.store, self.ledger = store, ledger

    def forward(self, chunk_id: str, before: int | None = None, after: int | None = None):
        hits = self.store.neighbors(chunk_id, 1 if before is None else before, 2 if after is None else after)
        _log(self.ledger, self.name, {"chunk_id": chunk_id}, len(hits))
        return [self.ledger.see(h) for h in hits]


class ReadPage(Tool):
    name = "read_page"
    description = "Le todos os trechos de uma pagina de um documento (doc_id, page)."
    inputs = {"doc_id": {"type": "integer", "description": "id do documento"},
              "page": {"type": "integer", "description": "numero da pagina"}}
    output_type = "array"

    def __init__(self, store: KnowledgeStore, ledger: EvidenceLedger):
        super().__init__()
        self.store, self.ledger = store, ledger

    def forward(self, doc_id: int, page: int):
        hits = self.store.page(doc_id, page)
        _log(self.ledger, self.name, {"doc_id": doc_id, "page": page}, len(hits))
        return [self.ledger.see(h) for h in hits]


class ListTables(Tool):
    name = "list_tables"
    description = ("Lista as tabelas estruturadas extraidas dos documentos: table_id, doc, page, section, title, "
                   "columns, n_rows. Use para descobrir onde estao dados comparaveis/calculaveis.")
    inputs = {"doc_id": {"type": "integer", "description": "filtra por documento (opcional)", "nullable": True}}
    output_type = "array"

    def __init__(self, store: KnowledgeStore, ledger: EvidenceLedger):
        super().__init__()
        self.store, self.ledger = store, ledger

    def forward(self, doc_id: int | None = None):
        ts = self.store.tables(doc_id)
        _log(self.ledger, self.name, {"doc_id": doc_id}, len(ts))
        return [{k: t[k] for k in ("id", "doc", "page", "section", "title", "columns", "n_rows")} for t in ts]


class LoadTable(Tool):
    name = "load_table"
    description = ("Carrega uma tabela como pandas.DataFrame (todas as celulas como texto, exatamente como no "
                   "documento). Converta/interprete os valores com codigo Python antes de comparar ou calcular.")
    inputs = {"table_id": {"type": "string", "description": "id da tabela, ex. 't3'"}}
    output_type = "object"

    def __init__(self, store: KnowledgeStore, ledger: EvidenceLedger):
        super().__init__()
        self.store, self.ledger = store, ledger

    def forward(self, table_id: str):
        df = self.store.load_table(table_id)
        info = next((t for t in self.store.tables() if t["id"] == table_id), {})
        self.ledger.see_table(table_id, info, df)
        _log(self.ledger, self.name, {"table_id": table_id}, len(df))
        return df


def build_tools(store: KnowledgeStore, ledger: EvidenceLedger) -> list[Tool]:
    return [cls(store, ledger) for cls in
            (ListDocuments, SearchDocuments, ReadContext, ReadPage, ListTables, LoadTable)]
