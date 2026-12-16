"""4.0.0-rc5: resposta de conversa num perfil proprio (9b sem raciocinio), exemplos de fala por agente, atualidade
para continuacao e "consegue achar", e o fato de que a rota de conversa nao buscou nada. Deterministicos e simulados
(Roteiro): nada aqui mede a qualidade do modelo."""
from __future__ import annotations

import sqlite3
import threading
import time

from campanario_nucleo import personas
from campanario_nucleo.config import Settings, modelos_necessarios
from campanario_nucleo.prompts import prompt

from test_hibrido import hibrido  # noqa: F401  (fixture)
from test_m17_v4 import _comp, _conv


def test_perfil_conversa_no_especialista_sem_raciocinio_e_mesma_janela():
    s = Settings(model="esp", num_ctx=16384, keep_alive="10m", reasoning="medio", model_rapido="rap",
                 num_ctx_rapido=8192, temperatura_rapido=0.4, model_conversa="esp",
                 temperatura_conversa=0.6).normalized()
    c = s.perfil("conversa")
    assert (c.model, c.reasoning, c.num_ctx, c.keep_alive, c.temperature) == ("esp", "desligado", 16384, "10m", 0.6)
    assert s.reasoning == "medio"                                 # copia: o especialista segue com raciocinio
    assert modelos_necessarios(s)[:2] == ["rap", "esp"] and modelos_necessarios(s).count("esp") == 1               # sem repetir o 9b


def test_perfil_conversa_vazio_ou_sem_roteamento_e_o_rapido():
    s = Settings(model="esp", model_rapido="rap").normalized()
    assert s.perfil("conversa").model == "rap"
    s2 = Settings(model="esp", model_rapido="rap", model_conversa="esp", roteamento=False).normalized()
    assert s2.perfil("conversa").model == "esp" and s2.perfil("conversa").reasoning == "baixo"


def test_conversa_escrita_pelo_perfil_conversa_e_compreensao_no_rapido(hibrido):  # noqa: F811
    camp, rap, esp = hibrido
    camp.update_settings({"model_conversa": "especialista"})
    cid = _conv(camp, "morgana")
    rap.estruturadas = [_comp(["conversa"], pergunta="oii")]
    esp.respostas = ["Oi! Manda."]
    out = camp.send(cid, "oii", lambda *a: None)
    assert out["content"] == "Oi! Manda." and out["meta"]["v4"]["rota"] == "rapido"
    assert out["meta"]["model"] == "especialista"
    assert [c for c in rap.chamadas if c["formato"] is None] == []   # o 4b so compreendeu
    assert camp.trava("conversa") is camp.gpu_lock


def test_conversa_no_mesmo_modelo_espera_o_especialista_e_avisa(hibrido):  # noqa: F811
    """OLLAMA_NUM_PARALLEL=1: a conversa no 9b espera a geracao do especialista em curso, com aviso."""
    camp, rap, esp = hibrido
    camp.update_settings({"model_conversa": "especialista"})
    cid = _conv(camp, "morgana")
    rap.estruturadas = [_comp(["conversa"], pergunta="oii")]
    esp.respostas = ["Oi!"]
    eventos, pegou = [], threading.Event()

    def ocupado():
        with camp.gpu_lock:
            pegou.set()
            time.sleep(0.4)

    t = threading.Thread(target=ocupado)
    t.start()
    pegou.wait()
    out = camp.send(cid, "oii", lambda k, d: eventos.append((k, d)))
    t.join()
    assert out["content"] == "Oi!"
    assert [d for k, d in eventos if k == "status" and "Aguardando o modelo" in str(d.get("text"))]


def test_exemplos_de_fala_entram_no_prompt_com_as_quebras(hibrido):  # noqa: F811
    camp, _rap, _esp = hibrido
    for so_voz in (True, False):
        bloco = camp.personas.prompt_block("todd", so_voz=so_voz)
        assert "Como Todd soa" in bloco and "\nTodd: Entao vamos direto ao que interessa.\n" in bloco
    camp.personas.update("todd", {"exemplos": ""})
    assert "Como Todd soa" not in camp.personas.prompt_block("todd", so_voz=True)


