"""Motor de fala local (sessao 12): UMA instancia do faster-whisper para todo o Campanario.

Problemas resolvidos de forma definitiva (relatados no Windows):
- **PyAV x faster-whisper:** `faster_whisper.decode_audio` chama `av.open(..., metadata_errors="ignore")`, argumento
  removido no PyAV 15+. O Campanario nunca chama `decode_audio` e nunca passa caminhos ao modelo: decodifica sozinho
  (WAV pela biblioteca padrao; outros formatos pelo PyAV sem esse argumento; por fim o binario ffmpeg, se houver) e
  entrega um vetor numpy 16 kHz mono.
- **cublas64_12.dll / cuDNN:** no Windows, as DLLs das rodas `nvidia-cublas-cu12`/`nvidia-cudnn-cu12` ficam em
  `site-packages/nvidia/*/bin` e nao entram sozinhas no caminho de busca. `preparar_cuda()` registra essas pastas
  (`os.add_dll_directory` + PATH) ANTES de importar o ctranslate2.
- **Fallback CPU/GPU:** a GPU so e usada se o ctranslate2 enxergar um dispositivo CUDA. Erro de CUDA ao carregar OU
  na primeira transcricao (e ai que o cublas costuma faltar) recarrega o modelo em CPU int8 e repete a chamada. O
  motivo fica em `status()` para a interface mostrar.
- **Recursos:** modelo carregado sob demanda, uso serializado, descarregamento explicito (`liberar`) e por
  inatividade (`ocioso_s`).

Escolha automatica do modelo (`stt_model="auto"`): GPU -> large-v3-turbo float16; CPU -> small int8 (medido na
sessao 12: ver ARCHITECTURE_REVIEW §17). Qualquer nome aceito pelo faster-whisper continua valendo.
"""
from __future__ import annotations

import glob
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

log = logging.getLogger(__name__)
RATE = 16000
CPU_PADRAO = "small"
GPU_PADRAO = "large-v3-turbo"
_CUDA_PREPARADO = False


# ------------------------------------------------------------------ dependencias
def disponivel() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:  # noqa: BLE001 - ImportError ou DLL quebrada: indisponivel, sem derrubar o servidor
        return False


def preparar_cuda() -> list[str]:
    """Registra as pastas de DLL das rodas NVIDIA (Windows). Idempotente; devolve as pastas adicionadas."""
    global _CUDA_PREPARADO
    if _CUDA_PREPARADO or os.name != "nt":
        _CUDA_PREPARADO = True
        return []
    _CUDA_PREPARADO = True
    pastas: list[str] = []
    for base in {p for p in sys.path if p and os.path.isdir(p)}:
        for pat in ("nvidia/*/bin", "nvidia/*/lib", "ctranslate2"):
            pastas += [d for d in glob.glob(os.path.join(base, pat)) if os.path.isdir(d)]
    for d in dict.fromkeys(pastas):
        try:
            os.add_dll_directory(d)
        except (OSError, AttributeError):
            continue
        os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
    return pastas


def gpu_cuda() -> int:
    preparar_cuda()
    try:
        import ctranslate2
        return int(ctranslate2.get_cuda_device_count())
    except Exception:  # noqa: BLE001
        return 0


def _erro_de_gpu(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(k in msg for k in ("cuda", "cublas", "cudnn", "gpu", "device", ".dll", "out of memory"))


# ------------------------------------------------------------------ audio
def _resample(x, rate: int, alvo: int = RATE):
    import numpy as np

    if rate == alvo or len(x) == 0:
        return x.astype(np.float32)
    bloco = rate * 30                                    # FFT por blocos de 30 s: sem aliasing e memoria limitada
    out = []
    for i in range(0, len(x), bloco):
        seg = x[i:i + bloco]
        n_out = max(1, int(round(len(seg) * alvo / rate)))
        spec = np.fft.rfft(seg)
        keep = n_out // 2 + 1
        spec = spec[:keep] if len(spec) >= keep else np.pad(spec, (0, keep - len(spec)))
        out.append(np.fft.irfft(spec, n_out) * (n_out / len(seg)))
    return np.concatenate(out).astype(np.float32)


def _wav(path: Path):
    import numpy as np

    with wave.open(str(path), "rb") as w:
        ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if width == 1:
        x = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128) / 128
    elif width == 2:
        x = np.frombuffer(raw, "<i2").astype(np.float32) / 32768
    elif width == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        x = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        x = np.where(x >= 1 << 23, x - (1 << 24), x).astype(np.float32) / (1 << 23)
    else:
        x = np.frombuffer(raw, "<i4").astype(np.float32) / 2 ** 31
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return _resample(x, rate)


def _pyav(path: Path):
    import av
    import numpy as np

    partes = []
    with av.open(str(path), mode="r") as cont:           # sem metadata_errors (removido no PyAV 15+)
        stream = next(s for s in cont.streams if s.type == "audio")
        res = av.AudioResampler(format="s16", layout="mono", rate=RATE)
        for frame in cont.decode(stream):
            for f in res.resample(frame):
                partes.append(f.to_ndarray().reshape(-1))
        for f in res.resample(None):
            partes.append(f.to_ndarray().reshape(-1))
    if not partes:
        return np.zeros(0, np.float32)
    return np.concatenate(partes).astype(np.float32) / 32768


