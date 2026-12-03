"""Macrossessao 16 (Cognicao): projetos, relacoes, planos, decisao, investigacao, aprendizado, consolidacao,
metacognicao, esforco adaptativo e busca por modo.

Testes DETERMINISTICOS (contratos, persistencia, calculos) e SIMULADOS (Ollama falso so para o laco). Nao provam que o
modelo real escolhe bem as ferramentas: isso e medido a parte com o gpt-oss (docs/validacao)."""
from __future__ import annotations

import time

import pytest

from test_nucleo import FakeOllama, _collect, camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.metacognicao import consolidar, decidir, diagnostico, autoconhecimento
from campanario_nucleo.tools import ToolError


def _tb(camp, persona="morgana"):
    c = camp.db.create_conversation()["id"]
    tb = camp.toolbox(c)
    tb.conv_id, tb.persona, tb.user_id = c, persona, camp.usuarios.current_id()
    return tb


def test_projeto_itens_versionados_e_contexto(camp):
    tb = _tb(camp)
    assert "Projeto criado" in tb.call("projetos", {"acao": "criar", "nome": "Romance", "descricao": "livro de fantasia"})
    tb.call("projetos", {"acao": "item", "projeto": "Romance", "tipo": "decisao", "texto": "narrador em primeira pessoa"})
    it = camp.cognicao.itens(camp.cognicao.projeto("Romance", tb.user_id)["id"])[0]
    out = tb.call("projetos", {"acao": "item", "projeto": "Romance", "tipo": "decisao", "texto": "narrador em terceira pessoa",
                               "substitui": it["id"], "motivo": "mais liberdade"})
    assert "substituindo" in out
    hist = tb.call("projetos", {"acao": "historico", "item_id": it["id"]})
    assert "primeira pessoa" in hist and "terceira pessoa" in hist and "mais liberdade" in hist
    with pytest.raises(ToolError):        # nao substitui de novo uma versao ja substituida
        tb.call("projetos", {"acao": "item", "projeto": "Romance", "tipo": "decisao", "texto": "x", "substitui": it["id"]})
    tb.call("projetos", {"acao": "vincular", "projeto": "Romance"})
    conv = camp.db.conversation(tb.conv_id)
    camp.participantes.add(tb.conv_id, "morgana")
    camp.send(tb.conv_id, "como esta o livro?", _collect()[1])
    sysp = FakeOllama.requests[-1]["messages"][0]["content"]
    assert "## Projeto desta conversa" in sysp and "terceira pessoa" in sysp and "primeira pessoa" not in sysp
    assert conv is None or conv  # so garante que a leitura nao quebra
    with pytest.raises(ToolError):
        tb.call("projetos", {"acao": "ver", "projeto": "Inexistente"})


def test_relacoes_caminho_cronologia_conflitos_e_natureza(camp):
    tb = _tb(camp)
    tb.call("relacoes", {"acao": "adicionar", "sujeito": "Ana", "relacao": "irma de", "objeto": "Bia",
                         "natureza": "extraida", "fonte": "doc:1", "contexto": "Romance"})
    tb.call("relacoes", {"acao": "adicionar", "sujeito": "Bia", "relacao": "mora em", "objeto": "Lisboa",
                         "natureza": "extraida", "fonte": "doc:1", "quando": "2019", "contexto": "Romance"})
    out = tb.call("relacoes", {"acao": "adicionar", "sujeito": "Bia", "relacao": "mora em", "objeto": "Porto",
                               "natureza": "extraida", "fonte": "doc:2", "quando": "03/2021", "contexto": "Romance"})
    assert "ATENCAO" in out and "Lisboa" in out
    cad = tb.call("relacoes", {"acao": "caminho", "de": "ana", "para": "lisboa"})
    assert "Ana" in cad and "Lisboa" in cad
    assert "nao prova" in tb.call("relacoes", {"acao": "caminho", "de": "Ana", "para": "Marte"})
    cr = tb.call("relacoes", {"acao": "cronologia", "entidade": "Bia"})
    assert cr.index("Lisboa") < cr.index("Porto")
    assert "Lisboa" in tb.call("relacoes", {"acao": "conflitos"})
    # duplicata nao e repetida; fonte apagada leva junto as relacoes derivadas
    assert tb.call("relacoes", {"acao": "adicionar", "sujeito": "ana", "relacao": "Irma de", "objeto": "bia",
                                "natureza": "extraida", "fonte": "doc:1", "contexto": "Romance"}).startswith("Ja registrada")
    camp.cognicao.apagar_relacoes_da_fonte("doc:1")
    assert "Lisboa" not in tb.call("relacoes", {"acao": "consultar", "entidade": "Bia"})


