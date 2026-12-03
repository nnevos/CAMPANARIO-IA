"""Documentos de saida (sessao 11): Markdown -> .docx (python-docx) ou .pdf (reportlab).

Conversao de formato, nao decisao: o modelo escreve o conteudo em Markdown e escolhe o formato; aqui so se traduz a
estrutura (titulos, paragrafos, listas, tabelas, codigo, imagens ja salvas na pasta da conversa).
Imagens so sao lidas da pasta de arquivos da conversa (nome simples, sem caminhos).
"""
from __future__ import annotations

import io
import re
from pathlib import Path

_INLINE = re.compile(r"(\*\*[^*]+\*\*|__[^_]+__|\*[^*\s][^*]*\*|_[^_\s][^_]*_|`[^`]+`)")
_IMG = re.compile(r"^!\[([^\]]*)\]\(([^)\s]+)\)\s*$")
_NUM = re.compile(r"^\d+[.)]\s+")
IMG_EXT = {".png", ".jpg", ".jpeg"}


def parse(text: str) -> list[tuple]:
    """Blocos: (h, nivel, txt) (p, txt) (ul, [itens]) (ol, [itens]) (table, [linhas]) (code, txt) (img, alt, nome) (hr,)."""
    blocks: list[tuple] = []
    lines = text.replace("\r\n", "\n").split("\n")
    i, para = 0, []

    def flush():
        if para:
            blocks.append(("p", " ".join(s.strip() for s in para)))
            para.clear()

    while i < len(lines):
        raw = lines[i]
        line = raw.strip()
        if line.startswith("```"):
            flush()
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            blocks.append(("code", "\n".join(lines[i + 1:j])))
            i = j + 1
            continue
        if not line:
            flush()
        elif line.startswith("#") and line.lstrip("#").startswith(" "):
            flush()
            blocks.append(("h", min(len(line) - len(line.lstrip("#")), 4), line.lstrip("#").strip()))
        elif line in ("---", "***", "___"):
            flush()
            blocks.append(("hr",))
        elif _IMG.match(line):
            flush()
            m = _IMG.match(line)
            blocks.append(("img", m.group(1), Path(m.group(2)).name))
        elif line.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(set(c) <= set(":- ") for c in cells):           # linha separadora |---|:--:|
                    rows.append(cells)
                i += 1
            blocks.append(("table", rows))
            continue
        elif line[:2] in ("- ", "* ", "+ ") or _NUM.match(line):
            flush()
            kind = "ol" if _NUM.match(line) else "ul"
            items = []
            while i < len(lines):
                s = lines[i].strip()
                if kind == "ul" and s[:2] in ("- ", "* ", "+ "):
                    items.append(s[2:].strip())
                elif kind == "ol" and _NUM.match(s):
                    items.append(_NUM.sub("", s, 1).strip())
                elif s and items and lines[i].startswith(("  ", "\t")):    # continuacao do item
                    items[-1] += " " + s
                else:
                    break
                i += 1
            blocks.append((kind, items))
            continue
        else:
            para.append(line)
        i += 1
    flush()
    return blocks


def runs(text: str) -> list[tuple[str, str]]:
    """Trechos com estilo: [(estilo, texto)], estilo em {'', 'b', 'i', 'code'}."""
    out = []
    for part in _INLINE.split(text):
        if not part:
            continue
        if (part.startswith("**") and part.endswith("**")) or (part.startswith("__") and part.endswith("__")):
            out.append(("b", part[2:-2]))
        elif part.startswith("`") and part.endswith("`"):
            out.append(("code", part[1:-1]))
        elif len(part) > 2 and part[0] in "*_" and part[-1] == part[0]:
            out.append(("i", part[1:-1]))
        else:
            out.append(("", part))
    return out


def _image(folder: Path, name: str) -> Path | None:
    p = Path(folder) / Path(name).name
    return p if p.suffix.lower() in IMG_EXT and p.is_file() else None


