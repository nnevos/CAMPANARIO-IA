"""Percepcao (sessao 11): midia anexada a conversa, ferramentas ver_imagem/transcrever_audio, medidas acusticas.
Testes DETERMINISTICOS com servidor Ollama falso: provam o encaminhamento (imagem -> modelo de visao, anexos, rotas,
mensagens de indisponibilidade), nao a qualidade da visao ou da transcricao, que exigem modelos reais."""
from __future__ import annotations

import io
import math

import pytest
from test_nucleo import FakeOllama, camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.tools import ToolError
from campanario_nucleo.percepcao import Percepcao, image_b64, media_kind

PIL = pytest.importorskip("PIL.Image")


def _png(size=(40, 30), color=(200, 0, 0)) -> bytes:
    buf = io.BytesIO()
    PIL.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def test_tipos_e_reducao_de_imagem(tmp_path):
    assert media_kind("foto.JPG") == "imagem" and media_kind("nota.m4a") == "audio" and media_kind("a.pdf") is None
    big = tmp_path / "grande.png"
    big.write_bytes(_png((4000, 1000)))
    import base64
    im = PIL.open(io.BytesIO(base64.b64decode(image_b64(big))))
    assert max(im.size) == 1600                                    # reduzida antes de ir ao modelo


def test_acustica_mede_volume_e_silencio():
    rate = 1000
    tone = [0.5 * math.sin(i / 3) for i in range(3 * rate)]
    sig = tone + [0.0] * (3 * rate) + tone
    ac = Percepcao.acoustics(sig, rate)
    assert ac["duracao_s"] == 9.0 and ac["silencios_s"] == [(3, 6)]
    assert ac["volume_por_segundo_db"][4] == -120.0 and ac["volume_por_segundo_db"][0] > -10
    assert set(ac["momentos_mais_altos_s"]) <= {0, 1, 2, 6, 7, 8}


def test_ver_imagem_usa_modelo_de_visao_e_descarrega(camp):
    conv = camp.db.create_conversation()
    m = camp.save_media(conv["id"], "placa.png", _png())
    tb = camp.toolbox(conv["id"])
    tb.media = camp.db.media(conv["id"])
    names = {t["function"]["name"] for t in tb.schemas(has_documents=False)}
    assert "ver_imagem" in names and "transcrever_audio" not in names
    # sem modelo de visao: diz isso, nao inventa
    with pytest.raises(ToolError, match="nenhum modelo de visao"):
        tb.call("ver_imagem", {"imagem": "placa.png", "pergunta": "O que esta escrito?"})
    FakeOllama.vision = {"qwen3:14b"}
    camp.perception.vision_models(refresh=True)
    out = tb.call("ver_imagem", {"imagem": str(m["id"]), "pergunta": "O que esta escrito?"})
    assert "PLACA 42" in out and "qwen3:14b" in out
    req = FakeOllama.requests[-1]
    assert req["model"] == "qwen3:14b" and req["keep_alive"] == 0 and req["messages"][-1]["images"]
    # o prompt do sistema anuncia a midia e o servidor informa o modelo de visao
    sp = camp.system_prompt(camp.db.conversation(conv["id"]), tb)
    assert "placa.png" in sp and "ver_imagem" in sp
    assert camp.status()["vision_model"] == "qwen3:14b"


def test_audio_sem_faster_whisper_avisa(camp, monkeypatch):
    conv = camp.db.create_conversation()
    camp.save_media(conv["id"], "nota.wav", b"RIFF0000WAVE")
    tb = camp.toolbox(conv["id"])
    tb.media = camp.db.media(conv["id"])
    monkeypatch.setattr(Percepcao, "stt_available", staticmethod(lambda: False))
    with pytest.raises(ToolError, match="faster-whisper"):
        tb.call("transcrever_audio", {"audio": "nota.wav"})


def test_api_de_midia(camp):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app

    client = TestClient(create_app(camp))
    cid = client.post("/api/conversas").json()["id"]
    assert client.post("/api/documentos", files={"file": ("a.png", _png())}).status_code == 400   # sem conversa
    r = client.post(f"/api/documentos?conversa={cid}", files={"file": ("a.png", _png())}).json()
    assert r["status"] == "ready" and r["media"]["kind"] == "imagem"
    r2 = client.post(f"/api/documentos?conversa={cid}", files={"file": ("a.png", _png())}).json()
    assert r2["media"]["name"] == "a_1.png"                         # nao sobrescreve
    conv = client.get(f"/api/conversas/{cid}").json()
    assert [m["name"] for m in conv["media"]] == ["a.png", "a_1.png"]
    assert client.get(conv["media"][0]["url"]).content == _png()
    assert client.delete(conv["media"][1]["url"]).json()["ok"]
    assert len(client.get(f"/api/conversas/{cid}").json()["media"]) == 1
    client.delete(f"/api/conversas/{cid}")
    assert camp.db.media(cid) == []


def test_rota_de_voz_transcreve_e_nao_guarda_audio(camp, monkeypatch):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app

    client = TestClient(create_app(camp))
    monkeypatch.setattr(Percepcao, "stt_available", staticmethod(lambda: False))
    r = client.post("/api/voz/transcrever", content=b"RIFF", headers={"Content-Type": "audio/wav"})
    assert r.status_code == 503 and "faster-whisper" in r.json()["detail"]
    assert client.post("/api/voz/transcrever", content=b"x", headers={"Content-Type": "text/plain"}).status_code == 415
    seen = {}

    def fake(self, path, language="pt", prompt=None):
        seen.update(exists=path.exists(), language=language, data=path.read_bytes(), prompt=prompt)
        return {"text": "ola", "idioma": "pt"}

    monkeypatch.setattr(Percepcao, "stt_available", staticmethod(lambda: True))
    monkeypatch.setattr(Percepcao, "transcribe_text", fake)
    r = client.post("/api/voz/transcrever?idioma=auto", content=b"RIFFdados", headers={"Content-Type": "audio/wav"})
    assert r.json() == {"text": "ola", "idioma": "pt"}
    prompt = seen.pop("prompt")
    assert seen == {"exists": True, "language": None, "data": b"RIFFdados"}
    assert "Campanário" in prompt and "Morgana" in prompt          # nomes viram dica de vocabulario do reconhecimento
    assert list((camp.root / "tmp").glob("voz-*")) == []           # a gravacao e apagada logo apos transcrever
