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
import statistics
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
    absorvidas: list = field(default_factory=list)   # M16.9: secoes minusculas juntadas a este trecho (store)
    antes: list = field(default_factory=list)        # M16.10: secoes juntadas que vem ANTES da secao dona (titulo solto)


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
        # M16.9: contar ou somar so as linhas visiveis da um total errado; o aviso diz onde esta a tabela inteira
        lines.append(f"... ({len(df) - max_rows} de {len(df)} linhas omitidas aqui; para contar, somar ou filtrar use "
                     "a tabela inteira: abrir_tabela com o id da tabela e executar_codigo)")
    return "\n".join(lines)


_MD_TITULO = re.compile(r"^(#{1,6})(?:\s+(.*?))?\s*#*\s*$")   # titulo ATX na coluna 0 (recuado = exemplo de codigo)
_MD_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


LEITURA_TXT = 3   # M16.10: alvos de link do RST ignorados; M16.4: titulos de texto puro pela tipografia; M16.8/M16.9: titulos sublinhados e codigo ignorado

_ADORNO = set("=-~^*\"+#`':.<>_")     # caracteres de sublinhado de titulo do reStructuredText
_CERCA = re.compile(r"^\s{0,3}(`{3,}|~{3,})")    # bloco de codigo cercado do Markdown


def _sublinhado(ln: str) -> str | None:
    """Linha que so repete um caractere de adorno (>= 3): '=====', '-----', '^^^^'. Devolve o caractere."""
    t = ln.rstrip()
    return t[0] if len(t) >= 3 and t[0] in _ADORNO and len(set(t)) == 1 and not ln[:1].isspace() else None


def titulos_marcados(lines: list[str], formato: str = "markdown") -> dict[int, tuple[int, str, int]]:
    """Titulos que a SINTAXE do formato marca (nunca o significado do texto): {linha: (nivel, titulo, linhas usadas)}.
    - Markdown: '#' (ATX) e titulo sublinhado com '=' ou '-' (Setext), fora de blocos de codigo cercados.
    - reStructuredText (e texto puro que o use): titulo sublinhado (opcionalmente sobrelinhado) por um caractere de
      adorno repetido pelo menos do tamanho do titulo; o nivel e a ordem em que cada estilo aparece (regra do RST).
    Linha comecada por '#' dentro de codigo ("# comentario", "#include") nunca e titulo. M16.9: antes, comentarios de
    exemplos de codigo viravam secoes e titulos sublinhados se perdiam (documentacao Python/Linux em RST)."""
    out: dict[int, tuple[int, str, int]] = {}
    estilos: list[tuple[str, bool]] = []
    cerca = None
    i = 0
    while i < len(lines):
        ln = lines[i]
        m = _CERCA.match(ln) if formato == "markdown" else None
        if m:
            cerca = None if cerca and ln.strip().startswith(cerca) else (cerca or m.group(1)[:3])
            i += 1
            continue
        if cerca:
            i += 1
            continue
        prox = lines[i + 1] if i + 1 < len(lines) else ""
        antes_vazia = i == 0 or not lines[i - 1].strip()
        texto = ln.strip()
        if formato == "markdown":
            cab = _MD_TITULO.match(ln)
            if cab and (cab.group(2) or "").strip():
                out[i] = (len(cab.group(1)), cab.group(2).strip(), 1)
                i += 1
                continue
            sub = _sublinhado(prox)
            if (texto and antes_vazia and sub in ("=", "-") and not ln[:1].isspace() and _sublinhado(ln) is None
                    and not texto.startswith(("|", "-", "*", "+", ">")) and len(prox.strip()) >= 3):
                out[i] = (1 if sub == "=" else 2, texto, 2)
                i += 2
                continue
        else:
            sobre = _sublinhado(ln)
            if sobre and prox.strip() and i + 2 < len(lines) and _sublinhado(lines[i + 2]) == sobre \
                    and len(lines[i + 2].rstrip()) >= len(prox.strip()):
                estilo = (sobre, True)
                if estilo not in estilos:
                    estilos.append(estilo)
                out[i] = (estilos.index(estilo) + 1, prox.strip(), 3)
                i += 3
                continue
            sub = _sublinhado(prox)
            if (sub and texto and antes_vazia and not ln[:1].isspace() and _sublinhado(ln) is None
                    and len(prox.rstrip()) >= len(ln.rstrip()) and any(c.isalnum() for c in texto)):
                estilo = (sub, False)
                if estilo not in estilos:
                    estilos.append(estilo)
                out[i] = (estilos.index(estilo) + 1, texto, 2)
                i += 2
                continue
        i += 1
    return out


