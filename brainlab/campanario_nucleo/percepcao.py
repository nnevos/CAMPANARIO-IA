"""Percepcao (sessao 11): transforma imagens e audio em observacoes utilizaveis pelo raciocinio.

- Imagens: modelo de VISAO local do Ollama (capacidade "vision" informada pelo proprio servidor, ex.: qwen2.5vl,
  gemma3, llama3.2-vision). O modelo principal (ex.: gpt-oss) nao precisa enxergar: chama `ver_imagem` com uma
  pergunta e recebe observacoes. O modelo auxiliar e descarregado logo apos o uso (keep_alive=0) para nao disputar
  VRAM com o principal.
- Audio: faster-whisper (local), com marcas de tempo, idioma e medidas acusticas reais (duracao, volume ao longo do
  tempo, trechos de silencio). Classificacao de eventos sonoros (musica, ruidos) exige outro modelo: roadmap.
Nada e simulado: sem modelo de visao ou sem faster-whisper, as ferramentas dizem isso ao modelo e ao usuario.
"""
from __future__ import annotations

import base64
import io
import math
import threading
import time
from pathlib import Path

import httpx

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".ogg", ".oga", ".opus", ".flac", ".webm", ".aac"}
MAX_SIDE = 1600

VISION_PROMPT = """Voce e o modulo de percepcao visual de um assistente. Observe a imagem com atencao e responda ao pedido.
Regras:
- Separe o que e OBSERVADO diretamente na imagem do que e INFERIDO; marque inferencias como tal e diga o grau de certeza.
- Transcreva fielmente todo texto relevante visivel (OCR), preservando a estrutura (tabelas, listas, rotulos, numeros).
- Descreva elementos, relacoes espaciais, quantidades, cores e estados quando forem uteis ao pedido; em graficos, diagramas, mapas e interfaces, explique eixos, legendas, valores e o que eles mostram.
- Se algo nao puder ser determinado pela imagem (ilegivel, cortado, ambiguo), diga isso em vez de adivinhar.
Responda no idioma do pedido."""


def media_kind(name: str) -> str | None:
    ext = Path(name).suffix.lower()
    return "imagem" if ext in IMAGE_EXT else "audio" if ext in AUDIO_EXT else None


def image_b64(path: Path) -> str:
    """Imagem em base64 (reduzida para no maximo MAX_SIDE px quando o Pillow estiver disponivel)."""
    data = Path(path).read_bytes()
    try:
        from PIL import Image

        im = Image.open(io.BytesIO(data))
        if max(im.size) > MAX_SIDE or im.format not in ("PNG", "JPEG"):
            im = im.convert("RGB")
            im.thumbnail((MAX_SIDE, MAX_SIDE))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=90)
            data = buf.getvalue()
    except Exception:  # noqa: BLE001 - sem Pillow ou formato raro: envia o original
        pass
    return base64.b64encode(data).decode()


