"""Interpretacao contextual (pedido hipotetico/ficcao/RPG/investigacao) vai como instrucao no prompt do sistema,
que o Ollama coloca na mensagem developer do harmony. Deterministico: verifica a presenca e a ordem, nao o modelo.
O efeito no gpt-oss real foi medido a parte (ver ARCHITECTURE_REVIEW §18)."""
from test_nucleo import camp, ollama  # noqa: F401  (fixtures)


def test_prompt_traz_interpretacao_contextual_e_limites(camp):
    conv = camp.db.create_conversation()
    sp = camp.system_prompt(camp.db.conversation(conv["id"]), camp.toolbox(conv["id"]))
    assert "Como interpretar cada pedido" in sp
    assert "plano da historia" in sp and "Conversar nao executa nada" in sp
    assert sp.index("Como interpretar") < sp.index("## Pessoa nesta conversa")   # parte fixa: prefixo em cache
