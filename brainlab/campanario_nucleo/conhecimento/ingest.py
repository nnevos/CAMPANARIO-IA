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
import warnings
import re
from collections.abc import Callable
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
    warnings: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)


class ImportCancelled(Exception):
    pass


Progress = Callable[[str, float | None, str], None]   # (etapa, fracao 0..1 ou None, detalhe)


def _noop(*_a) -> None:
    pass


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


def promote_header(df: pd.DataFrame) -> pd.DataFrame:
    """Cabecalho perdido na extracao (sessao 6, registro real com Docling: colunas '0', '1' e o cabecalho
    "Patente | Capacidades recebidas" como primeira linha de dados). Regra estrutural, nao de dominio: se TODAS as
    colunas sao indices numericos e a primeira linha esta completa e e predominantemente textual, ela vira o
    cabecalho. Nomes repetidos recebem sufixo."""
    if df is None or df.empty or len(df) < 2:
        return df
    if not all(re.fullmatch(r"\d+", str(c).strip()) for c in df.columns):
        return df
    first = [str(v).strip() for v in df.iloc[0].tolist()]
    if any(not v for v in first):
        return df
    numeric = sum(1 for v in first if re.fullmatch(r"[-+]?[\d.,%]+", v))
    if numeric > len(first) / 3:
        return df
    names, seen = [], {}
    for v in first:
        seen[v] = seen.get(v, 0) + 1
        names.append(v if seen[v] == 1 else f"{v} ({seen[v]})")
    out = df.iloc[1:].reset_index(drop=True)
    out.columns = names
    return out


def df_to_markdown(df: pd.DataFrame, max_rows: int = 60) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, row in df.head(max_rows).iterrows():
        lines.append("| " + " | ".join(str(v) for v in row.tolist()) + " |")
    if len(df) > max_rows:
        lines.append(f"... ({len(df) - max_rows} linhas omitidas)")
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


MIN_TEXT_CHARS = 25        # pagina com menos texto que isso e tratada como imagem (precisa de OCR)
DOCLING_BATCH = 8          # paginas por lote: progresso real e cancelamento entre lotes
_CONVERTERS: dict[bool, object] = {}   # modelos do Docling carregados uma vez por processo (com/sem OCR)


def text_layer(path: Path) -> list[int]:
    """Quantidade de caracteres extraiveis por pagina (camada de texto digital)."""
    from pypdf import PdfReader

    counts = []
    for page in PdfReader(str(path)).pages:
        try:
            counts.append(len((page.extract_text() or "").strip()))
        except Exception:  # pagina corrompida: trata como sem texto
            counts.append(0)
    return counts


def rotulos_de_pagina(path: Path) -> dict[str, int]:
    """Numeracao impressa definida no proprio PDF (PageLabels), quando difere da posicao no arquivo:
    {"319": 321, "iv": 4}. Vazio quando o PDF nao define rotulos ou eles coincidem com 1..n."""
    from pypdf import PdfReader

    try:
        labels = list(PdfReader(str(path)).page_labels)
    except Exception:  # noqa: BLE001 - PDF sem rotulos legiveis
        return {}
    out = {str(lab).strip(): i + 1 for i, lab in enumerate(labels) if str(lab).strip() and str(lab).strip() != str(i + 1)}
    return out if len(out) < 5000 else {}


def _docling_converter(ocr: bool):
    if ocr not in _CONVERTERS:
        from docling.datamodel.base_models import InputFormat  # type: ignore
        from docling.datamodel.pipeline_options import PdfPipelineOptions  # type: ignore
        from docling.document_converter import DocumentConverter, PdfFormatOption  # type: ignore

        opts = PdfPipelineOptions(do_ocr=ocr, do_table_structure=True)
        _CONVERTERS[ocr] = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
    return _CONVERTERS[ocr]


