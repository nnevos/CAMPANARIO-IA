"""Central do Sistema (sessao 15): diagnostico REAL da maquina e do Campanario, so leitura.

Regra: so valores obtidos do sistema operacional, do driver ou dos servicos. O que nao puder ser lido vira
"indisponivel" (com o motivo), nunca um valor estimado. Usado pela interface (Configuracoes > Central do Sistema) e
pela ferramenta `diagnostico_sistema` dos agentes (leitura local, sem efeito externo).
"""
from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import subprocess
import time
from pathlib import Path

IND = "indisponivel"
DEPENDENCIAS = [("ddgs", "busca e noticias na internet"), ("trafilatura", "leitura de paginas"),
                ("pdfplumber", "PDF"), ("docling", "PDF avancado"), ("faster_whisper", "reconhecimento de fala"),
                ("pocket_tts", "voz dos agentes"), ("piper", "voz dos agentes (alternativa)"), ("matplotlib", "graficos"),
                ("openpyxl", "planilhas"), ("docx", "documentos Word"), ("psutil", "metricas da maquina"),
                ("smolagents", "interpretador do sandbox")]


def _gb(n) -> float:
    return round(n / 1024 ** 3, 1)


def _tamanho(p: Path) -> int:
    total = 0
    try:
        for root, _d, files in os.walk(p):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
    except OSError:
        pass
    return total


def cpu_ram() -> dict:
    out = {"sistema": f"{platform.system()} {platform.release()}", "processador": platform.processor() or IND,
           "nucleos": os.cpu_count() or IND}
    try:
        import psutil
    except ImportError:
        return {**out, "uso_cpu": IND, "ram": IND, "temperaturas": IND, "motivo": "psutil nao instalado"}
    vm = psutil.virtual_memory()
    out.update({"uso_cpu": psutil.cpu_percent(interval=0.3), "ram_total_gb": _gb(vm.total),
                "ram_usada_gb": _gb(vm.total - vm.available), "ram_uso": vm.percent,
                "nucleos_fisicos": psutil.cpu_count(logical=False) or IND})
    temps = {}
    fn = getattr(psutil, "sensors_temperatures", None)          # nao existe no Windows
    if fn:
        try:
            for k, v in (fn() or {}).items():
                if v:
                    temps[k] = round(max(x.current for x in v), 1)
        except Exception:  # noqa: BLE001
            temps = {}
    out["temperaturas"] = temps or IND
    return out


def gpus() -> list[dict] | str:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return IND + " (nvidia-smi nao encontrado)"
    try:
        r = subprocess.run([exe, "--query-gpu=name,memory.total,memory.used,utilization.gpu,temperature.gpu,driver_version",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=8,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        return f"{IND} ({type(exc).__name__})"
    out = []
    for line in (r.stdout or "").strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) >= 6:
            num = lambda x: float(x) if x.replace(".", "", 1).isdigit() else IND   # noqa: E731
            out.append({"nome": p[0], "vram_total_mb": num(p[1]), "vram_usada_mb": num(p[2]), "uso": num(p[3]),
                        "temperatura": num(p[4]), "driver": p[5]})
    return out or IND


def armazenamento(raiz: Path) -> dict:
    try:
        du = shutil.disk_usage(raiz)
        disco = {"total_gb": _gb(du.total), "livre_gb": _gb(du.free), "uso": round(100 * (du.total - du.free) / du.total, 1)}
    except OSError:
        disco = IND
    return {"disco_dos_dados": disco, "pasta_de_dados": str(raiz), "tamanho_dos_dados_mb": round(_tamanho(raiz) / 1024 ** 2, 1)}


def dependencias() -> list[dict]:
    return [{"modulo": m, "uso": u, "instalado": importlib.util.find_spec(m) is not None} for m, u in DEPENDENCIAS]


def diagnostico(camp) -> dict:
    """Retrato atual. `camp` = servico do nucleo (modelo/servidor/rotinas vem dele)."""
    t0 = time.time()
    try:
        st = camp.status()
    except Exception as exc:  # noqa: BLE001
        st = {"server_ok": False, "erro": f"{type(exc).__name__}: {exc}"}
    db = camp.root / "campanario.sqlite3"
    return {
        "coletado_em": t0,
        "maquina": cpu_ram(),
        "gpu": gpus(),
        "armazenamento": armazenamento(camp.root),
        "modelo": {"backend": camp.settings.backend, "servidor": st.get("server") or IND, "servidor_ok": bool(st.get("server_ok")),
                   "modelo": camp.settings.model, "modelo_instalado": bool(st.get("model_ok")),
                   "modelos": st.get("models") or [], "contexto": camp.settings.num_ctx,
                   "raciocinio": camp.settings.reasoning, "visao": st.get("vision_model") or IND},
        "nucleo": {"versao": st.get("version") or IND, "banco_mb": round(db.stat().st_size / 1024 ** 2, 2) if db.exists() else IND,
                   "conversas": camp.db.db.execute("SELECT COUNT(*) FROM conversations").fetchone()[0],
                   "memorias": camp.db.db.execute("SELECT COUNT(*) FROM memories WHERE status='ativa'").fetchone()[0],
                   "documentos": len(camp.store.documents()), "agentes": len(camp.personas.list()),
                   "rotinas_em_execucao": camp.rotinas.estado()},
        "dependencias": dependencias(),
        "duracao_ms": round((time.time() - t0) * 1000),
    }


def texto(d: dict) -> str:
    """Versao legivel para os agentes (ferramenta diagnostico_sistema)."""
    m, g, a, mo, n = d["maquina"], d["gpu"], d["armazenamento"], d["modelo"], d["nucleo"]
    linhas = [f"Diagnostico real coletado agora ({time.strftime('%d/%m/%Y %H:%M', time.localtime(d['coletado_em']))}). "
              "Valores 'indisponivel' nao puderam ser lidos; nao os estime.",
              f"Sistema: {m['sistema']}; CPU: {m.get('processador')} ({m.get('nucleos')} threads), uso {m.get('uso_cpu')}%; "
              f"RAM: {m.get('ram_usada_gb', IND)}/{m.get('ram_total_gb', IND)} GB; temperaturas: {m.get('temperaturas')}"]
    if isinstance(g, list):
        for x in g:
            linhas.append(f"GPU: {x['nome']}, VRAM {x['vram_usada_mb']}/{x['vram_total_mb']} MB, uso {x['uso']}%, "
                          f"{x['temperatura']}°C, driver {x['driver']}")
    else:
        linhas.append(f"GPU: {g}")
    linhas.append(f"Disco dos dados: {a['disco_dos_dados']}; dados do Campanario: {a['tamanho_dos_dados_mb']} MB")
    linhas.append(f"Modelo: {mo['modelo']} ({'instalado' if mo['modelo_instalado'] else 'NAO instalado'}) em {mo['backend']} "
                  f"{mo['servidor']} ({'respondendo' if mo['servidor_ok'] else 'sem resposta'}); contexto {mo['contexto']}")
    linhas.append(f"Nucleo {n['versao']}: {n['conversas']} conversas, {n['memorias']} memorias, {n['documentos']} documentos, "
                  f"{n['agentes']} agentes; banco {n['banco_mb']} MB")
    faltam = [x["modulo"] for x in d["dependencias"] if not x["instalado"]]
    linhas.append("Dependencias ausentes: " + (", ".join(faltam) if faltam else "nenhuma"))
    return "\n".join(linhas)