def _titulos_texto_puro(text: str) -> str:
    """TXT exportado de livro/PDF nao tem '#': os titulos sao linhas curtas, sozinhas e em maiusculas
    ("TRILHAS DE ESPECIALISTA"). Sem isso, nenhum trecho do TXT tinha secao. So tipografia (caixa, tamanho e
    proporcao de letras), nunca o significado das palavras; linhas de dados ("AGI 1 FOR 3 INT 0") nao contam.
    M16.9: so desiste quando ha titulos de verdade na sintaxe do autor (um '#include' de exemplo nao conta)."""
    linhas = text.splitlines()
    if titulos_marcados(linhas, "markdown") or titulos_marcados(linhas, "rst"):
        return text                                      # ja tem marcacao de titulo: respeita a do autor
    out = []
    for i, ln in enumerate(linhas):
        t = ln.strip()
        sozinha = (i == 0 or not linhas[i - 1].strip()) and (i + 1 >= len(linhas) or not linhas[i + 1].strip())
        visiveis = [c for c in t if not c.isspace()]
        letras = [c for c in visiveis if c.isalpha()]
        if (sozinha and 3 <= len(t) <= 70 and not t.startswith("|") and len(letras) >= 3
                and not any(c.islower() for c in letras) and len(letras) >= 0.8 * len(visiveis)):
            out.append("## " + t)
        else:
            out.append(ln)
    return "\n".join(out)


def formato_de_texto(text: str, ext: str) -> str:
    """Qual sintaxe de titulos o texto usa: .rst e texto puro com titulos sublinhados no estilo RST -> 'rst'."""
    if ext in (".rst", ".rest"):
        return "rst"
    if ext == ".txt":
        linhas = text.splitlines()
        md, rst = titulos_marcados(linhas, "markdown"), titulos_marcados(linhas, "rst")
        # sublinhado com '=' ou '-' vale nas duas sintaxes; com '#' (ATX) e Markdown; com outros adornos, RST
        if rst and len(rst) >= len(md) and not any(u == 1 for _, _, u in md.values()):
            return "rst"
    return "markdown"


def _split_markdown(text: str, page: int | None = None, formato: str = "markdown") -> list[Block]:
    """Texto com titulos e tabelas Markdown -> blocos. M16.8: a secao e o CAMINHO de titulos pelo nivel (como no
    PDF): "### 3.2 Excecao" fica "Protocolo > 3. Envio > 3.2 Excecao". M16.9: os titulos vem de `titulos_marcados`
    (ATX, Setext, RST; nunca '#' dentro de codigo)."""
    blocks: list[Block] = []
    section = None
    pilha: list[tuple[float, str]] = []
    buf: list[str] = []
    lines = text.splitlines()
    titulos = titulos_marcados(lines, formato)
    em_codigo = False

    def flush():
        t = "\n".join(buf).strip()
        if t:
            blocks.append(Block("text", t, page, section))
        buf.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        if i in titulos:
            nivel, titulo, usadas = titulos[i]
            flush()
            _empilha(pilha, -nivel, titulo)
            section = _secao(pilha)
            buf.append(line if usadas == 1 else titulo)     # '#' fica como estava; sublinhado nao vira texto
            i += usadas
            continue
        if formato == "markdown" and _CERCA.match(line):
            em_codigo = not em_codigo
        if not em_codigo and "|" in line and i + 1 < len(lines) and _MD_SEP.match(lines[i + 1]):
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
        if formato == "rst" and _RST_ALVO.match(line):
            i += 1                  # M16.10 (F2): alvo de link do RST (".. _nome:") e marcacao invisivel, nao texto
            continue
        buf.append(line)
        i += 1
    flush()
    return blocks


