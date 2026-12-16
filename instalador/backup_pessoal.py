"""Backup pessoal do Campanario: exportar, verificar e importar (separado do instalador).

O instalador reconstroi o ambiente sem nenhum dado pessoal. Este script leva os DADOS de um computador para outro:

    python instalador\\backup_pessoal.py exportar  <pasta-destino> [--dados <pasta>] [--incluir-legado]
    python instalador\\backup_pessoal.py verificar <pasta-do-backup>
    python instalador\\backup_pessoal.py importar  <pasta-do-backup> [--dados <pasta>] [--sim]

O backup (uma pasta `campanario_backup_<data>`) contem:
  nucleo/              a pasta de dados do nucleo: bancos SQLite (copia consistente pela API de backup do SQLite,
                       nunca o arquivo com WAL pendente), documentos, anexos, arquivos das conversas, configuracoes
  configuracao/        .env do repositorio, brainlab/brainlab.env, %USERPROFILE%/.campanario (voz)
  variaveis.json       variaveis de ambiente CAMPANARIO_* e OLLAMA_* do usuario
  legado/              (com --incluir-legado) %LOCALAPPDATA%/Campanario do produto antigo
  MANIFESTO.json       cada arquivo com tamanho e SHA-256
  SEGREDOS.txt         lista (sem valores) dos arquivos que contem credenciais

Garantias:
- exportar nunca altera a origem (os bancos sao lidos em modo de leitura pela API de backup);
- importar confere o manifesto inteiro ANTES de tocar em qualquer coisa, recusa com o Campanario aberto, e guarda a
  pasta de dados atual como `<pasta>.antes_importacao_<data>` (nada e apagado);
- .env existente nunca e sobrescrito: o importado fica ao lado como `.env.importado` e os caminhos dele que nao
  existem neste computador sao listados.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import socket
import sqlite3
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
BRAINLAB = RAIZ / "brainlab"
SQLITE_EXT = {".sqlite3", ".sqlite", ".db"}
IGNORAR = {"-wal", "-shm", "-journal"}
SEGREDO_NOMES = (".env", "credential", "credencial", "token", "secret", "segredo")
VARS_PREFIXOS = ("CAMPANARIO_", "OLLAMA_")


def _dados_padrao() -> Path:
    return Path(os.environ.get("CAMPANARIO_NUCLEO_DADOS") or BRAINLAB / "campanario_dados").resolve()


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def _eh_sqlite(p: Path) -> bool:
    if p.suffix.lower() not in SQLITE_EXT:
        return False
    try:
        with p.open("rb") as f:
            return f.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False


def _copiar_sqlite(origem: Path, destino: Path) -> None:
    """Copia consistente (inclui o que esta no WAL) sem escrever na origem."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(f"file:{origem}?mode=ro", uri=True, timeout=30)
    dst = sqlite3.connect(destino)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    con = sqlite3.connect(destino)
    try:
        res = con.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        con.close()
    if res != "ok":
        raise RuntimeError(f"copia de {origem.name} sem integridade: {res}")


def _copiar_pasta(origem: Path, destino: Path, registro: list[str]) -> None:
    for p in sorted(origem.rglob("*")):
        if p.is_dir() or any(p.name.endswith(s) for s in IGNORAR):
            continue
        alvo = destino / p.relative_to(origem)
        try:
            if _eh_sqlite(p):
                _copiar_sqlite(p, alvo)
            else:
                alvo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, alvo)
        except (OSError, sqlite3.Error, RuntimeError) as exc:
            registro.append(f"{p}: {exc}")


def _campanario_aberto(porta: int = 8770) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", porta)) == 0


def _manifesto(raiz: Path) -> dict:
    arqs = {}
    for p in sorted(raiz.rglob("*")):
        if p.is_file() and p.name != "MANIFESTO.json":
            arqs[p.relative_to(raiz).as_posix()] = {"bytes": p.stat().st_size, "sha256": _sha(p)}
    return arqs


def _variaveis_usuario() -> dict:
    out = {}
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            i = 0
            while True:
                try:
                    nome, valor, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                if nome.upper().startswith(VARS_PREFIXOS):
                    out[nome] = valor
                i += 1
    except ImportError:
        out = {k: v for k, v in os.environ.items() if k.upper().startswith(VARS_PREFIXOS)}
    return out


