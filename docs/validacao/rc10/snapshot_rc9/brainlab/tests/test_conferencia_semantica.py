"""rc7 experimental: conferencia semantica por modelo. Deterministicos e simulados (Roteiro): nada aqui mede a
qualidade do julgamento (isso e a avaliacao com rotulos da pessoa em docs/validacao/conferencia_semantica/)."""
from __future__ import annotations

from campanario_nucleo import atualidades
from campanario_nucleo.config import Settings
from campanario_nucleo.v4 import conferencia as cf

from test_hibrido import hibrido  # noqa: F401  (fixture)
from test_m17_v4 import _comp, _conv

FEED = ("Noticias\n1. Natural de Limoeiro, Manoel passa a integrar a Academia\n   Fontes: [CBN](https://cbn.com/a)\n"
        "2. PEC nao deveria remendar o fundao\n   Fontes: [Estadao](https://estadao.com/b)")


def test_desligada_por_padrao():
    assert Settings().conferencia_semantica is False
    assert Settings(conferencia_semantica="nao").normalized().conferencia_semantica is False


def test_afirmacoes_herdam_a_fonte_do_titulo_e_ignoram_o_que_nao_cita_fonte():
    r = ("Resumo:\n\n### Manoel na Academia [CBN](https://cbn.com/a)\n\nUm politico local de Limoeiro entra para a "
         "Academia.\n\n---\n\nTexto solto sem fonte nenhuma aqui.\n\n- A PEC acaba com o fundao [Estadao](https://estadao.com/b)")
    a = cf.afirmacoes_com_fonte(r, [FEED])
    assert [x["fonte"] for x in a] == ["CBN", "Estadao"]
    assert "politico local" in a[0]["afirmacao"] and "Limoeiro, Manoel" in a[0]["texto_fonte"]
    assert "Estadao" not in a[0]["texto_fonte"]                      # so o item da fonte citada
    assert cf.afirmacoes_com_fonte("Link de outra resposta [X](https://x.com/z) com texto longo.", [FEED]) == []


class _Falha:
    def chat(self, *a, **k):
        raise RuntimeError("fora do ar")


def test_falha_do_modelo_nao_inventa_julgamento():
    j = cf.julgar(_Falha(), "afirmacao", "fonte")
    assert j["ok"] is False and j["julgamento"] == "" and "fora do ar" in j["erro"]


def _resposta_com_fonte(camp, rap, monkeypatch, ligar):
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    if ligar:
        camp.update_settings({"conferencia_semantica": True})
    monkeypatch.setattr(atualidades, "noticias", lambda *a, **k: FEED, raising=False)
    rap.estruturadas = [_comp(["conversa"], pergunta="noticias"),
                        {"julgamento": "acrescimo", "confianca": "media", "trecho": "Natural de Limoeiro"}]
    resp = "### Manoel [CBN](https://cbn.com/a)\n\nUm politico local de Limoeiro entra para a Academia."
    rap.respostas = [[("buscar_noticias", {})], resp]
    return camp.send(cid, "noticias", lambda *a: None), resp


def test_ligada_registra_sem_mudar_a_resposta(hibrido, monkeypatch):  # noqa: F811
    camp, rap, _esp = hibrido
    monkeypatch.setattr("campanario_nucleo.tools.Toolbox._t_buscar_noticias", lambda self, **k: FEED, raising=False)
    out, resp = _resposta_com_fonte(camp, rap, monkeypatch, ligar=True)
    cs = out["meta"]["v4"]["conferencia_semantica"]
    assert out["content"] == resp                                    # nao corrige
    assert cs["corrige"] is False and cs["experimental"] is True
    item = cs["itens"][0]
    assert (item["fonte"], item["julgamento"], item["confianca"]) == ("CBN", "acrescimo", "media")
    assert "politico local" in item["afirmacao"] and item["trecho_da_fonte"] == "Natural de Limoeiro"
    assert cs["contestadas"] == [item]


def test_desligada_nao_chama_o_modelo(hibrido, monkeypatch):  # noqa: F811
    camp, rap, _esp = hibrido
    monkeypatch.setattr("campanario_nucleo.tools.Toolbox._t_buscar_noticias", lambda self, **k: FEED, raising=False)
    out, _ = _resposta_com_fonte(camp, rap, monkeypatch, ligar=False)
    assert "conferencia_semantica" not in out["meta"]["v4"]
    assert len(rap.estruturadas) == 1                                 # o julgamento roteirizado nao foi consumido
