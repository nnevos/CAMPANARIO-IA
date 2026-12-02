"""Ingestao de documentos -> blocos de texto e TABELAS ESTRUTURADAS (DataFrames).

Principio: tabela nunca vira so texto corrido. Cada tabela e guardada como DataFrame (CSV) para
que o agente possa filtrar, ordenar e calcular com pandas, e tambem como texto Markdown para busca.

Motores (em ordem):
  PDF  -> Docling (se instalado; melhor layout/tabelas/OCR) -> pdfplumber (fallback)
  DOCX -> python-docx (paragrafos + tabelas na ordem do corpo, titulos como secao)
  XLSX/CSV -> pandas (cada planilha e uma tabela)
  MD/TXT -> texto + tabelas Markdown
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)


@dataclass
class Block:
    kind: str                 # "text" | "table"
    text: str
    page: int | None = None
    section: str | None = None
    table: pd.DataFrame | None = None
    title: str | None = None


@dataclass
class ParsedDocument:
    name: str
    path: str
    engine: str
    blocks: list[Block] = field(default_factory=list)


def _clean_df(rows: list[list]) -> pd.DataFrame | None:
    rows = [[("" if c is None else str(c).replace("\n", " ").strip()) for c in r] for r in rows]
    rows = [r for r in rows if any(r)]
    if len(rows) < 2 or max(len(r) for r in rows) < 2:
        return None
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    header = [h or f"col{i+1}" for i, h in enumerate(rows[0])]
    seen: dict[str, int] = {}
    for i, h in enumerate(header):  # nomes de coluna unicos
        if h in seen:
            seen[h] += 1
            header[i] = f"{h}_{seen[h]}"
        else:
            seen[h] = 0
    return pd.DataFrame(rows[1:], columns=header)


def df_to_markdown(df: pd.DataFrame, max_rows: int = 60) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, row in df.head(max_rows).iterrows():
        lines.append("| " + " | ".join(str(v) for v in row.tolist()) + " |")
    if len(df) > max_rows:
        lines.append(f"... ({len(df) - max_rows} linhas omitidas; use load_table)")
    return "\n".join(lines)


_MD_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _split_markdown(text: str, page: int | None = None) -> list[Block]:
    """Texto com titulos '#' e tabelas Markdown -> blocos."""
    blocks: list[Block] = []
    section = None
    buf: list[str] = []
    lines = text.splitlines()

    def flush():
        t = "\n".join(buf).strip()
        if t:
            blocks.append(Block("text", t, page, section))
        buf.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith("#"):
            flush()
            section = line.strip("# ").strip() or section
            buf.append(line)
            i += 1
            continue
        if "|" in line and i + 1 < len(lines) and _MD_SEP.match(lines[i + 1]):
            title = next((b for b in reversed(buf) if b.strip()), None)
            flush()
            rows = [[c.strip() for c in line.strip().strip("|").split("|")]]
            i += 2
            while i < len(lines) and "|" in lines[i]:
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            df = _clean_df(rows)
            if df is not None:
                blocks.append(Block("table", df_to_markdown(df), page, section, df,
                                    title=(title or section)))
            continue
        buf.append(line)
        i += 1
    flush()
    return blocks


def _pdf_docling(path: Path) -> ParsedDocument:
    from docling.document_converter import DocumentConverter  # type: ignore

    conv = DocumentConverter().convert(str(path)).document
    doc = ParsedDocument(path.name, str(path), "docling")
    section = None
    for item, _level in conv.iterate_items():
        label = str(getattr(item, "label", ""))
        page = item.prov[0].page_no if getattr(item, "prov", None) else None
        if "table" in label:
            df = item.export_to_dataframe()
            if df is not None and not df.empty:
                df.columns = [str(c) for c in df.columns]
                doc.blocks.append(Block("table", df_to_markdown(df), page, section,
                                        df.astype(str), title=section))
        elif getattr(item, "text", None):
            if "section_header" in label or "title" in label:
                section = item.text.strip()
            doc.blocks.append(Block("text", item.text, page, section))
    return doc


def _pdf_plumber(path: Path) -> ParsedDocument:
    import pdfplumber

    doc = ParsedDocument(path.name, str(path), "pdfplumber")
    with pdfplumber.open(str(path)) as pdf:
        for pno, page in enumerate(pdf.pages, start=1):
            found = page.find_tables()
            bboxes = [t.bbox for t in found]

            def outside(obj, bboxes=bboxes):
                x0, top = obj.get("x0", 0), obj.get("top", 0)
                return not any(b[0] - 1 <= x0 <= b[2] + 1 and b[1] - 1 <= top <= b[3] + 1
                               for b in bboxes)

            text = (page.filter(outside) if bboxes else page).extract_text() or ""
            # texto e tabelas na ordem vertical da pagina
            items: list[tuple[float, Block]] = []
            for t in found:
                df = _clean_df(t.extract())
                if df is None:
                    continue
                above = page.crop((0, max(0, t.bbox[1] - 40), page.width, t.bbox[1]))
                caption = ((above.extract_text() or "").strip().splitlines() or [""])[-1]
                items.append((t.bbox[1], Block("table", df_to_markdown(df), pno, None, df,
                                               title=caption or None)))
            if text.strip():
                items.append((-1.0, Block("text", text.strip(), pno, None)))
            for _, b in sorted(items, key=lambda x: x[0]):
                doc.blocks.append(b)
    return doc


def _docx(path: Path) -> ParsedDocument:
    import docx  # python-docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    d = docx.Document(str(path))
    doc = ParsedDocument(path.name, str(path), "python-docx")
    section, buf, last_par = None, [], None

    def flush():
        if buf:
            doc.blocks.append(Block("text", "\n".join(buf), None, section))
            buf.clear()

    for child in d.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, d)
            txt = p.text.strip()
            if not txt:
                continue
            if p.style is not None and p.style.name.lower().startswith(("heading", "título", "title")):
                flush()
                section = txt
            buf.append(txt)
            last_par = txt
        elif tag == "tbl":
            flush()
            t = Table(child, d)
            df = _clean_df([[c.text for c in r.cells] for r in t.rows])
            if df is not None:
                doc.blocks.append(Block("table", df_to_markdown(df), None, section, df,
                                        title=last_par or section))
    flush()
    return doc


def _spreadsheet(path: Path) -> ParsedDocument:
    doc = ParsedDocument(path.name, str(path), "pandas")
    if path.suffix.lower() == ".csv":
        sheets = {"csv": pd.read_csv(path, dtype=str, keep_default_na=False)}
    else:
        sheets = pd.read_excel(path, sheet_name=None, dtype=str, keep_default_na=False)
    for name, df in sheets.items():
        df.columns = [str(c) for c in df.columns]
        doc.blocks.append(Block("table", df_to_markdown(df), None, str(name), df, title=str(name)))
    return doc


def parse_file(path: str | Path, prefer_docling: bool = True) -> ParsedDocument:
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".pdf":
        if prefer_docling:
            try:
                return _pdf_docling(path)
            except ImportError:
                log.info("docling nao instalado; usando pdfplumber")
            except Exception as exc:  # docling falhou neste arquivo: registra e segue
                log.warning("docling falhou (%s); usando pdfplumber", exc)
        return _pdf_plumber(path)
    if ext == ".docx":
        return _docx(path)
    if ext in (".xlsx", ".xlsm", ".xls", ".csv"):
        return _spreadsheet(path)
    if ext in (".md", ".txt", ".markdown"):
        text = path.read_text(encoding="utf-8", errors="replace")
        return ParsedDocument(path.name, str(path), "markdown", _split_markdown(text))
    raise ValueError(f"formato nao suportado: {ext}")
