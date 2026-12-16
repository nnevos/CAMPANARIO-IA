"""4.0.0-rc10: fidelidade frase x fonte, memoria de falas, contexto e planilhas, ids e marcas.

DETERMINISTICOS (funcoes puras, banco, sandbox real) e SIMULADOS (motor com o backend roteirizado `Roteiro`). Nada
aqui mede a qualidade do modelo: isso e da bateria `viability/rc10_bateria.py` com modelos reais.
"""
from __future__ import annotations

import pytest

from campanario_nucleo.v4 import evidencias as ev
from campanario_nucleo.v4 import memoria as mem
from campanario_nucleo.v4 import verificacao as vf

from test_hibrido import hibrido  # noqa: F401  (fixture)
from test_m17_v4 import _comp, _conv

INSS = ("Mudancas no beneficio - Jornal Ficticio",
        "O governo afirma que o INSS nao vai alterar as regras de concessao do beneficio neste ano.\n\n"
        "Segundo especialistas ouvidos pela reportagem, a fila de pedidos passa de 900 mil processos.\n\n"
        "O governo tambem disse que vai contratar peritos para reduzir a fila de pedidos de beneficio.")
OBRAS = ("Coleta seletiva - Radio Ficticia",
         "O secretario de Obras Paulo Lima afirmou que a coleta seletiva comecara pelos bairros da zona norte.\n\n"
         "A prefeitura vai instalar pontos de entrega voluntaria em escolas e pracas da regiao central.")


def _segs(*paginas):
    return vf.segmentos([{"src": f"w{i}", "prefixo": f"w{i}", "titulo": t, "passagens": ev.passagens(x)}
                         for i, (t, x) in enumerate(paginas, 1)])


# ================================================================== Frente A — confronto frase x fonte
def test_alegacao_de_alguem_dada_como_fato_ou_atribuida_a_outro_e_apontada():
    segs = _segs(INSS)
    its = vf.confronto("O INSS nao vai alterar as regras de concessao do beneficio [w1:p1].", segs)
    assert [i["tipo"] for i in its] == ["moldura"] and "governo" in its[0]["frase_fonte"]
    # com quem afirma, como a fonte faz: nada a apontar
    assert not vf.confronto("Segundo o governo, o INSS nao vai alterar as regras de concessao [w1:p1].", segs)
    # a resposta repete so a parte central da frase da fonte (bateria rc10, a_resumo)
    t = ("Gazeta", "O secretario de Agricultura Renato Dias afirmou que as primeiras hortas devem ficar no bairro Sao "
                   "Jorge, onde ha terrenos publicos sem uso. A reportagem procurou a associacao de moradores.")
    assert [i["tipo"] for i in vf.confronto("As primeiras hortas devem ser no bairro Sao Jorge [w1:p1].", _segs(t))] \
        == ["moldura"]
    # nome capitalizado no meio da frase da fonte tambem e quem afirma
    its = vf.confronto("A coleta seletiva comecara pelos bairros da zona norte [w1:p1].", _segs(OBRAS))
    assert [i["tipo"] for i in its] == ["moldura"]


def test_sujeito_parafraseado_nao_e_moldura():
    t = ("Regulamento", "Leitores com 65 anos ou mais ficam isentos ate 10 dias de atraso na devolucao.")
    assert not vf.confronto("Idosos ficam isentos ate 10 dias de atraso na devolucao [w1:p1].", _segs(t))


def test_linha_de_registro_nao_tem_quem_afirme():
    t = ("Camara", "Situacao: aprovado em segundo turno; aguardando o envio do autografo ao prefeito para sancao.")
    assert not vf.confronto("Aguarda o envio do autografo ao prefeito para sancao [w1:p1].", _segs(t))


