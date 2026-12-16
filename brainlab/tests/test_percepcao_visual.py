"""M18 — percepcao visual: testes deterministicos (o modelo de visao e um servidor falso; nada de GPU)."""
from __future__ import annotations

import json

import pytest

from campanario_nucleo import percepcao_visual
from campanario_nucleo.service import Campanario
from test_m17_v4 import Roteiro, _comp

PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


class Visao:
    """Servidor de visao falso: grava os corpos e devolve uma observacao estruturada."""

    def __init__(self):
        self.corpos = []

    def post(self, url, json=None, timeout=None):  # noqa: A002 - mesma assinatura do httpx
        self.corpos.append(json)
        n = len(json["messages"][-1]["images"])
        dados = {"tipo": "captura_de_tela", "descricao": f"janela com {n} imagem(ns)", "textos": ["Salvar", "Total: 42"],
                 "elementos": ["botao Salvar no canto inferior direito"], "incertezas": ["rodape cortado"],
                 "resposta": "a primeira tem o botao; a segunda nao" if n > 1 else ""}

        class R:
            status_code = 200
            text = ""

            def json(self_inner):
                return {"message": {"content": __import__("json").dumps(dados)}}
        return R()


@pytest.fixture()
def camp(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rot = Roteiro()
    c = Campanario(tmp_path / "dados", backend_factory=lambda s: rot)
    c.update_settings({"embed_model": "off", "pdf_engine": "pdfplumber", "motor": "v4", "auto_titles": False,
                       "reflexao": False, "memoria_automatica": False})
    c.rotinas.candidatas_conversa = lambda: []
    falso = Visao()
    monkeypatch.setattr(percepcao_visual.httpx, "post", falso.post)
    c.perception.vision_model = lambda: c.settings.model          # o modelo principal enxerga (qwen3.5:9b)
    yield c, rot, falso
    c.close()


def _conv(c):
    cid = c.db.create_conversation()["id"]
    c.participantes.add(cid, "morgana")
    return cid


def test_observacao_estruturada_gravada_e_reaproveitada(camp):
    c, _, falso = camp
    cid = _conv(c)
    m = c.save_media(cid, "tela.png", PNG)
    o = c.visao.observar([m])
    assert o["tipo"] == "captura_de_tela" and o["textos"] == ["Salvar", "Total: 42"] and o["incertezas"]
    corpo = falso.corpos[0]
    assert corpo["format"] == percepcao_visual.SCHEMA and len(corpo["messages"][-1]["images"]) == 1
    # o proprio especialista enxerga: mesma janela e keep_alive (o Ollama nao recarrega o modelo)
    assert corpo["options"]["num_ctx"] == c.settings.num_ctx and corpo["keep_alive"] == c.settings.keep_alive
    assert c.visao.observar([m])["obs_id"] == o["obs_id"] and len(falso.corpos) == 1      # registro, sem nova chamada


def test_sem_modelo_de_visao_diz_o_motivo_e_nao_inventa(camp):
    c, rot, falso = camp
    c.perception.vision_model = lambda: ""
    cid = _conv(c)
    c.save_media(cid, "foto.png", PNG)
    rot.estruturadas = [_comp()]
    rot.respostas = ["Nao consegui ver a imagem."]
    out = c.motor_v4.send(cid, "o que tem nessa foto?", lambda *a: None)
    p = out["meta"]["v4"]["percepcao"]
    assert p["observadas"] == [] and "nenhum modelo de visao" in p["erros"][0] and not falso.corpos
    sistema = next(ch for ch in rot.chamadas if ch["formato"] is None)["messages"][0]["content"]
    assert "`foto.png` (id" in sistema and "nao foi possivel observar" in sistema


def test_turno_com_imagem_leva_o_registro_e_oferece_ver_imagem_para_comparar(camp):
    c, rot, falso = camp
    cid = _conv(c)
    c.save_media(cid, "antes.png", PNG)
    c.save_media(cid, "depois.png", PNG)
    rot.estruturadas = [_comp()]
    rot.respostas = [[("ver_imagem", {"imagem": "antes.png", "pergunta": "o que mudou?", "outras": ["depois.png"]})],
                     "Na primeira tem o botao Salvar; na segunda, nao."]
    out = c.motor_v4.send(cid, "compara essas duas telas", lambda *a: None)
    v4 = out["meta"]["v4"]
    assert v4["rota"] == "rapido" and len(v4["percepcao"]["observadas"]) == 2      # uma observacao geral por imagem
    laco = [ch for ch in rot.chamadas if ch["formato"] is None]
    sistema = laco[0]["messages"][0]["content"]
    assert "Total: 42" in sistema and "Nao determinado: rodape cortado" in sistema
    assert "ver_imagem" in [t["function"]["name"] for t in laco[0]["tools"]]       # rota de conversa tambem
    comparacao = falso.corpos[-1]
    assert len(comparacao["messages"][-1]["images"]) == 2 and "o que mudou?" in comparacao["messages"][-1]["content"]
    passo = next(s for s in out["meta"]["steps"] if s.get("type") == "tool")
    assert "a primeira tem o botao" in passo["output"] and "antes.png, depois.png" in passo["output"]
    # o segundo habitante (ou a proxima mensagem) usa o MESMO registro: nenhuma observacao nova
    n = len(falso.corpos)
    rot.estruturadas = [_comp()]
    rot.respostas = ["Sim, a primeira."]
    c.motor_v4.send(cid, "qual tinha o total?", lambda *a: None)
    assert len(falso.corpos) == n


def test_conversa_sem_imagem_nao_muda(camp):
    c, rot, falso = camp
    cid = _conv(c)
    rot.estruturadas = [_comp()]
    rot.respostas = ["Oi!"]
    out = c.motor_v4.send(cid, "oi", lambda *a: None)
    assert "percepcao" not in out["meta"]["v4"] and not falso.corpos
    laco = next(ch for ch in rot.chamadas if ch["formato"] is None)
    assert "Imagens anexadas" not in laco["messages"][0]["content"]
    assert "ver_imagem" not in [t["function"]["name"] for t in laco["tools"] or []]
