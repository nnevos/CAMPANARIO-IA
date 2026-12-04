"""Sessao 12: voz propria por agente (arquivo de vozes/, nunca caminho arbitrario). Deterministico, sem sintetizar."""
from campanario import voice25


def test_voz_escolhida_so_aceita_arquivos_da_pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("CAMPANARIO_VOZES", str(tmp_path))
    (tmp_path / "a.onnx").write_bytes(b"x")
    (tmp_path / "a.onnx.json").write_text("{}")
    (tmp_path / "sem_json.onnx").write_bytes(b"x")
    assert voice25._voz_escolhida("a.onnx") == str(tmp_path / "a.onnx")
    assert voice25._voz_escolhida("../../etc/a.onnx") == str(tmp_path / "a.onnx")   # so o nome do arquivo conta
    assert voice25._voz_escolhida("sem_json.onnx") == ""
    assert voice25._voz_escolhida("/etc/passwd") == ""
    assert voice25.vozes() == {"vozes": ["a.onnx"]}
    assert voice25.SpeakRequest(agent="x", text="oi").rate == 1.0
