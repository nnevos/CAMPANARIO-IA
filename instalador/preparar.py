"""Etapas do instalador do Campanario que rodam em Python (so biblioteca padrao).

Chamado pelo instalar.ps1 depois que o ambiente existe; tambem pode ser usado sozinho:

    python instalador\\preparar.py modelos   --perfil essencial [--extras gpt-oss:20b,...] [--verificar-hash] [--simular]
    python instalador\\preparar.py banco     --dados <pasta>
    python instalador\\preparar.py voz
    python instalador\\preparar.py verificar --perfil essencial --dados <pasta> [--porta 8795] [--dados-produto <pasta>]
    python instalador\\preparar.py hardware

Tudo e idempotente: o que ja esta pronto e conferido e pulado. Saida: linhas "[ok]", "[..]", "[aviso]", "[erro]";
codigo de saida 0 = etapa pronta, 1 = falhou (a mensagem diz o que fazer), 2 = pronta com avisos.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
BRAINLAB = RAIZ / "brainlab"
def _url_ollama() -> str:
    """O mesmo servidor que o `ollama` usaria: OLLAMA_HOST (variavel padrao do Ollama), senao 127.0.0.1:11434."""
    h = (os.environ.get("OLLAMA_HOST") or "127.0.0.1:11434").strip().rstrip("/")
    if "://" not in h:
        h = "http://" + h
    esquema, _, resto = h.partition("://")
    host, _, porta = resto.partition(":")
    if host in ("", "0.0.0.0", "[::]", "::"):
        host = "127.0.0.1"
    return f"{esquema}://{host}:{porta or '11434'}"


OLLAMA = _url_ollama()
PASTA_ESTADO = Path(os.environ.get("CAMPANARIO_INSTALADOR_ESTADO") or
                    Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "CampanarioInstalador")
AVISOS: list[str] = []


def ok(m):
    print(f"[ok] {m}", flush=True)


def passo(m):
    print(f"[..] {m}", flush=True)


def aviso(m):
    AVISOS.append(m)
    print(f"[aviso] {m}", flush=True)


def erro(m):
    print(f"[erro] {m}", flush=True)


# ---------------------------------------------------------------------------------------------------- hardware
def hardware() -> dict:
    """RAM, GPU NVIDIA (nome e VRAM) e espaco livre. So leitura."""
    info = {"ram_gb": None, "gpus": [], "vram_gb": 0.0, "nvidia": False}
    try:
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        ms = MS()
        ms.dwLength = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
        info["ram_gb"] = round(ms.ullTotalPhys / 1024 ** 3, 1)
    except Exception:  # noqa: BLE001 - fora do Windows ou sem ctypes
        pass
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            out = subprocess.run([smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=15).stdout
            for linha in out.strip().splitlines():
                nome, mem = [x.strip() for x in linha.split(",")]
                info["gpus"].append({"nome": nome, "vram_gb": round(float(mem) / 1024, 1)})
            if info["gpus"]:
                info["nvidia"] = True
                info["vram_gb"] = max(g["vram_gb"] for g in info["gpus"])
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    return info


# ---------------------------------------------------------------------------------------------------- ollama
def _api(caminho: str, corpo: dict | None = None, timeout: float = 10):
    req = urllib.request.Request(OLLAMA + caminho, data=json.dumps(corpo).encode() if corpo is not None else None,
                                 headers={"Content-Type": "application/json"}, method="POST" if corpo else "GET")
    return urllib.request.urlopen(req, timeout=timeout)


def ollama_no_ar(espera: float = 0) -> bool:
    fim = time.time() + espera
    while True:
        try:
            with _api("/api/version", timeout=3):
                return True
        except (urllib.error.URLError, OSError):
            if time.time() >= fim:
                return False
            time.sleep(2)


def iniciar_ollama() -> bool:
    if ollama_no_ar():
        return True
    exe = shutil.which("ollama") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe")
    if not Path(exe).exists() and not shutil.which("ollama"):
        return False
    PASTA_ESTADO.mkdir(parents=True, exist_ok=True)
    log = PASTA_ESTADO / "ollama_serve.log"
    passo(f"iniciando o servidor do Ollama em {OLLAMA} (registro: {log})")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    with log.open("ab") as f:
        subprocess.Popen([exe, "serve"], stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags)
    return ollama_no_ar(espera=40)


def instalados() -> set[str]:
    with _api("/api/tags") as r:
        nomes = {m["name"] for m in json.load(r).get("models", [])}
    return nomes | {n.removesuffix(":latest") for n in nomes}


def pasta_modelos() -> Path:
    return Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")


def _manifesto_ollama(nome: str) -> Path:
    base, _, tag = nome.partition(":")
    tag = tag or "latest"
    partes = base.split("/")
    if len(partes) == 1:
        partes = ["library"] + partes
    return pasta_modelos() / "manifests" / "registry.ollama.ai" / Path(*partes) / tag


def conferir_modelo(nome: str, hash_completo: bool = False) -> tuple[bool, str]:
    """Confere o modelo no disco: manifesto presente, cada camada existe com o tamanho do manifesto e, com
    `hash_completo`, o SHA-256 de cada arquivo igual ao do nome (o Ollama ja confere ao baixar)."""
    man = _manifesto_ollama(nome)
    if not man.is_file():
        return False, f"manifesto ausente ({man})"
    try:
        dados = json.loads(man.read_text(encoding="utf-8"))
    except ValueError:
        return False, "manifesto ilegivel"
    camadas = [dados.get("config") or {}] + list(dados.get("layers") or [])
    for c in camadas:
        dig = c.get("digest", "")
        if not dig.startswith("sha256:"):
            continue
        blob = pasta_modelos() / "blobs" / dig.replace(":", "-")
        if not blob.is_file():
            return False, f"camada ausente {dig[:19]}"
        if c.get("size") is not None and blob.stat().st_size != c["size"]:
            return False, f"camada com tamanho errado {dig[:19]}"
        if hash_completo:
            h = hashlib.sha256()
            with blob.open("rb") as f:
                for bloco in iter(lambda: f.read(1 << 22), b""):
                    h.update(bloco)
            if h.hexdigest() != dig.split(":", 1)[1]:
                return False, f"SHA-256 diferente na camada {dig[:19]}"
    return True, f"{len(camadas)} arquivos conferidos" + (" (SHA-256)" if hash_completo else " (tamanho)")


def baixar(nome: str, tentativas: int = 3) -> bool:
    """`/api/pull` com progresso. O Ollama retoma camadas parciais e confere o SHA-256 de cada uma."""
    for t in range(1, tentativas + 1):
        try:
            ultimo = 0.0
            with _api("/api/pull", {"model": nome, "stream": True}, timeout=600) as r:
                for linha in r:
                    ev = json.loads(linha or b"{}")
                    if ev.get("error"):
                        raise RuntimeError(ev["error"])
                    if ev.get("total") and time.time() - ultimo > 5:
                        ultimo = time.time()
                        pct = 100 * (ev.get("completed") or 0) / ev["total"]
                        print(f"     {nome}: {ev.get('status', '')} {pct:5.1f}% de {ev['total'] / 1024 ** 3:.1f} GB",
                              flush=True)
                    if ev.get("status") == "success":
                        return True
            raise RuntimeError("o download terminou sem confirmacao")
        except (urllib.error.URLError, OSError, RuntimeError, ValueError) as exc:
            aviso(f"{nome}: tentativa {t} de {tentativas} falhou ({exc}); retomando de onde parou")
            time.sleep(3 * t)
    return False


def modelos_do_config() -> list[str]:
    """Os modelos que a configuracao atual do Campanario usa (o mesmo comando do START.bat)."""
    py = BRAINLAB / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        return []
    env = dict(os.environ, PYTHONPATH=str(BRAINLAB))
    try:
        out = subprocess.run([str(py), "-m", "campanario_nucleo.config"], capture_output=True, text=True,
                             cwd=str(BRAINLAB), env=env, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [x.strip() for x in out.splitlines() if x.strip()]


def plano_modelos(perfil: str, extras: list[str], vram: float, manifesto: dict) -> list[dict]:
    itens = {m["nome"]: m for m in manifesto["ollama"]}
    plano = [dict(m, motivo=f"{m['categoria']} no perfil {perfil}") for m in manifesto["ollama"] if perfil in m["perfis"]]
    nomes = {m["nome"] for m in plano}
    for n in modelos_do_config():
        if n not in nomes and n.removesuffix(":latest") not in nomes:
            aviso(f"config.yaml usa {n}, que nao esta no manifesto: incluido como obrigatorio (atualize o manifesto)")
            plano.append({"nome": n, "categoria": "obrigatorio", "tamanho_gb": 0, "vram_gb": 0, "motivo": "config.yaml"})
            nomes.add(n)
    for n in extras:
        if n and n not in nomes:
            plano.append(dict(itens.get(n, {"nome": n, "categoria": "extra", "tamanho_gb": 0, "vram_gb": 0}),
                              motivo="pedido no instalador"))
            nomes.add(n)
    for m in plano:
        if vram and m.get("vram_gb", 0) > vram:
            if m["categoria"] == "recomendado" and m["motivo"].startswith("recomendado"):
                m["pular"] = f"precisa de ~{m['vram_gb']} GB de VRAM e esta placa tem {vram} GB"
            else:
                aviso(f"{m['nome']} precisa de ~{m['vram_gb']} GB de VRAM (esta placa: {vram} GB): vai rodar em parte "
                      "na CPU, mais devagar")
        elif not vram and m["categoria"] in ("obrigatorio", "recomendado"):
            if m["categoria"] == "recomendado":
                m["pular"] = "sem placa NVIDIA detectada"
    return plano


def cmd_modelos(a) -> int:
    manifesto = json.loads((AQUI / "manifesto_modelos.json").read_text(encoding="utf-8"))
    hw = hardware()
    if not hw["nvidia"]:
        aviso("nenhuma placa NVIDIA detectada: os modelos rodam na CPU (respostas bem mais lentas)")
    extras = [x.strip() for x in (a.extras or "").split(",") if x.strip()]
    plano = plano_modelos(a.perfil, extras, hw["vram_gb"], manifesto)
    if not iniciar_ollama():
        erro("o Ollama nao esta respondendo em " + OLLAMA + ". Instale/abra o Ollama e rode o instalador de novo.")
        return 1
    ja = instalados()
    baixar_lista = [m for m in plano if not m.get("pular") and m["nome"] not in ja]
    total = sum(m.get("tamanho_gb", 0) for m in baixar_lista)
    livre = shutil.disk_usage(pasta_modelos().anchor or str(Path.home())).free / 1024 ** 3
    passo(f"modelos do perfil: {', '.join(m['nome'] for m in plano)}; a baixar: "
          f"{', '.join(m['nome'] for m in baixar_lista) or 'nenhum'} (~{total:.1f} GB; livre no disco: {livre:.0f} GB)")
    for m in plano:
        if m.get("pular"):
            aviso(f"{m['nome']} ({m['categoria']}) nao sera baixado: {m['pular']}")
    if total + 2 > livre:
        erro(f"espaco insuficiente para os modelos: precisa de ~{total + 2:.0f} GB, livre {livre:.0f} GB")
        return 1
    if a.simular:
        ok("simulacao: nada foi baixado")
        return 0
    if a.offline and baixar_lista:
        obrig = [m["nome"] for m in baixar_lista if m["categoria"] == "obrigatorio"]
        (erro if obrig else aviso)("modo offline: faltam " + ", ".join(m["nome"] for m in baixar_lista) +
                                  ". Copie a pasta de modelos do Ollama (%USERPROFILE%\\.ollama\\models) de um backup.")
        if obrig:
            return 1
        plano = [m for m in plano if m not in baixar_lista]
    falhas = []
    for m in plano:
        if m.get("pular"):
            continue
        if m["nome"] in ja:
            bom, det = conferir_modelo(m["nome"], a.verificar_hash)
            if bom:
                ok(f"{m['nome']} ja instalado ({det})")
                continue
            aviso(f"{m['nome']} instalado mas incompleto ({det}): baixando de novo as partes que faltam")
        passo(f"baixando {m['nome']} (~{m.get('tamanho_gb', '?')} GB)")
        if not baixar(m["nome"]):
            falhas.append(m["nome"])
            continue
        bom, det = conferir_modelo(m["nome"], a.verificar_hash)
        (ok if bom else erro)(f"{m['nome']}: {det}")
        if not bom:
            falhas.append(m["nome"])
    obrig = [n for n in falhas if any(m["nome"] == n and m["categoria"] == "obrigatorio" for m in plano)]
    if obrig:
        erro(f"modelos obrigatorios sem instalar: {', '.join(obrig)}. Rode o instalador de novo para retomar.")
        return 1
    if falhas:
        aviso(f"modelos opcionais sem instalar: {', '.join(falhas)}")
    return 2 if AVISOS else 0


# ---------------------------------------------------------------------------------------------------- banco
def _venv_python() -> str:
    py = BRAINLAB / ".venv" / "Scripts" / "python.exe"
    return str(py) if py.exists() else sys.executable


def cmd_banco(a) -> int:
    """Cria (ou abre) a pasta de dados do nucleo: o proprio Campanario cria as tabelas, as migracoes aditivas e os
    habitantes padrao. Banco existente: so abre e confere, nada e apagado."""
    dados = Path(a.dados).resolve()
    novo = not (dados / "campanario.sqlite3").exists()
    codigo = (
        "import sys, json; from pathlib import Path; sys.path.insert(0, r'%s');"
        "from campanario_nucleo.service import Campanario;"
        "c = Campanario(Path(r'%s'));"
        "ps = [p['slug'] for p in c.personas.list()] if hasattr(c.personas, 'list') else [];"
        "print(json.dumps({'personas': ps}));"
        "c.close()" % (BRAINLAB, dados))
    passo(("criando" if novo else "abrindo") + f" a pasta de dados {dados}")
    r = subprocess.run([_venv_python(), "-c", codigo], capture_output=True, text=True, cwd=str(BRAINLAB), timeout=300)
    if r.returncode != 0:
        erro("o Campanario nao conseguiu abrir a pasta de dados:\n" + r.stderr[-1500:])
        return 1
    try:
        ps = json.loads(r.stdout.strip().splitlines()[-1]).get("personas", [])
    except (ValueError, IndexError):
        ps = []
    for f in ("campanario.sqlite3", "conhecimento/knowledge.sqlite3"):
        p = dados / f
        if not p.exists():
            erro(f"banco nao criado: {p}")
            return 1
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        res = con.execute("PRAGMA quick_check").fetchone()[0]
        n = con.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        con.close()
        if res != "ok":
            erro(f"{f}: verificacao do SQLite falhou ({res})")
            return 1
        ok(f"{f}: {n} tabelas, integridade ok")
    if ps:
        ok("habitantes: " + ", ".join(ps))
    return 0


# ---------------------------------------------------------------------------------------------------- voz
def cmd_voz(a) -> int:
    """Reaproveita campanario_nucleo.dependencias (o mesmo do START.bat): faster-whisper, Piper, rodas CUDA com
    NVIDIA, modelo de reconhecimento e vozes pt-BR. Idempotente. Offline: so confere o que ja existe."""
    env = dict(os.environ, PYTHONPATH=str(BRAINLAB))
    if a.offline:
        env["HF_HUB_OFFLINE"] = "1"
    cmd = [_venv_python(), "-m", "campanario_nucleo.dependencias"] + (["--sem-download"] if a.offline else [])
    r = subprocess.run(cmd, cwd=str(BRAINLAB), env=env)
    if r.returncode != 0:
        erro("a preparacao da voz nao terminou (veja acima). O Campanario abre sem voz; rode o instalador de novo.")
        return 1
    st = subprocess.run([_venv_python(), "-c", "import json, campanario_nucleo.dependencias as d; "
                         "print(json.dumps(d.verificar()))"], capture_output=True, text=True,
                        cwd=str(BRAINLAB), env=env).stdout.strip().splitlines()
    try:
        v = json.loads(st[-1])
    except (ValueError, IndexError):
        erro("nao foi possivel conferir a voz")
        return 1
    if not (v["faster_whisper"] and v["piper"] and v["vozes"]):
        erro(f"voz incompleta: {v}")
        return 1
    ok(f"voz pronta: reconhecimento e sintese instalados; vozes {', '.join(v['vozes'])}"
       + ("; CUDA para o reconhecimento" if v.get("cuda_rodas") else ""))
    return 0


# ---------------------------------------------------------------------------------------------------- verificar
MODULOS = {"essencial": ["fastapi", "uvicorn", "smolagents", "trafilatura", "ddgs", "pdfplumber", "sqlalchemy"],
           "desenvolvimento": ["pytest", "docling"],
           "completo": ["pytest", "docling", "faster_whisper", "piper"]}


def cmd_verificar(a) -> int:
    falhas = []
    mods = MODULOS["essencial"] + MODULOS.get(a.perfil, [])
    r = subprocess.run([_venv_python(), "-c", "import importlib,sys\nfalta=[]\nfor m in sys.argv[1:]:\n try: "
                        "importlib.import_module(m)\n except Exception as e: falta.append(f'{m}: {e}')\n"
                        "print('|'.join(falta))", *mods], capture_output=True, text=True, timeout=600)
    falta = [x for x in r.stdout.strip().split("|") if x]
    if falta or r.returncode:
        falhas.append("pacotes Python: " + "; ".join(falta or [r.stderr[-300:]]))
    else:
        ok(f"pacotes Python do perfil {a.perfil} importam ({len(mods)})")
    if ollama_no_ar(espera=5):
        ja = instalados()
        faltam = [m for m in modelos_do_config() if m not in ja]
        if faltam:
            falhas.append("modelos da configuracao ausentes: " + ", ".join(faltam))
        else:
            ok("Ollama respondendo; modelos da configuracao presentes")
    else:
        falhas.append("o Ollama nao responde")
    # abre o produto de verdade numa porta propria e consulta a API
    env = dict(os.environ, PYTHONPATH=f"{RAIZ / 'src'};{BRAINLAB}", CAMPANARIO_NUCLEO_DADOS=str(Path(a.dados).resolve()),
               CAMPANARIO_NUCLEO_SEGUNDO_PLANO="0")
    if a.dados_produto:
        env["CAMPANARIO_DATA_DIR"] = str(Path(a.dados_produto).resolve())
    passo(f"abrindo o Campanario na porta {a.porta} para conferir")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen([_venv_python(), "-m", "campanario.app.iniciar", "--porta", str(a.porta),
                             "--sem-navegador"], cwd=str(RAIZ), env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, creationflags=flags)
    resposta = None
    personas = None
    try:
        fim = time.time() + 120
        while time.time() < fim and proc.poll() is None:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{a.porta}/api/whoami", timeout=3) as r2:
                    resposta = json.load(r2)
                with urllib.request.urlopen(f"http://127.0.0.1:{a.porta}/api/personas", timeout=10) as r3:
                    personas = {p["slug"]: p.get("habilitado", True) for p in json.load(r3)}
                break
            except (urllib.error.URLError, OSError, ValueError):
                time.sleep(2)
    finally:
        if proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        saida = (proc.stdout.read() if proc.stdout else b"").decode("utf-8", "replace")
    if resposta:
        ok(f"Campanario abriu e respondeu: {json.dumps(resposta, ensure_ascii=False)[:160]}")
        if personas is None:
            falhas.append("nao foi possivel listar os habitantes em /api/personas")
        else:
            faltam = [s for s in ("morgana", "todd") if s not in personas]
            if faltam:
                falhas.append("habitantes ausentes: " + ", ".join(faltam))
            else:
                ok("habitantes disponiveis: " + ", ".join(f"{s} ({'habilitado' if h else 'desabilitado'})"
                                                         for s, h in personas.items()))
    else:
        falhas.append("o Campanario nao respondeu em /api/whoami: " + saida[-800:])
    for f in falhas:
        erro(f)
    return 1 if falhas else 0


def cmd_hardware(a) -> int:
    print(json.dumps(hardware(), ensure_ascii=False))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="preparar")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("modelos")
    m.add_argument("--perfil", default="essencial", choices=["essencial", "desenvolvimento", "completo"])
    m.add_argument("--extras", default="")
    m.add_argument("--verificar-hash", action="store_true")
    m.add_argument("--simular", action="store_true")
    m.add_argument("--offline", action="store_true")
    b = sub.add_parser("banco")
    b.add_argument("--dados", default=str(BRAINLAB / "campanario_dados"))
    vz = sub.add_parser("voz")
    vz.add_argument("--offline", action="store_true")
    v = sub.add_parser("verificar")
    v.add_argument("--perfil", default="essencial", choices=["essencial", "desenvolvimento", "completo"])
    v.add_argument("--dados", default=str(BRAINLAB / "campanario_dados"))
    v.add_argument("--dados-produto", default="")
    v.add_argument("--porta", type=int, default=8795)
    sub.add_parser("hardware")
    a = ap.parse_args(argv)
    return {"modelos": cmd_modelos, "banco": cmd_banco, "voz": cmd_voz, "verificar": cmd_verificar,
            "hardware": cmd_hardware}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
