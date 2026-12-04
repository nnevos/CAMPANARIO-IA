"""Motor de fala (sessao 12). DETERMINISTICO: decodificador proprio (sem o bug PyAV `metadata_errors`), escolha de
modelo e fallback GPU->CPU com um WhisperModel FALSO. A qualidade real do reconhecimento foi medida a parte (whisper
real em CPU, fala sintetizada: ARCHITECTURE_REVIEW §17)."""
from __future__ import annotations

import sys
import types
import wave

import pytest

np = pytest.importorskip("numpy")
from campanario_nucleo import fala  # noqa: E402


def _wav(path, x, rate, ch=1, width=2):
    data = np.repeat(x[:, None], ch, axis=1).reshape(-1)
    if width == 2:
        raw = (data * 32767).astype("<i2").tobytes()
    else:  # 24 bits
        v = (data * (2 ** 23 - 1)).astype(np.int32)
        raw = np.stack([v & 255, (v >> 8) & 255, (v >> 16) & 255], axis=1).astype(np.uint8).tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(ch); w.setsampwidth(width); w.setframerate(rate); w.writeframes(raw)


@pytest.mark.parametrize("rate,ch,width", [(16000, 1, 2), (48000, 2, 2), (44100, 1, 3), (8000, 1, 2)])
def test_decodifica_wav_qualquer_taxa(tmp_path, rate, ch, width):
    t = np.arange(rate) / rate
    x = 0.5 * np.sin(2 * np.pi * 440 * t)
    _wav(tmp_path / "a.wav", x, rate, ch, width)
    y = fala.decodificar(tmp_path / "a.wav")
    assert y.dtype == np.float32 and abs(len(y) - 16000) <= 1
    spec = np.abs(np.fft.rfft(y))
    assert abs(int(np.argmax(spec)) - 440) <= 2                  # frequencia preservada na reamostragem
    assert 0.3 < float(np.max(np.abs(y))) < 0.6


def test_decodifica_outros_formatos_sem_metadata_errors(tmp_path):
    av = pytest.importorskip("av")
    path = tmp_path / "a.ogg"
    with av.open(str(path), "w") as out:                          # gera um ogg/opus real com o proprio PyAV
        st = out.add_stream("libopus", rate=48000)
        t = np.arange(48000) / 48000
        frame = av.AudioFrame.from_ndarray((0.4 * np.sin(2 * np.pi * 300 * t) * 32767).astype("<i2")[None, :],
                                           format="s16", layout="mono")
        frame.sample_rate = 48000
        for pkt in st.encode(frame):
            out.mux(pkt)
        for pkt in st.encode(None):
            out.mux(pkt)
    y = fala.decodificar(path)
    assert 15000 < len(y) < 17500 and float(np.max(np.abs(y))) > 0.2


def test_arquivo_invalido_explica_o_motivo(tmp_path):
    p = tmp_path / "x.webm"
    p.write_bytes(b"lixo")
    with pytest.raises(RuntimeError, match="nao foi possivel decodificar"):
        fala.decodificar(p)


class _Seg:
    def __init__(self, text):
        self.text, self.start, self.end = text, 0.0, 1.0


def _fake_whisper(monkeypatch, falha_cuda_ao_transcrever=False, falha_cuda_ao_carregar=False):
    carregados = []

    class WhisperModel:
        def __init__(self, nome, device, compute_type, **kw):
            if device == "cuda" and falha_cuda_ao_carregar:
                raise RuntimeError("CUDA driver version is insufficient")
            self.device = device
            carregados.append((nome, device, compute_type))

        def transcribe(self, audio, **kw):
            assert hasattr(audio, "dtype")                           # nunca recebe caminho (evita decode_audio)
            if self.device == "cuda" and falha_cuda_ao_transcrever:
                def gen():
                    raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
                    yield
                return gen(), types.SimpleNamespace(language="pt")
            return iter([_Seg(f"ola ({self.device})")]), types.SimpleNamespace(language="pt")

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=WhisperModel))
    return carregados


def test_escolha_automatica_do_modelo(monkeypatch):
    monkeypatch.setattr(fala, "gpu_cuda", lambda: 0)
    assert fala.MotorFala.escolher("auto", "auto") == ("small", "cpu", "int8")
    monkeypatch.setattr(fala, "gpu_cuda", lambda: 1)
    assert fala.MotorFala.escolher("auto", "auto") == ("large-v3-turbo", "cuda", "float16")
    assert fala.MotorFala.escolher("turbo", "cpu") == ("large-v3-turbo", "cpu", "int8")
    assert fala.MotorFala.escolher("medium", "auto")[0] == "medium"


def test_cublas_ausente_na_transcricao_cai_para_cpu(monkeypatch):
    carregados = _fake_whisper(monkeypatch, falha_cuda_ao_transcrever=True)
    monkeypatch.setattr(fala, "gpu_cuda", lambda: 1)
    m = fala.MotorFala()
    segs, info = m.transcrever(np.zeros(16000, np.float32))
    assert segs[0].text == "ola (cpu)" and carregados == [("large-v3-turbo", "cuda", "float16"),
                                                          ("large-v3-turbo", "cpu", "int8")]
    st = m.status()
    assert st["dispositivo"] == "cpu" and "cublas64_12" in st["fallback"]
    m.transcrever(np.zeros(16000, np.float32))                     # nao tenta a GPU de novo a cada chamada
    assert len(carregados) == 2
    assert m.liberar() and not m.status()["carregado"]


def test_cuda_falha_ao_carregar_cai_para_cpu(monkeypatch):
    carregados = _fake_whisper(monkeypatch, falha_cuda_ao_carregar=True)
    monkeypatch.setattr(fala, "gpu_cuda", lambda: 1)
    m = fala.MotorFala()
    assert m.transcrever(np.zeros(1600, np.float32))[0][0].text == "ola (cpu)"
    assert carregados == [("large-v3-turbo", "cpu", "int8")] and "ao carregar" in m.status()["fallback"]


def test_erro_que_nao_e_de_gpu_nao_e_mascarado(monkeypatch):
    _fake_whisper(monkeypatch)
    monkeypatch.setattr(fala, "gpu_cuda", lambda: 0)
    m = fala.MotorFala()
    with pytest.raises(RuntimeError, match="nao foi possivel decodificar"):
        m.transcrever("/nao/existe.webm")
