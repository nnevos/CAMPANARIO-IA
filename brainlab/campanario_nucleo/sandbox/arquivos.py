"""Funcoes de entrega de arquivos binarios DENTRO do sandbox (codigo nosso, nao do modelo).

O processo-filho nao grava arquivos: graficos e planilhas sao gerados em memoria (BytesIO) e os bytes vao ao pai
por RPC (`gravar_binario_interno`), que so grava na pasta de arquivos da conversa e so com extensoes permitidas.
"""
from __future__ import annotations

import base64
import io

FIG_EXT = (".png", ".svg", ".pdf")


def _ext(nome: str, allowed: tuple[str, ...], default: str) -> str:
    nome = str(nome or "").strip() or "arquivo" + default
    low = nome.lower()
    return nome if low.endswith(allowed) else nome.rsplit(".", 1)[0] + default if "." in nome else nome + default


def make_helpers(send, send_sheets) -> dict:
    """Proxies RPC para o pai: `send(nome, b64)` grava bytes; `send_sheets(nome, {aba: json})` monta a planilha.
    Devolvem a mensagem de confirmacao do pai."""

    def salvar_grafico(nome: str = "grafico.png", figura=None, dpi: int = 150):
        """Salva a figura do matplotlib (a atual, se `figura` nao for dada) como PNG, SVG ou PDF para o usuario."""
        import matplotlib.pyplot as plt

        fig = figura if figura is not None else plt.gcf()
        if not fig.get_axes():
            raise ValueError("a figura esta vazia: desenhe o grafico (plt.plot, ax.bar...) antes de salvar_grafico")
        nome = _ext(nome, FIG_EXT, ".png")
        buf = io.BytesIO()
        fig.savefig(buf, format=nome.rsplit(".", 1)[1].lower(), dpi=dpi, bbox_inches="tight")
        plt.close(fig)
        return send(nome, base64.b64encode(buf.getvalue()).decode())

    def salvar_planilha(nome: str = "planilha.xlsx", dados=None):
        """Salva uma planilha .xlsx. `dados`: DataFrame, lista de dicionarios, dicionario de colunas ou
        {nome_da_aba: qualquer um desses} para varias abas."""
        import pandas as pd

        if dados is None:
            raise ValueError("informe os dados: salvar_planilha('nome.xlsx', df) ou {'Aba': df, ...}")
        nome = _ext(nome, (".xlsx",), ".xlsx")

        def frame(x):
            return x if isinstance(x, pd.DataFrame) else x.to_frame() if isinstance(x, pd.Series) else pd.DataFrame(x)

        many = isinstance(dados, dict) and bool(dados) and all(        # {aba: tabela}; {coluna: valores} e 1 aba
            isinstance(v, (pd.DataFrame, pd.Series)) or (isinstance(v, list) and v and isinstance(v[0], dict))
            for v in dados.values())
        sheets = {str(k)[:31] or f"Aba{i + 1}": frame(v) for i, (k, v) in enumerate(dados.items())} if many \
            else {"Dados": frame(dados)}
        # o .xlsx e montado pelo pai (o openpyxl usa arquivos temporarios, que o sandbox nao pode gravar);
        # orient="table" preserva tipos (datas, inteiros) e o indice
        return send_sheets(nome, {sheet: df.to_json(orient="table", date_format="iso") for sheet, df in sheets.items()})

    return {"salvar_grafico": salvar_grafico, "salvar_planilha": salvar_planilha}
