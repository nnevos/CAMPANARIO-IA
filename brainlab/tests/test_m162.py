"""Macrossessao 16.2 (consolidacao cognitiva e confiabilidade do conhecimento).

Testes DETERMINISTICOS (formatacao de proveniencia, paginacao, memoria) e SIMULADOS (Ollama falso so para o laco).
Nao provam que o modelo real corrige erros ou consulta melhor: isso e medido a parte (docs/validacao/m162_*)."""
from __future__ import annotations

from test_nucleo import FakeOllama, _collect, camp, nova_conversa, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.agent import RECUPERACAO, citacoes_sem_leitura
from campanario_nucleo.service import REGISTRO, registro_de_fontes


def _doc(camp, tmp_path, nome="regras.md", texto="# Regras\n\nO prazo de entrega e de 30 dias corridos.\n"):
    f = tmp_path / nome
    f.write_text(texto, encoding="utf-8")
    return camp.import_file(f, f.name)["doc_id"]


def test_registro_de_fontes_formato():
    meta = {"steps": [
        {"type": "tool", "name": "buscar_documentos", "args": {"consulta": "prazo"}, "output": "<<x>>\n[d1:c3] a\n\n[d1:c4] b"},
        {"type": "tool", "name": "ler_documento", "args": {"documento_id": 1, "pagina": 319}, "error": True,
         "output": "ERRO: documento 9 nao existe"}],
        "unverified": ["d1:c15"]}
    r = registro_de_fontes(meta)
    assert REGISTRO in r and "«prazo» -> d1:c3, d1:c4" in r and "pagina=319 -> ERRO" in r
    assert "citou SEM ter lido: d1:c15" in r
    assert "nenhuma ferramenta" in registro_de_fontes({"unverified": ["d2:c1"]})
    assert registro_de_fontes({"steps": [{"type": "think"}]}) == ""          # resposta simples: sem ruido


def test_citacoes_sem_leitura():
    assert citacoes_sem_leitura("ver [d1:c1] e [d2:c15]", {"d1:c1"}) == ["d2:c15"]
    assert citacoes_sem_leitura("sem citacao", set()) == []
    assert citacoes_sem_leitura("[d1:c1]", None) == []


def test_historico_leva_registro_e_seen_sobrevive_ao_reinicio(camp, tmp_path):
    _doc(camp, tmp_path)
    conv = nova_conversa(camp)
    camp.send(conv["id"], "busque o prazo", _collect()[1])          # Fake: buscar_documentos e cita o trecho lido
    camp.toolboxes.clear()                                           # simula reinicio do servidor
    events, emit = _collect()
    camp.send(conv["id"], "e a multa?", emit)
    msgs = FakeOllama.requests[-1]["messages"]
    anterior = [m for m in msgs if m["role"] == "assistant"][-1]["content"]
    assert REGISTRO in anterior and "buscar_documentos «prazo de entrega» -> d1:c" in anterior
    tb = camp.toolboxes[conv["id"]]
    assert any(c.startswith("d1:c") for c in tb.seen)                # o trecho lido antes conta como lido
    # o registro nunca vai para o texto gravado da resposta
    assert all(REGISTRO not in m["content"] for m in camp.db.messages(conv["id"]))


def test_erro_de_ferramenta_orienta_recuperacao_so_para_o_modelo(camp):
    conv = nova_conversa(camp)
    tb = camp.toolbox(conv["id"])
    from campanario_nucleo.agent import run_turn
    from campanario_nucleo.llm import Reply, ToolCall

    class B:
        reasoning = None
        n = 0

        def chat(self, messages, tools, on_delta=None, cancel=None):
            B.n += 1
            if B.n == 1:
                return Reply(tool_calls=[ToolCall("1", "ler_documento", {"documento_id": 77, "pagina": 3})])
            return Reply(content="ok")

        def assistant_message(self, r):
            return {"role": "assistant", "content": r.content or ""}

        def tool_message(self, call, out):
            return {"role": "tool", "content": out}

    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    res = run_turn(B(), msgs, tb, [{"type": "function"}], lambda *_: None)
    tool = [m for m in msgs if m["role"] == "tool"][0]["content"]
    assert tool.startswith("ERRO: documento 77 nao existe") and RECUPERACAO in tool
    assert RECUPERACAO not in res.steps[-1]["output"] and res.answer == "ok"


def test_formato_rejeitado_pede_repeticao_sem_desistir(camp):
    conv = nova_conversa(camp)
    camp.send(conv["id"], "teste de formato", _collect()[1])
    aviso = [m["content"] for m in FakeOllama.requests[-1]["messages"] if "formato" in m.get("content", "")
             and m["role"] == "user" and m["content"].startswith("(sistema)")][-1]
    assert "NAO foi executada" in aviso and "Nao peca a pessoa para repetir" in aviso and "senao, responda" not in aviso


