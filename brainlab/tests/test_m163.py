"""M16.3 — consolidacao do conhecimento local e da conversa basica (testes deterministicos/simulados).

Nenhum destes testes prova inteligencia: verificam a extracao, o armazenamento, o contexto entregue ao modelo e a
vez de falar no grupo. A validacao com modelo real e o roteiro `viability/m163_conhecimento.py` no PC de referencia.
"""
from __future__ import annotations

import json

import pytest

from test_nucleo import FakeOllama, _collect, camp, nova_conversa, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.agent import MAX_SAIDA_GRAVADA
from campanario_nucleo.conhecimento.ingest import Block, parse_file
from campanario_nucleo.conhecimento.store import CHUNK_CHARS, _juntar_blocos
from campanario_nucleo.tools import MAX_RESULT_CHARS


def _pdf_duas_colunas(path):
    """Pagina 1: titulo de largura total + duas colunas com regras diferentes na mesma altura. Pagina 2: uma coluna."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import BaseDocTemplate, Frame, FrameBreak, NextPageTemplate, PageBreak, PageTemplate, Paragraph

    ss = getSampleStyleSheet()
    w, h = A4
    doc = BaseDocTemplate(str(path), pagesize=A4)
    topo = Frame(40, h - 120, w - 80, 60)
    c1 = Frame(40, 60, (w - 100) / 2, h - 190)
    c2 = Frame(60 + (w - 100) / 2, 60, (w - 100) / 2, h - 190)
    doc.addPageTemplates([PageTemplate("dois", frames=[topo, c1, c2]), PageTemplate("um", frames=[Frame(40, 60, w - 80, h - 120)])])
    esq = "Classe Alfa. Pontos de Vida iniciais: 12 mais Vigor. A cada novo nivel: 2 pontos mais Vigor. " * 4
    dir_ = "Classe Beta. Pontos de Vida iniciais: 20 mais Vigor. A cada novo nivel: 4 pontos mais Vigor. " * 4
    corrido = "Uma frase comum de uma coluna so que atravessa a pagina inteira de um lado ao outro. " * 10
    doc.build([Paragraph("CAPITULO UM: AS CLASSES", ss["Heading1"]), FrameBreak(), Paragraph(esq, ss["BodyText"]),
               FrameBreak(), Paragraph(dir_, ss["BodyText"]), NextPageTemplate("um"), PageBreak(),
               Paragraph(corrido, ss["BodyText"])])


def test_pdf_em_colunas_nao_mistura_regras_de_colunas_vizinhas(tmp_path):
    """Antes: o pdfplumber juntava na mesma linha 'Classe Alfa ... 12 mais Vigor. A Classe Beta ... 20 mais Vigor.'"""
    pdf = tmp_path / "regras.pdf"
    _pdf_duas_colunas(pdf)
    doc = parse_file(pdf, prefer_docling=False)
    p1 = next(b.text for b in doc.blocks if b.page == 1 and b.kind == "text")
    assert p1.startswith("CAPITULO UM")
    linhas = p1.splitlines()
    assert not any("Alfa" in ln and "Beta" in ln for ln in linhas)          # nenhuma linha com as duas classes
    assert p1.rindex("Alfa") < p1.index("Beta")                              # coluna esquerda inteira antes da direita
    p2 = next(b.text for b in doc.blocks if b.page == 2)
    assert " ".join(p2.split()).startswith("Uma frase comum de uma coluna so que atravessa a pagina inteira")
    assert doc.stats["leitura_pdf"] >= 2                                    # 3 desde a M16.3.1 (secoes)


def test_blocos_pequenos_da_mesma_pagina_e_secao_viram_um_trecho():
    paragrafos = [Block("text", "Ocultista", 42, "Ocultista"), Block("text", "Pontos de vida iniciais: 12.", 42, "Ocultista"),
                  Block("text", "Pontos de esforco iniciais: 4.", 42, "Ocultista"),
                  Block("text", "Outra pagina.", 43, "Ocultista"),
                  Block("table", "|a|", 43, "Ocultista"), Block("text", "Depois da tabela. " * 20, 43, "Ocultista"),
                  Block("text", "Nova secao. " * 30, 43, "Combatente")]
    out = _juntar_blocos(paragrafos)
    # M16.4: blocos de tamanho normal de secoes diferentes continuam separados (blocos minusculos se juntam: test_m164)
    assert [b.text.split(".")[0] for b in out] == ["Ocultista\nPontos de vida iniciais: 12", "Outra pagina", "|a|",
                                                   "Depois da tabela", "Nova secao"]
    assert out[0].text == "Ocultista\nPontos de vida iniciais: 12.\nPontos de esforco iniciais: 4."
    grandes = [Block("text", "x" * (CHUNK_CHARS - 10), 1, None), Block("text", "y" * 50, 1, None)]
    assert len(_juntar_blocos(grandes)) == 2                                 # nao passa do tamanho de trecho


def test_resultado_gravado_inteiro_e_cache_nao_reaproveita_leitura_cortada(camp, tmp_path):
    """Antes: os passos guardavam 4000 caracteres e o cache recarregado apos reinicio devolvia meia leitura."""
    assert MAX_SAIDA_GRAVADA > MAX_RESULT_CHARS + 500
    conv = nova_conversa(camp)
    longo = "".join(f"[d1:c{i}] doc, p.1\n" + "palavra " * 60 + "\n\n" for i in range(1, 20))
    curto = "[d1:c1] doc\ntexto curto"
    meta = {"status": "ok", "steps": [
        {"type": "tool", "name": "ler_documento", "args": {"documento_id": 1, "inicio": 1}, "output": longo, "error": False},
        {"type": "tool", "name": "buscar_documentos", "args": {"consulta": "x"}, "output": curto, "error": False}]}
    camp.db.add_message(conv["id"], "user", "leia")
    camp.db.add_message(conv["id"], "assistant", "ok", meta)
    res = camp.resultados_recentes(conv["id"], limite=10, por_item=4000)
    assert [r["completo"] for r in res] == [False, True]
    tb = camp.toolbox(conv["id"])
    tb.cache.clear()
    tb.preload_cache(res)
    assert list(tb.cache) == [tb.chave_cache("buscar_documentos", {"consulta": "x"})]
    tb.cache.clear()
    tb.preload_cache(camp.resultados_recentes(conv["id"], limite=10, por_item=MAX_SAIDA_GRAVADA))
    assert len(tb.cache) == 2 and tb.cache[tb.chave_cache("ler_documento", {"documento_id": 1, "inicio": 1})]["saida"] == longo


def _grupo(camp, *slugs):
    conv = camp.db.create_conversation()
    for s in slugs:
        camp.participantes.add(conv["id"], s)
    return conv["id"]


def test_segundo_agente_recebe_a_vez_anotada_na_ultima_mensagem(camp):
    """Antes: a fala de Morgana era a ultima mensagem `user` do historico de Todd, e ele a atendia como se fosse o
    pedido da pessoa (reapresentava a tabela ou respondia 'Tudo bem, Morgana!')."""
    cid = _grupo(camp, "morgana", "todd")
    FakeOllama.coord = [json.dumps({"proximo": "morgana", "funcao": "responder"}),
                        json.dumps({"proximo": "todd", "funcao": "complementar", "foco": "as tempestades"}),
                        json.dumps({"proximo": None})]
    camp.send(cid, "Morgana, o tempo em Maringa; Todd, as tempestades recentes", _collect()[1])
    req_todd = [r for r in FakeOllama.requests if "## Persona ativa: Todd" in r["messages"][0]["content"]][-1]
    ultima = req_todd["messages"][-1]["content"]
    assert ultima.startswith("[Morgana]: Aqui é Morgana")
    assert "a fala acima e de Morgana, outro agente desta conversa, nao da pessoa" in ultima
    assert "«Morgana, o tempo em Maringa; Todd, as tempestades recentes»" in ultima
    assert "Sua vez: complementar — as tempestades" in ultima
    req_morgana = [r for r in FakeOllama.requests if "## Persona ativa: Morgana" in r["messages"][0]["content"]][-1]
    assert "registro do sistema: a fala acima" not in req_morgana["messages"][-1]["content"]   # 1a fala: sem nota
    gravada = camp.db.messages(cid)[-1]["content"]
    assert "registro do sistema" not in gravada                              # a nota nunca vai para o texto salvo


def test_fala_vazia_nao_entra_no_historico_do_grupo(camp):
    cid = _grupo(camp, "morgana", "todd")
    camp.db.add_message(cid, "user", "oi")
    camp.db.add_message(cid, "assistant", "", {"status": "cancelled"}, author="agente:morgana")
    camp.db.add_message(cid, "assistant", "Bom dia!", {"status": "ok"}, author="agente:morgana")
    conv = camp.db.conversation(cid)
    hist = camp._historico_grupo(conv, "todd")
    assert len(hist) == 2 and hist[0]["content"].endswith("]: oi") and hist[1]["content"] == "[Morgana]: Bom dia!"


def test_pessoa_nao_fica_sem_resposta_duas_vezes_seguidas(camp):
    cid = _grupo(camp, "morgana", "todd")
    FakeOllama.coord = [json.dumps({"proximo": None})]
    fim = camp.send(cid, "Obrigado.", _collect()[1])
    # M16.10 (revisa a M16.3): a coordenacao deixava passar uma mensagem; no uso real (M16.9) deixou passar perguntas
    # diretas. Mensagem nova da pessoa sempre tem uma resposta (quem tem mais iniciativa); "ninguem" vale para extras.
    assert [f["agente"] for f in fim["falas"]] == ["morgana"]
    FakeOllama.coord = [json.dumps({"proximo": None})]
    fim = camp.send(cid, "Eu pedi um resumo das noticias.", _collect()[1])
    assert len(fim["falas"]) == 1                                            # a segunda vez, alguem responde
    assert camp.db.messages(cid)[-1]["role"] == "assistant"


def test_reprocessar_documento_refaz_a_extracao_e_mantem_vinculos(camp, tmp_path):
    arq = tmp_path / "manual.md"
    arq.write_text("# Regras\n\nO prazo e de 30 dias.\n", encoding="utf-8")
    res = camp.import_file(arq, "manual.md")
    conv = nova_conversa(camp)
    camp.db.attach(conv["id"], res["doc_id"])
    assert camp.store.add_file(arq)["status"] == "ja_indexado"               # reimportar nao refaz a extracao
    novo = camp.reprocess_document(res["doc_id"])
    assert novo["status"] == "reprocessado" and novo["doc_id"] != res["doc_id"]
    docs = camp.store.documents()
    assert [d["name"] for d in docs] == ["manual.md"] and docs[0]["id"] == novo["doc_id"]
    assert camp.db.attached(conv["id"]) == [novo["doc_id"]]
    assert camp.store.add_file(arq) == {"doc_id": novo["doc_id"], "status": "ja_indexado"}   # mesmo hash
    assert "30 dias" in camp.store.full_text(novo["doc_id"])
    nota = camp.store.add_text("nota", "texto", "nota")
    with pytest.raises(ValueError):
        camp.reprocess_document(nota["doc_id"])
