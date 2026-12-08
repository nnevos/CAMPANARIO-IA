"""M16.3.1 — confiabilidade do conhecimento: secoes, sustentacao das citacoes, revisao contra evidencia e tokens.

Testes deterministicos/simulados (ScriptedModel/FakeOllama). Nao provam inteligencia: verificam o que o sistema
extrai, confere e entrega ao modelo. A validacao com modelo real segue o roteiro `viability/m163_conhecimento.py`.
"""
from __future__ import annotations

from test_nucleo import FakeOllama, _collect, camp, nova_conversa, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.agent import citacoes_sem_sustentacao, mensagem_de_revisao, run_turn
from campanario_nucleo.conhecimento.ingest import parse_file
from campanario_nucleo.llm import Reply, ToolCall
from campanario_nucleo.service import registro_de_fontes

TRECHOS = {
    "d3:c107": "Livro\nCOMBATENTE\nTABELA 1.3: O COMBATENTE\nPontos de Vida Iniciais: 20 + Vigor. A cada novo NEX: 4 PV.",
    "d3:c200": "Livro\nOCULTISTA\nPontos de Vida Iniciais: 12 + Vigor. A cada novo NEX: 2 PV + Vigor. "
               "Pontos de Esforco iniciais: 4 + Presenca. Sanidade iniciais: 20.",
}