def _ffmpeg(path: Path):
    import numpy as np

    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg nao encontrado")
    r = subprocess.run([exe, "-nostdin", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"],
                       capture_output=True, timeout=600)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace")[:300])
    return np.frombuffer(r.stdout, "<i2").astype(np.float32) / 32768


def decodificar(path: Path):
    """Audio em vetor float32 16 kHz mono. WAV -> PyAV -> ffmpeg; a primeira que funcionar."""
    path = Path(path)
    if not path.is_file():
        raise RuntimeError(f"nao foi possivel decodificar o audio: arquivo inexistente ({path.name})")
    with open(path, "rb") as fh:
        riff = fh.read(4) == b"RIFF"
    erros = []
    for nome, fn in (("wav", _wav), ("pyav", _pyav), ("ffmpeg", _ffmpeg)):
        if nome == "wav" and not riff:
            continue
        try:
            return fn(path)
        except Exception as exc:  # noqa: BLE001 - tenta o proximo decodificador
            erros.append(f"{nome}: {type(exc).__name__}: {str(exc)[:160]}")
    raise RuntimeError("nao foi possivel decodificar o audio (" + "; ".join(erros) + ")")


# ------------------------------------------------------------------ motor
class MotorFala:
    def __init__(self):
        self._modelo = None
        self._chave: tuple | None = None
        self._lock = threading.Lock()                     # carga
        self.uso = threading.Lock()                       # inferencia (serializada: um modelo, varios usuarios)
        self._ultimo = 0.0
        self.estado: dict = {"carregado": False}

    # ---- configuracao
    @staticmethod
    def escolher(nome: str | None = "auto", dispositivo: str | None = "auto") -> tuple[str, str, str]:
        nome = (nome or "auto").strip()
        dispositivo = (dispositivo or "auto").strip().lower()
        if dispositivo == "auto":
            dispositivo = "cuda" if gpu_cuda() > 0 else "cpu"
        if nome in ("auto", ""):
            nome = GPU_PADRAO if dispositivo == "cuda" else CPU_PADRAO
        elif nome == "turbo":
            nome = "large-v3-turbo"
        return nome, dispositivo, ("float16" if dispositivo == "cuda" else "int8")

    def _carregar(self, nome: str, dispositivo: str, tipo: str, motivo: str = ""):
        preparar_cuda()
        from faster_whisper import WhisperModel

        t = time.time()
        raiz = os.environ.get("CAMPANARIO_MODELOS_FALA") or None
        threads = max(1, (os.cpu_count() or 4) - 1) if dispositivo == "cpu" else 0
        modelo = WhisperModel(nome, device=dispositivo, compute_type=tipo, download_root=raiz, cpu_threads=threads)
        self._modelo, self._chave = modelo, (nome, dispositivo, tipo)
        self.estado = {"carregado": True, "modelo": nome, "dispositivo": dispositivo, "precisao": tipo,
                       "carga_s": round(time.time() - t, 1), "fallback": motivo or None}
        log.info("fala: %s em %s/%s (%.1fs)%s", nome, dispositivo, tipo, time.time() - t, f" [{motivo}]" if motivo else "")
        return modelo

    def modelo(self, nome: str | None = "auto", dispositivo: str | None = "auto"):
        alvo = self.escolher(nome, dispositivo)
        with self._lock:
            if self._modelo is not None and (self._chave == alvo or (self.estado.get("fallback") and self._chave[0] == alvo[0])):
                return self._modelo
            self._modelo = None
            try:
                return self._carregar(*alvo)
            except Exception as exc:  # noqa: BLE001
                if alvo[1] == "cpu":
                    raise
                return self._carregar(alvo[0], "cpu", "int8", f"GPU indisponivel ao carregar: {str(exc)[:200]}")

    def _para_cpu(self, exc: BaseException):
        with self._lock:
            nome = self._chave[0] if self._chave else CPU_PADRAO
            self._modelo = None
            return self._carregar(nome, "cpu", "int8", f"GPU falhou na transcricao: {str(exc)[:200]}")

    def transcrever(self, audio, *, nome: str | None = "auto", dispositivo: str | None = "auto",
                    idioma: str | None = "pt", feixe: int = 5, prompt: str | None = None, vad: bool = True,
                    palavras: bool = False) -> tuple[list, object]:
        """Transcreve um vetor numpy 16 kHz (ou caminho, que e decodificado aqui). Devolve (segmentos, info)."""
        if not hasattr(audio, "dtype"):
            audio = decodificar(Path(audio))
        kw = dict(language=idioma or None, beam_size=max(1, int(feixe)), vad_filter=vad,
                  condition_on_previous_text=False, initial_prompt=prompt or None, word_timestamps=palavras)
        if vad:
            kw["vad_parameters"] = {"min_silence_duration_ms": 500, "speech_pad_ms": 300}
        modelo = self.modelo(nome, dispositivo)
        with self.uso:
            try:
                segs, info = modelo.transcribe(audio, **kw)
                segs = list(segs)                          # a inferencia (e o erro de cublas) acontece aqui
            except Exception as exc:  # noqa: BLE001
                if not (self._chave and self._chave[1] == "cuda" and _erro_de_gpu(exc)):
                    raise
                segs, info = self._para_cpu(exc).transcribe(audio, **kw)
                segs = list(segs)
            self._ultimo = time.time()
        return segs, info

    def liberar(self, ocioso_s: float = 0) -> bool:
        """Descarrega o modelo (ja ou se ocioso ha mais de `ocioso_s`)."""
        with self._lock:
            if self._modelo is None or (ocioso_s and time.time() - self._ultimo < ocioso_s):
                return False
            if not self.uso.acquire(blocking=False):
                return False
            try:
                self._modelo, self._chave = None, None
                self.estado = {"carregado": False}
            finally:
                self.uso.release()
        import gc
        gc.collect()
        return True

    def status(self) -> dict:
        return {"instalado": disponivel(), **self.estado}


MOTOR = MotorFala()                                       # instancia unica do processo (nucleo + produto)