_RST_ALVO = re.compile(r"^\.\. _[^:\s][^:]*:\s*$")    # sintaxe de alvo de hiperlink do reStructuredText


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


def _docling_blocks(conv, section: str | None, secoes: list | None = None) -> tuple[list[Block], str | None]:
    """`secoes`: pilha (nivel, titulo) entre lotes. M16.3.1: antes a secao era so o ULTIMO titulo ("Trilhas" perdia o
    "Ocultista" de cima); agora e o caminho, quando o Docling informa o nivel do titulo (titulo de documento = topo)."""
    secoes = secoes if secoes is not None else []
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
                nivel = 0 if "title" in label and "section" not in label else int(getattr(item, "level", 1) or 1)
                _empilha(secoes, -float(nivel), item.text.strip())    # nivel 1 acima do 2: inverte para a pilha
                section = _secao(secoes)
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


LEITURA_PDF = 4      # versao da leitura do caminho pdfplumber (2 = por colunas, M16.3; 3 = + caminho de secao, M16.3.1; 4 = tabelas na ordem, titulo em negrito, sem cabecalho/rodape corrido, M16.9); documentos antigos nao tem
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


def _linhas_por_colunas(words: list[dict], x0: float, x1: float, depth: int = 0) -> list[list[dict]]:
    """Linhas (listas de palavras) na ordem de leitura de paginas em colunas. O `extract_text` do pdfplumber junta
    numa mesma linha palavras de colunas vizinhas que estao na mesma altura (ex.: regras de duas classes misturadas,
    M16.3). Aqui: trechos de linhas abaixo/acima de titulos de largura total sao lidos coluna por coluna."""
    linhas = _linhas(words)
    x = _calha(linhas, x0, x1) if depth < 2 else None
    if x is None:
        return linhas
    out: list[list[dict]] = []
    bloco: list[list[dict]] = []

    def flush():
        if bloco:
            esq = [w for ln in bloco for w in ln if w["x1"] <= x]
            dir_ = [w for ln in bloco for w in ln if w["x0"] >= x]
            out.extend(_linhas_por_colunas(esq, x0, x, depth + 1))
            out.extend(_linhas_por_colunas(dir_, x, x1, depth + 1))
            bloco.clear()

    for ln in linhas:
        if any(w["x0"] < x < w["x1"] for w in ln):     # linha de largura total (titulo, legenda): separa os blocos
            flush()
            out.append(ln)
        else:
            bloco.append(ln)
    flush()
    return out


def _texto_por_colunas(words: list[dict], x0: float, x1: float, depth: int = 0) -> list[str]:
    return [" ".join(w["text"] for w in ln) for ln in _linhas_por_colunas(words, x0, x1, depth)]


TITULO_FATOR = 1.15     # linha com fonte >= 15% maior que o corpo da pagina = titulo (geometria, nao conteudo)
SECAO_NIVEIS = 8        # M16.10: teto de exibicao do caminho (raiz + os mais proximos); a pilha guarda TODOS os niveis


def _tamanho(ln: list[dict]) -> float:
    tams = [w.get("size") or 0 for w in ln]
    return statistics.median(tams) if tams else 0.0


def _corpo(linhas: list[list[dict]]) -> float:
    """Tamanho de fonte do corpo: o mais frequente, ponderado pelo numero de caracteres."""
    peso: dict[float, int] = {}
    for ln in linhas:
        for w in ln:
            k = round(w.get("size") or 0, 1)
            peso[k] = peso.get(k, 0) + len(w["text"])
    return max(peso, key=peso.get) if peso else 0.0