# ---------------------------------------------------------------------------------------------- docx
def markdown_to_docx(text: str, folder: Path) -> tuple[bytes, list[str]]:
    from docx import Document
    from docx.shared import Inches, Pt

    doc = Document()
    missing: list[str] = []

    def fill(par, txt):
        for style, t in runs(txt):
            r = par.add_run(t)
            r.bold = style == "b"
            r.italic = style == "i"
            if style == "code":
                r.font.name = "Consolas"
                r.font.size = Pt(9.5)

    for b in parse(text):
        kind = b[0]
        if kind == "h":
            fill(doc.add_heading("", level=b[1] - 1), b[2])           # '#' = titulo do documento, '##' = secao
        elif kind == "p":
            fill(doc.add_paragraph(), b[1])
        elif kind in ("ul", "ol"):
            for it in b[1]:
                fill(doc.add_paragraph(style="List Bullet" if kind == "ul" else "List Number"), it)
        elif kind == "table" and b[1]:
            width = max(len(r) for r in b[1])
            table = doc.add_table(rows=len(b[1]), cols=width)
            table.style = "Table Grid"
            for ri, row in enumerate(b[1]):
                for ci in range(width):
                    cell = table.cell(ri, ci)
                    cell.text = ""
                    fill(cell.paragraphs[0], row[ci] if ci < len(row) else "")
                    if ri == 0:
                        for r in cell.paragraphs[0].runs:
                            r.bold = True
        elif kind == "code":
            p = doc.add_paragraph()
            r = p.add_run(b[1])
            r.font.name = "Consolas"
            r.font.size = Pt(9.5)
        elif kind == "img":
            path = _image(folder, b[2])
            if path is None:
                missing.append(b[2])
                continue
            doc.add_picture(str(path), width=Inches(6))
            if b[1]:
                cap = doc.add_paragraph()
                r = cap.add_run(b[1])
                r.italic = True
        elif kind == "hr":
            doc.add_paragraph("―" * 30)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue(), missing


# ---------------------------------------------------------------------------------------------- pdf
def _xml(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _markup(text: str) -> str:
    tags = {"b": ("<b>", "</b>"), "i": ("<i>", "</i>"), "code": ('<font face="Courier">', "</font>"), "": ("", "")}
    return "".join(tags[s][0] + _xml(t) + tags[s][1] for s, t in runs(text))


def markdown_to_pdf(text: str, folder: Path) -> tuple[bytes, list[str]]:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (HRFlowable, Image, ListFlowable, ListItem, Paragraph, Preformatted,
                                    SimpleDocTemplate, Spacer, Table, TableStyle)

    ss = getSampleStyleSheet()
    heads = {1: ss["Title"], 2: ss["Heading1"], 3: ss["Heading2"], 4: ss["Heading3"]}
    body, missing = [], []
    width = A4[0] - 4 * cm
    for b in parse(text):
        kind = b[0]
        if kind == "h":
            body.append(Paragraph(_markup(b[2]), heads[b[1]]))
        elif kind == "p":
            body.append(Paragraph(_markup(b[1]), ss["BodyText"]))
        elif kind in ("ul", "ol"):
            body.append(ListFlowable([ListItem(Paragraph(_markup(it), ss["BodyText"])) for it in b[1]],
                                     bulletType="bullet" if kind == "ul" else "1", leftIndent=14))
        elif kind == "table" and b[1]:
            n = max(len(r) for r in b[1])
            data = [[Paragraph(_markup(r[c] if c < len(r) else ""), ss["BodyText"]) for c in range(n)] for r in b[1]]
            t = Table(data, colWidths=[width / n] * n, repeatRows=1)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8ecef")),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            body += [t, Spacer(1, 8)]
        elif kind == "code":
            body.append(Preformatted(b[1], ss["Code"]))
        elif kind == "img":
            path = _image(folder, b[2])
            if path is None:
                missing.append(b[2])
                continue
            from reportlab.lib.utils import ImageReader

            iw, ih = ImageReader(str(path)).getSize()
            w = min(width, iw)
            body.append(Image(str(path), width=w, height=ih * w / iw))
            if b[1]:
                body.append(Paragraph(f"<i>{_xml(b[1])}</i>", ss["BodyText"]))
        elif kind == "hr":
            body.append(HRFlowable(width="100%", color=colors.grey))
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm,
                      bottomMargin=2 * cm).build(body or [Spacer(1, 1)])
    return buf.getvalue(), missing