def test_frase_que_cita_uma_passagem_e_diz_o_que_esta_em_outra():
    t = ("Obras", "A ponte do rio Verde sera reformada a partir de marco com recursos estaduais.\n\n"
                  "A escola municipal do bairro Alto ganhara quadra coberta e biblioteca nova ate o fim do ano.")
    segs = _segs(t)
    frase = "A escola municipal do bairro Alto ganhara quadra coberta e biblioteca nova [w1:p1]."
    its = vf.confronto(frase, segs)
    assert [i["tipo"] for i in its] == ["outra_passagem"] and its[0]["passagem"]["id"] == "w1:p2"
    novo, trocas = vf.reparar_fonte_errada(frase, its)
    assert trocas and trocas[0]["modo"] == "troca" and "[w1:p2]" in novo and "w1:p1" not in novo


def test_frase_sem_citacao_e_so_registro_nao_correcao():
    t = ("Obras", "A ponte do rio Verde sera reformada a partir de marco com recursos estaduais do programa.")
    v = vf.verificar("A ponte do rio Verde sera reformada a partir de marco com recursos estaduais.", seen=set(),
                     texto_de=None, evidencia_ids=[], fontes_texto="", conversa="", documental=False, segs=_segs(t))
    assert v["confronto_registro"] and not [p for p in v["problemas"] if p["tipo"] == "confronto"]


def test_resultado_curto_leva_o_item_anterior_como_contexto():
    t = ("Camara", "- 03/11 Plenario\n- Acao:\n  Votacao do destaque da bancada rural ao artigo 9.\n\n"
                   "- 03/11 Plenario\n- Acao:\n  Aprovado o destaque. Suprimido o dispositivo. Sim: 12; Nao: 5.")
    its = vf.confronto("O destaque da bancada rural ao artigo 9 foi aprovado por 12 a 5 [w1:p2].", _segs(t))
    assert not [i for i in its if i["tipo"] == "outra_passagem"]


def test_correcao_mostra_a_passagem_literal():
    it = vf.confronto("O INSS nao vai alterar as regras de concessao do beneficio [w1:p1].", _segs(INSS))[0]
    txt = vf.mensagem_de_correcao([{"tipo": "confronto", "itens": [it]}])
    assert "O governo afirma" in txt and "quem afirma" in txt


# ================================================================== Frente D — ids, marcas e narracao
def test_faixas_de_ids_viram_a_lista_dos_ids():
    assert vf.normalizar_ids("cortes [w31:p15–p23]") == "cortes [" + ", ".join(f"w31:p{k}" for k in range(15, 24)) + "]"
    assert vf.normalizar_ids("[w1:p2-w1:p4]") == "[w1:p2, w1:p3, w1:p4]"
    assert vf.normalizar_ids("[w2:p1:w2:p2]") == "[w2:p1, w2:p2]"           # rc9 continua
    assert vf.normalizar_ids("[w1:p1-p40]") == "[w1:p1, w1:p40]"              # faixa longa: os extremos


def test_palavra_entre_colchetes_nao_e_fonte():
    assert vf.marcas_de_palavra("parece chuva [clima]. tarefa [x] e [link](http://a.b) [w1:p2]") == ["[clima]"]
    assert vf.marcas_de_palavra("nao reconhece o local [consulta falhou].") == ["[consulta falhou]"]
    v = vf.verificar("Hoje deve chover em Pedra Alta [clima].", seen=set(), texto_de=None, evidencia_ids=[],
                     fontes_texto="", conversa="", documental=False)
    probs = vf.corrigiveis(v, consultou=False)
    assert [p["tipo"] for p in probs] == ["marca_sem_fonte"]
    assert "nao foi consultado" in vf.mensagem_de_correcao(probs)