def _secao(pilha: list[tuple[float, str]]) -> str | None:
    """Caminho de titulos do trecho. M16.10 (auditoria M16.9, F1): a pilha era cortada nos 3 ultimos niveis e a raiz se
    perdia de vez (no sqlite, "Explanation" virava topo do documento). Agora a pilha guarda todos os niveis; so a
    exibicao de caminhos muito fundos (> SECAO_NIVEIS) omite niveis do meio, mantendo sempre a raiz."""
    nomes = [t for _, t in pilha]
    if len(nomes) > SECAO_NIVEIS:
        nomes = nomes[:1] + nomes[-(SECAO_NIVEIS - 1):]
    return " > ".join(nomes) or None


def _empilha(pilha: list[tuple[float, str]], nivel: float, texto: str) -> None:
    """Titulo de nivel `nivel` (maior = mais alto): fecha os titulos de nivel igual ou menor e entra na pilha."""
    while pilha and pilha[-1][0] <= nivel + 0.01:
        pilha.pop()
    pilha.append((nivel, texto[:120]))


_NEGRITO = re.compile(r"(?i)bold|black|heavy|semibold|demibold|,b$|-b$")   # nome da FONTE (metadado), nao texto
MARGEM = 0.08           # faixa do alto e do pe da pagina onde ficam cabecalho e rodape corridos


def _negrito(ln: list[dict]) -> bool:
    return bool(ln) and all(_NEGRITO.search(str(w.get("fontname") or "")) for w in ln)


def _plumber_pages(path: Path, pages: list[int], estado: dict | None = None) -> list[Block]:
    """Extrai as paginas indicadas (1-based) com pdfplumber: texto + tabelas na ordem de leitura.
    M16.3.1: titulos pelo tamanho da fonte formam um caminho de secao que atravessa paginas (`estado` guarda a pilha
    entre lotes). M16.9 (medido no relatorio da bateria m169):
    - tabelas entram na posicao vertical em que aparecem (antes iam todas para o fim da pagina, depois de secoes
      seguintes);
    - linha inteira em negrito com fonte >= corpo tambem e titulo (subtitulos de relatorio/artigo costumam ter o
      tamanho do corpo), e o limiar de tamanho tolera arredondamento (11,4999 contra 11,5);
    - linhas na faixa do alto/pe da pagina sao anotadas em `estado["margem"]` para `_tirar_moldura`."""
    import pdfplumber

    estado = estado if estado is not None else {}
    pilha: list[tuple[float, str]] = estado.setdefault("pilha", [])
    margem: list[tuple[int, str]] = estado.setdefault("margem", [])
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
            tabelas = []
            for t in sorted(found, key=lambda t: t.bbox[1]):
                df = _clean_df(t.extract())
                if df is None:
                    continue
                above = page.crop((0, max(0, t.bbox[1] - 40), page.width, t.bbox[1]))
                caption = ((above.extract_text() or "").strip().splitlines() or [""])[-1]
                tabelas.append((t.bbox[1], df, caption or None))
            blocos: list[Block] = []

            def poe_tabelas(ate: float, buf: list[str]) -> None:
                while tabelas and tabelas[0][0] <= ate:
                    _, df, caption = tabelas.pop(0)
                    if buf:
                        blocos.append(Block("text", "\n".join(buf), pno, _secao(pilha)))
                        buf.clear()
                    blocos.append(Block("table", df_to_markdown(df), pno, _secao(pilha), df, title=caption))
            try:
                linhas = _linhas_por_colunas(region.extract_words(extra_attrs=["size", "fontname"]), 0.0,
                                             float(page.width))
                corpo = _corpo(linhas)
                altura = float(page.height or 0)
                buf: list[str] = []
                i = 0
                while i < len(linhas):
                    ln = linhas[i]
                    texto = " ".join(w["text"] for w in ln)
                    topo = ln[0].get("top", 0)
                    poe_tabelas(topo, buf)
                    if altura and (topo < altura * MARGEM or topo > altura * (1 - MARGEM)):
                        margem.append((pno, texto))
                    tam = _tamanho(ln)
                    negrito = _negrito(ln)
                    curto = len(texto) <= 90 and any(c.isalpha() for c in texto)
                    titulo = corpo and curto and (tam >= corpo * TITULO_FATOR - 0.05 or (
                        negrito and tam >= corpo - 0.05 and not texto.rstrip().endswith((".", ",", ";"))))
                    if titulo:
                        partes = [texto]                    # titulo quebrado em varias linhas do mesmo tamanho
                        while i + 1 < len(linhas) and abs(_tamanho(linhas[i + 1]) - tam) < 0.3 and \
                                _negrito(linhas[i + 1]) == negrito and len(" ".join(partes)) < 90:
                            i += 1
                            partes.append(" ".join(w["text"] for w in linhas[i]))
                        if buf:
                            blocos.append(Block("text", "\n".join(buf), pno, _secao(pilha)))
                            buf = []
                        _empilha(pilha, tam + (0.01 if negrito else 0.0), " ".join(partes))
                        buf.extend(partes)
                    else:
                        buf.append(texto)
                    i += 1
                poe_tabelas(float("inf"), buf)
                if buf:
                    blocos.append(Block("text", "\n".join(buf), pno, _secao(pilha)))
            except Exception:  # noqa: BLE001 - pagina atipica: extracao linear de antes
                t = region.extract_text() or ""
                blocos = [Block("text", t.strip(), pno, _secao(pilha))] if t.strip() else []
                for _, df, caption in tabelas:
                    blocos.append(Block("table", df_to_markdown(df), pno, _secao(pilha), df, title=caption))
            out.extend(b for b in blocos if b.text.strip())
    return out