def _pdf_capitulos(path):
    """Dois capitulos com subtitulos de mesmo nome; o subtitulo de Alfa continua na pagina 2."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

    ss = getSampleStyleSheet()
    corpo = ss["BodyText"]
    SimpleDocTemplate(str(path), pagesize=A4).build([
        Paragraph("CLASSE ALFA", ss["Heading1"]), Paragraph("Pontos de vida iniciais: 20 mais Vigor. " * 3, corpo),
        Paragraph("Habilidades", ss["Heading2"]), Paragraph("Ataque especial custa 2 pontos. " * 4, corpo), PageBreak(),
        Paragraph("Continuacao das habilidades de Alfa. " * 3, corpo),
        Paragraph("CLASSE BETA", ss["Heading1"]), Paragraph("Pontos de vida iniciais: 12 mais Vigor. " * 3, corpo),
        Paragraph("Habilidades", ss["Heading2"]), Paragraph("Ritual basico custa 1 ponto. " * 4, corpo)])


def test_pdf_sem_docling_guarda_o_caminho_de_secao_e_separa_capitulos(tmp_path):
    """Antes: o pdfplumber nao gerava secao; trechos de 'Habilidades' de classes diferentes eram indistinguiveis."""
    pdf = tmp_path / "livro.pdf"
    _pdf_capitulos(pdf)
    doc = parse_file(pdf, prefer_docling=False)
    assert doc.stats["leitura_pdf"] == 4      # M16.9: versao 4 (tabelas na ordem, moldura)
    por_secao = {}
    for b in doc.blocks:
        por_secao.setdefault(b.section, []).append(b)
    assert "CLASSE ALFA > Habilidades" in por_secao and "CLASSE BETA > Habilidades" in por_secao
    assert all("Ritual" not in b.text for b in por_secao["CLASSE ALFA > Habilidades"])
    assert any(b.page == 2 and "Continuacao" in b.text for b in por_secao["CLASSE ALFA > Habilidades"])  # atravessa pagina
    assert any("12 mais Vigor" in b.text for b in por_secao["CLASSE BETA"])
    assert all("20 mais Vigor" not in b.text for b in por_secao["CLASSE BETA"])


def test_citacao_lida_que_nao_sustenta_a_frase_e_apontada():
    resposta = ("## Ficha\n- **PV:** 16 + Vigor [d3:c200]\n- **PE:** 4 + Presenca [d3:c200]\n- **SAN:** 20 [d3:c200]\n"
                "- Ocultistas conjuram rituais poderosos usando conhecimento proibido [d3:c107]\n"
                "- PV no NEX 20%: 12 + Vigor (Vigor 2) = 14 [d3:c200]\n"
                "- PV iniciais 20 + Vigor [d3:c107]")
    out = citacoes_sem_sustentacao(resposta, TRECHOS.get)
    assert [(x["ids"], x["motivo"].split(":")[0]) for x in out] == [
        (["d3:c200"], "valores ausentes no trecho"),                        # 16 nao esta no trecho do Ocultista
        (["d3:c107"], "o trecho quase nao contem os termos da frase")]      # trecho do Combatente para outra coisa
    assert out[0]["afirmacao"] == "PV: 16 + Vigor"
    assert citacoes_sem_sustentacao("Sem citacoes aqui.", TRECHOS.get) == []
    assert citacoes_sem_sustentacao(resposta, None) == []


def test_parafrase_e_citacao_em_linha_propria_nao_viram_falso_alarme():
    resposta = ("O Ocultista começa com 12 pontos de vida mais Vigor e ganha 2 por NEX.\n(Fonte: [d3:c200])\n"
                "Hit points start at twelve [d3:c200]")                     # lingua diferente: sem criterio lexical
    assert citacoes_sem_sustentacao(resposta, TRECHOS.get) == []


class _Roteiro:
    """Modelo roteirizado: busca, responde com uma citacao sem sustentacao e, apos a revisao, corrige."""

    def __init__(self, respostas):
        self.respostas, self.vistos = list(respostas), []

    reasoning = None

    def chat(self, messages, tools=None, on_delta=None, cancel=None):
        self.vistos.append([dict(m) for m in messages])
        r = self.respostas.pop(0)
        r.tokens_in = 1000 * len(self.vistos)
        return r

    def assistant_message(self, r):
        return {"role": "assistant", "content": r.content or ""}

    def tool_message(self, call, out):
        return {"role": "tool", "content": out}


class _Caixa:
    def __init__(self):
        self.seen = {"d3:c200", "d3:c107"}

    def texto_trecho(self, cid):
        return TRECHOS.get(cid)

    def call(self, name, args, conv_id=None):
        return "[d3:c200] Livro, OCULTISTA\n" + TRECHOS["d3:c200"]


def test_revisao_unica_lista_as_frases_sem_sustentacao_e_mantem_o_resto():
    modelo = _Roteiro([Reply(content="", tool_calls=[ToolCall("1", "ler_documento", {"trecho_id": "d3:c200"})]),
                       Reply(content="- PV: 16 + Vigor [d3:c200]\n- PE: 4 + Presenca [d3:c200]"),
                       Reply(content="- PV: 12 + Vigor [d3:c200]\n- PE: 4 + Presenca [d3:c200]")])
    res = run_turn(modelo, [{"role": "user", "content": "ficha"}], _Caixa(), [{"type": "function"}], lambda *a: None)
    assert res.answer.startswith("- PV: 12 + Vigor")
    pedido = modelo.vistos[-1][-1]["content"]
    assert "«PV: 16 + Vigor» [d3:c200]: valores ausentes no trecho: 16" in pedido
    assert "mantenha o que o documento confirma" in pedido and "PE: 4" not in pedido
    assert res.revisao_sustentacao and res.revisao_citacoes == ["d3:c200"]
    assert res.tokens_por_chamada == [1000, 2000, 3000] and res.tokens_in == 6000   # soma x por chamada


def test_mensagem_de_revisao_sem_frases_preserva_o_pedido_de_leitura():
    msg = mensagem_de_revisao(["d9:c9"], [])
    assert "d9:c9" in msg and "nenhum desses trechos foi lido" in msg and "Frases cujo" not in msg


def test_registro_leva_o_que_o_trecho_nao_sustenta_para_a_contestacao():
    meta = {"steps": [{"type": "tool", "name": "ler_documento", "args": {"trecho_id": "d3:c107"},
                       "output": "[d3:c107] Livro\n...", "error": False}],
            "sem_sustentacao": [{"ids": ["d3:c107"], "afirmacao": "PV 16 + Vigor", "motivo": "valores ausentes no trecho: 16"}]}
    reg = registro_de_fontes(meta)
    assert "trecho citado NAO contem o afirmado" in reg and "confira antes de concluir que e falso" in reg   # M16.4
    assert "«PV 16 + Vigor» [d3:c107] (valores ausentes no trecho: 16)" in reg
    assert registro_de_fontes({"sem_sustentacao": meta["sem_sustentacao"]})   # mesmo sem ferramentas


def test_resposta_gravada_tem_tokens_por_chamada_e_limite_de_contexto(camp):
    conv = nova_conversa(camp)
    out = camp.send(conv["id"], "Oi", _collect()[1])
    meta = out["meta"]
    assert meta["tokens_por_chamada"] and sum(meta["tokens_por_chamada"]) == meta["tokens_in"]
    assert meta["contexto_max"] == camp.settings.num_ctx
    assert "sem_sustentacao" not in meta
