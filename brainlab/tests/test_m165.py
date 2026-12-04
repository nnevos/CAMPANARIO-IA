"""M16.5 — fidelidade do raciocinio sobre documentos e coordenacao do grupo.

Deterministicos/simulados (FakeOllama roteirizado). Nao provam compreensao: verificam o que o sistema confere
(citacoes literais, frase separada do trecho copiado), o que entrega ao modelo (instrucoes gerais, nota de ultima
fala) e o que grava (a vez dada pela coordenacao). O caso real (O Capital, d9) esta em ARCHITECTURE_REVIEW §27;
o PDF nao esta neste ambiente, entao os trechos aqui sao sinteticos.
"""
from __future__ import annotations

import json

from test_nucleo import FakeOllama, _collect, camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.agent import _literal_confere, citacoes_sem_sustentacao, mensagem_de_revisao
from campanario_nucleo.coletivo import COORD, GRUPO
from campanario_nucleo.personas import GUIDE
from campanario_nucleo.service import SYSTEM

T = {
    "d9:c20": "Livro\nCapitulo 22\nA reducao forcada do salario abaixo desse valor transforma, dentro de certos "
              "limites, o fundo necessario de consumo do trabalhador num fundo de acumu-\nlacao de capital. Quanto mais "
              "cresca o capital por meio de acumulacoes sucessivas, tanto mais crescera tambem a soma de valor.",
    "d9:c30": "Livro\nCapitulo 23\nEm Manchester, a duracao media de vida na classe abastada e de 38 anos, ao passo "
              "que na classe operaria e de apenas 17 anos.",
    "d9:c31": "Livro\nCapitulo 23\nA superpopulacao relativa e o pano de fundo sobre o qual a lei da oferta e da "
              "demanda de trabalho se move.",
}


def _sem_apoio(resposta):
    return citacoes_sem_sustentacao(resposta, T.get, set(T))


def test_citacao_literal_inventada_e_apontada_mesmo_com_vocabulario_comum():
    """Visto no uso real: uma frase sobre superproducao entre aspas, atribuida a um trecho que nao a contem."""
    r = ("| Superproducao | A reinversao gera producao excedente | d9:c20 – “quanto mais cresca o capital, maior a "
         "producao; porem, se a producao exceder o mercado, ocorre superproducao” |")
    out = _sem_apoio(r)
    assert out and out[0]["motivo"] == "citacao literal nao encontrada no trecho citado"
    assert "Texto entre aspas tem de ser copia do trecho citado" in mensagem_de_revisao([], out)


def test_trecho_copiado_nao_sustenta_outra_afirmacao_na_mesma_linha():
    """Antes: a frase vinha com um trecho real copiado ao lado; as palavras copiadas faziam a conferencia passar."""
    r = ("| Capital e meio de vida | O poder de compra dos trabalhadores nao acompanha o crescimento da producao | "
         "d9:c30 – “a duracao media de vida na classe abastada e de 38 anos, ao passo que na classe operaria e de "
         "apenas 17 anos” |")
    out = _sem_apoio(r)
    assert out and out[0]["motivo"] == "o trecho quase nao contem os termos da frase"


def test_citacao_fiel_destacada_traduzida_ou_com_hifenizacao_nao_vira_alarme():
    fiel = ("A queda do salario abaixo do valor converte parte do fundo de consumo em acumulacao: “transforma, dentro "
            "de certos limites, o fundo necessario de consumo do trabalhador num fundo de acumulacao de capital” [d9:c20].")
    destacada = "> “A superpopulacao relativa e o pano de fundo sobre o qual a lei da oferta… se move” [d9:c31]"
    traduzida = "Marx writes that “the relative surplus population is the background of supply and demand” [d9:c31]."
    for r in (fiel, destacada, traduzida):
        assert _sem_apoio(r) == [], r
    assert _literal_confere("fundo de acumulacao de capital", T["d9:c20"])     # "acumu-\nlacao" do PDF


def test_citacao_literal_achada_em_outro_trecho_lido_vira_sugestao():
    r = "A lei da oferta e da procura: “a duracao media de vida na classe abastada e de 38 anos” [d9:c31]."
    out = _sem_apoio(r)
    assert out and out[0]["sugestao"] == ["d9:c30"]


def test_instrucoes_gerais_de_fonte_conceitos_relacoes_e_consistencia():
    assert "Documento e conhecimento geral" in SYSTEM and "nunca leva citacao nem aspas de documento" in SYSTEM
    assert "mostra onde ele esta, nao o que ele diz" in SYSTEM
    assert "diga a diferenca antes de relaciona-los" in SYSTEM
    assert "cada passagem precisa da sua propria sustentacao" in SYSTEM
    assert "diga claramente o que muda em vez de mudar de tom em silencio" in SYSTEM
    assert "sem tabela de status nem avisos repetidos" in SYSTEM
    assert "afirmacao dele, nao fonte" in GRUPO
    assert "uma nova fala precisa\n  servir a esse pedido" in COORD and "perguntar a Morgana" not in COORD
    assert "a certeza com que voce afirma um fato segue a evidencia" in GUIDE


def _grupo(camp, *slugs):
    conv = camp.db.create_conversation()
    for s in slugs:
        camp.participantes.add(conv["id"], s)
    return conv["id"]


def test_ultima_fala_da_rodada_sabe_que_a_palavra_volta_para_a_pessoa_e_a_vez_fica_gravada(camp):
    """Visto no uso real: a 6a fala (teto) terminou com Todd perguntando a Morgana, que nao podia mais responder."""
    camp.update_settings({"coletivo_falas": 2, "coletivo_seguranca": 2})
    cid = _grupo(camp, "morgana", "todd")
    FakeOllama.coord = [json.dumps({"proximo": "morgana", "funcao": "responder"}),
                        json.dumps({"proximo": "todd", "funcao": "complementar", "foco": "corrigir a definicao"})]
    fim = camp.send(cid, "resuma o livro", _collect()[1])
    assert [f["agente"] for f in fim["falas"]] == ["morgana", "todd"]
    sys_m = [r for r in FakeOllama.requests if "## Persona ativa: Morgana" in r["messages"][0]["content"]][-1]
    sys_t = [r for r in FakeOllama.requests if "## Persona ativa: Todd" in r["messages"][0]["content"]][-1]
    assert "Esta e a ultima fala desta rodada" not in sys_m["messages"][0]["content"]
    assert "Esta e a ultima fala desta rodada" in sys_t["messages"][0]["content"]
    assert camp.db.messages(cid)[-1]["meta"]["vez"] == "complementar — corrigir a definicao"


def test_aspas_sobre_o_que_ja_foi_dito_na_conversa_nao_sao_citacao_do_documento():
    """Visto no uso real (romance): ao rever a resposta anterior, o agente pos entre aspas a frase que ELE tinha dito,
    na mesma linha da citacao do trecho; isso nao e citacao do documento."""
    antes = "Morgana: O conflito entre o Reino da Energia e o Reino do Fogo mostra reinos baseados em elementos."
    r = ("Eu disse “o Reino da Energia e o Reino do Fogo mostra reinos baseados em elementos”, mas o trecho fala de "
         "salario e acumulacao [d9:c20].")
    assert all(x["motivo"] != "citacao literal nao encontrada no trecho citado"
               for x in citacoes_sem_sustentacao(r, T.get, set(T), antes))
    assert any(x["motivo"] == "citacao literal nao encontrada no trecho citado" for x in _sem_apoio(r))
