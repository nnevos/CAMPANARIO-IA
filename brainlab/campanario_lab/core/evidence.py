"""Ledger de evidencias: tudo o que foi REALMENTE lido ou executado numa investigacao.

Compartilhado por todos os cerebros. A verificacao de respostas so aceita referencias presentes aqui.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EvidenceLedger:
    texts: dict[str, str] = field(default_factory=dict)      # id -> conteudo lido (trecho ou tabela)
    meta: dict[str, dict] = field(default_factory=dict)      # id -> origem (doc, pagina, secao, tipo)
    searches: list[str] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)

    def record(self, ref: str, text: str, **meta) -> None:
        self.texts[ref] = text
        self.meta[ref] = meta

    def log(self, tool: str, args: dict, results: int | None) -> None:
        self.tool_calls.append({"tool": tool, "args": args, "results": results})

    def tool_calls_of(self, name: str) -> list[dict]:
        return [c for c in self.tool_calls if c["tool"] == name]

    @property
    def retrieval_actions(self) -> int:
        return len(self.tool_calls)