def test_narracao_da_revisao_e_retirada_so_quando_e_nova_e_sem_fonte():
    antes = "## Resumo\nA PEC foi aprovada [w1:p2]."
    depois = ("A verificacao revelou que algumas citacoes estavam incorretas.\n\nAqui esta a informacao corrigida:"
              "\n\n---\n\n## Resumo\nA PEC foi aprovada [w1:p2].")
    novo, tirado = vf.narracao_da_revisao(antes, depois)
    assert novo.startswith("## Resumo") and "verificacao revelou" in tirado
    # abertura que ja existia antes (nao e narracao) fica
    a2 = "Oi! Segue o resumo da votacao de ontem.\n\n## Resumo\nx [w1:p2]"
    assert vf.narracao_da_revisao(a2, a2)[1] == ""
    # sem separador nada sai
    assert vf.narracao_da_revisao(antes, "Corrigi as citacoes. A PEC foi aprovada [w1:p2].")[1] == ""


# ================================================================== Frente B — memoria de falas
def test_registro_de_falas_numera_e_atribui_cada_fala():
    msgs = [{"role": "user", "content": "Quantos livros posso pegar?"},
            {"role": "assistant", "content": "Ate 3 livros.", "author": "agente:morgana"},
            {"role": "user", "content": "Todd, concorda?"},
            {"role": "assistant", "content": "Concordo, o regulamento manda.", "author": "agente:todd"}]
    txt = mem.registro_de_falas(msgs, lambda m: m.get("author", "agente:pessoa")[7:].capitalize())
    assert "- [1] Morgana: Ate 3 livros." in txt and "- [2] Todd: Concordo" in txt
    assert "nao fonte" in txt.lower() or "nao confirma" in txt


def test_registro_de_falas_cabe_no_orcamento():
    msgs = []
    for k in range(40):
        msgs += [{"role": "user", "content": f"pergunta {k} " + "x" * 300},
                 {"role": "assistant", "content": f"resposta {k} " + "y" * 600}]
    from campanario_nucleo.agent import est_tokens
    assert est_tokens(mem.registro_de_falas(msgs, lambda m: "Morgana", 600)) < 900


def test_quem_e_assunto_da_pergunta_nao_e_chamado(hibrido):  # noqa: F811
    camp, rap, esp = hibrido
    from campanario_nucleo.v4 import compreensao
    hab = [{"agente": "morgana", "nome": "Morgana"}, {"agente": "todd", "nome": "Todd"}]

    def comp(dest, papeis, debate=False):
        d = _comp(["conversa"], pergunta="x")
        d.update(destinatarios=dest, papeis=[{"habitante": h, "papel": p} for h, p in papeis], debate=debate)
        rap.estruturadas = [d]
        return compreensao.compreender(rap, "x", [], [], hab).destinatarios
    # indep4 t14: o modelo punha o assunto nos destinatarios; o papel prevalece
    assert comp(["todd"], [("morgana", "chamado"), ("todd", "assunto")]) == ["morgana"]
    assert comp(["morgana"], [("morgana", "assunto")]) == []
    # bateria rc10 (regressao do 1o desenho): "Todd, escolhe um..." -> todd chamado continua chamado
    assert comp(["todd"], [("todd", "chamado")]) == ["todd"]
    assert comp([], [("morgana", "chamado")]) == ["morgana"]
    assert comp(["todd"], []) == ["todd"]                                  # sem papeis: como antes
    assert comp(["morgana", "todd"], [("todd", "assunto")], debate=True) == ["morgana", "todd"]
    # indep4 t4 (rc10): o 4b escrevia "tod"; o esquema da chamada so aceita os slugs reais
    rap.chamadas.clear()
    comp(["todd"], [("todd", "chamado")])
    fmt = [c["formato"] for c in rap.chamadas if c["formato"] is not None][-1]
    assert fmt["properties"]["destinatarios"]["items"]["enum"] == ["morgana", "todd"]
    assert fmt["properties"]["papeis"]["items"]["properties"]["habitante"]["enum"] == ["morgana", "todd"]
    assert compreensao.SCHEMA["properties"]["destinatarios"]["items"] == {"type": "string"}     # o global nao muda


