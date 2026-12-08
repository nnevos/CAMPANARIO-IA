"""M16.4 — compreensao documental: estrutura, fragmentacao, contexto de posicao, navegacao e citacoes.

Deterministicos/simulados, com documentos sinteticos (os arquivos reais da pessoa nao entram no repositorio). Nao
provam inteligencia: verificam o que a extracao guarda, o que a busca devolve e o que o sistema confere.
A comparacao com os arquivos reais (livro em TXT, romance em DOCX) esta em ARCHITECTURE_REVIEW §26.
"""
from __future__ import annotations

from test_nucleo import FakeOllama, _collect, camp, nova_conversa, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.agent import citacoes_sem_sustentacao, mensagem_de_revisao
from campanario_nucleo.conhecimento.ingest import Block, _titulos_texto_puro, parse_file
from campanario_nucleo.conhecimento.store import CHUNK_CHARS, KnowledgeStore, _juntar_blocos, _split_text
from campanario_nucleo.service import SYSTEM, sem_registro_imitado
from campanario_nucleo.tools import Toolbox

CORPO = "Golpe certeiro. Gaste 2 PE para somar +5 no ataque e escolha o alvo com cuidado antes de agir. " * 5


def _livro_txt(path):
    path.write_text("\n\n".join([
        "LIVRO DE TESTE",
        "HABILIDADES DE ALFA", CORPO,
        "CARACTERISTICAS",
        "PONTOS DE VIDA INICIAIS 16+VIGOR",
        "A cada novo nivel de exposicao 3 PV (+Vig)",
        "HABILIDADES DE BETA", CORPO.replace("Golpe certeiro", "Ritual simples"),
        "GERACAO DE ATRIBUTOS",
        "Todos os seus atributos comecam em 1 e voce recebe 4 pontos para distribuir entre eles como quiser. " * 3,
        "ZUMBI DE TESTE", "ATRIBUTOS", "AGI 1 FOR 3 INT 0 PRE 1 VIG 3",
        "PERICIAS", "Luta 2O+5, Percepcao O",
    ]), encoding="utf-8")


def test_txt_ganha_titulos_pela_tipografia_e_linhas_de_dados_nao_contam():
    md = _titulos_texto_puro("INTRODUCAO\n\nTexto comum aqui.\n\nAGI 1 FOR 3 INT 0 PRE 1 VIG 3\n\n| A | B |\n\nCapitulo")
    assert md.splitlines()[0] == "## INTRODUCAO"
    assert "## AGI" not in md and "## | A" not in md and "## Capitulo" not in md
    assert _titulos_texto_puro("# Ja marcado\n\nOUTRO") == "# Ja marcado\n\nOUTRO"   # respeita a marcacao do autor


def test_bloco_so_com_titulo_abre_o_trecho_do_corpo():
    """Antes: 'ATRIBUTOS' sozinho virava um trecho e vencia a busca por ser curto."""
    blocos = [Block("text", "## ESPECIALISTA", 5, "ESPECIALISTA"),
              Block("text", "Habilidades", 6, "ESPECIALISTA > Habilidades"),
              Block("text", "Eclético. " + "x " * 400, 6, "ESPECIALISTA > Habilidades")]
    out = _juntar_blocos(blocos)
    assert len(out) == 1 and out[0].text.startswith("## ESPECIALISTA\nHabilidades\nEclético.")
    assert out[0].section == "ESPECIALISTA > Habilidades" and out[0].page == 6


def test_secoes_minusculas_vizinhas_formam_um_trecho():
    blocos = [Block("text", "## ATRIBUTOS\nAGI 1 FOR 3", None, "ATRIBUTOS"),
              Block("text", "## PERICIAS\nLuta 2O+5", None, "PERICIAS"),
              Block("text", "y " * 400, None, "OUTRA")]
    out = _juntar_blocos(blocos)
    assert [b.section for b in out] == ["ATRIBUTOS", "OUTRA"] and "Luta 2O+5" in out[0].text
    assert len(_juntar_blocos([Block("text", "a " * 200, 1, "A"), Block("text", "b " * 200, 1, "B")])) == 2


def test_sobreposicao_entre_trechos_comeca_numa_palavra_inteira():
    partes = _split_text("\n".join(f"Frase numero {i} com palavras completas sobre o assunto." for i in range(80)))
    assert len(partes) > 1 and all(len(p) <= CHUNK_CHARS + 260 for p in partes)
    assert all(p.split()[0] in ("Frase", "numero", "com", "palavras", "completas", "sobre", "o", "assunto.")
               or p.split()[0].isdigit() for p in partes[1:])