def _table_title(item, conv, last_text: tuple[str, int | None] | None, page, section) -> str | None:
    """Titulo da tabela com a mesma regra do caminho pdfplumber: legenda do Docling; senao a linha curta
    imediatamente anterior na mesma pagina; senao a secao. Assim os metadados nao dependem do extrator."""
    try:
        cap = (item.caption_text(conv) or "").strip()
    except Exception:  # API varia entre versoes do docling-core
        cap = ""
    if cap:
        return cap[:200]
    if last_text and last_text[1] == page and 0 < len(last_text[0]) <= 120:
        return last_text[0]
    return section


def _docling_blocks(conv, section: str | None) -> tuple[list[Block], str | None]:
    blocks: list[Block] = []
    last_text: tuple[str, int | None] | None = None
    for item, _level in conv.iterate_items():
        label = str(getattr(item, "label", ""))
        page = item.prov[0].page_no if getattr(item, "prov", None) else None
        if "table" in label:
            try:
                df = item.export_to_dataframe(doc=conv)
            except TypeError:
                df = item.export_to_dataframe()
            if df is not None and not df.empty:
                df.columns = [str(c) for c in df.columns]
                df = promote_header(df.astype(str))
                title = _table_title(item, conv, last_text, page, section)
                blocks.append(Block("table", df_to_markdown(df), page, section, df.astype(str), title=title))
            last_text = None
        elif getattr(item, "text", None):
            if "section_header" in label or "title" in label:
                section = item.text.strip()
            blocks.append(Block("text", item.text, page, section))
            last_text = (item.text.strip(), page)
    return blocks, section


def _linhas(words: list[dict], tol: float = 3.0) -> list[list[dict]]:
    """Palavras agrupadas em linhas pela altura (topo), cada linha da esquerda para a direita."""
    out: list[list[dict]] = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if out and abs(out[-1][0]["top"] - w["top"]) <= tol:
            out[-1].append(w)
        else:
            out.append([w])
    return [sorted(ln, key=lambda w: w["x0"]) for ln in out]


LEITURA_PDF = 2      # versao da leitura do caminho pdfplumber (2 = por colunas, M16.3); documentos antigos nao tem
GUTTER_MIN = 5.0     # pt: espaco minimo entre colunas (espaco entre palavras justificado fica abaixo disso)


def _calha(linhas: list[list[dict]], x0: float, x1: float) -> float | None:
    """Posicao x da separacao entre duas colunas: uma faixa vertical que a maioria das linhas atravessa com palavras
    dos dois lados e nenhuma palavra por cima. Geometria pura (nada de conteudo)."""
    if len(linhas) < 4 or x1 - x0 < 100:
        return None
    melhor, melhor_n = None, 0
    x = x0 + (x1 - x0) * 0.25
    while x <= x0 + (x1 - x0) * 0.75:
        n = 0
        for ln in linhas:
            esq = [w for w in ln if w["x1"] <= x]
            dir_ = [w for w in ln if w["x0"] >= x]
            if esq and dir_ and len(esq) + len(dir_) == len(ln) and dir_[0]["x0"] - esq[-1]["x1"] >= GUTTER_MIN:
                n += 1
        if n > melhor_n:
            melhor, melhor_n = x, n
        x += 2.0
    return melhor if melhor_n >= max(3, 0.5 * len(linhas)) else None


def _texto_por_colunas(words: list[dict], x0: float, x1: float, depth: int = 0) -> list[str]:
    """Texto na ordem de leitura de paginas em colunas. O `extract_text` do pdfplumber junta numa mesma linha
    palavras de colunas vizinhas que estao na mesma altura (ex.: regras de duas classes misturadas, M16.3). Aqui:
    trechos de linhas abaixo/acima de titulos de largura total sao lidos coluna por coluna."""
    linhas = _linhas(words)
    x = _calha(linhas, x0, x1) if depth < 2 else None
    if x is None:
        return [" ".join(w["text"] for w in ln) for ln in linhas]
    out: list[str] = []
    bloco: list[list[dict]] = []

    def flush():
        if bloco:
            esq = [w for ln in bloco for w in ln if w["x1"] <= x]
            dir_ = [w for ln in bloco for w in ln if w["x0"] >= x]
            out.extend(_texto_por_colunas(esq, x0, x, depth + 1))
            out.extend(_texto_por_colunas(dir_, x, x1, depth + 1))
            bloco.clear()

    for ln in linhas:
        if any(w["x0"] < x < w["x1"] for w in ln):     # linha de largura total (titulo, legenda): separa os blocos
            flush()
            out.append(" ".join(w["text"] for w in ln))
        else:
            bloco.append(ln)
    flush()
    return out


