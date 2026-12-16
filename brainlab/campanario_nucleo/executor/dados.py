"""Capacidade 5 — Analise de Dados (M17).

Le CSV/TSV/XLSX locais sem tocar no original: perfil com qualidade (tipos, ausentes, duplicadas, valores atipicos por
IQR, tipos misturados), estatisticas, comparacao de dois conjuntos, consulta SQLite SOMENTE LEITURA, grafico (PNG) e
exportacao. Toda saida diz o metodo usado. Calculos livres continuam no sandbox (`executar_codigo`): `dados.carregar`
poe a tabela la como variavel, para o calculo rodar sobre os dados reais e nao sobre linhas copiadas no contexto.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .arquivos import _registrar_arquivo, _sem_colisao, nivel_caminhos, resolver
from .registro import Ctx, Falha, arg, operacao, resultado

MAX_LINHAS_SQL = 200


def carregar_df(ctx: Ctx, caminho, aba=None):
    import pandas as pd
    p = resolver(ctx, caminho)
    if not p.is_file():
        raise Falha(f"arquivo nao encontrado: {p}")
    s = p.suffix.lower()
    if s in (".xlsx", ".xlsm", ".xls"):
        abas = pd.ExcelFile(p).sheet_names
        if aba not in (None, "") and str(aba) not in abas and not str(aba).isdigit():
            raise Falha(f"aba '{aba}' nao existe; abas: {', '.join(abas)}")
        nome = abas[int(aba)] if str(aba).isdigit() else (aba or abas[0])
        return pd.read_excel(p, sheet_name=nome), p, f"aba '{nome}' de {len(abas)} ({', '.join(abas[:10])})"
    if s in (".csv", ".tsv", ".txt"):
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                df = pd.read_csv(p, sep=None, engine="python", encoding=enc)
                return df, p, f"CSV ({enc}, separador detectado)"
            except UnicodeDecodeError:
                continue
    if s == ".json":
        return pd.read_json(p), p, "JSON"
    raise Falha(f"formato {s} nao e tabela (use CSV, TSV, XLSX ou JSON)")


def perfil_texto(df) -> tuple[str, dict]:
    import pandas as pd
    linhas = [f"{len(df)} linhas x {len(df.columns)} colunas"]
    dup = int(df.duplicated().sum())
    problemas = []
    if dup:
        problemas.append(f"{dup} linhas duplicadas inteiras")
    cols = {}
    for c in df.columns:
        s = df[c]
        aus = int(s.isna().sum())
        info = {"tipo": str(s.dtype), "ausentes": aus, "distintos": int(s.nunique(dropna=True))}
        desc = f"- {c} [{s.dtype}] ausentes {aus}" + (f" ({aus / max(len(df), 1):.0%})" if aus else "") + \
            f", distintos {info['distintos']}"
        num = pd.to_numeric(s, errors="coerce")
        validos_num = int(num.notna().sum())
        if s.dtype == object and 0 < validos_num < s.notna().sum():
            n_txt = int(s.notna().sum()) - validos_num
            if validos_num >= 0.5 * s.notna().sum():
                problemas.append(f"coluna '{c}': {n_txt} valores nao numericos numa coluna majoritariamente numerica")
        if validos_num and validos_num >= 0.8 * max(s.notna().sum(), 1):
            q1, q3 = num.quantile(0.25), num.quantile(0.75)
            iqr = q3 - q1
            atip = int(((num < q1 - 1.5 * iqr) | (num > q3 + 1.5 * iqr)).sum()) if iqr > 0 else 0
            info.update(min=float(num.min()), max=float(num.max()), media=float(num.mean()), mediana=float(num.median()),
                        soma=float(num.sum()), atipicos=atip)
            desc += (f"; min {num.min():g}, mediana {num.median():g}, media {num.mean():.4g}, max {num.max():g}, "
                     f"soma {num.sum():.6g}" + (f"; {atip} atipicos (fora de 1,5 IQR)" if atip else ""))
        elif s.dtype == object:
            top = s.value_counts().head(5)
            desc += "; mais frequentes: " + ", ".join(f"{k} ({v})" for k, v in top.items())
            datas = pd.to_datetime(s, errors="coerce", dayfirst=True, format="mixed") if s.notna().any() else None
            if datas is not None and datas.notna().sum() >= 0.8 * s.notna().sum() and s.notna().sum():
                desc += f"; datas de {datas.min():%Y-%m-%d} a {datas.max():%Y-%m-%d}"
        if aus:
            problemas.append(f"coluna '{c}': {aus} valores ausentes")
        cols[str(c)] = info
        linhas.append(desc)
    linhas.append("Qualidade: " + ("; ".join(problemas) if problemas else "nenhum problema detectado pelos criterios"))
    linhas.append("Metodo: pandas; numerico = valores convertiveis em numero; atipico = fora de Q1-1,5*IQR..Q3+1,5*IQR; "
                  "duplicada = linha inteira igual.")
    return "\n".join(linhas), {"linhas": len(df), "colunas": cols, "duplicadas": dup, "problemas": problemas}


@operacao("dados.perfil", "Perfil e qualidade de uma tabela (CSV/XLSX): tipos, ausentes, duplicadas, atipicos, "
          "estatisticas por coluna.", nivel=lambda c, a: nivel_caminhos(c, 0, a.get("arquivo")))
def perfil(ctx: Ctx, a: dict) -> dict:
    df, p, como = carregar_df(ctx, arg(a, "arquivo", obrigatorio=True), a.get("aba"))
    txt, d = perfil_texto(df)
    amostra = df.head(8).to_csv(index=False)
    return resultado(True, f"{p} — {como}\n{txt}\nPrimeiras linhas:\n{amostra}", True,
                     "calculado sobre o arquivo inteiro (o original nao foi alterado)", d)


@operacao("dados.carregar", "Carrega uma tabela local no sandbox de calculo como variavel (para executar_codigo).",
          nivel=lambda c, a: nivel_caminhos(c, 0, a.get("arquivo")))
def carregar(ctx: Ctx, a: dict) -> dict:
    df, p, como = carregar_df(ctx, arg(a, "arquivo", obrigatorio=True), a.get("aba"))
    nome = str(a.get("nome") or "df")
    if not nome.isidentifier():
        raise Falha("nome de variavel invalido")
    if not ctx.toolbox:
        raise Falha("sem sandbox nesta execucao")
    ctx.toolbox.sandbox.set_variables({nome: df})
    return resultado(True, f"`{nome}` carregado no sandbox: {len(df)} linhas x {len(df.columns)} colunas ({como}). "
                     f"Colunas: {', '.join(map(str, df.columns))}. Use executar_codigo com `{nome}`.", True,
                     "tabela inteira enviada ao sandbox", {"variavel": nome})


@operacao("dados.comparar", "Compara duas tabelas: colunas, linhas, e (com chave) linhas so de um lado e valores "
          "diferentes.", nivel=lambda c, a: nivel_caminhos(c, 0, a.get("arquivo"), a.get("outro")))
def comparar(ctx: Ctx, a: dict) -> dict:
    a1, p1, _ = carregar_df(ctx, arg(a, "arquivo", obrigatorio=True), a.get("aba"))
    a2, p2, _ = carregar_df(ctx, arg(a, "outro", obrigatorio=True), a.get("aba_outro"))
    c1, c2 = set(map(str, a1.columns)), set(map(str, a2.columns))
    linhas = [f"{p1.name}: {len(a1)} linhas, {len(c1)} colunas; {p2.name}: {len(a2)} linhas, {len(c2)} colunas",
              f"colunas so no primeiro: {sorted(c1 - c2) or 'nenhuma'}; so no segundo: {sorted(c2 - c1) or 'nenhuma'}"]
    d = {"so_primeiro_colunas": sorted(c1 - c2), "so_segundo_colunas": sorted(c2 - c1)}
    chave = a.get("chave")
    if chave:
        if chave not in a1.columns or chave not in a2.columns:
            raise Falha(f"a chave '{chave}' precisa existir nas duas tabelas")
        k1, k2 = set(a1[chave].astype(str)), set(a2[chave].astype(str))
        comuns = sorted(k1 & k2)
        difs = []
        m = a1.astype(str).set_index(chave).join(a2.astype(str).set_index(chave), lsuffix="__1", rsuffix="__2",
                                                 how="inner")
        for col in sorted(c1 & c2 - {chave}):
            if f"{col}__1" in m:
                dif = m[m[f"{col}__1"] != m[f"{col}__2"]]
                for k, r in dif.head(20).iterrows():
                    difs.append(f"{chave}={k}: {col} {r[f'{col}__1']} -> {r[f'{col}__2']}")
        linhas += [f"chave '{chave}': {len(comuns)} em comum, {len(k1 - k2)} so no primeiro, {len(k2 - k1)} so no segundo",
                   "valores diferentes (ate 20 por coluna):\n" + ("\n".join(difs[:120]) or "nenhum")]
        d.update(comuns=len(comuns), so_primeiro=sorted(k1 - k2)[:50], so_segundo=sorted(k2 - k1)[:50], diferencas=difs[:120])
    else:
        comuns = sorted(c1 & c2)
        if comuns:
            m = a1[comuns].astype(str).merge(a2[comuns].astype(str), how="outer", indicator=True)
            linhas.append(f"linhas identicas nas colunas comuns: {int((m['_merge'] == 'both').sum())}; so no primeiro: "
                          f"{int((m['_merge'] == 'left_only').sum())}; so no segundo: {int((m['_merge'] == 'right_only').sum())}")
    return resultado(True, "\n".join(linhas) + "\nMetodo: comparacao textual dos valores (pandas).", True,
                     "calculado sobre os dois arquivos inteiros", d)


@operacao("dados.sqlite", "Consulta um banco SQLite em modo somente leitura (SELECT/WITH/PRAGMA; ate 200 linhas). "
          "Sem sql: lista as tabelas.", nivel=lambda c, a: nivel_caminhos(c, 0, a.get("arquivo")))
def consultar_sqlite(ctx: Ctx, a: dict) -> dict:
    p = resolver(ctx, arg(a, "arquivo", obrigatorio=True))
    if not p.is_file():
        raise Falha(f"banco nao encontrado: {p}")
    con = sqlite3.connect(f"{p.as_uri()}?mode=ro", uri=True, timeout=10)
    try:
        con.execute("PRAGMA query_only=ON")
        sql = (a.get("sql") or "").strip()
        if not sql:
            rs = con.execute("SELECT name, type FROM sqlite_master WHERE type IN ('table','view') ORDER BY name").fetchall()
            out = []
            for nome, tipo in rs:
                cols = [r[1] for r in con.execute(f'PRAGMA table_info("{nome}")')]
                try:
                    n = con.execute(f'SELECT COUNT(*) FROM "{nome}"').fetchone()[0]
                except sqlite3.Error:
                    n = "?"
                out.append(f"- {nome} ({tipo}, {n} linhas): {', '.join(cols)}")
            return resultado(True, f"{p}: {len(rs)} tabelas/visoes\n" + "\n".join(out), True, "lido do banco (somente leitura)")
        cur = con.execute(sql)
        nomes = [d[0] for d in cur.description or []]
        linhas = cur.fetchmany(MAX_LINHAS_SQL + 1)
    except sqlite3.Error as exc:
        raise Falha(f"SQLite: {exc}") from None
    finally:
        con.close()
    mais = len(linhas) > MAX_LINHAS_SQL
    linhas = linhas[:MAX_LINHAS_SQL]
    txt = " | ".join(nomes) + "\n" + "\n".join(" | ".join("" if v is None else str(v) for v in r) for r in linhas)
    return resultado(True, f"{len(linhas)} linhas{' (cortado em 200)' if mais else ''}\n{txt}", True,
                     "consulta executada no banco aberto em modo somente leitura", {"colunas": nomes, "n": len(linhas)})


@operacao("dados.grafico", "Gera um grafico PNG (linha, barras, dispersao, histograma, pizza) de uma tabela.",
          nivel=lambda c, a: nivel_caminhos(c, 1, a.get("arquivo"), a.get("saida")))
def grafico(ctx: Ctx, a: dict) -> dict:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    df, p, _ = carregar_df(ctx, arg(a, "arquivo", obrigatorio=True), a.get("aba"))
    tipo = a.get("tipo") or "barras"
    x, y = a.get("x"), a.get("y")
    for c in (x, y):
        if c and c not in df.columns:
            raise Falha(f"coluna '{c}' nao existe; colunas: {', '.join(map(str, df.columns))}")
    fig, ax = plt.subplots(figsize=(9, 5), dpi=110)
    agreg = ""
    if tipo == "histograma":
        pd.to_numeric(df[y or x], errors="coerce").dropna().plot.hist(ax=ax, bins=int(a.get("bins") or 20))
    elif tipo == "dispersao":
        ax.scatter(pd.to_numeric(df[x], errors="coerce"), pd.to_numeric(df[y], errors="coerce"), s=12)
        ax.set_xlabel(x)
        ax.set_ylabel(y)
    else:
        if not x or not y:
            raise Falha("diga x e y")
        serie = pd.to_numeric(df[y], errors="coerce")
        if df[x].duplicated().any() and tipo != "linha":
            serie = serie.groupby(df[x]).sum()
            agreg = f" (soma de {y} por {x})"
        else:
            serie.index = df[x]
        if tipo == "pizza":
            serie.plot.pie(ax=ax, ylabel="")
        elif tipo == "linha":
            serie.plot.line(ax=ax, marker="o")
        else:
            serie.plot.bar(ax=ax)
    ax.set_title(a.get("titulo") or f"{y or x}{agreg}")
    fig.tight_layout()
    saida = resolver(ctx, a.get("saida") or f"{p.stem}_{tipo}.png")
    saida = _sem_colisao(saida.with_suffix(".png"))
    saida.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(saida)
    plt.close(fig)
    ok = saida.is_file() and saida.stat().st_size > 1000
    return resultado(ok, f"grafico salvo: {saida}{agreg}", ok, "imagem existe e nao esta vazia", {"caminho": str(saida)},
                     _registrar_arquivo(ctx, saida))


@operacao("dados.exportar", "Exporta uma tabela (opcional: colunas, filtro pandas query, ordenar) para CSV, XLSX, "
          "JSON ou Markdown.", nivel=lambda c, a: nivel_caminhos(c, 1, a.get("arquivo"), a.get("saida")))
def exportar(ctx: Ctx, a: dict) -> dict:
    df, p, _ = carregar_df(ctx, arg(a, "arquivo", obrigatorio=True), a.get("aba"))
    n0 = len(df)
    if a.get("filtro"):
        try:
            df = df.query(str(a["filtro"]), engine="python")
        except Exception as exc:  # noqa: BLE001
            raise Falha(f"filtro invalido: {exc}") from None
    if a.get("colunas"):
        cols = a["colunas"] if isinstance(a["colunas"], list) else [c.strip() for c in str(a["colunas"]).split(",")]
        df = df[cols]
    if a.get("ordenar"):
        df = df.sort_values(a["ordenar"], ascending=not a.get("decrescente"))
    fmt = (a.get("formato") or "csv").lower()
    saida = _sem_colisao(resolver(ctx, a.get("saida") or f"{p.stem}_exportado.{'md' if fmt == 'markdown' else fmt}"))
    saida.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "xlsx":
        df.to_excel(saida, index=False)
    elif fmt == "json":
        df.to_json(saida, orient="records", force_ascii=False, indent=1)
    elif fmt in ("md", "markdown"):
        saida.write_text(df.to_markdown(index=False) if hasattr(df, "to_markdown") else df.to_csv(index=False),
                         encoding="utf-8")
    else:
        df.to_csv(saida, index=False)
    ok = saida.is_file()
    return resultado(ok, f"exportado: {saida} ({len(df)} de {n0} linhas, {len(df.columns)} colunas); original intacto",
                     ok, "arquivo novo existe", {"caminho": str(saida), "linhas": len(df)}, _registrar_arquivo(ctx, saida))
