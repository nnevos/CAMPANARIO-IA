"""Registro das operacoes do executor (M17).

Uma operacao e uma acao concreta de uma capacidade ("arquivos.mover", "midia.tocar"): funcao, nivel de permissao
(fixo ou calculado pelos argumentos), se repeti-la duplica efeitos (`idempotente`), e o texto de efeitos e riscos que
a aprovacao mostra a pessoa. As sete capacidades sao conjuntos de operacoes do MESMO executor; os habitantes as usam
pelas mesmas ferramentas.

Resultado de toda operacao: {"ok", "resumo", "verificado", "verificacao", "dados", "arquivos"}. `verificado` so e
True quando a operacao conferiu o efeito no mundo (arquivo existe com o hash certo, a sessao de midia mudou de
estado...); sem conferencia possivel, `verificado` fica False e `verificacao` diz por que.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

NIVEIS = {
    0: "leitura",
    1: "criacao",
    2: "modificacao e execucao controlada",
    3: "alteracao sensivel (aprovacao antes)",
    4: "operacao critica ou externa (aprovacao explicita imediatamente antes)",
}


class Falha(Exception):
    """Erro esperado de uma operacao (argumento, arquivo inexistente, app fechado): volta ao modelo como texto."""


@dataclass
class Ctx:
    camp: object = None
    conv_id: int | None = None
    user_id: int | None = None
    toolbox: object = None
    cancel: threading.Event = field(default_factory=threading.Event)
    web: dict | None = None                 # config da internet desta conversa (None = desligada)
    area: Path | None = None                # pasta de trabalho do Campanario para esta conversa
    pastas: list[Path] = field(default_factory=list)   # pastas onde o executor atua sem aprovacao
    protegidas: list[Path] = field(default_factory=list)  # dados do proprio Campanario: nunca escritos
    dados: Path | None = None               # pasta do executor (versoes, lixeira, logs)
    executor: object = None
    tarefa: int | None = None
    etapa: int | None = None


@dataclass
class Operacao:
    nome: str
    descricao: str
    fn: Callable[[Ctx, dict], dict]
    nivel: int | Callable[[Ctx, dict], int] = 0
    idempotente: bool = True
    efeitos: str = ""
    riscos: str = ""
    precisa_web: bool = False

    @property
    def capacidade(self) -> str:
        return self.nome.split(".", 1)[0]

    def nivel_para(self, ctx: Ctx, args: dict) -> int:
        n = self.nivel(ctx, args) if callable(self.nivel) else self.nivel
        return max(0, min(4, int(n)))


REGISTRO: dict[str, Operacao] = {}


def operacao(nome: str, descricao: str, nivel=0, idempotente: bool = True, efeitos: str = "", riscos: str = "",
             precisa_web: bool = False):
    def deco(fn):
        REGISTRO[nome] = Operacao(nome, descricao, fn, nivel, idempotente, efeitos, riscos, precisa_web)
        return fn
    return deco


def resultado(ok: bool, resumo: str, verificado: bool = False, verificacao: str = "", dados: dict | None = None,
              arquivos: list | None = None) -> dict:
    return {"ok": ok, "resumo": resumo, "verificado": verificado, "verificacao": verificacao,
            "dados": dados or {}, "arquivos": arquivos or []}


def arg(args: dict, nome: str, padrao=None, obrigatorio: bool = False):
    v = args.get(nome, padrao)
    if obrigatorio and (v is None or v == ""):
        raise Falha(f"falta o argumento '{nome}'")
    return v
