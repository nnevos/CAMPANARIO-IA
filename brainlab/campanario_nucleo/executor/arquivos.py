"""Capacidade 1 — Gerenciador de Arquivos (M17).

Regras:
- caminho relativo = pasta de trabalho da conversa (a mesma de `salvar_arquivo`, aparece em Arquivos);
- dentro das pastas permitidas (`Settings.executor_pastas`; padrao: a pasta de trabalho e as pastas pessoais
  Documentos, Area de Trabalho, Downloads, Musica, Imagens, Videos): ler = 0, criar = 1, alterar = 2;
- fora delas: nivel 3 (aprovacao); dados do proprio Campanario (bancos, configuracoes): nunca escritos;
- nada e sobrescrito sem `sobrescrever=true`, e o que seria perdido vira uma VERSAO guardada antes;
- excluir = mover para a lixeira do Campanario (nivel 4, restauravel com `restaurar`);
- toda escrita e conferida depois (existe, tamanho, hash) antes de dizer que foi feita.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import shutil
import time
from pathlib import Path

from .registro import Ctx, Falha, arg, operacao, resultado

TEXTO = {".txt", ".md", ".csv", ".tsv", ".json", ".py", ".js", ".ts", ".html", ".htm", ".css", ".xml", ".yaml", ".yml",
         ".ini", ".cfg", ".toml", ".log", ".sql", ".bat", ".ps1", ".sh", ".rst", ".jsx", ".tsx", ".java", ".c", ".cpp",
         ".h", ".cs", ".go", ".rs", ".php", ".rb", ".kt", ".swift", ".lua", ".r", ".tex", ".env.example"}
MAX_LER = 60_000
MAX_LISTA = 300
IGNORAR = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache", "$RECYCLE.BIN"}


# --------------------------------------------------------------------------- caminhos e niveis
def pastas_padrao(area: Path | None) -> list[Path]:
    casa = Path.home()
    nomes = ["Documents", "Documentos", "Desktop", "Área de Trabalho", "Downloads", "Music", "Músicas", "Pictures",
             "Imagens", "Videos", "Vídeos"]
    out = [area] if area else []
    for n in nomes:
        p = casa / n
        if p.exists():
            out.append(p)
    try:                                   # OneDrive costuma redirecionar Documentos e Area de Trabalho
        od = Path(os.environ.get("OneDrive", ""))
        if str(od) and od.exists():
            out += [od / n for n in ("Documents", "Documentos", "Desktop", "Área de Trabalho") if (od / n).exists()]
    except OSError:
        pass
    return [p.resolve() for p in out if p]


def resolver(ctx: Ctx, caminho) -> Path:
    if caminho is None or str(caminho).strip() == "":
        raise Falha("diga o caminho")
    c = os.path.expandvars(os.path.expanduser(str(caminho).strip().strip('"')))
    p = Path(c)
    if not p.is_absolute():
        if not ctx.area:
            raise Falha("caminho relativo sem pasta de trabalho")
        p = ctx.area / p
    return p.resolve()


def _dentro(p: Path, raiz: Path) -> bool:
    try:
        p.relative_to(raiz)
        return True
    except ValueError:
        return False


def permitido(ctx: Ctx, p: Path) -> bool:
    return any(_dentro(p, r) for r in ctx.pastas)


def protegido(ctx: Ctx, p: Path) -> bool:
    """Dados do Campanario (bancos, configuracoes, versoes e lixeira do executor) e internos do git."""
    if ctx.area and _dentro(p, ctx.area):
        return False
    if ".git" in p.parts:
        return True
    return any(_dentro(p, r) for r in ctx.protegidas)


def nivel_caminhos(ctx: Ctx, base: int, *caminhos) -> int:
    n = base
    for c in caminhos:
        if c in (None, ""):
            continue
        p = resolver(ctx, c)
        if base > 0 and protegido(ctx, p):
            return 4
        if not permitido(ctx, p):
            n = max(n, 3)
    return n


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _rel(ctx: Ctx, p: Path) -> str:
    if ctx.area and _dentro(p, ctx.area):
        return str(p.relative_to(ctx.area)).replace("\\", "/") or "."
    return str(p)


def guardar_versao(ctx: Ctx, p: Path) -> Path | None:
    """Copia o arquivo antes de alterar ou sobrescrever (versoes/AAAAMMDD-HHMMSS_nome)."""
    if not p.is_file() or not ctx.dados:
        return None
    pasta = ctx.dados / "versoes"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{time.strftime('%Y%m%d-%H%M%S')}_{int(time.time() * 1000) % 1000:03d}_{p.name}"
    shutil.copy2(p, destino)
    with open(pasta / "indice.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"original": str(p), "copia": str(destino), "quando": time.time()}, ensure_ascii=False) + "\n")
    return destino


def _sem_colisao(destino: Path) -> Path:
    if not destino.exists():
        return destino
    for i in range(2, 1000):
        c = destino.with_name(f"{destino.stem} ({i}){destino.suffix}")
        if not c.exists():
            return c
    raise Falha(f"nomes demais iguais a {destino.name}")


def _registrar_arquivo(ctx: Ctx, p: Path) -> list[dict]:
    """Arquivos criados na pasta de trabalho aparecem na conversa com link (mesmo formato de salvar_arquivo). So os que
    ficam direto na pasta: a rota de download (/api/arquivos/{conversa}/{nome}) nao tem subpastas."""
    if ctx.area and p.is_file() and p.parent.resolve() == Path(ctx.area).resolve():
        return [{"name": p.name, "bytes": p.stat().st_size}]
    return []


# --------------------------------------------------------------------------- leitura (nivel 0)
def ler_texto(p: Path, max_chars: int = MAX_LER) -> tuple[str, str]:
    """(texto, como_foi_lido). PDF, DOCX, XLSX, CSV e texto."""
    suf = p.suffix.lower()
    if suf == ".pdf":
        try:
            import pdfplumber
            partes = []
            with pdfplumber.open(str(p)) as pdf:
                for i, pg in enumerate(pdf.pages, 1):
                    partes.append(f"--- pagina {i} ---\n{pg.extract_text() or ''}")
                    if sum(len(x) for x in partes) > max_chars:
                        break
            return "\n".join(partes)[:max_chars], f"PDF ({len(partes)} paginas lidas)"
        except Exception as exc:  # noqa: BLE001
            raise Falha(f"nao consegui ler o PDF: {exc}") from None
    if suf == ".docx":
        import docx
        d = docx.Document(str(p))
        linhas = [x.text for x in d.paragraphs]
        for t in d.tables:
            for r in t.rows:
                linhas.append(" | ".join(c.text for c in r.cells))
        return "\n".join(linhas)[:max_chars], "DOCX (paragrafos e tabelas)"
    if suf in (".xlsx", ".xlsm", ".xls"):
        import pandas as pd
        abas = pd.read_excel(p, sheet_name=None)
        partes = [f"--- aba {n} ({len(df)} linhas x {len(df.columns)} colunas) ---\n{df.head(40).to_csv(index=False)}"
                  for n, df in abas.items()]
        return "\n".join(partes)[:max_chars], "planilha (ate 40 linhas por aba; use dados.perfil para a analise)"
    if suf in TEXTO or suf == "":
        b = p.read_bytes()[: max_chars * 4]
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                return b.decode(enc)[:max_chars], f"texto ({enc})"
            except UnicodeDecodeError:
                continue
    raise Falha(f"formato {suf or 'sem extensao'} nao e lido como texto (tamanho {p.stat().st_size} bytes)")


@operacao("arquivos.listar", "Lista uma pasta (padrao opcional, ex.: *.pdf; recursivo opcional).",
          nivel=lambda c, a: nivel_caminhos(c, 0, a.get("caminho") or "."))
def listar(ctx: Ctx, a: dict) -> dict:
    p = resolver(ctx, a.get("caminho") or ".")
    if not p.is_dir():
        raise Falha(f"pasta nao encontrada: {p}")
    padrao, rec = a.get("padrao") or "*", bool(a.get("recursivo"))
    itens = []
    it = p.rglob(padrao) if rec else p.glob(padrao)
    for x in it:
        if any(part in IGNORAR for part in x.relative_to(p).parts):
            continue
        try:
            st = x.stat()
        except OSError:
            continue
        itens.append({"nome": str(x.relative_to(p)).replace("\\", "/"), "pasta": x.is_dir(),
                      "tamanho": st.st_size if x.is_file() else None,
                      "modificado": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))})
        if len(itens) >= MAX_LISTA:
            break
    itens.sort(key=lambda i: (not i["pasta"], i["nome"].lower()))
    linhas = [f"{'[pasta] ' if i['pasta'] else ''}{i['nome']}" + (f"  ({i['tamanho']} bytes, {i['modificado']})"
                                                                   if not i["pasta"] else "") for i in itens]
    extra = f"\n(lista cortada em {MAX_LISTA})" if len(itens) >= MAX_LISTA else ""
    return resultado(True, f"{p}: {len(itens)} itens\n" + "\n".join(linhas) + extra, True, "lido do disco",
                     {"caminho": str(p), "itens": itens})


@operacao("arquivos.ler", "Le um arquivo de texto, PDF, DOCX ou planilha.",
          nivel=lambda c, a: nivel_caminhos(c, 0, a.get("caminho")))
def ler(ctx: Ctx, a: dict) -> dict:
    p = resolver(ctx, arg(a, "caminho", obrigatorio=True))
    if not p.is_file():
        raise Falha(f"arquivo nao encontrado: {p}")
    inicio = max(0, int(a.get("inicio") or 0))
    texto, como = ler_texto(p, MAX_LER + inicio)
    trecho = texto[inicio:inicio + 9000]
    resto = len(texto) - inicio - len(trecho)
    return resultado(True, f"{p} — {como}, {p.stat().st_size} bytes" + (f", a partir do caractere {inicio}" if inicio else "")
                     + f"\n{trecho}" + (f"\n(... mais {resto} caracteres: chame de novo com inicio={inicio + len(trecho)})"
                                        if resto > 0 else ""), True, "lido do disco", {"caminho": str(p)})


@operacao("arquivos.info", "Informacoes de um arquivo ou pasta (tamanho, datas, hash).",
          nivel=lambda c, a: nivel_caminhos(c, 0, a.get("caminho")))
def info(ctx: Ctx, a: dict) -> dict:
    p = resolver(ctx, arg(a, "caminho", obrigatorio=True))
    if not p.exists():
        return resultado(True, f"nao existe: {p}", True, "conferido no disco", {"existe": False})
    st = p.stat()
    d = {"existe": True, "pasta": p.is_dir(), "tamanho": st.st_size,
         "modificado": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
         "criado": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_ctime))}
    if p.is_file() and st.st_size < 200 * 1024 * 1024:
        d["sha256"] = _sha(p)
    return resultado(True, f"{p}: " + json.dumps(d, ensure_ascii=False), True, "conferido no disco", d)


@operacao("arquivos.procurar", "Procura arquivos por nome, extensao e/ou conteudo dentro de uma pasta.",
          nivel=lambda c, a: nivel_caminhos(c, 0, a.get("pasta") or "."))
def procurar(ctx: Ctx, a: dict) -> dict:
    base = resolver(ctx, a.get("pasta") or ".")
    if not base.is_dir():
        raise Falha(f"pasta nao encontrada: {base}")
    nome = (a.get("nome") or "").lower()
    ext = (a.get("extensao") or "").lower().lstrip(".")
    conteudo = (a.get("conteudo") or "").lower()
    maximo = max(1, min(int(a.get("max") or 50), 200))
    achados, vistos = [], 0
    for raiz, dirs, arqs in os.walk(base):
        dirs[:] = [d for d in dirs if d not in IGNORAR]
        if ctx.cancel.is_set():
            break
        for f in arqs:
            vistos += 1
            fl = f.lower()
            if ext and not fl.endswith("." + ext):
                continue
            if nome and not (fnmatch.fnmatch(fl, nome) if any(ch in nome for ch in "*?") else nome in fl):
                continue
            p = Path(raiz) / f
            linha = ""
            if conteudo:
                try:
                    if p.stat().st_size > 30 * 1024 * 1024:
                        continue
                    texto, _ = ler_texto(p, 400_000)
                except Exception:  # noqa: BLE001
                    continue
                i = texto.lower().find(conteudo)
                if i < 0:
                    continue
                linha = " ".join(texto[max(0, i - 60):i + 80].split())
            achados.append({"caminho": str(p), "trecho": linha})
            if len(achados) >= maximo:
                break
        if len(achados) >= maximo:
            break
    txt = "\n".join(f"{x['caminho']}" + (f"  …{x['trecho']}…" if x["trecho"] else "") for x in achados)
    return resultado(True, f"{len(achados)} encontrados ({vistos} arquivos examinados em {base})\n{txt}", True,
                     "busca no disco", {"achados": achados})


@operacao("arquivos.duplicados", "Acha arquivos com conteudo identico (hash) numa pasta.",
          nivel=lambda c, a: nivel_caminhos(c, 0, a.get("pasta") or "."))
def duplicados(ctx: Ctx, a: dict) -> dict:
    base = resolver(ctx, a.get("pasta") or ".")
    por_tamanho: dict[int, list[Path]] = {}
    for raiz, dirs, arqs in os.walk(base):
        dirs[:] = [d for d in dirs if d not in IGNORAR]
        for f in arqs:
            p = Path(raiz) / f
            try:
                por_tamanho.setdefault(p.stat().st_size, []).append(p)
            except OSError:
                pass
    grupos = []
    for tam, ps in por_tamanho.items():
        if len(ps) < 2 or tam == 0:
            continue
        por_hash: dict[str, list[str]] = {}
        for p in ps:
            if ctx.cancel.is_set():
                break
            por_hash.setdefault(_sha(p), []).append(str(p))
        grupos += [{"tamanho": tam, "arquivos": v} for v in por_hash.values() if len(v) > 1]
    # mesmo nome com conteudo diferente: conflito provavel ao juntar pastas
    nomes: dict[str, set] = {}
    for ps in por_tamanho.values():
        for p in ps:
            nomes.setdefault(p.name.lower(), set()).add(str(p))
    conflitos = [sorted(v) for v in nomes.values() if len(v) > 1 and
                 not any(set(v) <= set(g["arquivos"]) for g in grupos)][:30]
    txt = "\n".join(f"- {g['tamanho']} bytes: " + " | ".join(g["arquivos"]) for g in grupos[:50]) or "nenhum duplicado"
    if conflitos:
        txt += "\nMesmo nome, conteudo diferente:\n" + "\n".join("- " + " | ".join(c) for c in conflitos)
    return resultado(True, f"{len(grupos)} grupos de duplicados em {base}\n{txt}", True,
                     "comparacao por SHA-256 do conteudo", {"grupos": grupos, "conflitos": conflitos})


# --------------------------------------------------------------------------- criacao e alteracao
def _gravar(p: Path, texto: str) -> None:
    """Grava exatamente o texto pedido (sem o Windows trocar \n por \r\n): a conferencia rele os mesmos bytes."""
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(texto)


def _reler(p: Path) -> str:
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


def _escrever(ctx: Ctx, p: Path, conteudo: str, sobrescrever: bool) -> tuple[Path, Path | None]:
    if p.exists() and p.is_dir():
        raise Falha(f"{p} e uma pasta")
    versao = None
    if p.exists():
        if not sobrescrever:
            raise Falha(f"ja existe {p}. Use outro nome ou sobrescrever=true (a versao atual e guardada antes)")
        versao = guardar_versao(ctx, p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".campanario-tmp")
    _gravar(tmp, conteudo)
    os.replace(tmp, p)
    return p, versao


def _nivel_criar(ctx: Ctx, a: dict) -> int:
    p = resolver(ctx, a.get("caminho"))
    base = 2 if p.exists() else 1
    return nivel_caminhos(ctx, base, a.get("caminho"))


@operacao("arquivos.criar", "Cria um arquivo de texto (md, txt, html, css, js, py, csv, json...).",
          nivel=_nivel_criar, efeitos="cria (ou substitui, guardando a versao anterior) um arquivo")
def criar(ctx: Ctx, a: dict) -> dict:
    p = resolver(ctx, arg(a, "caminho", obrigatorio=True))
    conteudo = str(arg(a, "conteudo", ""))
    p, versao = _escrever(ctx, p, conteudo, bool(a.get("sobrescrever")))
    ok = p.is_file() and _reler(p) == conteudo
    return resultado(ok, f"{'substituido' if versao else 'criado'}: {p} ({p.stat().st_size} bytes)"
                     + (f"; versao anterior guardada em {versao}" if versao else ""),
                     ok, "conteudo relido do disco e igual ao pedido" if ok else "o conteudo gravado difere",
                     {"caminho": str(p), "versao": str(versao) if versao else ""}, _registrar_arquivo(ctx, p))


@operacao("arquivos.criar_pasta", "Cria uma pasta (e as intermediarias).",
          nivel=lambda c, a: nivel_caminhos(c, 1, a.get("caminho")))
def criar_pasta(ctx: Ctx, a: dict) -> dict:
    p = resolver(ctx, arg(a, "caminho", obrigatorio=True))
    p.mkdir(parents=True, exist_ok=True)
    return resultado(p.is_dir(), f"pasta pronta: {p}", p.is_dir(), "conferida no disco", {"caminho": str(p)})


@operacao("arquivos.editar", "Edita um arquivo de texto: troca um trecho exato (trocar/por) ou acrescenta no fim "
          "(acrescentar). Guarda a versao anterior.", nivel=lambda c, a: nivel_caminhos(c, 2, a.get("caminho")),
          idempotente=False, efeitos="altera o conteudo de um arquivo (a versao anterior e guardada)")
def editar(ctx: Ctx, a: dict) -> dict:
    p = resolver(ctx, arg(a, "caminho", obrigatorio=True))
    if not p.is_file():
        raise Falha(f"arquivo nao encontrado: {p}")
    atual, _ = ler_texto(p, 20_000_000)
    trocar, por, acrescentar = a.get("trocar"), a.get("por"), a.get("acrescentar")
    if trocar:
        n = atual.count(trocar)
        if n == 0:
            raise Falha("o trecho 'trocar' nao existe no arquivo (copie exatamente, com espacos e quebras)")
        if n > 1 and not a.get("todas"):
            raise Falha(f"o trecho aparece {n} vezes: inclua mais contexto ou use todas=true")
        novo = atual.replace(trocar, str(por or ""))
    elif acrescentar is not None:
        novo = atual + ("" if atual.endswith("\n") or not atual else "\n") + str(acrescentar)
    else:
        raise Falha("diga trocar/por ou acrescentar")
    versao = guardar_versao(ctx, p)
    tmp = p.with_name(p.name + ".campanario-tmp")
    _gravar(tmp, novo)
    os.replace(tmp, p)
    ok = _reler(p) == novo
    return resultado(ok, f"editado: {p} ({len(atual)} -> {len(novo)} caracteres); versao anterior em {versao}", ok,
                     "conteudo relido e igual ao esperado" if ok else "o conteudo gravado difere",
                     {"caminho": str(p), "versao": str(versao)}, _registrar_arquivo(ctx, p))


def _nivel_dois(base: int):
    return lambda c, a: nivel_caminhos(c, base, a.get("origem") or a.get("caminho"), a.get("destino"))


def _mover_ou_copiar(ctx: Ctx, a: dict, copiar: bool) -> dict:
    o = resolver(ctx, arg(a, "origem", obrigatorio=True))
    if not o.exists():
        raise Falha(f"nao existe: {o}")
    d = resolver(ctx, arg(a, "destino", obrigatorio=True))
    if d.exists() and d.is_dir():
        d = d / o.name
    if d.exists():
        if not a.get("sobrescrever"):
            raise Falha(f"ja existe {d}; escolha outro destino ou sobrescrever=true")
        guardar_versao(ctx, d)
    d.parent.mkdir(parents=True, exist_ok=True)
    sha = _sha(o) if o.is_file() else None
    if copiar:
        (shutil.copytree if o.is_dir() else shutil.copy2)(o, d)
    else:
        shutil.move(str(o), str(d))
    ok = d.exists() and (o.exists() if copiar else not o.exists())
    if ok and sha:
        ok = _sha(d) == sha
    return resultado(ok, f"{'copiado' if copiar else 'movido'}: {o} -> {d}", ok,
                     "destino existe com o mesmo hash" + ("" if copiar else " e a origem saiu") if ok else
                     "o destino nao confere", {"origem": str(o), "destino": str(d)}, _registrar_arquivo(ctx, d))


@operacao("arquivos.mover", "Move um arquivo ou pasta (nao sobrescreve sem pedido).", nivel=_nivel_dois(2),
          idempotente=False, efeitos="muda o arquivo de lugar")
def mover(ctx: Ctx, a: dict) -> dict:
    return _mover_ou_copiar(ctx, a, False)


@operacao("arquivos.copiar", "Copia um arquivo ou pasta.", nivel=_nivel_dois(1), efeitos="cria uma copia")
def copiar(ctx: Ctx, a: dict) -> dict:
    return _mover_ou_copiar(ctx, a, True)


@operacao("arquivos.renomear", "Renomeia um arquivo ou pasta (novo_nome sem pasta).",
          nivel=lambda c, a: nivel_caminhos(c, 2, a.get("caminho")), idempotente=False, efeitos="muda o nome")
def renomear(ctx: Ctx, a: dict) -> dict:
    o = resolver(ctx, arg(a, "caminho", obrigatorio=True))
    novo = str(arg(a, "novo_nome", obrigatorio=True))
    if "/" in novo or "\\" in novo:
        raise Falha("novo_nome e so o nome; para mudar de pasta use mover")
    return _mover_ou_copiar(ctx, {"origem": str(o), "destino": str(o.with_name(novo))}, False)


def _categoria(p: Path, criterio: str) -> str:
    if criterio == "data":
        return time.strftime("%Y-%m", time.localtime(p.stat().st_mtime))
    if criterio == "extensao":
        return (p.suffix.lower().lstrip(".") or "sem extensao")
    tipos = {"Documentos": {".pdf", ".doc", ".docx", ".odt", ".txt", ".md", ".rtf", ".epub"},
             "Planilhas": {".xls", ".xlsx", ".csv", ".ods", ".tsv"}, "Imagens": {".png", ".jpg", ".jpeg", ".gif", ".webp",
                                                                               ".bmp", ".svg", ".heic"},
             "Audio": {".mp3", ".wav", ".flac", ".ogg", ".m4a"}, "Videos": {".mp4", ".mkv", ".avi", ".mov", ".webm"},
             "Compactados": {".zip", ".rar", ".7z", ".tar", ".gz"}, "Codigo": {".py", ".js", ".ts", ".html", ".css",
                                                                              ".json", ".java", ".c", ".cpp"},
             "Apresentacoes": {".ppt", ".pptx", ".odp"}, "Instaladores": {".exe", ".msi"}}
    for nome, exts in tipos.items():
        if p.suffix.lower() in exts:
            return nome
    return "Outros"


def _nivel_organizar(ctx: Ctx, a: dict) -> int:
    return nivel_caminhos(ctx, 2 if a.get("aplicar") else 0, a.get("pasta") or ".")


@operacao("arquivos.organizar", "Organiza os arquivos de UMA pasta em subpastas por tipo, extensao ou data "
          "(criterio). Sem aplicar=true so mostra o plano.", nivel=_nivel_organizar, idempotente=False,
          efeitos="move arquivos para subpastas; um registro permite desfazer")
def organizar(ctx: Ctx, a: dict) -> dict:
    base = resolver(ctx, a.get("pasta") or ".")
    criterio = a.get("criterio") or "tipo"
    if criterio not in ("tipo", "extensao", "data"):
        raise Falha("criterio: tipo, extensao ou data")
    plano = []
    for p in sorted(base.iterdir()):
        if p.is_file() and not p.name.startswith("."):
            plano.append({"origem": str(p), "destino": str(base / _categoria(p, criterio) / p.name)})
    if not a.get("aplicar"):
        grupos: dict[str, int] = {}
        for x in plano:
            k = Path(x["destino"]).parent.name
            grupos[k] = grupos.get(k, 0) + 1
        return resultado(True, f"Plano para {base} ({len(plano)} arquivos, criterio {criterio}): " +
                         ", ".join(f"{k}: {v}" for k, v in sorted(grupos.items())) +
                         ". Nada foi movido; para aplicar chame com aplicar=true.", True, "so leitura",
                         {"plano": plano})
    feitos, falhas = [], []
    for x in plano:
        if ctx.cancel.is_set():
            break
        d = _sem_colisao(Path(x["destino"]))
        try:
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(x["origem"], str(d))
            feitos.append({"origem": x["origem"], "destino": str(d)})
        except OSError as exc:
            falhas.append(f"{x['origem']}: {exc}")
    registro = None
    if ctx.dados and feitos:
        (ctx.dados / "organizacoes").mkdir(parents=True, exist_ok=True)
        registro = ctx.dados / "organizacoes" / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
        registro.write_text(json.dumps(feitos, ensure_ascii=False, indent=1), encoding="utf-8")
    ok_todos = all(Path(f["destino"]).exists() and not Path(f["origem"]).exists() for f in feitos)
    return resultado(not falhas, f"{len(feitos)} arquivos movidos em {base}" + (f"; {len(falhas)} falharam: " +
                     "; ".join(falhas[:5]) if falhas else "") + (f". Registro para desfazer: {registro}" if registro else ""),
                     ok_todos, "cada destino conferido" if ok_todos else "algum destino nao confere",
                     {"movidos": feitos, "falhas": falhas, "registro": str(registro or "")})


@operacao("arquivos.converter", "Converte: md/txt -> docx/pdf/html; docx/pdf -> txt/md; csv <-> xlsx; xlsx -> csv.",
          nivel=lambda c, a: nivel_caminhos(c, 1, a.get("origem"), a.get("destino")),
          efeitos="cria um arquivo novo no formato pedido (o original fica)")
def converter(ctx: Ctx, a: dict) -> dict:
    o = resolver(ctx, arg(a, "origem", obrigatorio=True))
    if not o.is_file():
        raise Falha(f"arquivo nao encontrado: {o}")
    fmt = str(arg(a, "formato", obrigatorio=True)).lower().lstrip(".")
    d = resolver(ctx, a.get("destino")) if a.get("destino") else o.with_suffix("." + fmt)
    d = d if a.get("sobrescrever") else _sem_colisao(d)
    so, sd = o.suffix.lower(), "." + fmt
    if so in (".csv", ".tsv", ".xlsx", ".xls") and sd in (".csv", ".xlsx"):
        import pandas as pd
        df = pd.read_csv(o, sep="\t" if so == ".tsv" else None, engine="python") if so in (".csv", ".tsv") \
            else pd.read_excel(o, sheet_name=a.get("aba") or 0)
        (df.to_excel(d, index=False) if sd == ".xlsx" else df.to_csv(d, index=False))
        conf = f"{len(df)} linhas x {len(df.columns)} colunas"
    elif sd in (".txt", ".md"):
        texto, _ = ler_texto(o, 20_000_000)
        d.write_text(texto, encoding="utf-8")
        conf = f"{len(texto)} caracteres"
    elif sd in (".docx", ".pdf", ".html"):
        texto, _ = ler_texto(o, 20_000_000)
        from .. import documentos_saida as ds
        if sd == ".html":
            import html
            corpo = "\n".join(f"<p>{html.escape(x)}</p>" for x in texto.split("\n\n"))
            d.write_text(f"<!doctype html><meta charset='utf-8'><title>{html.escape(o.stem)}</title>{corpo}",
                         encoding="utf-8")
        else:
            dados, avisos = (ds.markdown_to_docx if sd == ".docx" else ds.markdown_to_pdf)(texto, o.parent)
            d.write_bytes(dados)
        conf = f"gerado a partir de {len(texto)} caracteres"
    else:
        raise Falha(f"conversao {so} -> {sd} nao suportada")
    ok = d.is_file() and d.stat().st_size > 0
    return resultado(ok, f"convertido: {o} -> {d} ({conf})", ok, "arquivo novo existe e nao esta vazio",
                     {"destino": str(d)}, _registrar_arquivo(ctx, d))


@operacao("arquivos.documento", "Cria um documento (docx, pdf ou md) a partir de texto em Markdown (relatorio, "
          "carta, resumo).", nivel=lambda c, a: nivel_caminhos(c, 1, a.get("caminho")))
def documento(ctx: Ctx, a: dict) -> dict:
    p = resolver(ctx, arg(a, "caminho", obrigatorio=True))
    texto = str(arg(a, "conteudo", obrigatorio=True))
    if a.get("titulo") and not texto.lstrip().startswith("#"):
        texto = f"# {a['titulo']}\n\n{texto}"
    if p.exists() and not a.get("sobrescrever"):
        p = _sem_colisao(p)
    elif p.exists():
        guardar_versao(ctx, p)
    p.parent.mkdir(parents=True, exist_ok=True)
    suf = p.suffix.lower()
    if suf in (".docx", ".pdf"):
        from .. import documentos_saida as ds
        dados, _ = (ds.markdown_to_docx if suf == ".docx" else ds.markdown_to_pdf)(texto, p.parent)
        p.write_bytes(dados)
    else:
        p.write_text(texto, encoding="utf-8")
    ok = p.is_file() and p.stat().st_size > 0
    return resultado(ok, f"documento criado: {p} ({p.stat().st_size} bytes)", ok, "arquivo existe e nao esta vazio",
                     {"caminho": str(p)}, _registrar_arquivo(ctx, p))


# --------------------------------------------------------------------------- exclusao (nivel 4) e restauracao
@operacao("arquivos.excluir", "Exclui um arquivo ou pasta movendo para a lixeira do Campanario (restauravel).",
          nivel=lambda c, a: 4, idempotente=False, efeitos="o arquivo sai do lugar e vai para a lixeira do Campanario",
          riscos="programas ou atalhos que dependem do arquivo deixam de encontra-lo ate ele ser restaurado")
def excluir(ctx: Ctx, a: dict) -> dict:
    p = resolver(ctx, arg(a, "caminho", obrigatorio=True))
    if not p.exists():
        raise Falha(f"nao existe: {p}")
    if protegido(ctx, p):
        raise Falha("dados do proprio Campanario nao sao excluidos pelo executor")
    if not ctx.dados:
        raise Falha("sem pasta de lixeira")
    pasta = ctx.dados / "lixeira" / time.strftime("%Y%m%d-%H%M%S")
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / p.name
    shutil.move(str(p), str(destino))
    with open(ctx.dados / "lixeira" / "indice.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"original": str(p), "lixeira": str(destino), "quando": time.time()}, ensure_ascii=False) + "\n")
    ok = destino.exists() and not p.exists()
    return resultado(ok, f"movido para a lixeira: {p} (restauravel: arquivos.restaurar com caminho={p})", ok,
                     "origem saiu e a copia esta na lixeira" if ok else "nao confere", {"lixeira": str(destino)})


@operacao("arquivos.restaurar", "Restaura da lixeira do Campanario o item excluido de um caminho.",
          nivel=lambda c, a: nivel_caminhos(c, 2, a.get("caminho")), idempotente=False)
def restaurar(ctx: Ctx, a: dict) -> dict:
    alvo = str(resolver(ctx, arg(a, "caminho", obrigatorio=True)))
    idx = (ctx.dados / "lixeira" / "indice.jsonl") if ctx.dados else None
    if not idx or not idx.exists():
        raise Falha("a lixeira esta vazia")
    itens = [json.loads(x) for x in idx.read_text(encoding="utf-8").splitlines() if x.strip()]
    cand = [x for x in itens if x["original"] == alvo and Path(x["lixeira"]).exists()]
    if not cand:
        raise Falha(f"nada na lixeira veio de {alvo}")
    x = cand[-1]
    if Path(alvo).exists():
        raise Falha(f"ja existe algo em {alvo}; mova antes")
    Path(alvo).parent.mkdir(parents=True, exist_ok=True)
    shutil.move(x["lixeira"], alvo)
    ok = Path(alvo).exists()
    return resultado(ok, f"restaurado: {alvo}", ok, "conferido no disco", {"caminho": alvo})