class Percepcao:
    def __init__(self, settings_getter):
        self._settings = settings_getter
        self._vision_cache: tuple[float, str, list[str]] = (0.0, "", [])
        self._stt = None
        self._stt_lock = threading.Lock()
        self._run_lock = threading.Lock()          # um uso por vez do modelo de fala (ferramenta e voz compartilham)

    # ---------------------------------------------------------------- visao
    def _url(self) -> str:
        return (self._settings().url or "http://127.0.0.1:11434").rstrip("/")

    def vision_models(self, refresh: bool = False) -> list[str]:
        """Modelos instalados que o servidor declara com capacidade 'vision' (cache de 60 s)."""
        ts, url, cached = self._vision_cache
        if not refresh and time.time() - ts < 60 and url == self._url():
            return cached
        found: list[str] = []
        try:
            tags = httpx.get(f"{self._url()}/api/tags", timeout=3).json().get("models", [])
            for m in tags:
                try:
                    info = httpx.post(f"{self._url()}/api/show", json={"model": m["name"]}, timeout=5).json()
                except (httpx.HTTPError, ValueError):
                    continue
                if "vision" in (info.get("capabilities") or []):
                    found.append(m["name"])
        except (httpx.HTTPError, ValueError):
            pass
        self._vision_cache = (time.time(), self._url(), found)
        return found

    def vision_model(self) -> str:
        s = self._settings()
        if s.backend != "ollama" or s.vision_model == "off":
            return ""
        if s.vision_model not in ("", "auto"):
            return s.vision_model
        models = self.vision_models()
        if s.model in models:                     # o proprio modelo principal enxerga
            return s.model
        return models[0] if models else ""

    def see(self, path: Path, question: str) -> str:
        model = self.vision_model()
        if not model:
            raise RuntimeError("nenhum modelo de visao local disponivel. O usuario pode instalar um (ex.: qwen2.5vl:7b "
                               "ou gemma3:12b) em Ajustes > Modelo de IA.")
        s = self._settings()
        body = {"model": model, "stream": False,
                "messages": [{"role": "system", "content": VISION_PROMPT},
                             {"role": "user", "content": question or "Descreva a imagem em detalhes.",
                              "images": [image_b64(path)]}],
                "options": {"num_ctx": 8192, "temperature": 0.2}}
        if model != s.model:
            body["keep_alive"] = 0                # libera a VRAM para o modelo principal logo apos o uso
        try:
            r = httpx.post(f"{self._url()}/api/chat", json=body, timeout=600)
        except httpx.HTTPError as exc:
            raise RuntimeError(f"servidor de modelos indisponivel: {exc}") from None
        if r.status_code >= 400:
            raise RuntimeError(f"o modelo de visao {model} falhou: {r.text[:300]}")
        text = (r.json().get("message") or {}).get("content", "").strip()
        return f"[observacao visual por {model}]\n{text}" if text else "(o modelo de visao nao respondeu)"

    def transcribe_text(self, path: Path, language: str | None = "pt") -> dict:
        """Transcricao rapida de uma fala curta (conversa por voz): so o texto, sem medidas acusticas."""
        if not self.stt_available():
            raise RuntimeError("reconhecimento de fala local nao instalado (faster-whisper).")
        model = self._stt_model()
        with self._run_lock:
            segments, info = model.transcribe(str(path), language=language or None, vad_filter=True, beam_size=1,
                                              condition_on_previous_text=False)
            text = " ".join(s.text.strip() for s in segments).strip()
        return {"text": text, "idioma": info.language}

    # ---------------------------------------------------------------- audio
    @staticmethod
    def stt_available() -> bool:
        try:
            import faster_whisper  # noqa: F401
            return True
        except ImportError:
            return False

    def _stt_model(self):
        with self._stt_lock:
            if self._stt is None:
                from faster_whisper import WhisperModel

                s = self._settings()
                self._stt = WhisperModel(s.stt_model or "small", device="auto", compute_type="default")
            return self._stt

    def release(self) -> None:
        with self._stt_lock:
            self._stt = None

    @staticmethod
    def acoustics(samples, rate: int = 16000) -> dict:
        """Medidas acusticas reais de um sinal mono float: duracao, volume por segundo e trechos de silencio."""
        n = len(samples)
        dur = n / rate if rate else 0
        per_sec = []
        try:
            import numpy as np

            arr = np.asarray(samples, dtype="float32")
            for i in range(0, n, rate):
                seg = arr[i:i + rate]
                rms = float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0
                per_sec.append(round(20 * math.log10(rms), 1) if rms > 1e-6 else -120.0)
        except ImportError:
            for i in range(0, n, rate):
                seg = samples[i:i + rate]
                rms = math.sqrt(sum(float(x) * float(x) for x in seg) / len(seg)) if len(seg) else 0.0
                per_sec.append(round(20 * math.log10(rms), 1) if rms > 1e-6 else -120.0)
        silent = [i for i, db in enumerate(per_sec) if db < -45]
        spans, start = [], None
        for i in range(len(per_sec) + 1):
            if i in silent and start is None:
                start = i
            elif i not in silent and start is not None:
                if i - start >= 2:
                    spans.append((start, i))
                start = None
        loud = sorted(range(len(per_sec)), key=lambda i: -per_sec[i])[:3]
        return {"duracao_s": round(dur, 1), "volume_medio_db": round(sum(per_sec) / len(per_sec), 1) if per_sec else None,
                "volume_por_segundo_db": per_sec[:600], "silencios_s": spans[:30],
                "momentos_mais_altos_s": sorted(loud)}

    def transcribe(self, path: Path, language: str | None = None) -> dict:
        if not self.stt_available():
            raise RuntimeError("reconhecimento de fala local nao instalado (faster-whisper). O usuario pode instalar com "
                               "`python -m pip install faster-whisper` no ambiente do Campanario.")
        from faster_whisper.audio import decode_audio

        samples = decode_audio(str(path), sampling_rate=16000)
        model = self._stt_model()
        with self._run_lock:
            segments, info = model.transcribe(samples, language=language or None, vad_filter=True, beam_size=5)
            segments = list(segments)
        segs = [{"inicio": round(sg.start, 1), "fim": round(sg.end, 1), "texto": sg.text.strip()} for sg in segments]
        return {"idioma": info.language, "confianca_idioma": round(info.language_probability, 2),
                "segmentos": segs, "acustica": self.acoustics(samples)}
