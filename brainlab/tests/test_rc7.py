"""4.0.0-rc7 (evolucao da Cognicao pos-Fase 0): continuidade da compreensao (registro do que a resposta anterior fez),
conversa que executa em vez de anunciar, pagina sem texto como falha, noticias e clima com dados do sistema, e
conferencia de numeros por fonte. Deterministicos e simulados (Roteiro): nada aqui mede a qualidade do modelo."""
from __future__ import annotations

import pytest

from campanario_nucleo import atualidades, service
from campanario_nucleo.tools import ToolError
from campanario_nucleo.v4 import compreensao as cm
from campanario_nucleo.v4 import verificacao as vf
from campanario_nucleo.web_acesso import Page

from test_hibrido import hibrido  # noqa: F401  (fixture)
from test_m17_v4 import _comp, _conv


# ------------------------------------------------------------------ ferramentas
def test_pagina_so_com_titulo_e_falha_e_nao_vai_ao_cache(hibrido, monkeypatch):  # noqa: F811
    camp, _rap, _esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    tb = camp.toolbox(cid)
    monkeypatch.setattr("campanario_nucleo.web_acesso.fetch",
                        lambda url, allow_private=False: Page(url=url, final_url=url, title="Google Notícias",
                                                              text="Google Notícias", meta={}, fetched_at=1.0))
    with pytest.raises(ToolError, match="texto nao foi obtido"):
        tb._t_ler_pagina("https://news.google.com/rss/articles/abc")
    assert camp.db.cached_page("https://news.google.com/rss/articles/abc", max_age=None) is None


def test_clima_traz_dia_da_semana_calculado_pelo_sistema():
    def get_json(url):
        if "geocoding" in url:
            return {"results": [{"latitude": -23.4, "longitude": -51.9, "name": "Maringá", "admin1": "Paraná",
                                 "country": "Brasil"}]}
        return {"current": {"time": "2026-12-10T19:45", "temperature_2m": 23.0},
                "daily": {"time": ["2026-12-10", "2026-12-11", "2026-12-12"], "weather_code": [95, 96, 96],
                          "temperature_2m_max": [27.7, 28.4, 25.4], "temperature_2m_min": [20.7, 21.8, 22.2],
                          "precipitation_probability_max": [92, 98, 88], "precipitation_sum": [10.9, 18.7, 17.9]}}
    txt = atualidades.clima("Maringá", get_json=get_json)
    assert "2026-12-10 (quinta-feira, hoje no local)" in txt
    assert "2026-12-12 (sabado, depois de amanha no local)" in txt
    assert "Agora (2026-12-10T19:45, quinta-feira, hora local)" in txt


def test_buscador_sem_resultado_nao_e_fonte_que_falhou():
    rss = b"<rss><channel></channel></rss>"

    def vazio(*a):
        raise RuntimeError("No results found.")

    def quebrado(*a):
        raise RuntimeError("HTTP 503")
    assert atualidades.coletar("x", get=lambda u: rss, ddgs=vazio)[1] == []
    assert atualidades.coletar("x", get=lambda u: rss, ddgs=quebrado)[1] == ["buscador de noticias: RuntimeError"]


def test_noticias_do_agregador_avisam_que_o_link_nao_e_a_materia():
    item = {"titulo": "Lula é diplomado", "url": "https://news.google.com/rss/articles/X", "veiculo": "Agência Brasil",
            "publicado": None, "resumo": "", "origem": "Google Noticias (RSS)"}
    sep = atualidades.separar(atualidades.agrupar([item]), "hoje", "America/Sao_Paulo")
    assert "abrem o agregador, nao a materia" in atualidades.formatar(sep, "politica", "hoje", "America/Sao_Paulo", [])


def test_registro_diz_quando_nenhuma_materia_foi_aberta():
    so_lista = {"steps": [{"type": "tool", "name": "buscar_noticias", "args": {}, "output": "Noticias ..."}]}
    assert "nenhuma materia ou pagina foi aberta" in service.registro_de_fontes(so_lista)
    lida = {"steps": so_lista["steps"] + [{"type": "tool", "name": "ler_pagina", "args": {"url": "https://a.b/c"},
                                           "output": "Titulo: x"}]}
    assert "nenhuma materia" not in service.registro_de_fontes(lida)


# ------------------------------------------------------------------ compreensao
def test_entrada_da_compreensao_tira_enderecos_e_mostra_o_registro():
    hist = [{"role": "user", "content": "qual o tempo hoje?", "rotulo": "NEVES"},
            {"role": "assistant", "content": "Em qual cidade? Veja [G1](https://g1.globo.com/" + "x" * 500 + ")",
             "rotulo": "MORGANA", "registro": "consultar_clima {} -> ERRO: nenhum local informado"}]
    e = cm._entrada("moro em Recife", hist, [], [])
    assert "Veja G1" in e and "https://" not in e
    assert "[registro do sistema: consultar_clima {} -> ERRO: nenhum local informado]" in e


