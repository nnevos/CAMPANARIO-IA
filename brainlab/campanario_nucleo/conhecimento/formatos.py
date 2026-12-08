"""Macrossessao 16: ingestao de HTML, EPUB e JSON sem dependencias novas (so a biblioteca padrao + pandas).

Tudo vira Markdown (titulos e tabelas preservados) e passa pelo mesmo divisor de blocos dos outros formatos, para que a
busca, as citacoes [dN:cM] e as tabelas (abrir_tabela) funcionem igual. Conteudo de documento e DADO: scripts, estilos,
formularios e comentarios sao descartados, nunca interpretados."""
from __future__ import annotations

import json
import posixpath
import zipfile
from html.parser import HTMLParser
from pathlib import Path

_IGNORAR = {"script", "style", "noscript", "template", "svg", "iframe", "object", "form", "button", "select",
            "textarea", "head", "nav"}
_BLOCO = {"p", "div", "section", "article", "main", "aside", "header", "footer", "blockquote", "pre", "figure",
          "figcaption", "ul", "ol", "dl", "dt", "dd", "address", "hr", "body"}


class _Html2Md(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0
        self.titulo = ""
        self._in_title = False
        self.tabela: list[list[str]] | None = None
        self.linha: list[str] | None = None
        self.celula: list[str] | None = None
        self.pre = 0

    def _nl(self, n=2):
        self.out.append("\n" * n)

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in _IGNORAR:
            self.skip += 1
            return
        if self.skip:
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._nl()
            self.out.append("#" * int(tag[1]) + " ")
        elif tag == "li":
            self._nl(1)
            self.out.append("- ")
        elif tag == "br":
            self._nl(1)
        elif tag == "pre":                        # codigo vai cercado: "# comentario" nao vira titulo
            self.pre += 1
            self._nl()
            if self.pre == 1:
                self.out.append("```\n")
        elif tag in _BLOCO:
            self._nl()
        elif tag == "table":
            self.tabela = []
        elif tag == "tr" and self.tabela is not None:
            self.linha = []
        elif tag in ("td", "th") and self.linha is not None:
            self.celula = []

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in _IGNORAR:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6") or tag in _BLOCO:
            if tag == "pre" and self.pre:
                self.pre -= 1
                if not self.pre:
                    self._nl(1)
                    self.out.append("```")
            self._nl()
        elif tag in ("td", "th") and self.celula is not None and self.linha is not None:
            self.linha.append(" ".join("".join(self.celula).split()).replace("|", "/"))
            self.celula = None
        elif tag == "tr" and self.linha is not None and self.tabela is not None:
            if any(c for c in self.linha):
                self.tabela.append(self.linha)
            self.linha = None
        elif tag == "table" and self.tabela is not None:
            self._emitir_tabela(self.tabela)
            self.tabela = None

    def _emitir_tabela(self, rows):
        if not rows:
            return
        n = max(len(r) for r in rows)
        rows = [r + [""] * (n - len(r)) for r in rows]
        if len(rows) == 1 or n == 1:            # tabela de layout: vira texto
            self.out.append("\n" + "\n".join(" ".join(r) for r in rows) + "\n")
            return
        md = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * n] + ["| " + " | ".join(r) + " |" for r in rows[1:]]
        self.out.append("\n\n" + "\n".join(md) + "\n\n")

    def handle_data(self, data):
        if self._in_title:
            self.titulo += data
        if self.skip:
            return
        if self.celula is not None:
            self.celula.append(data)
        elif self.tabela is not None:
            return                               # texto solto entre celulas
        elif self.pre:
            self.out.append(data)
        else:
            self.out.append(" ".join(data.split()) + (" " if data[-1:].isspace() else ""))

    def markdown(self) -> str:
        texto = "".join(self.out)
        linhas = [ln.rstrip() if self.pre else " ".join(ln.split()) if not ln.lstrip().startswith("|") else ln.strip()
                  for ln in texto.splitlines()]
        out, vazias = [], 0
        for ln in linhas:
            vazias = vazias + 1 if not ln else 0
            if vazias <= 1:
                out.append(ln)
        return "\n".join(out).strip()


def html_para_markdown(html: str) -> tuple[str, str]:
    """Devolve (titulo, markdown)."""
    p = _Html2Md()
    p.feed(html)
    p.close()
    return " ".join(p.titulo.split()), p.markdown()


def ler_texto(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def epub_capitulos(path: Path) -> list[tuple[str, str]]:
    """[(titulo, markdown)] na ordem de leitura (spine do OPF). EPUB e um zip de XHTML; nada e executado."""
    from xml.etree import ElementTree as ET
    with zipfile.ZipFile(path) as z:
        nomes = set(z.namelist())
        opf = None
        if "META-INF/container.xml" in nomes:
            root = ET.fromstring(z.read("META-INF/container.xml"))
            el = next((e for e in root.iter() if e.tag.endswith("rootfile")), None)
            opf = el.get("full-path") if el is not None else None
        ordem: list[str] = []
        if opf and opf in nomes:
            base = posixpath.dirname(opf)
            root = ET.fromstring(z.read(opf))
            manifest = {e.get("id"): e.get("href") for e in root.iter() if e.tag.endswith("item")}
            for e in root.iter():
                if e.tag.endswith("itemref") and manifest.get(e.get("idref")):
                    ordem.append(posixpath.normpath(posixpath.join(base, manifest[e.get("idref")].split("#")[0])))
        if not ordem:                            # EPUB sem OPF valido: XHTML em ordem alfabetica
            ordem = sorted(n for n in nomes if n.lower().endswith((".xhtml", ".html", ".htm")))
        caps = []
        for n in ordem:
            if n not in nomes:
                continue
            titulo, md = html_para_markdown(z.read(n).decode("utf-8", errors="replace"))
            if md.strip():
                caps.append((titulo, md))
        return caps


def json_para_markdown(dado, nome: str = "") -> tuple[str, list]:
    """Devolve (markdown, tabelas). Listas de objetos com chaves parecidas viram tabela; o resto vira 'caminho: valor'
    agrupado por secao de primeiro nivel."""
    import pandas as pd
    tabelas: list[tuple[str, pd.DataFrame]] = []
    linhas: list[str] = []

    def eh_tabela(v):
        return isinstance(v, list) and len(v) >= 2 and all(isinstance(x, dict) for x in v) and \
            len({k for x in v for k in x}) <= 40

    def andar(v, caminho):
        if eh_tabela(v):
            df = pd.json_normalize(v, max_level=1).astype(str)
            tabelas.append((caminho or nome or "dados", df))
            linhas.append(f"{caminho or 'raiz'}: tabela com {len(df)} linhas (colunas: {', '.join(map(str, df.columns[:15]))})")
        elif isinstance(v, dict):
            for k, x in v.items():
                andar(x, f"{caminho}.{k}" if caminho else str(k))
        elif isinstance(v, list):
            for i, x in enumerate(v[:500]):
                andar(x, f"{caminho}[{i}]")
            if len(v) > 500:
                linhas.append(f"{caminho}: (+{len(v) - 500} itens nao listados)")
        else:
            linhas.append(f"{caminho or 'valor'}: {json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v}")

    if isinstance(dado, dict):
        partes = []
        for k, v in dado.items():
            antes = len(linhas)
            andar(v, str(k))
            partes.append(f"## {k}\n" + "\n".join(linhas[antes:]))
        return "\n\n".join(partes), tabelas
    andar(dado, "")
    return "\n".join(linhas), tabelas