def _tirar_moldura(blocks: list[Block], margem: list[tuple[int, str]], paginas: int) -> list[str]:
    """Cabecalho e rodape corridos: a mesma linha (numeros ignorados: "Pagina 2", "Pagina 3") na faixa do alto ou do pe
    de varias paginas. Sai do texto dos trechos (a pagina continua registrada no trecho); conteudo que so aparece uma
    vez nunca sai. Devolve as linhas removidas (para o aviso)."""
    def chave(t: str) -> str:
        return " ".join("".join(c for c in t if not c.isdigit()).split()).lower()
    pags: dict[str, set] = {}
    for pno, t in margem:
        pags.setdefault(chave(t), set()).add(pno)
    minimo = max(2, int(paginas * 0.3))
    moldura = {k for k, v in pags.items() if k and len(v) >= minimo}
    if not moldura:
        return []
    tirar: dict[int, set] = {}
    for pno, t in margem:
        if chave(t) in moldura:
            tirar.setdefault(pno, set()).add(t)
    for b in blocks:
        if b.kind == "text" and b.page in tirar:
            linhas = b.text.split("\n")
            b.text = "\n".join(x for x in linhas if x not in tirar[b.page])
    blocks[:] = [b for b in blocks if b.text.strip()]
    return sorted(moldura)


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
    secoes: list = []                     # pilha de titulos do Docling (nivel, texto) entre lotes
    estado_plumber: dict = {}             # pilha de titulos do caminho pdfplumber entre lotes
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
                    blocks, section = _docling_blocks(res.document, section, secoes)
                    doc.blocks.extend(blocks)
                    engine = "docling+ocr" if need_ocr else "docling"
                    if need_ocr:
                        doc.stats["ocr_pages"] += sum(1 for p in pages if p in textless)
                else:
                    doc.warnings.append(f"Docling falhou em {detail} ({getattr(res, 'status', '?')}); usado pdfplumber")
                    doc.blocks.extend(_plumber_pages(path, pages, estado_plumber))
            except ImportCancelled:
                raise
            except Exception as exc:  # falha do Docling neste lote: registra e cai para pdfplumber
                doc.warnings.append(f"Docling falhou em {detail}: {exc}; usado pdfplumber")
                doc.blocks.extend(_plumber_pages(path, pages, estado_plumber))
        else:
            doc.blocks.extend(_plumber_pages(path, pages, estado_plumber))
        engines.add(engine)
        doc.stats["batches"].append({"pages": [start, end], "engine": engine, "ocr": need_ocr and docling_ok})
    if estado_plumber.get("margem"):
        removidas = _tirar_moldura(doc.blocks, estado_plumber["margem"], n)
        if removidas:
            doc.stats["moldura_removida"] = removidas[:10]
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
    pilha: list[tuple[float, str]] = []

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
            estilo = p.style.name.lower() if p.style is not None else ""
            if estilo.startswith(("heading", "título", "titulo", "title")):
                flush()
                num = "".join(c for c in estilo if c.isdigit())       # "Heading 2" -> 2; "Title" -> 0
                _empilha(pilha, -(int(num) if num else (0 if estilo.startswith("title") else 1)), txt)
                section = _secao(pilha)       # M16.8: caminho de titulos, como no PDF e no Markdown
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
    formulas = _formulas_xlsx(path) if path.suffix.lower() in (".xlsx", ".xlsm") else {}
    for name, df in sheets.items():
        df.columns = [str(c) for c in df.columns]
        titulo = str(name)
        f = formulas.get(str(name))
        if f and f["total"]:
            # M17-E2: o valor de uma formula e o ULTIMO calculado pelo Excel (cache do arquivo). Sem cache (arquivo
            # gerado por programa e nunca aberto no Excel), a celula chega vazia: e ausente, nao zero.
            nota = f"{f['total']} celulas com formula"
            if f["sem_valor"]:
                nota += f", {f['sem_valor']} sem valor calculado no arquivo (ausentes: {', '.join(f['exemplos'])})"
                doc.warnings.append(f"Aba {name}: {f['sem_valor']} formulas sem valor calculado (ex.: "
                                    f"{', '.join(f['exemplos'])}); esses valores estao ausentes, nao sao zero.")
            titulo = f"{name} ({nota})"
        doc.blocks.append(Block("table", df_to_markdown(df), None, str(name), df, title=titulo))
    return doc