# ================================================================== Frente C — contexto e planilhas
CSV = "categoria,situacao,dias\n" + "\n".join(
    f"{c},{s},{d}" for c, s, d in [("literatura", "ok", 2), ("literatura", "cancelado", 0), ("infantil", "ok", 5),
                                   ("literatura", "ok", 1), ("poesia", "ok", 3), ("infantil", "ok", 0)] * 5)


def test_tabela_citada_no_codigo_e_carregada_e_abrir_tabela_funciona_no_codigo(hibrido, tmp_path):  # noqa: F811
    camp, rap, esp = hibrido
    p = tmp_path / "emprestimos.csv"
    p.write_text(CSV, encoding="utf-8")
    camp.import_file(p, p.name)
    tb = camp.toolbox(_conv(camp, "morgana"))
    out = tb.call("executar_codigo", {"codigo": "print(len(t1), int((t1.situacao == 'cancelado').sum()))"})
    assert "30 5" in out and "carregadas pelo sistema" in out
    out = tb.call("executar_codigo", {"codigo": "d = abrir_tabela('t1')\nprint(d[d.situacao!='cancelado']"
                                                ".groupby('categoria').size().to_dict())"})
    assert "'literatura': 10" in out and "'infantil': 10" in out
    busca = tb.call("buscar_documentos", {"consulta": "categoria situacao literatura"})
    assert "Tabela t1: 30 linhas" in busca and "Ja carregada como DataFrame" in busca


def test_evidencia_com_tabela_oferece_o_calculo(hibrido, tmp_path):  # noqa: F811
    camp, rap, esp = hibrido
    p = tmp_path / "emprestimos.csv"
    p.write_text(CSV, encoding="utf-8")
    camp.import_file(p, p.name)
    cid = _conv(camp, "morgana")
    rap.estruturadas = [_comp(["documento"], consultas=["categoria situacao"], pergunta="categoria mais emprestada")]
    esp.respostas = ["Literatura [d1:c1].", "Literatura [d1:c1]."]
    out = camp.send(cid, "Qual categoria foi mais emprestada?", lambda *a: None)
    assert "executar_codigo" in out["meta"]["v4"]["ferramentas"] and out["meta"]["v4"]["calculo_pela_evidencia"]


def test_chamada_repetida_no_mesmo_turno_nao_executa_de_novo(hibrido, tmp_path):  # noqa: F811
    camp, rap, esp = hibrido
    p = tmp_path / "regras.md"
    p.write_text("# Regras\n\nCada leitor pode retirar ate tres livros por vez, por catorze dias.\n", encoding="utf-8")
    camp.import_file(p, p.name)
    cid = _conv(camp, "morgana")
    rap.estruturadas = [_comp(["documento"], pergunta="quantos livros posso retirar")]
    chamada = ("buscar_documentos", {"consulta": "quantos livros retirar"})
    esp.respostas = [[chamada], [chamada], "Ate tres livros por vez [d1:c1].", "Ate tres livros por vez [d1:c1]."]
    out = camp.send(cid, "Quantos livros posso retirar?", lambda *a: None)
    tools = [s for s in out["meta"]["steps"] if s.get("type") == "tool"]
    assert len(tools) == 2 and tools[1].get("repetida") is True
    assert out["meta"]["controle_contexto"]["repetidas"] == 1


def test_apertar_encurta_resultados_antigos_do_turno_mantendo_ids():
    from campanario_nucleo.agent import _apertar
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"},
            {"role": "tool", "content": "[d1:c1] " + "a" * 3000},
            {"role": "tool", "content": "[d1:c2] " + "b" * 3000}]
    _apertar(msgs, 2, 0)
    assert len(msgs[2]["content"]) < 1000 and "d1:c1" in msgs[2]["content"]
    assert len(msgs[3]["content"]) > 3000                                   # o ultimo resultado fica inteiro


@pytest.mark.parametrize("ctx,esperado", [(8192, 1536), (16384, 2457)])
def test_reserva_de_saida(ctx, esperado):
    from campanario_nucleo.agent import reserva_de_saida
    assert reserva_de_saida(ctx) == esperado