def test_plano_so_a_pessoa_aprova_e_estado_vem_da_tarefa(camp):
    tb = _tb(camp)
    out = tb.call("planos", {"acao": "criar", "titulo": "Mudanca", "objetivo": "mudar de casa", "criterio": "morando",
                             "etapas": [{"titulo": "orcar"}, {"titulo": "contratar", "depende": [1]},
                                        {"titulo": "embalar", "subetapas": ["livros", "cozinha"]}]})
    assert "SUGERIDO" in out
    plid = camp.cognicao.planos(tb.user_id)[0]["id"]
    with pytest.raises(ToolError, match="so a pessoa"):
        tb.call("planos", {"acao": "estado", "plano_id": plid, "estado": "aprovado"})
    with pytest.raises(ToolError, match="nao foi aprovado"):
        tb.call("planos", {"acao": "estado", "plano_id": plid, "estado": "em_execucao"})
    pr = camp.cognicao.progresso(plid)
    assert pr["total"] == 4 and any(b["titulo"] == "contratar" for b in pr["bloqueadas"])
    orcar = next(e for e in camp.cognicao.etapas(plid) if e["titulo"] == "orcar")
    with pytest.raises(ToolError, match="evidencia"):
        tb.call("planos", {"acao": "etapa", "etapa_id": orcar["id"], "estado": "concluida"})
    tb.call("planos", {"acao": "etapa", "etapa_id": orcar["id"], "estado": "concluida", "evidencia": "3 orcamentos"})
    assert any(e["titulo"] == "contratar" for e in camp.cognicao.progresso(plid)["prontas"])
    camp.cognicao.mudar_plano(plid, "aprovado", "usuario")
    n = camp.cognicao.materializar(plid, camp.tarefas, tb.user_id)
    assert n == 3                       # contratar, livros, cozinha (orcar ja concluida; embalar tem subetapas)
    livros = next(e for e in camp.cognicao.etapas(plid) if e["titulo"] == "livros")
    camp.tarefas.atualizar(livros["tarefa"], estado="concluida")
    assert next(e for e in camp.cognicao.etapas(plid) if e["titulo"] == "livros")["estado"] == "concluida"
    with pytest.raises(ToolError, match="ligada a tarefa"):
        tb.call("planos", {"acao": "etapa", "etapa_id": livros["id"], "estado": "pendente"})
    with pytest.raises(ToolError, match="motivo"):
        tb.call("planos", {"acao": "revisar", "plano_id": plid, "adicionar": ["x"]})
    assert "pintar" in tb.call("planos", {"acao": "revisar", "plano_id": plid, "motivo": "parede manchada",
                                          "adicionar": ["pintar"]})


def test_decidir_nao_inventa_valores_e_detecta_dominancia():
    r = decidir(["A", "B", "C"],
                [{"nome": "preco", "sentido": "menor", "peso": 2}, {"nome": "qualidade", "peso": 1}],
                {"A": {"preco": 10, "qualidade": 8}, "B": {"preco": 12, "qualidade": 6}, "C": {"qualidade": 9}})
    assert r["ranking"][0] == "A"
    assert {"alternativa": "B", "dominada_por": "A"} in r["dominadas"]
    assert any("C/preco" in a for a in r["avisos"])        # ausente, nao virou zero nem media
    assert any("C:" in l and "1/2" in l for l in r["linhas"]) and any("poderia" in a and "C" in a for a in r["avisos"])
    sem_peso = decidir(["A", "B"], [{"nome": "x"}, {"nome": "y"}], {"A": {"x": 1, "y": 1}, "B": {"x": 1, "y": 1}})
    assert any("peso" in a.lower() for a in sem_peso["avisos"]) and any("empate" in a.lower() for a in sem_peso["avisos"])