def _plumber_pages(path: Path, pages: list[int]) -> list[Block]:
    """Extrai as paginas indicadas (1-based) com pdfplumber: texto + tabelas na ordem vertical."""
    import pdfplumber

    out: list[Block] = []
    with pdfplumber.open(str(path)) as pdf:
        for pno in pages:
            page = pdf.pages[pno - 1]
            found = page.find_tables()
            bboxes = [t.bbox for t in found]

            def outside(obj, bboxes=bboxes):
                x0, top = obj.get("x0", 0), obj.get("top", 0)
                return not any(b[0] - 1 <= x0 <= b[2] + 1 and b[1] - 1 <= top <= b[3] + 1 for b in bboxes)

            region = page.filter(outside) if bboxes else page
            try:
                words = region.extract_words()
                text = "\n".join(_texto_por_colunas(words, 0.0, float(page.width))) if words else ""
            except Exception:  # noqa: BLE001 - pagina atipica: extracao linear de antes
                text = region.extract_text() or ""
            items: list[tuple[float, Block]] = []
            for t in found:
                df = _clean_df(t.extract())
                if df is None:
                    continue
                above = page.crop((0, max(0, t.bbox[1] - 40), page.width, t.bbox[1]))
                caption = ((above.extract_text() or "").strip().splitlines() or [""])[-1]
                items.append((t.bbox[1], Block("table", df_to_markdown(df), pno, None, df, title=caption or None)))
            if text.strip():
                items.append((-1.0, Block("text", text.strip(), pno, None)))
            out.extend(b for _, b in sorted(items, key=lambda x: x[0]))
    return out


def _pdf(path: Path, prefer_docling: bool, progress: Progress, cancel) -> ParsedDocument:
    progress("analisando camada de texto", 0.0, path.name)
    counts = text_layer(path)
    n = len(counts)
    textless = [i + 1 for i, c in enumerate(counts) if c < MIN_TEXT_CHARS]
    doc = ParsedDocument(path.name, str(path), "pdfplumber",
                         stats={"pages": n, "pages_without_text": len(textless), "ocr_pages": 0, "batches": [],
                                "leitura_pdf": LEITURA_PDF})
    rotulos = rotulos_de_pagina(path)
    if rotulos:
        doc.stats["rotulos"] = rotulos
    docling_ok = False
    if prefer_docling:
        try:
            import docling  # noqa: F401  # type: ignore
            docling_ok = True
        except ImportError:
            doc.warnings.append("Docling nao instalado: usando pdfplumber (tabelas complexas e OCR indisponiveis)")
    section = None
    engines = set()
    for start in range(1, n + 1, DOCLING_BATCH):
        if cancel is not None and cancel.is_set():
            raise ImportCancelled()
        end = min(n, start + DOCLING_BATCH - 1)
        pages = list(range(start, end + 1))
        need_ocr = any(p in textless for p in pages)
        detail = f"paginas {start}-{end} de {n}" + (" (com OCR)" if need_ocr and docling_ok else "")
        if docling_ok and need_ocr not in _CONVERTERS:
            progress("extraindo", (start - 1) / max(n, 1),
                     detail + " — carregando modelos do Docling" + (" e do OCR" if need_ocr else ""))
        else:
            progress("extraindo", (start - 1) / max(n, 1), detail)
        engine = "pdfplumber"
        if docling_ok:
            try:
                logging.getLogger("RapidOCR").setLevel(logging.ERROR)  # avisos de "resultado vazio" sao ruido
                with warnings.catch_warnings():   # avisos de depreciacao internos do Docling (nao do nosso uso)
                    warnings.filterwarnings("ignore", category=DeprecationWarning)
                    res = _docling_converter(need_ocr).convert(str(path), page_range=(start, end),
                                                               raises_on_error=False)
                if str(getattr(res, "status", "")).lower().endswith(("success", "partial_success")):
                    blocks, section = _docling_blocks(res.document, section)
                    doc.blocks.extend(blocks)
                    engine = "docling+ocr" if need_ocr else "docling"
                    if need_ocr:
                        doc.stats["ocr_pages"] += sum(1 for p in pages if p in textless)
                else:
                    doc.warnings.append(f"Docling falhou em {detail} ({getattr(res, 'status', '?')}); usado pdfplumber")
                    doc.blocks.extend(_plumber_pages(path, pages))
            except ImportCancelled:
                raise
            except Exception as exc:  # falha do Docling neste lote: registra e cai para pdfplumber
                doc.warnings.append(f"Docling falhou em {detail}: {exc}; usado pdfplumber")
                doc.blocks.extend(_plumber_pages(path, pages))
        else:
            doc.blocks.extend(_plumber_pages(path, pages))
        engines.add(engine)
        doc.stats["batches"].append({"pages": [start, end], "engine": engine, "ocr": need_ocr and docling_ok})
    if textless and not docling_ok:
        doc.warnings.append(f"{len(textless)} pagina(s) sem camada de texto e sem OCR disponivel: conteudo dessas "
                            "paginas nao foi extraido (instale o Docling pelo SETUP.bat)")
    doc.engine = "+".join(sorted(engines)) or "pdfplumber"
    progress("extraindo", 1.0, f"{n} paginas")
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


