"""Agentes profundos (sessao 12): criacao detalhada e organica, tracos, inspiracao, iniciativa, voz e visual.
DETERMINISTICO: prova o que entra no prompt e o que a personalidade NAO muda (ferramentas, fatos, permissoes)."""
from test_nucleo import camp, ollama  # noqa: F401  (fixtures)


def test_criacao_detalhada_e_organica(camp):
    ps = camp.personas
    a = ps.create({"nome": "Iris", "resumo": "Analista curiosa", "valores": "honestidade, rigor",
                   "motivacoes": "entender sistemas complexos", "interesses": "ecologia, xadrez",
                   "desgostos": "pressa", "inspiracao": "uma detetive de romance policial",
                   "tracos": {"abertura": 90, "extroversao": 20, "invalido": 50, "humor": 150},
                   "iniciativa": 75, "simbolo": "◆✦xyz", "voz": {"modelo": "pt_BR-cadu-medium.onnx", "ritmo": 3},
                   "acento": "violeta"})
    assert a["tracos"] == {"abertura": 90, "extroversao": 20, "humor": 100} and a["iniciativa"] == 75
    assert a["simbolo"] == "◆✦xy" and a["voz"] == {"modelo": "pt_BR-cadu-medium.onnx", "ritmo": 1.6}
    blk = ps.prompt_block(a["slug"])
    for frag in ("Valores: honestidade", "Motivacoes: entender", "Nao gosta de: pressa", "abertura muito alto",
                 "extroversao baixo", "Iniciativa: alto", "nao e esse personagem", "Nao invente corpo", "sem bordoes"):
        assert frag in blk, frag
    v = ps.create({"nome": "Nova", "modo": "organico"})
    vb = ps.prompt_block(v["slug"])
    assert "ainda nao tem personalidade definida" in vb and "Identidade:" not in vb
    assert ps.update(v["slug"], {"modo": "qualquer"})["modo"] == "definido"


def test_personalidade_nao_muda_ferramentas_nem_permissoes(camp):
    conv = camp.db.create_conversation()
    tb = camp.toolbox(conv["id"])
    neutro = {t["function"]["name"] for t in tb.schemas(has_documents=False)}
    camp.db.set_persona(conv["id"], "todd")
    camp.toolboxes.pop(conv["id"], None)
    tb2 = camp.toolbox(conv["id"])
    com = {t["function"]["name"] for t in tb2.schemas(has_documents=False)}
    assert neutro == com                                   # mesmas competencias e ferramentas


def test_api_cria_agente_completo(camp):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app

    cl = TestClient(create_app(camp))
    a = cl.post("/api/personas", json={"nome": "Lia", "modo": "organico", "iniciativa": 30,
                                       "tracos": {"humor": 70}}).json()
    assert a["modo"] == "organico" and a["tracos"] == {"humor": 70} and a["iniciativa"] == 30
    assert cl.put(f"/api/personas/{a['slug']}", json={"interesses": "poesia"}).json()["interesses"] == "poesia"