def test_investigacao_independencia_das_fontes(camp):
    tb = _tb(camp)
    # caso real do gpt-oss: projeto inventado nao pode impedir a abertura
    out = tb.call("investigacao", {"acao": "abrir", "pergunta": "A ponte caiu por falha de projeto?", "escopo": "externa",
                                   "projeto": "ponte_inexistente", "investigacao_id": 1})
    assert "registrado sem projeto" in out
    iid = camp.cognicao.investigacoes(tb.user_id)[0]["id"]
    assert camp.cognicao.investigacao(iid)["escopo"] == "local"      # internet desligada
    h = tb.call("investigacao", {"acao": "hipotese", "investigacao_id": iid, "texto": "falha de projeto"})
    hid = int(h.split("[h")[1].split("]")[0])
    for site in ("https://a.com/x", "https://b.com/y"):
        tb.call("investigacao", {"acao": "evidencia", "investigacao_id": iid, "texto": "laudo citado", "fonte": "jornal",
                                 "url": site, "origem": "laudo oficial", "hipotese_id": hid, "posicao": "favor",
                                 "data": "2024-05-01"})
    av = tb.call("investigacao", {"acao": "avaliar", "investigacao_id": iid})
    assert "1 origem independente" in av or "mesma origem" in av.lower()
    with pytest.raises(ToolError):
        tb.call("investigacao", {"acao": "concluir", "investigacao_id": iid, "conclusao": "sim"})
    tb.call("investigacao", {"acao": "concluir", "investigacao_id": iid, "conclusao": "provavel",
                             "limitacoes": "so uma origem"})
    assert camp.cognicao.investigacao(iid)["estado"] == "concluida"


def test_aprender_experiencia_procedimento_e_correcao_tipada(camp):
    tb = _tb(camp)
    with pytest.raises(ToolError):
        tb.call("aprender", {"acao": "experiencia", "situacao": "x"})
    tb.call("aprender", {"acao": "experiencia", "situacao": "planilha com datas em texto", "estrategia": "converter antes",
                         "resultado": "funcionou", "licao": "converter datas primeiro"})
    out = tb.call("aprender", {"acao": "procedimento", "objetivo": "fechar o mes", "passos": ["exportar", "conciliar"],
                               "criterio": "saldo bate"})
    mid = int(out.split("[m")[1].split("]")[0])
    assert "nao executa nada" in out
    tb.call("aprender", {"acao": "resultado_procedimento", "memoria_id": mid, "sucesso": True})
    tb.call("aprender", {"acao": "resultado_procedimento", "memoria_id": mid, "sucesso": False, "observacao": "faltou extrato"})
    m = camp.memory.get(mid)
    assert m["dados"]["usos"] == 2 and m["dados"]["falhas"] == 1
    v2 = tb.call("aprender", {"acao": "procedimento", "memoria_id": mid, "objetivo": "fechar o mes",
                              "passos": ["baixar extrato", "exportar", "conciliar"]})
    assert "versao 2" in v2
    novo = camp.memory.search("fechar o mes", 4, kinds=("procedimento",))[0]
    assert novo["dados"]["usos"] == 2 and "historico" in v2
    busca = tb.call("aprender", {"acao": "buscar", "consulta": "datas planilha"})
    assert "experiencia" in busca and "converter" in busca
    r = camp.memory.add("prefere reunioes de manha", "usuario", user_id=tb.user_id)
    tb.call("corrigir_memoria", {"memoria_id": r["id"], "nova_informacao": "prefere reunioes a tarde",
                                 "tipo_correcao": "preferencia"})
    atual = camp.memory.search("reunioes", 4, kinds=("usuario",))[0]
    assert atual["dados"]["correcao"]["tipo"] == "preferencia" if isinstance(atual["dados"].get("correcao"), dict) \
        else atual["dados"]["correcao"] == "preferencia"