def test_compreensao_recebe_o_registro_das_ultimas_respostas(hibrido):  # noqa: F811
    camp, rap, _esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.add_message(cid, "user", "qual o tempo hoje?")
    camp.db.add_message(cid, "assistant", "Em qual cidade?", {"steps": [
        {"type": "tool", "name": "consultar_clima", "args": {}, "output": "ERRO: nenhum local informado",
         "error": True}]}, author="agente:morgana")
    rap.estruturadas = [_comp(["conversa"], pergunta="moro em Recife")]
    rap.respostas = ["ok"]
    camp.send(cid, "moro em Recife", lambda *a: None)
    entrada = [c for c in rap.chamadas if c["formato"] is not None][0]["messages"][-1]["content"]
    assert "[registro do sistema: consultar_clima" in entrada and "ERRO: nenhum local informado" in entrada


# ------------------------------------------------------------------ conversa que executa
def test_conversa_com_internet_tem_as_ferramentas_web_e_executa(hibrido, monkeypatch):  # noqa: F811
    camp, rap, _esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    monkeypatch.setattr(atualidades, "clima", lambda local, **k: f"Clima em {local} | fonte: Open-Meteo. 23.0°C")
    rap.estruturadas = [_comp(["conversa"], pergunta="qual o tempo para Recife?")]
    rap.respostas = [[("consultar_clima", {"local": "Recife"})], "Em Recife, 23.0°C agora (Open-Meteo)."]
    out = camp.send(cid, "qual o tempo para Recife?", lambda *a: None)
    assert out["meta"]["v4"]["rota"] == "rapido"
    assert "consultar_clima" in out["meta"]["v4"]["ferramentas"]
    assert [st["name"] for st in out["meta"]["steps"] if st.get("type") == "tool"] == ["consultar_clima"]
    assert out["meta"]["v4"]["verificacao"]["status"] == "ok"           # 23.0 esta na saida desta resposta


def test_conversa_sem_internet_nao_ganha_ferramentas_web(hibrido):  # noqa: F811
    camp, rap, _esp = hibrido
    cid = _conv(camp, "morgana")
    rap.estruturadas = [_comp(["conversa"], pergunta="oii")]
    rap.respostas = ["oi"]
    out = camp.send(cid, "oii", lambda *a: None)
    assert not {"consultar_clima", "buscar_noticias", "pesquisar_web", "ler_pagina"} & set(out["meta"]["v4"]["ferramentas"])


# ------------------------------------------------------------------ verificacao por fonte
NOTICIAS = ("Noticias de hoje\n\n## Publicadas\n1. Dolar sobe 1,67%\n   Publicado: 10/12/2026 17:08 | Fontes: "
            "[UOL](https://uol.com/a)\n2. IR de 5% sobre LCI\n   Publicado: 10/12/2026 18:28 | Fontes: "
            "[Estadao](https://estadao.com/b)")


def test_numero_precisa_estar_no_item_da_fonte_citada():
    certo = "- Dolar sobe 1,67% [UOL](https://uol.com/a), 10/12 17:08"
    trocado = "- Dolar sobe 5% [UOL](https://uol.com/a), 10/12 18:28"        # 5 e 18:28 sao do OUTRO item
    assert vf.numeros_fora_da_fonte(certo, [NOTICIAS]) == []
    fora = vf.numeros_fora_da_fonte(trocado, [NOTICIAS])
    # "18:28": a extracao de numeros (ja existente) ignora o que vem depois de ":"; o 18 basta para apontar
    assert fora and set(fora[0]["numeros"]) == {"18"} and fora[0]["fontes"] == ["UOL"]


def test_link_que_nenhuma_ferramenta_trouxe_e_apontado():
    r = "Veja [UOL](https://uol.com/a) e [Folha](https://folha.uol.com.br/inventado)."
    assert vf.links_sem_origem(r, NOTICIAS) == ["https://folha.uol.com.br/inventado"]


def test_verificar_aponta_e_pede_correcao_dos_problemas_por_fonte():
    r = "- Dolar sobe 5% [UOL](https://uol.com/a), 10/12 18:28 e [X](https://x.com/y)"
    v = vf.verificar(r, seen=set(), texto_de=lambda i: "", evidencia_ids=[], fontes_texto=NOTICIAS, conversa="",
                     documental=False, saidas=[NOTICIAS])
    tipos = {p["tipo"] for p in v["problemas"]}
    assert {"link_sem_origem", "numero_fora_da_fonte"} <= tipos
    assert {p["tipo"] for p in vf.corrigiveis(v, consultou=True)} >= {"link_sem_origem", "numero_fora_da_fonte"}
    msg = vf.mensagem_de_correcao(vf.corrigiveis(v, consultou=True))
    assert "https://x.com/y" in msg and "nao aparecem no item dessa fonte" in msg