def _formulas_xlsx(path: Path) -> dict:
    """Por aba: quantas celulas tem formula e quantas nao trazem o valor calculado (openpyxl, leitura apenas)."""
    try:
        import openpyxl
        com_formula = openpyxl.load_workbook(path, data_only=False, read_only=True)
        valores = openpyxl.load_workbook(path, data_only=True, read_only=True)
    except Exception:  # noqa: BLE001 - sem openpyxl ou arquivo exotico: segue so com os valores do pandas
        return {}
    out = {}
    for ws in com_formula.worksheets:
        wv = valores[ws.title]
        total, sem, exemplos = 0, 0, []
        for row_f, row_v in zip(ws.iter_rows(), wv.iter_rows()):
            for cf, cv in zip(row_f, row_v):
                if isinstance(cf.value, str) and cf.value.startswith("="):
                    total += 1
                    if cv.value is None:
                        sem += 1
                        if len(exemplos) < 5:
                            exemplos.append(cf.coordinate)
        out[ws.title] = {"total": total, "sem_valor": sem, "exemplos": exemplos}
    com_formula.close()
    valores.close()
    return out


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
    if ext in (".md", ".txt", ".markdown", ".rst", ".rest"):
        text = path.read_text(encoding="utf-8", errors="replace")
        formato = formato_de_texto(text, ext)
        if ext == ".txt" and formato == "markdown":
            text = _titulos_texto_puro(text)
        doc = ParsedDocument(path.name, str(path), "restructuredtext" if formato == "rst" else "markdown",
                             _split_markdown(text, formato=formato))
        doc.stats["leitura_txt"] = LEITURA_TXT if ext in (".txt", ".rst", ".rest") else None
        return doc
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
