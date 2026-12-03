"""gpt-oss no mecanismo antigo (celular/gateway): o raciocinio nao pode ser desligado com think=false (o Ollama
ignora e, em algumas rotas, o canal analysis vaza para content) nem esgotar um num_predict curto. Deterministico."""
from campanario.chat.models import MessageRole
from campanario.model.adapters.ollama import OllamaProvider
from campanario.model.protocol import ModelMessage, ModelRequest


def _payload(model, think, max_tokens=320):
    p = OllamaProvider("http://127.0.0.1:11434", think=think, max_output_tokens=max_tokens)
    return p._build_payload(ModelRequest(model=model, messages=(ModelMessage(role=MessageRole.USER, content="oi"),)),
                            stream=True)


def test_gpt_oss_recebe_nivel_de_raciocinio_e_folga_de_tokens():
    p = _payload("gpt-oss:20b", False)
    assert p["think"] == "low" and p["options"]["num_predict"] == 320 + 1024
    assert _payload("gpt-oss:20b", True)["think"] == "medium"
    assert _payload("gpt-oss:20b", "high")["think"] == "high"


def test_outros_modelos_inalterados():
    p = _payload("qwen3:14b", False)
    assert p["think"] is False and p["options"]["num_predict"] == 320
    assert "think" not in _payload("llama3:8b", None)