def test_consolidacao_arquiva_e_nunca_apaga(camp):
    a = camp.memory.add("o servidor de testes do laboratorio fica na sala 3 do predio central", "fato")["id"]
    b = camp.memory.add("o servidor de testes do laboratorio fica na sala 3 do predio central novo", "fato")
    assert b["status"] == "novo"
    total0 = camp.memory.db.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
    rel = consolidar(camp, aplicar=False)
    assert rel["duplicatas"]
    assert {r[0] for r in camp.memory.db.execute("SELECT status FROM memories")} == {"ativa"}    # relatorio nao muda nada
    consolidar(camp, aplicar=True)
    st = {r[0] for r in camp.memory.db.execute("SELECT status FROM memories WHERE id IN (?,?)", (a, b["id"]))}
    assert st == {"ativa", "arquivada"}
    assert camp.memory.db.execute("SELECT COUNT(*) FROM memories").fetchone()[0] == total0     # nada apagado
    assert camp.memory.db.execute("SELECT COUNT(*) FROM consolidacoes").fetchone()[0] >= 1


def test_esforco_adaptativo_amplia_e_restaura(camp):
    conv = camp.db.create_conversation()["id"]
    camp.participantes.add(conv, "morgana")
    r0 = camp.backend.reasoning
    camp.send(conv, "aprofunde este problema", _collect()[1])
    assert camp.backend.reasoning == r0                        # restaurado ao fim do turno
    msgs = camp.db.messages(conv)
    meta = [m for m in msgs if m["role"] == "assistant"][-1].get("meta") or {}
    assert meta.get("aprofundado") is True
    tb = camp.toolbox(conv)
    tb.passos_extras = 0
    assert "+16" in tb.call("aprofundar", {"motivo": "x"}) and "ja esta" in tb.call("aprofundar", {"motivo": "x"})
    camp.backend.reasoning = r0


def test_autoconhecimento_e_diagnostico_vem_do_sistema(camp):
    tb = _tb(camp)
    a = autoconhecimento(camp, tb)
    assert a["internet_nesta_conversa"] is False and "pesquisar_web" in " ".join(a["indisponiveis"])
    assert a["memorias_ativas"] == {} and "projetos" in str(a["estruturas"])
    d = diagnostico(camp)
    assert isinstance(d, dict)
    txt = tb.call("autoconhecimento", {})
    assert "pesquisar_web" in txt or "internet" in txt.lower()


def test_busca_literal_e_conceito(camp, tmp_path):
    f = tmp_path / "fala.txt"
    f.write_text("O capitao disse: o mar nao perdoa os distraidos. Depois foi dormir.\n\nOutro paragrafo sobre o porto.",
                 encoding="utf-8")
    camp.import_file(f, "fala.txt")
    assert camp.store.search("mar nao perdoa", modo="literal")
    assert not camp.store.search("perdoa o mar", modo="literal")
    assert camp.store.search("porto", modo="conceito")          # sem embeddings: cai no hibrido/lexico