GN = "https://news.google.com/rss/articles/CBMi"
A_ = GN + "QWxhYmFzdGVyLWNvbXBsZXRvLWRhLW1hdGVyaWEtdW0?oc=5"
B_ = GN + "Ym9tYmFzdGljby1vdXRyYS1tYXRlcmlhLWRvaXM?oc=5"


def test_reparar_links_restaura_copia_e_tira_link_sem_correspondencia():
    origem = f"1. X | Fontes: [UOL]({A_})\n2. Y | Fontes: [G1]({B_})"
    sem_sufixo = A_.removesuffix("?oc=5")
    corrompido = A_[:len(GN) + 25] + "ZZZZerro"                  # diverge depois de 25 caracteres do identificador
    inventado = GN + "Q"                                          # so o trecho comum do site
    txt, alt = vf.reparar_links(f"a [UOL]({sem_sufixo}) b [UOL]({corrompido}) c [G1]({B_}) d [Folha]({inventado})"
                                " e [Outro](https://inventado.com/x)", origem)
    assert txt == f"a [UOL]({A_}) b [UOL]({A_}) c [G1]({B_}) d Folha e Outro"
    assert [a["para"] for a in alt] == [A_, A_, None, None]


def test_numero_de_data_iso_da_fonte_conta_como_origem():
    fonte = "1. Dolar | Publicado: 2026-12-10T09:05 | Fontes: [Mercado](https://m.com/a)"
    assert vf.numeros_fora_da_fonte("- Dolar as 09h05 [Mercado](https://m.com/a)", [fonte]) == []


def test_guardar_conhecimento_so_em_tarefa():
    from campanario_nucleo.v4.motor import FERRAMENTAS
    assert "guardar_conhecimento" not in FERRAMENTAS["atualidade"]
    assert "guardar_conhecimento" not in FERRAMENTAS["conversa"]
    assert "guardar_conhecimento" in FERRAMENTAS["tarefa"]


def test_marca_de_id_sem_trecho_e_citacao_invalida_e_pede_correcao():
    r = "- IPCA sobe 0,36% [d2]. Flamengo negocia tecnico [d4] e [d6]. Regra [d3:c4]."
    assert vf.citacoes_invalidas(r) == ["[d2]", "[d4]", "[d6]"]
    v = vf.verificar(r, seen={"d3:c4"}, texto_de=lambda i: None, evidencia_ids=[], fontes_texto="0,36",
                     conversa="", documental=False, saidas=[])
    probs = vf.corrigiveis(v, consultou=False)
    assert [p["tipo"] for p in probs] == ["citacao_invalida"]
    assert "[d2]" in vf.mensagem_de_correcao(probs)


def test_id_completo_nunca_lido_pede_correcao_do_motor():
    """Sem ferramentas (rotina) a revisao do laco nao roda; o motor corrige uma vez."""
    r = "- Clima em Maringa: 93% de chuva [d1:c4]."
    v = vf.verificar(r, seen=set(), texto_de=lambda i: None, evidencia_ids=[], fontes_texto="93",
                     conversa="", documental=False, saidas=[])
    probs = vf.corrigiveis(v, consultou=False)
    assert [p["tipo"] for p in probs] == ["citacao_sem_leitura"]
    assert "nenhum desses trechos da biblioteca foi lido" in vf.mensagem_de_correcao(probs)


def test_rotina_com_id_inventado_e_corrigida_uma_vez(hibrido, monkeypatch):  # noqa: F811
    from campanario_nucleo import atualidades
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    monkeypatch.setattr(atualidades, "clima", lambda local, **k: "Clima em Recife | fonte: Open-Meteo. 93% de chuva")
    r = camp.rotinas.criar({"nome": "Cedo", "acoes": [{"tipo": "clima", "local": "Recife"}]})
    rap.respostas = ["Bom dia! Chuva de 93% [d1:c4].", "Bom dia! Chuva de 93% (Open-Meteo)."]
    camp.rotinas.executar(r["id"], conv_id=cid)
    m = [x for x in camp.db.messages(cid) if x["role"] == "assistant"][-1]
    assert m["content"] == "Bom dia! Chuva de 93% (Open-Meteo)."
    assert m["meta"]["v4"]["correcao"]["problemas_antes"] == ["citacao_sem_leitura"]
    assert m["meta"]["v4"]["correcao"]["adotada"] is True