def parse_file(path: str | Path, prefer_docling: bool = True, progress: Progress | None = None,
               cancel=None) -> ParsedDocument:
    """cancel: threading.Event opcional (verificado entre lotes de paginas)."""
    path = Path(path)
    ext = path.suffix.lower()
    progress = progress or _noop
    if ext == ".pdf":
        return _pdf(path, prefer_docling, progress, cancel)
    progress("extraindo", None, path.name)
    if ext == ".docx":
        return _docx(path)
    if ext in (".xlsx", ".xlsm", ".xls", ".csv"):
        return _spreadsheet(path)
    if ext in (".md", ".txt", ".markdown"):
        text = path.read_text(encoding="utf-8", errors="replace")
        return ParsedDocument(path.name, str(path), "markdown", _split_markdown(text))
    if ext in (".html", ".htm", ".xhtml"):
        from .formatos import html_para_markdown, ler_texto
        titulo, md = html_para_markdown(ler_texto(path))
        doc = ParsedDocument(path.name, str(path), "html", _split_markdown(md))
        if titulo:
            doc.stats["titulo"] = titulo
        return doc
    if ext == ".epub":
        from .formatos import epub_capitulos
        doc = ParsedDocument(path.name, str(path), "epub")
        for i, (titulo, md) in enumerate(epub_capitulos(path), 1):
            # cada capitulo conta como uma "pagina": as citacoes apontam para o capitulo
            for blk in _split_markdown(md, page=i):
                blk.section = blk.section or titulo or f"capitulo {i}"
                doc.blocks.append(blk)
        if not doc.blocks:
            doc.warnings.append("EPUB sem texto extraivel (pode ser so imagens ou protegido por DRM)")
        return doc
    if ext == ".json":
        import json as _json
        from .formatos import json_para_markdown, ler_texto
        try:
            dado = _json.loads(ler_texto(path))
        except ValueError as exc:
            raise ValueError(f"JSON invalido: {exc}") from None
        md, tabelas = json_para_markdown(dado, path.stem)
        doc = ParsedDocument(path.name, str(path), "json", _split_markdown(md))
        for nome, df in tabelas[:30]:
            df.columns = [str(c) for c in df.columns]
            doc.blocks.append(Block("table", df_to_markdown(df), None, nome, df, title=nome))
        return doc
    raise ValueError(f"formato nao suportado: {ext}")