# ---------------------------------------------------------------- rc10 (correcao): historico que enchia a janela
def test_estado_da_compactacao_tem_teto():
    # grupo B rep3: o 4b pos a conversa inteira 6 vezes em fatos_com_fonte, com ids inventados -> hipoteses sem limite
    enorme = "Horta na escola e um otimo comeco [m1:01]. " + "Manjericao e o mais resistente. " * 150
    dados = {"objetivos": ["organizar a horta"], "decisoes": ["manjericao"], "afirmado_pela_pessoa": ["a pessoa disse x"],
             "fatos_com_fonte": [{"texto": enorme + str(i % 2), "ids": ["m1:01"]} for i in range(6)],
             "hipoteses": [f"hipotese {i}" for i in range(10)], "pendencias": [], "perguntas_abertas": [],
             "resumo": "r" * 5000}
    bruto = mem.render_estado(mem.filtrar_estado(dados, set()))
    limpo = mem.limpar_estado(mem.filtrar_estado(dados, set()), 1200)
    txt = mem.render_estado(limpo)
    from campanario_nucleo.agent import est_tokens
    assert est_tokens(bruto) > 5000 and est_tokens(txt) <= 1200
    assert len(limpo["hipoteses"]) <= mem.SCHEMA_ESTADO["properties"]["hipoteses"]["maxItems"]
    assert all(len(h) <= mem.ITEM_MAX + 6 for h in limpo["hipoteses"])
    # o que a pessoa disse e as decisoes sao os ultimos a sair
    assert limpo["afirmado_pela_pessoa"] == ["a pessoa disse x"] and limpo["decisoes"] == ["manjericao"]
    # repetidos saem (mesmo texto dobrado)
    assert len(mem.limpar_estado({"hipoteses": ["Ola  mundo", "ola mundo"]}, 1000)["hipoteses"]) == 1


def test_historico_antigo_sai_quando_nao_sobra_espaco_para_a_resposta():
    from campanario_nucleo.agent import messages_tokens, reserva_de_saida, run_turn
    from campanario_nucleo.llm import Reply

    class B:
        visto: list = []

        def chat(self, messages, tools=None, on_delta=None, cancel=None):
            B.visto = [dict(m) for m in messages]
            return Reply(content="Resposta inteira.", tokens_in=messages_tokens(messages))

    hist = []
    for k in range(30):
        hist += [{"role": "user", "content": f"pergunta antiga {k} " + "x" * 2000},
                 {"role": "assistant", "content": f"resposta antiga {k} " + "y" * 2000}]
    msgs = [{"role": "system", "content": "sistema"}] + hist + [{"role": "user", "content": "pergunta atual"}]
    res = run_turn(B(), msgs, None, [], lambda *a: None, num_ctx=16384)
    assert res.answer == "Resposta inteira." and res.historico_cortado > 0
    assert B.visto[0]["content"] == "sistema" and B.visto[-1]["content"] == "pergunta atual"
    assert "pergunta antiga 0 " not in str(B.visto) and "resposta antiga 29" in str(B.visto)   # sai o mais antigo
    assert messages_tokens(B.visto) <= 16384 - reserva_de_saida(16384)
    # cabe: nada sai
    curto = [{"role": "system", "content": "s"}, {"role": "user", "content": "a"}, {"role": "assistant", "content": "b"},
             {"role": "user", "content": "c"}]
    assert run_turn(B(), curto, None, [], lambda *a: None, num_ctx=16384).historico_cortado == 0