# ---------------------------------------------------------------------------------------------------- exportar
def exportar(a) -> int:
    dados = Path(a.dados).resolve() if a.dados else _dados_padrao()
    if not (dados / "campanario.sqlite3").exists():
        print(f"[erro] {dados} nao tem campanario.sqlite3: nao e uma pasta de dados do Campanario")
        return 1
    raiz = Path(a.destino).resolve() / f"campanario_backup_{dt.datetime.now():%Y%m%d_%H%M%S}"
    raiz.mkdir(parents=True)
    falhas: list[str] = []
    print(f"[..] nucleo: {dados}")
    _copiar_pasta(dados, raiz / "nucleo", falhas)
    conf = raiz / "configuracao"
    for origem, nome in ((RAIZ / ".env", ".env"), (BRAINLAB / "brainlab.env", "brainlab.env"),
                         (Path.home() / ".campanario", "usuario_campanario")):
        if origem.is_file():
            conf.mkdir(exist_ok=True)
            shutil.copy2(origem, conf / nome)
        elif origem.is_dir():
            _copiar_pasta(origem, conf / nome, falhas)
    (raiz / "variaveis.json").write_text(json.dumps(_variaveis_usuario(), ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    if a.incluir_legado:
        leg = Path(os.environ.get("LOCALAPPDATA", "")) / "Campanario"
        if leg.is_dir():
            print(f"[..] legado: {leg}")
            _copiar_pasta(leg, raiz / "legado" / "localappdata_Campanario", falhas)
    segredos = sorted(p.relative_to(raiz).as_posix() for p in raiz.rglob("*")
                      if p.is_file() and any(s in p.name.lower() for s in SEGREDO_NOMES))
    segredos.append("variaveis.json (variaveis CAMPANARIO_* podem conter chaves)")
    (raiz / "SEGREDOS.txt").write_text(
        "Arquivos deste backup que contem credenciais ou configuracao pessoal (valores NAO listados aqui).\n"
        "Guarde o backup num disco protegido (ex.: BitLocker To Go) e nunca o publique.\n\n"
        + "\n".join(segredos) + "\n", encoding="utf-8")
    man = {"criado": dt.datetime.now().isoformat(timespec="seconds"), "origem_dados": str(dados),
           "versao_campanario": _versao(), "falhas": falhas, "arquivos": _manifesto(raiz)}
    (raiz / "MANIFESTO.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(x["bytes"] for x in man["arquivos"].values())
    print(f"[ok] backup em {raiz}: {len(man['arquivos'])} arquivos, {total / 1024 ** 2:.1f} MB")
    for f in falhas:
        print(f"[erro] nao copiado: {f}")
    return 1 if falhas else 0


def _versao() -> str:
    try:
        return json.loads((RAIZ / "VERSAO.json").read_text(encoding="utf-8")).get("version", "")
    except (OSError, ValueError):
        return ""


# ---------------------------------------------------------------------------------------------------- verificar
def _verificar(raiz: Path) -> list[str]:
    man_p = raiz / "MANIFESTO.json"
    if not man_p.is_file():
        return ["MANIFESTO.json ausente: nao e um backup deste script"]
    man = json.loads(man_p.read_text(encoding="utf-8"))
    probs = [f"falha registrada na exportacao: {f}" for f in man.get("falhas", [])]
    for rel, info in man["arquivos"].items():
        p = raiz / rel
        if not p.is_file():
            probs.append(f"ausente: {rel}")
        elif p.stat().st_size != info["bytes"] or _sha(p) != info["sha256"]:
            probs.append(f"alterado ou corrompido: {rel}")
    for p in (raiz / "nucleo").rglob("*"):
        if p.is_file() and _eh_sqlite(p):
            con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
            try:
                if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    probs.append(f"banco sem integridade: {p.relative_to(raiz)}")
            finally:
                con.close()
    return probs


def verificar(a) -> int:
    raiz = Path(a.backup).resolve()
    probs = _verificar(raiz)
    man = json.loads((raiz / "MANIFESTO.json").read_text(encoding="utf-8")) if (raiz / "MANIFESTO.json").is_file() else {}
    for p in probs:
        print(f"[erro] {p}")
    if not probs:
        print(f"[ok] {len(man['arquivos'])} arquivos conferidos por SHA-256; bancos integros "
              f"(backup de {man.get('criado')}, versao {man.get('versao_campanario') or '?'})")
    return 1 if probs else 0


# ---------------------------------------------------------------------------------------------------- importar
def importar(a) -> int:
    raiz = Path(a.backup).resolve()
    print(f"[..] conferindo o backup {raiz}")
    probs = _verificar(raiz)
    if probs:
        for p in probs:
            print(f"[erro] {p}")
        print("[erro] backup com problemas: nada foi importado")
        return 1
    if _campanario_aberto(a.porta):
        print(f"[erro] o Campanario parece aberto (porta {a.porta}). Feche-o e rode de novo: nada foi importado")
        return 1
    dados = Path(a.dados).resolve() if a.dados else _dados_padrao()
    carimbo = f"{dt.datetime.now():%Y%m%d_%H%M%S}"
    print(f"[..] destino dos dados: {dados}")
    if not a.sim:
        r = input("Importar agora? Os dados atuais serao guardados ao lado, sem apagar nada. [s/N] ").strip().lower()
        if r not in ("s", "sim"):
            print("[..] cancelado: nada foi alterado")
            return 0
    if dados.exists() and any(dados.iterdir()):
        guarda = dados.with_name(f"{dados.name}.antes_importacao_{carimbo}")
        dados.rename(guarda)
        print(f"[ok] dados atuais guardados em {guarda}")
    elif dados.exists():
        dados.rmdir()                          # pasta vazia (criada pelo instalador)
    shutil.copytree(raiz / "nucleo", dados)
    print(f"[ok] dados do nucleo importados ({sum(1 for p in dados.rglob('*') if p.is_file())} arquivos)")
    conf = raiz / "configuracao"
    if (conf / ".env").is_file():
        alvo = RAIZ / ".env"
        if alvo.exists():
            shutil.copy2(conf / ".env", RAIZ / ".env.importado")
            print("[aviso] ja existe um .env: o importado ficou em .env.importado (compare e copie o que quiser)")
        else:
            shutil.copy2(conf / ".env", alvo)
            print("[ok] .env importado")
        _caminhos_inexistentes(conf / ".env")
    if (conf / "brainlab.env").is_file() and not (BRAINLAB / "brainlab.env").exists():
        shutil.copy2(conf / "brainlab.env", BRAINLAB / "brainlab.env")
        print("[ok] brainlab.env importado")
    usu = conf / "usuario_campanario"
    if usu.is_dir():
        destino = Path.home() / ".campanario"
        for p in usu.rglob("*"):
            if p.is_file():
                alvo = destino / p.relative_to(usu)
                if alvo.exists():
                    print(f"[aviso] {alvo} ja existe: mantido (o do backup nao foi copiado)")
                    continue
                alvo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, alvo)
                print(f"[ok] {alvo}")
    vars_p = raiz / "variaveis.json"
    if vars_p.is_file() and not a.sem_variaveis:
        for k, v in json.loads(vars_p.read_text(encoding="utf-8")).items():
            if k.upper() == "CAMPANARIO_NUCLEO_DADOS":
                continue                      # a pasta de dados e a deste computador, nao a do antigo
            _definir_variavel(k, v)
    if (raiz / "legado").is_dir():
        print("[aviso] o backup tem dados do produto antigo em legado/: nao foram importados automaticamente "
              "(copie para %LOCALAPPDATA%\\Campanario se precisar)")
    print("[ok] importacao concluida. Abra o Campanario e confira as conversas, memorias e documentos.")
    return 0


def _definir_variavel(k: str, v: str) -> None:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as h:
            try:
                atual = winreg.QueryValueEx(h, k)[0]
            except OSError:
                atual = None
            if atual == v:
                return
            if atual is not None:
                print(f"[aviso] variavel {k} ja definida com outro valor: mantida")
                return
            winreg.SetValueEx(h, k, 0, winreg.REG_SZ, v)
            print(f"[ok] variavel {k} definida")
    except ImportError:
        print(f"[aviso] defina a variavel {k} manualmente")


def _caminhos_inexistentes(env: Path) -> None:
    for linha in env.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" not in linha or linha.lstrip().startswith("#"):
            continue
        k, v = linha.split("=", 1)
        v = v.strip().strip('"')
        if len(v) > 2 and v[1] == ":" and not Path(v).exists():
            print(f"[aviso] {k.strip()} aponta para {v}, que nao existe neste computador: ajuste no .env")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="backup_pessoal", description="Exporta, verifica e importa os dados pessoais.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("exportar")
    e.add_argument("destino")
    e.add_argument("--dados", default="")
    e.add_argument("--incluir-legado", action="store_true")
    v = sub.add_parser("verificar")
    v.add_argument("backup")
    i = sub.add_parser("importar")
    i.add_argument("backup")
    i.add_argument("--dados", default="")
    i.add_argument("--porta", type=int, default=8770)
    i.add_argument("--sim", action="store_true")
    i.add_argument("--sem-variaveis", action="store_true")
    a = ap.parse_args(argv)
    return {"exportar": exportar, "verificar": verificar, "importar": importar}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
