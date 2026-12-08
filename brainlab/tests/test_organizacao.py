"""Organizacao das conversas (sessao 10b): titulos automaticos em segundo plano, renomear, arquivar, buscar.

Testes DETERMINISTICOS com servidor de modelo FALSO: verificam a infraestrutura, nao a qualidade dos titulos.
"""
from __future__ import annotations

import time

from test_nucleo import FakeOllama, agente_teste, camp, nova_conversa, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.llm import Reply
from campanario_nucleo.service import _clean_title


class TitleBackend:
    def __init__(self, text):
        self.text, self.calls = text, []

    def chat(self, messages, **_k):
        self.calls.append(messages)
        return Reply(content=self.text)


def _conv_with_turn(camp, text="Oi, tudo bem?"):
    conv = nova_conversa(camp)
    camp.send(conv["id"], text, lambda *_: None)
    return conv["id"]


def test_titulo_provisorio_e_titulo_automatico(camp):
    cid = _conv_with_turn(camp, "Preciso montar um orçamento para a reforma da cozinha")
    conv = camp.db.conversation(cid)
    assert conv["title_source"] == "provisorio" and conv["title"].startswith("Preciso montar")
    tb = TitleBackend('Título: "Orçamento da reforma da cozinha."\nexplicação extra')
    camp.title_backend_factory = lambda s: tb
    assert camp.generate_title(cid) == "Orçamento da reforma da cozinha"
    conv = camp.db.conversation(cid)
    assert conv["title"] == "Orçamento da reforma da cozinha" and conv["title_source"] == "auto"
    sent = tb.calls[0]
    assert sent[0]["role"] == "system" and "reforma da cozinha" in sent[1]["content"]
    assert camp.generate_title(cid) is None                       # ja definido: nao gera de novo


def test_titulo_do_usuario_nunca_e_trocado(camp):
    cid = _conv_with_turn(camp)
    camp.db.rename(cid, "Meu título", "usuario")
    camp.title_backend_factory = lambda s: TitleBackend("Outro título")
    assert camp.generate_title(cid) is None
    assert camp.db.conversation(cid)["title"] == "Meu título"


def test_fila_de_titulos_so_com_segundo_plano_e_preferencia(camp):
    cid = _conv_with_turn(camp)
    assert camp.queue_title(cid) is False                         # testes/servico sem segundo plano: nada roda
    camp.title_backend_factory = lambda s: TitleBackend("Saudação inicial")
    camp.update_settings({"auto_titles": False})
    camp.background = True
    assert camp.queue_title(cid) is False                         # preferencia desligada
    camp.update_settings({"auto_titles": True})
    assert camp.queue_title(cid) is True
    for _ in range(100):
        if camp.db.conversation(cid)["title_source"] == "auto":
            break
        time.sleep(0.05)
    assert camp.db.conversation(cid)["title"] == "Saudação inicial"


def test_limpeza_do_titulo_nao_depende_do_conteudo():
    assert _clean_title("**Plano de estudos**") == "Plano de estudos"
    assert _clean_title("\n\n# Título: Viagem a Lisboa.\nmais") == "Viagem a Lisboa"
    assert len(_clean_title("x" * 300)) <= 80
    assert _clean_title("") == ""


def test_arquivar_buscar_e_contar(camp):
    a = _conv_with_turn(camp, "Receita de pão de fermentação natural")
    b = _conv_with_turn(camp, "Revisão do contrato de aluguel")
    titles = lambda rows: [r["id"] for r in rows]  # noqa: E731
    assert set(titles(camp.db.conversations())) == {a, b}
    found = camp.db.conversations(query="fermentação")
    assert titles(found) == [a]
    # busca tambem no conteudo das mensagens (resposta do modelo), com trecho
    by_content = camp.db.conversations(query="Tudo bem por aqui")
    assert set(titles(by_content)) == {a, b} and all(r.get("snippet") for r in by_content)
    assert camp.db.conversations(query="100%_") == []              # curingas do LIKE sao escapados
    camp.db.set_archived(a, True)
    assert titles(camp.db.conversations()) == [b]
    assert titles(camp.db.conversations(archived=True)) == [a]
    assert camp.db.count_conversations(False) == 1 and camp.db.count_conversations(True) == 1
    assert len(camp.db.conversations(archived=None)) == 2
    camp.db.set_archived(a, False)
    assert camp.db.count_conversations(True) == 0


def test_paginacao_escala(camp):
    for i in range(130):
        camp.db.create_conversation(f"Conversa {i}", created=1_700_000_000 + i)
    first = camp.db.conversations(limit=50)
    second = camp.db.conversations(limit=50, offset=50)
    assert len(first) == 50 and len(second) == 50
    assert not {r["id"] for r in first} & {r["id"] for r in second}
    assert first[0]["title"] == "Conversa 129"                    # mais recente primeiro


def test_api_organizacao(camp):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app

    client = TestClient(create_app(camp))
    cid = client.post("/api/conversas", json={"participantes": [agente_teste(camp)]}).json()["id"]
    with client.stream("POST", f"/api/conversas/{cid}/mensagens", json={"content": "arquivo"}) as r:
        "".join(r.iter_text())
    assert client.patch(f"/api/conversas/{cid}", json={"title": "  Dados de teste  "}).status_code == 200
    conv = client.get(f"/api/conversas/{cid}").json()
    assert conv["title"] == "Dados de teste" and conv["title_source"] == "usuario"
    assert client.patch(f"/api/conversas/{cid}", json={"archived": True}).status_code == 200
    assert client.get("/api/conversas").json() == []
    assert [c["id"] for c in client.get("/api/conversas?arquivadas=1").json()] == [cid]
    assert client.get("/api/conversas-contagem").json() == {"ativas": 0, "arquivadas": 1}
    assert [c["id"] for c in client.get("/api/conversas?q=Dados&arquivadas=1").json()] == [cid]
    # pedir titulo automatico de novo: volta a provisorio
    assert client.post(f"/api/conversas/{cid}/titulo").status_code == 200
    assert client.get(f"/api/conversas/{cid}").json()["title_source"] == "provisorio"
    # arquivos gerados em todas as conversas
    files = client.get("/api/arquivos").json()
    assert [f["name"] for f in files] == ["dados.csv"] and files[0]["conversa"] == cid
    assert client.get(files[0]["url"]).content == b"a,b\n1,2\n"