def test_busca_acha_o_quadro_pela_parte_anterior_e_o_cabecalho_mostra_a_posicao(tmp_path):
    """Antes: o quadro 'PONTOS DE VIDA INICIAIS 16+VIGOR' nao dizia de que parte era e voltava para outra classe."""
    arq = tmp_path / "livro.txt"
    _livro_txt(arq)
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    doc = st.add_file(arq)["doc_id"]
    top = st.search("pontos de vida alfa", k=3, doc_id=doc)[0]
    assert "16+VIGOR" in top.text
    assert "4 pontos para distribuir" in st.search("atributos", k=1, doc_id=doc)[0].text
    assert top.section == "HABILIDADES DE ALFA"          # o quadro pequeno ficou no trecho da parte a que pertence
    tb = Toolbox(st, None, tmp_path / "arquivos")
    beta = st.search("ritual simples", k=1, doc_id=doc)[0]
    cab = tb._fmt_hits([beta]).splitlines()[0]
    assert "HABILIDADES DE BETA" in cab and "(antes: HABILIDADES DE ALFA" in cab
    assert parse_file(arq).stats["leitura_txt"] == 3      # M16.9: versao 2 (titulos sublinhados); M16.10: 3 (alvos RST)


def test_sumario_por_secao_e_trecho_id_sem_prefixo(tmp_path):
    arq = tmp_path / "livro.txt"
    _livro_txt(arq)
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    doc = st.add_file(arq)["doc_id"]
    tb = Toolbox(st, None, tmp_path / "arquivos")
    sumario = tb._t_listar_documentos(documento_id=doc, secao="habilidades")
    assert "HABILIDADES DE ALFA" in sumario and "HABILIDADES DE BETA" in sumario and "GERACAO" not in sumario
    assert f"d{doc}:c" in sumario
    assert "Nenhuma secao" in tb._t_listar_documentos(documento_id=doc, secao="inexistente")
    assert f"[d{doc}:c1]" in tb._t_ler_documento(doc, trecho_id="c1")
    assert f"[d{doc}:c1]" in tb._t_ler_documento(doc, trecho_id="1")


TRECHOS = {"d5:c50": "Livro\nCapitulo 7\nLys saca sua espada e corta o vento; o barco sai da tempestade.",
           "d5:c51": "Livro\nCapitulo 7\nYuki coloca a mao sobre a agua, que congela; ele congela uma grande regiao.",
           "d5:c52": "Livro\nCapitulo 7\nYuki congela a onda e trava o navio com seus canhoes; congela o casco.",
           "d5:c3": "Livro\nPrologo\nTerrell fala com Elysia pelo dispositivo."}


def test_fato_certo_com_id_errado_recebe_a_sugestao_do_trecho_lido():
    """Visto no uso real: o fato estava em c51-c52, a citacao apontava c50 (1o trecho da leitura em sequencia)."""
    resp = "Yuki congela a agua e trava o navio e o casco com gelo [d5:c50]."
    out = citacoes_sem_sustentacao(resp, TRECHOS.get, {"d5:c50", "d5:c51", "d5:c52", "d5:c3"})
    assert out and out[0]["ids"] == ["d5:c50"] and out[0]["sugestao"][0] in ("d5:c51", "d5:c52")
    msg = mensagem_de_revisao([], out)
    assert "o conteudo aparece em" in msg and "pode estar certa e so mal citada" in msg
    assert "A pessoa nao ve esta verificacao" in msg and "sem relatar a conferencia" in msg


def test_ids_escritos_sem_prefixo_nao_sao_valores_afirmados():
    """Antes: 'Montis em c10, Jorge em c14, Elysia em c236 [d5:c3]' -> 'valores ausentes: 10, 14, 236'."""
    resp = "Terrell fala com Elysia (ver c10, c14 e c236) [d5:c3]."
    assert citacoes_sem_sustentacao(resp, TRECHOS.get) == []


def test_registro_imitado_sai_sem_apagar_a_resposta():
    """Antes: resposta que comecava imitando o registro do sistema era gravada vazia."""
    r = "(registro do sistema: buscar_documentos -> d1:c2)\n\n## Ficha\nNome: Ana [d1:c2]"
    assert sem_registro_imitado(r) == "## Ficha\nNome: Ana [d1:c2]"
    assert sem_registro_imitado("Resposta.\n\n(registro do sistema sobre esta resposta: x (y) z)") == "Resposta."
    assert sem_registro_imitado("Sem marca.") == "Sem marca."


def test_instrucoes_gerais_de_estado_epistemico_e_de_pedido():
    assert "encontrado (com a citacao), encontrado em parte" in SYSTEM and "contraditorio" in SYSTEM
    assert "Nao transfira o dado de uma parte para outra" in SYSTEM
    assert 'Se ela delegar uma escolha ("voce decide")' in SYSTEM


def test_listar_documentos_aceita_os_novos_argumentos_no_esquema(camp):
    conv = nova_conversa(camp)
    tb = camp.toolbox(conv["id"])
    esquema = next(t for t in tb.schemas(has_documents=True, web=False) if t["function"]["name"] == "listar_documentos")
    assert {"documento_id", "secao"} <= set(esquema["function"]["parameters"]["properties"])   # M16.6: + conceito