def test_migracao_preenche_exemplos_so_dos_agentes_de_exemplo_sem_texto(tmp_path):
    db = sqlite3.connect(tmp_path / "x.sqlite3")
    db.execute("CREATE TABLE conversations(id INTEGER PRIMARY KEY)")
    db.executescript(personas._SCHEMA)
    db.execute("INSERT INTO personas(slug, nome) VALUES('morgana','Morgana'),('iris','Iris')")
    personas.migrate(db)
    ex = dict(db.execute("SELECT slug, exemplos FROM personas"))
    assert ex["morgana"] == personas.EXEMPLOS["morgana"] and ex["iris"] == ""
    db.execute("UPDATE personas SET exemplos='meu' WHERE slug='morgana'")
    personas.migrate(db)                                          # coluna ja existe: nao sobrescreve
    assert db.execute("SELECT exemplos FROM personas WHERE slug='morgana'").fetchone()[0] == "meu"


def test_rota_de_conversa_sabe_que_nao_buscou(hibrido):  # noqa: F811
    camp, rap, _esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    rap.estruturadas = [_comp(["conversa"], pergunta="e sobre isso?")]
    rap.respostas = ["ok"]
    camp.send(cid, "e sobre isso?", lambda *a: None)
    chamada = [c for c in rap.chamadas if c["formato"] is None][-1]
    sistema = chamada["messages"][0]["content"]
    # rc7: a nota mudou (a rota de conversa passou a ter as ferramentas web com a internet ligada); a intencao e a
    # mesma: o modelo sabe que fatos de fora so vem do historico ou de uma ferramenta desta resposta
    assert "so os do historico e os que uma ferramenta trouxer nesta resposta" in sistema


def test_compreensao_trata_continuacao_e_achar_na_internet_como_atualidade():
    p = prompt("compreensao")
    assert "consegue achar o mapa da prefeitura?" in p and "e sobre politica" in p and "precisam de busca nova" in p


def test_um_unico_chamado_nao_vira_debate():
    from campanario_nucleo.v4.habitantes import selecionar
    ativos = [{"agente": "morgana", "nome": "Morgana", "iniciativa": 80}, {"agente": "todd", "nome": "Todd", "iniciativa": 50}]
    sel = selecionar("todd, o que acha disso?", ativos, para=None, destinatarios=["todd"], debate=True,
                     padrao="morgana")
    assert sel.falantes == ["todd"] and not sel.debate
    sel = selecionar("debatam", ativos, para=None, destinatarios=[], debate=True, padrao="morgana")
    assert sel.debate and set(sel.falantes) == {"morgana", "todd"}


def test_fala_de_outro_agente_recebe_nota_quando_so_um_responde(hibrido):  # noqa: F811
    camp, rap, _esp = hibrido
    cid = _conv(camp, "morgana", "todd")
    rap.estruturadas = [_comp(["conversa"], pergunta="todd, o que acha?", destinatarios=["todd"])]
    rap.respostas = ["Depende da implementacao."]
    camp.send(cid, "todd, o que acha?", lambda *a: None)
    rap.estruturadas = [_comp(["conversa"], pergunta="e voce, morgana?", destinatarios=["morgana"])]
    rap.respostas = ["Eu vejo diferente."]
    out = camp.send(cid, "e voce, morgana?", lambda *a: None)
    assert out["author"] == "agente:morgana"
    ultima = [c for c in rap.chamadas if c["formato"] is None][-1]["messages"][-1]["content"]
    assert "[Todd] acima sao de outro agente" in ultima and "Voce e Morgana" in ultima


def test_user_agent_identificado_so_para_wikimedia():
    from campanario_nucleo import web_acesso as w
    assert w.user_agent("https://pt.wikipedia.org/wiki/X") == w.USER_AGENT_IDENTIFICADO
    assert w.user_agent("https://commons.wikimedia.org/x") == w.USER_AGENT_IDENTIFICADO
    assert w.user_agent("https://g1.globo.com/") == w.USER_AGENT
    assert w.user_agent("https://fakewikipedia.org.evil.com/") == w.USER_AGENT
    assert "@" not in w.USER_AGENT_IDENTIFICADO                    # sem dado pessoal


def test_compreensao_busca_pessoa_publica_e_nao_usa_palpite_do_agente():
    p = prompt("compreensao")
    assert "quem e cellbit?" in p and "corrige ou detalha o alvo de uma busca" in p
    assert "o que um habitante supos sem" in p