def test_paginacao_ausente_e_rotulos_impressos(camp, tmp_path):
    did = _doc(camp, tmp_path, "livro.txt", "Capitulo 1\n\nTexto sem paginas.\n")
    tb = camp.toolbox(camp.db.create_conversation()["id"])
    out = tb.call("ler_documento", {"documento_id": did, "pagina": 319})
    assert "nao tem paginacao" in out and "buscar_documentos" in out
    assert "sem paginacao" in tb.call("listar_documentos", {})
    # PDF com numeracao impressa (PageLabels) diferente da posicao no arquivo
    camp.store.db.execute("UPDATE chunks SET page=1 WHERE doc_id=?", (did,))
    camp.store.db.execute("UPDATE documents SET stats=? WHERE id=?", ('{"rotulos": {"319": 1}}', did))
    camp.store.db.commit()
    out = tb.call("ler_documento", {"documento_id": did, "pagina": 1})
    assert "impressa como 319" in out
    out = tb.call("ler_documento", {"documento_id": did, "pagina": 5})
    assert "vai ate a pagina 1" in out


def test_memoria_parecida_marca_possivel_conflito_e_correcao_resolve(camp):
    uid = camp.usuarios.current_id()
    a = camp.memory.add("A pessoa prefere respostas curtas e diretas", "usuario", user_id=uid)
    b = camp.memory.add("A pessoa prefere respostas longas e detalhadas", "usuario", user_id=uid)
    assert b["similares"] and (camp.memory.get(b["id"])["dados"] or {}).get("parecidas") == [a["id"]]
    from campanario_nucleo.memoria import Escopo
    bloco, _ = camp.memory.context_block("respostas", escopo=Escopo(uid, ""))
    assert f"registrada depois de [m{a['id']}]" in bloco
    c = camp.memory.correct(b["id"], "A pessoa agora prefere respostas longas e bem detalhadas", tipo_correcao="preferencia")
    assert "parecidas" not in (camp.memory.get(c["id"])["dados"] or {})


def test_reconhecimento_nao_atropela_tarefa(camp):
    from campanario_nucleo.service import RECONHECIMENTO
    assert "atenda primeiro e por completo" in RECONHECIMENTO


def test_resposta_vazia_permite_chamar_a_ferramenta_em_vez_de_forcar_resposta(camp):
    """gpt-oss real (M16.2): chamada mal formada no canal de raciocinio chega como resposta vazia; o aviso nao pode
    empurrar o modelo a responder sem os dados que ele ia buscar."""
    from campanario_nucleo.agent import run_turn
    from campanario_nucleo.llm import Reply, ToolCall
    tb = camp.toolbox(nova_conversa(camp)["id"])
    vistos = []

    class B:
        reasoning = None
        n = 0

        def chat(self, messages, tools, on_delta=None, cancel=None):
            B.n += 1
            vistos.append((messages[-1]["content"], bool(tools)))
            if B.n == 1:
                return Reply(content="", thinking="vou buscar")
            if B.n == 2:
                return Reply(tool_calls=[ToolCall("1", "listar_documentos", {})])
            return Reply(content="pronto")

        def assistant_message(self, r):
            return {"role": "assistant", "content": r.content or ""}

        def tool_message(self, call, out):
            return {"role": "tool", "content": out}

    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    res = run_turn(B(), msgs, tb, [{"type": "function"}], lambda *_: None)
    aviso, com_ferramentas = vistos[1]
    assert "chame a ferramenta agora" in aviso and "pendente" in aviso and com_ferramentas
    assert res.answer == "pronto" and res.steps[-1]["name"] == "listar_documentos"


def test_argumento_inventado_e_ignorado_com_aviso(camp, tmp_path):
    _doc(camp, tmp_path)
    tb = camp.toolbox(camp.db.create_conversation()["id"])
    out = tb.call("listar_documentos", {"mood": "requested"})       # visto com o gpt-oss real
    assert out.startswith("(argumentos ignorados, nao existem nesta ferramenta: mood)") and "regras.md" in out


def test_resultado_reaproveitado_conta_como_lido(camp, tmp_path):
    _doc(camp, tmp_path)
    c = camp.db.create_conversation()["id"]
    tb = camp.toolbox(c)
    out = tb.call("buscar_documentos", {"consulta": "prazo de entrega"})
    tb.seen.clear()
    assert "reaproveitado" in tb.call("buscar_documentos", {"consulta": "prazo de entrega"}) and tb.seen
    assert out


def test_ajuste_de_contexto_desconta_os_esquemas_das_ferramentas():
    from campanario_nucleo.agent import _fit
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"},
            {"role": "tool", "content": "x" * 9000}, {"role": "assistant", "content": "a"}, {"role": "user", "content": "b"}]
    _fit(msgs, 2, 4096)                          # 9000/3.2 ~ 2800 tokens < 80% de 4096: nada muda
    assert len(msgs[2]["content"]) == 9000
    _fit(msgs, 2, 4096, reserva=1500)            # com os esquemas (1500) passa do limite: encurta o resultado antigo
    assert len(msgs[2]["content"]) < 1000


def test_nota_de_convergencia_busca_redundante_e_progresso():
    from campanario_nucleo.agent import nota_de_convergencia
    vistos: set = set()
    a = "<<x>>\n[d1:c1] a\n\n[d1:c2] b"
    assert nota_de_convergencia(a, vistos, 1, 2, 24) == "" and vistos == {"d1:c1", "d1:c2"}
    assert "nenhum trecho novo" in nota_de_convergencia(a, vistos, 2, 3, 24)
    assert "1 de 2 trechos" in nota_de_convergencia("[d1:c2] b\n\n[d1:c3] c", vistos, 3, 4, 24)
    assert "progresso: 6 consultas" in nota_de_convergencia("Nenhum trecho encontrado", vistos, 6, 7, 24)