def test_estado_gravado_enorme_tem_teto_no_prompt(hibrido):  # noqa: F811
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    for k in range(3):
        camp.db.add_message(cid, "user", f"pergunta {k}")
    camp.db.set_summary(cid, "Hipoteses:\n" + "\n".join(f"- item {i} " + "z" * 400 for i in range(80)), 1)
    from campanario_nucleo.v4.compreensao import Compreensao
    c = Compreensao(pergunta_autonoma="x", texto_original="x", estrategias=["conversa"])
    conv = camp.db.conversation(cid)
    from types import SimpleNamespace
    txt = camp.motor_v4._sistema(conv, "morgana", c, camp.toolbox(cid), SimpleNamespace(falantes=["morgana"], debate=False),
                                 0, "rapido")
    assert "estado encurtado" in txt and len(txt) < 33000


def test_chamada_estruturada_tem_teto_de_saida_e_saida_no_teto_nao_vale():
    """Medido (indep4, 14/12): sem teto, a compactacao do 4b repetiu o JSON por 81920 tokens (15 min por turno)."""
    from campanario_nucleo.llm import Reply
    from campanario_nucleo.v4 import estruturado
    schema = {"type": "object", "properties": {"x": {"type": "string"}}, "required": ["x"]}
    vistos = []

    class B:
        def __init__(self, motivo):
            self.motivo = motivo

        def chat(self, messages, cancel=None, formato=None, max_saida=None):
            vistos.append(max_saida)
            return Reply(content='{"x": "ok"}', done_reason=self.motivo)

    dados, info = estruturado.chamar(B("stop"), "s", "u", schema)
    assert info["ok"] and dados["x"] == "ok" and vistos[-1] == estruturado.MAX_SAIDA
    dados, info = estruturado.chamar(B("length"), "s", "u", schema, max_saida=100)
    assert not info["ok"] and "teto" in info["erro"] and vistos[-1] == 100


def test_ollama_envia_o_teto_de_saida(monkeypatch):
    import contextlib
    import json as _json
    from campanario_nucleo import llm
    enviado = {}

    class R:
        status_code = 200

        def iter_lines(self):
            yield _json.dumps({"message": {"content": "{}"}, "done": True, "done_reason": "stop"})

    @contextlib.contextmanager
    def stream(metodo, url, json=None, timeout=None):
        enviado.update(json)
        yield R()

    monkeypatch.setattr(llm.httpx, "stream", stream)
    b = llm.OllamaBackend(model="qwen3:4b-instruct")
    b.chat([{"role": "user", "content": "oi"}], formato={"type": "object"}, max_saida=321)
    assert enviado["options"]["num_predict"] == 321
    b.chat([{"role": "user", "content": "oi"}])
    assert "num_predict" not in enviado["options"]


def test_esquema_do_estado_limita_texto_e_ids():
    """rc10 §14 (medido): sem maxLength/maxItems o 4b copiava respostas inteiras ou enumerava ids sem fim."""
    def strings(no, caminho=""):
        if no.get("type") == "string":
            yield caminho, no
        for k, v in (no.get("properties") or {}).items():
            yield from strings(v, f"{caminho}.{k}")
        if "items" in no:
            assert "maxItems" in no, caminho
            yield from strings(no["items"], caminho + "[]")
    achadas = list(strings(mem.SCHEMA_ESTADO))
    assert achadas and all("maxLength" in s for _, s in achadas)


def test_compactacao_cabe_na_janela_de_quem_compacta():
    from campanario_nucleo.agent import CHARS_PER_TOKEN, est_tokens
    fixos = est_tokens(mem.SISTEMA_ESTADO)
    saida, limite = mem.orcamento_compactacao(8192, 4915, fixos)
    assert saida >= 1024 and saida + fixos + limite / CHARS_PER_TOKEN <= 8192
    # estado anterior grande: a transcricao encolhe, a saida nao
    saida2, limite2 = mem.orcamento_compactacao(8192, 4915, fixos + 2500)
    assert saida2 == saida and limite2 < limite
    # backend sem janela conhecida: comportamento anterior
    assert mem.orcamento_compactacao(None, 4915, fixos) == (4915, int(4915 * 2 * CHARS_PER_TOKEN))