def test_ingestao_html_epub_json(tmp_path):
    import json
    import zipfile
    from campanario_nucleo.conhecimento.ingest import parse_file
    h = tmp_path / "p.html"
    h.write_text("<html><head><title>Relatorio</title><script>alert('x')</script></head><body><nav>menu</nav>"
                 "<h1>Vendas</h1><p>O total subiu.</p><table><tr><th>Mes</th><th>Valor</th></tr>"
                 "<tr><td>jan</td><td>10</td></tr><tr><td>fev</td><td>12</td></tr></table></body></html>", encoding="utf-8")
    d = parse_file(h)
    txt = "\n".join(b.text for b in d.blocks)
    assert d.stats["titulo"] == "Relatorio" and "alert" not in txt and "menu" not in txt and "O total subiu" in txt
    tab = [b for b in d.blocks if b.kind == "table"][0]
    assert list(tab.table.columns) == ["Mes", "Valor"] and len(tab.table) == 2 and tab.section == "Vendas"
    e = tmp_path / "l.epub"
    with zipfile.ZipFile(e, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="OEBPS/c.opf"/></rootfiles></container>')
        z.writestr("OEBPS/c.opf", '<package><manifest><item id="a" href="2.xhtml"/><item id="b" href="1.xhtml"/></manifest>'
                                   '<spine><itemref idref="b"/><itemref idref="a"/></spine></package>')
        z.writestr("OEBPS/1.xhtml", "<html><body><h1>Capitulo Um</h1><p>Era uma vez um farol.</p></body></html>")
        z.writestr("OEBPS/2.xhtml", "<html><body><h1>Capitulo Dois</h1><p>O farol apagou.</p></body></html>")
    d = parse_file(e)
    assert [b.page for b in d.blocks] == [1, 2] and "farol" in d.blocks[0].text and d.blocks[1].section == "Capitulo Dois"
    j = tmp_path / "d.json"
    j.write_text(json.dumps({"empresa": {"nome": "Acme", "fundada": 1990},
                             "funcionarios": [{"nome": "Ana", "cargo": "dev"}, {"nome": "Rui", "cargo": "ops"}]}),
                 encoding="utf-8")
    d = parse_file(j)
    txt = "\n".join(b.text for b in d.blocks)
    assert "empresa.nome: Acme" in txt and "fundada: 1990" in txt
    t = [b for b in d.blocks if b.kind == "table"][0]
    assert t.title == "funcionarios" and len(t.table) == 2


def test_apagar_documento_leva_relacoes_derivadas_e_rotina_de_consolidacao(camp, tmp_path):
    f = tmp_path / "n.txt"
    f.write_text("Ana e irma de Bia.", encoding="utf-8")
    did = camp.import_file(f, "n.txt")["doc_id"]
    camp.cognicao.relacionar("Ana", "irma de", "Bia", "extraida", f"doc:{did}")
    camp.delete_document(did)
    assert not camp.cognicao.relacoes_de("Ana")
    r = camp.rotinas.criar({"nome": "Revisao", "gatilhos": [{"tipo": "manual"}],
                            "acoes": [{"tipo": "consolidacao"}, {"tipo": "planos"}]})
    passos = [camp.rotinas._acao(a, r, None) for a in r["acoes"]]
    assert all(p["ok"] for p in passos), passos
    assert "Nenhum plano" in passos[1]["saida"]


def test_rotas_da_central_cognitiva_e_aprovacao_pela_pessoa(camp):
    from fastapi.testclient import TestClient
    from campanario_nucleo.web import API_VERSION, create_app
    assert API_VERSION >= 16
    cl = TestClient(create_app(camp))
    tb = _tb(camp)
    tb.call("planos", {"acao": "criar", "titulo": "Viagem", "objetivo": "ir a Lisboa", "etapas": ["passagem", "hotel"]})
    d = cl.get("/api/cognicao").json()
    assert d["catalogo"]["competencias"] and d["contagens"] and "indisponiveis" in d["autoconhecimento"]
    pl = cl.get("/api/planos").json()["planos"][0]
    assert pl["estado"] == "sugerido" and len(pl["etapas"]) == 2
    r = cl.put(f"/api/planos/{pl['id']}", json={"estado": "aprovado", "materializar": True}).json()
    assert r["estado"] == "aprovado" and r["aprovado_por"] == "usuario" and r["tarefas_criadas"] == 2
    assert cl.put(f"/api/planos/{pl['id']}", json={"estado": "voando"}).status_code == 400
    tb.call("projetos", {"acao": "criar", "nome": "Casa"})
    pj = cl.get("/api/projetos").json()["projetos"][0]
    assert cl.put(f"/api/projetos/{pj['id']}", json={"estado": "pausado"}).json()["estado"] == "pausado"
    assert "Casa" in cl.get(f"/api/projetos/{pj['id']}").json()["resumo"]
    assert cl.post("/api/cognicao/consolidar", json={"aplicar": False}).status_code == 200
    assert cl.get("/api/investigacoes").json() == {"investigacoes": []}
