"""M17 — motor de turno v4 (testes deterministicos e SIMULADOS).

Estes testes provam o PROCEDIMENTO que o sistema garante (busca conduzida pelo sistema, ferramentas por estrategia,
verificacao, selecao de habitantes, modo neutro, memoria "a confirmar", estado estruturado), com um modelo roteirizado.
Nao provam competencia: a qualidade das respostas so e medida com o modelo real (brainlab\\M17_LABORATORIO.bat).
"""
from __future__ import annotations

import json

import pytest

from campanario_nucleo.config import Settings
from campanario_nucleo.llm import Reply, ToolCall
from campanario_nucleo.service import Campanario, SemInterlocutor
from campanario_nucleo.v4 import estruturado, verificacao
from campanario_nucleo.v4.habitantes import mencoes, selecionar
from campanario_nucleo.v4.memoria import filtrar_estado, render_estado
from campanario_nucleo.v4.recuperacao import Recuperador


class Roteiro:
    """Backend roteirizado: `estruturadas` responde chamadas com `formato`; `respostas` responde o laco."""

    def __init__(self):
        self.estruturadas: list = []
        self.respostas: list = []
        self.chamadas: list[dict] = []
        self.reasoning = "medio"

    def chat(self, messages, tools=None, on_delta=None, cancel=None, formato=None):
        self.chamadas.append({"messages": [dict(m) for m in messages], "tools": tools, "formato": formato})
        if formato is not None:
            item = self.estruturadas.pop(0) if self.estruturadas else {}
            return Reply(content=item if isinstance(item, str) else json.dumps(item))
        item = self.respostas.pop(0) if self.respostas else "ok"
        if isinstance(item, list):
            return Reply(tool_calls=[ToolCall(f"c{i}", n, a) for i, (n, a) in enumerate(item)])
        return Reply(content=item, tokens_in=100, tokens_out=10)

    def assistant_message(self, reply):
        m = {"role": "assistant", "content": reply.content}
        if reply.tool_calls:
            m["tool_calls"] = [{"function": {"name": c.name, "arguments": c.arguments}} for c in reply.tool_calls]
        return m

    def tool_message(self, call, result):
        return {"role": "tool", "content": result, "tool_name": call.name}

    def ping(self):
        return None


def _comp(estrategias=("conversa",), consultas=(), destinatarios=(), debate=False, pergunta=""):
    return {"pergunta_autonoma": pergunta, "estrategias": list(estrategias), "consultas": list(consultas),
            "documentos": [], "destinatarios": list(destinatarios), "somente": False, "debate": debate}


@pytest.fixture()
def v4(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rot = Roteiro()
    c = Campanario(tmp_path / "dados", backend_factory=lambda s: rot)
    c.update_settings({"embed_model": "off", "pdf_engine": "pdfplumber", "motor": "v4", "auto_titles": False,
                       "reflexao": False, "memoria_automatica": False})
    c.rotinas.candidatas_conversa = lambda: []
    yield c, rot
    c.close()


def _regulamento(tmp_path, camp) -> int:
    p = tmp_path / "regulamento.md"
    p.write_text("# Regulamento da biblioteca\n\n## Atrasos\n\nCada dia de atraso na devolucao gera dois dias sem poder "
                 "retirar livros. Leitores com 65 anos ou mais ficam isentos ate 10 dias de atraso.\n\n## Horario\n\n"
                 "A biblioteca abre das 8h as 18h de segunda a sexta.\n", encoding="utf-8")
    return camp.import_file(p, p.name)["doc_id"]


def _conv(camp, *agentes):
    conv = camp.db.create_conversation()
    for a in agentes:
        camp.participantes.add(conv["id"], a)
    return conv["id"]


def _sistema_e_ultima(chamada):
    msgs = chamada["messages"]
    return msgs[0]["content"], msgs[-1]["content"]


# ------------------------------------------------------------------ busca conduzida pelo sistema
def test_evidencia_entra_mesmo_quando_a_compreensao_diz_conversa(v4, tmp_path):
    camp, rot = v4
    did = _regulamento(tmp_path, camp)
    cid = _conv(camp, "morgana")
    rot.estruturadas = [_comp(["conversa"], pergunta="Quantos dias sem retirar livros gera cada dia de atraso?")]
    rot.respostas = [f"Dois dias por dia de atraso [d{did}:c1]."]
    out = camp.send(cid, "Quantos dias sem retirar livros gera cada dia de atraso?", lambda *a: None)
    laco = [c for c in rot.chamadas if c["formato"] is None]
    assert len(laco) == 1                                   # nenhuma correcao: a resposta cita a evidencia
    _, ultima = _sistema_e_ultima(laco[0])
    assert "evidencia recuperada pelo sistema" in ultima and "dois dias sem poder" in ultima
    v = out["meta"]["v4"]
    assert "documento" in v["compreensao"]["estrategias"] and v["compreensao"]["sinais"]   # a sondagem pegou
    assert v["evidencia"]["ids"] and v["verificacao"]["status"] == "ok"
    nomes = {t["function"]["name"] for t in laco[0]["tools"]}
    assert "buscar_documentos" in nomes and "executar_codigo" not in nomes and "autoconhecimento" not in nomes
    assert out["author"] == "agente:morgana"


def test_compreensao_invalida_tem_caminho_deterministico(v4, tmp_path):
    camp, rot = v4
    _regulamento(tmp_path, camp)
    cid = _conv(camp, "morgana")
    rot.estruturadas = ["isto nao e json"]
    rot.respostas = ["Nao encontrei."]
    out = camp.send(cid, "Qual o horario de funcionamento da biblioteca durante a semana?", lambda *a: None)
    c = out["meta"]["v4"]["compreensao"]
    assert c["valida"] is False and "documento" in c["estrategias"]     # sondagem lexical decidiu


def test_conversa_sem_biblioteca_nao_busca_e_oferece_poucas_ferramentas(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana")
    rot.estruturadas = [_comp(["conversa"], pergunta="Oi, tudo bem?")]
    rot.respostas = ["Tudo bem!"]
    out = camp.send(cid, "Oi, tudo bem?", lambda *a: None)
    laco = [c for c in rot.chamadas if c["formato"] is None][0]
    assert "evidencia" not in laco["messages"][-1]["content"]
    assert len(laco["tools"]) <= 5
    assert out["meta"]["v4"]["evidencia"]["ids"] == []


def test_evidencia_vazia_e_dita_ao_modelo(v4, tmp_path):
    camp, rot = v4
    _regulamento(tmp_path, camp)
    cid = _conv(camp, "morgana")
    rot.estruturadas = [_comp(["documento"], consultas=["xilografia japonesa"], pergunta="xilografia japonesa")]
    rot.respostas = ["Nao encontrei nada sobre isso nos documentos."]
    out = camp.send(cid, "O que o regulamento diz sobre xilografia japonesa?", lambda *a: None)
    v = out["meta"]["v4"]
    probs = [p["tipo"] for p in v["verificacao"]["problemas"]]
    assert "evidencia_vazia" in probs or v["evidencia"]["ids"]   # BM25 pode achar 'regulamento'; o contrato e o aviso


# ------------------------------------------------------------------ verificacao e correcao unica
def test_numero_sem_origem_gera_uma_correcao_conferida(v4, tmp_path):
    camp, rot = v4
    did = _regulamento(tmp_path, camp)
    cid = _conv(camp, "morgana")
    rot.estruturadas = [_comp(["documento"], pergunta="isencao de idosos")]
    # o numero sem origem esta numa frase SEM citacao: so a conferencia do v4 o pega (o laco revisa so citacoes)
    rot.respostas = [f"Idosos ficam isentos [d{did}:c1].\nA isencao vale ate 30 dias.",
                     f"Idosos ficam isentos ate 10 dias de atraso [d{did}:c1]."]
    out = camp.send(cid, "Ate quantos dias de atraso vale a isencao dos idosos?", lambda *a: None)
    cor = out["meta"]["v4"]["correcao"]
    assert cor["adotada"] is True and "numero_sem_origem" in cor["problemas_antes"]
    assert "10 dias" in out["content"] and out["meta"]["v4"]["verificacao"]["status"] == "ok"
    laco = [c for c in rot.chamadas if c["formato"] is None]
    assert len(laco) == 2 and "30" in laco[1]["messages"][-1]["content"]     # o retorno diz qual numero


def test_correcao_pior_nao_substitui(v4, tmp_path):
    camp, rot = v4
    did = _regulamento(tmp_path, camp)
    cid = _conv(camp, "morgana")
    rot.estruturadas = [_comp(["documento"], pergunta="isencao")]
    rot.respostas = [f"Idosos ficam isentos [d{did}:c1].\nVale ate 30 dias.", "Vale ate 30 ou 45 dias, sem fonte."]
    out = camp.send(cid, "Ate quantos dias vale a isencao?", lambda *a: None)
    assert out["meta"]["v4"]["correcao"]["adotada"] is False and "Vale ate 30 dias." in out["content"]


def test_revisao_do_laco_nao_ganha_segunda_correcao(v4, tmp_path):
    """O laco ja faz UMA revisao quando a citacao nao sustenta a frase; o v4 nao soma outra (sem ciclos)."""
    camp, rot = v4
    did = _regulamento(tmp_path, camp)
    cid = _conv(camp, "morgana")
    rot.estruturadas = [_comp(["documento"], pergunta="isencao")]
    rot.respostas = [f"A isencao vale ate 30 dias [d{did}:c1].", f"Vale ate 99 dias [d{did}:c1]."]
    out = camp.send(cid, "Ate quantos dias vale a isencao?", lambda *a: None)
    assert out["meta"]["v4"]["correcao"] is None
    assert len([c for c in rot.chamadas if c["formato"] is None]) == 2


def test_numeros_sem_origem_unitario():
    assert verificacao.numeros_sem_origem("Sao 24 dias e 1.250 reais [d1:c3].", "o total de 1250 reais") == ["24"]
    assert verificacao.numeros_sem_origem("O valor e 12,5.", "media 12.5") == []
    assert verificacao.numeros(" [d12:c34] 7 itens") == []      # ids e numeros de um digito nao contam


# ------------------------------------------------------------------ habitantes
def test_morgana_responde_por_padrao_e_uma_vez(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana", "todd")
    rot.estruturadas = [_comp(["conversa"], pergunta="Como voces estao?")]
    rot.respostas = ["Estou bem."]
    out = camp.send(cid, "Como voces estao?", lambda *a: None)
    assert out["author"] == "agente:morgana"
    assert [m["author"] for m in camp.db.messages(cid)].count("agente:todd") == 0
    assert len([c for c in rot.chamadas if c["formato"] is None]) == 1       # nenhuma fala extra


def test_todd_quando_chamado_pelo_nome_ou_mencao(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana", "todd")
    rot.estruturadas = [_comp(["conversa"], destinatarios=["Todd"], pergunta="Todd, o que acha?")]
    rot.respostas = ["Acho otimo."]
    assert camp.send(cid, "Todd, o que acha?", lambda *a: None)["author"] == "agente:todd"
    rot.estruturadas = [_comp(["conversa"], pergunta="e agora?")]
    rot.respostas = ["Agora sim."]
    assert camp.send(cid, "@todd e agora?", lambda *a: None)["author"] == "agente:todd"


def test_debate_so_quando_pedido_e_com_limite(v4):
    camp, rot = v4
    camp.update_settings({"debate_falas": 4})
    cid = _conv(camp, "morgana", "todd")
    rot.estruturadas = [_comp(["conversa"], debate=True, pergunta="Debatam: cafe ou cha?")]
    rot.respostas = ["Cafe.", "Cha.", "Cafe, porque...", "Cha, porque..."]
    out = camp.send(cid, "Debatam: cafe ou cha?", lambda *a: None)
    autores = [m["author"] for m in camp.db.messages(cid) if m["role"] == "assistant"]
    assert autores == ["agente:morgana", "agente:todd", "agente:morgana", "agente:todd"]
    assert len(out["falas"]) == 4


def test_modo_neutro_sem_habitantes(v4):
    camp, rot = v4
    for p in camp.personas.list():
        camp.personas.delete(p["slug"])
    cid = camp.db.create_conversation()["id"]
    assert camp.interlocutor(cid)["ok"] is True
    rot.estruturadas = [_comp(["conversa"], pergunta="Que horas sao?")]
    rot.respostas = ["Sao 10h."]
    out = camp.send(cid, "Que horas sao?", lambda *a: None)
    assert out["author"] == "sistema" and out["meta"]["neutro"] is True
    sistema, _ = _sistema_e_ultima([c for c in rot.chamadas if c["formato"] is None][0])
    assert "Sem habitante" in sistema


def test_todos_silenciados_continua_sem_resposta(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana")
    camp.participantes.mute(cid, "morgana", True)
    with pytest.raises(SemInterlocutor):
        camp.send(cid, "oi", lambda *a: None)


def test_selecao_unitaria():
    ativos = [{"agente": "morgana", "nome": "Morgana", "iniciativa": 60},
              {"agente": "todd", "nome": "Todd", "iniciativa": 35}]
    assert mencoes("oi @Todd tudo bem", ativos) == ["todd"]
    s = selecionar("oi", ativos, para=None, destinatarios=[], debate=False, padrao="morgana")
    assert s.falantes == ["morgana"] and s.motivo == "respondente padrao"
    s = selecionar("oi", ativos, para=None, destinatarios=["todd", "morgana"], debate=False, padrao="morgana")
    assert s.falantes == ["todd", "morgana"] and not s.debate
    s = selecionar("oi", [ativos[1]], para=None, destinatarios=[], debate=False, padrao="morgana")
    assert s.falantes == ["todd"]
    assert selecionar("oi", [], para=None, destinatarios=[], debate=False, padrao="morgana").neutro


# ------------------------------------------------------------------ memoria
def test_extracao_so_grava_com_citacao_literal_e_fica_a_confirmar(v4):
    camp, rot = v4
    uid = camp.usuarios.create("Ana")["id"]
    conv = camp.db.create_conversation(user_id=uid)
    rot.estruturadas = [{"memorias": [
        {"texto": "A pessoa prefere respostas curtas", "tipo": "usuario", "citacao": "prefiro respostas curtas"},
        {"texto": "A pessoa mora em Recife", "tipo": "usuario", "citacao": "moro em Recife"}]}]
    novas = camp.motor_v4.memoria.extrair(conv, "Oi! Eu prefiro respostas curtas, ta?", rot)
    assert [n["texto"] for n in novas] == ["A pessoa prefere respostas curtas"]   # a 2a nao tem citacao literal
    m = camp.memory.get(novas[0]["id"])
    assert m["author"] == "extraido"
    from campanario_nucleo.memoria import Escopo
    bloco, _ = camp.memory.context_block("respostas", escopo=Escopo(uid, ""))
    assert "respostas curtas" not in bloco                    # nao confirmada: nao entra sozinha no prompt


def test_estado_estruturado_rebaixa_fato_sem_leitura():
    d = filtrar_estado({"fatos_com_fonte": [{"texto": "Atraso gera 2 dias", "ids": ["d1:c1"]},
                                            {"texto": "Multa de 5 reais", "ids": ["d1:c9"]}],
                        "hipoteses": [], "afirmado_pela_pessoa": ["a pessoa disse que a multa e 3 reais"]},
                       lidos={"d1:c1"})
    assert [f["texto"] for f in d["fatos_com_fonte"]] == ["Atraso gera 2 dias"]
    assert any("Multa de 5 reais" in h for h in d["hipoteses"])
    txt = render_estado(d)
    assert "Afirmado pela pessoa (nao verificado)" in txt and "[d1:c1]" in txt


# ------------------------------------------------------------------ infraestrutura
def test_estruturado_recupera_json_e_coage_tipos():
    class B:
        def chat(self, messages, cancel=None):        # sem `formato`: cai para a chamada simples
            return Reply(content='```json\n{"estrategias": ["documento", "voar"], "debate": "sim"}\n```')
    from campanario_nucleo.v4.compreensao import SCHEMA
    d, info = estruturado.chamar(B(), "s", "u", SCHEMA)
    assert info["ok"] and d["estrategias"] == ["documento"] and d["debate"] is True and d["consultas"] == []


def test_recuperador_funde_consultas_e_respeita_orcamento(v4, tmp_path):
    camp, _ = v4
    _regulamento(tmp_path, camp)
    rec = Recuperador(camp.store)
    ev = rec.buscar(["dias de atraso", "horario de funcionamento"], orcamento_tokens=4000)
    textos = " ".join(h.text for h in ev.hits)
    assert "atraso" in textos and "18h" in textos
    assert rec.buscar(["dias de atraso"], orcamento_tokens=10).hits == []
    assert rec.sondagem("cada dia de atraso na devolucao") >= 0.6


def test_motor_padrao_e_v4_e_v3_continua_disponivel(monkeypatch):
    monkeypatch.delenv("CAMPANARIO_MOTOR", raising=False)
    assert Settings().motor == "v4"
    assert Settings(motor="v3").normalized().motor == "v3"
    assert Settings(motor="x").normalized().motor == "v4"


def test_turno_registrado_em_v4_turnos(v4):
    camp, rot = v4
    cid = _conv(camp, "morgana")
    rot.estruturadas = [_comp(["conversa"], pergunta="oi")]
    rot.respostas = ["oi!"]
    out = camp.send(cid, "oi", lambda *a: None)
    r = camp.db.db.execute("SELECT dados FROM v4_turnos WHERE msg_id=?", (out["id"],)).fetchone()
    assert r and json.loads(r["dados"])["habitantes"]["falantes"] == ["morgana"]


# ------------------------------------------------------------------ E2: estado documental, metadados, formulas
def test_estado_documental_e_metadados_no_cabecalho(v4, tmp_path):
    camp, rot = v4
    did = _regulamento(tmp_path, camp)
    st = camp.estado_documental(did)
    assert st["trechos"] > 0
    camp.store.set_metadados(did, versao="2.1", autoridade="diretoria", data="2026-01-10")
    meta = camp.store.document(did)["meta"]
    assert meta["versao"] == "2.1" and meta["autoridade"] == "diretoria"
    cid = _conv(camp, "morgana")
    cab = camp.toolbox(cid).call("buscar_documentos", {"consulta": "atraso devolucao"})
    assert "2.1" in cab and "diretoria" in cab
    with pytest.raises(ValueError):
        camp.store.set_metadados(did, inventado="x")
    with pytest.raises(KeyError):
        camp.estado_documental(99999)


def test_planilha_avisa_formula_sem_valor_calculado(v4, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    camp, _ = v4
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Vendas"
    ws.append(["mes", "valor"])
    ws.append(["jan", 10])
    ws.append(["fev", 20])
    ws["B4"] = "=SUM(B2:B3)"           # openpyxl nao calcula: o arquivo fica sem valor em cache
    p = tmp_path / "vendas.xlsx"
    wb.save(p)
    did = camp.import_file(p, p.name)["doc_id"]
    doc = camp.store.document(did)
    txt = json.dumps(doc, ensure_ascii=False, default=str)
    assert "formula" in txt and "B4" in txt


# ------------------------------------------------------------------ E3: execucao de planos
def _plano(camp, etapas):
    p = camp.cognicao.criar_plano("Revisar regulamento", "conferir as regras de atraso", etapas, autor="morgana")
    return p["id"]


def test_plano_so_executa_aprovado_e_conclui_com_evidencia(v4, tmp_path):
    camp, rot = v4
    did = _regulamento(tmp_path, camp)
    cid = _conv(camp, "morgana")
    plid = _plano(camp, [{"titulo": "Ler a regra de atraso"}, {"titulo": "Resumir a isencao", "depende": [1]}])
    with pytest.raises(ValueError):
        camp.executar_plano(plid, cid)                 # sugerido: so a pessoa aprova
    camp.cognicao.mudar_plano(plid, "aprovado", "usuario")
    rot.estruturadas = [_comp(["documento"], ["atraso"]), _comp(["documento"], ["isentos"])]
    rot.respostas = [f"Cada dia de atraso na devolucao gera dois dias sem poder retirar livros [d{did}:c1].",
                     f"Leitores com 65 anos ou mais ficam isentos [d{did}:c1]."]
    out = camp.executar_plano(plid, cid, max_etapas=5)
    estados = [e["estado"] for e in camp.cognicao.etapas(plid)]
    assert estados == ["concluida", "concluida"]
    assert all(e["evidencia"].startswith("resposta #") for e in camp.cognicao.etapas(plid))
    assert out["plano"]["estado"] == "concluido"
    msgs = camp.db.messages(cid)
    origem = [m for m in msgs if m["role"] == "user"]
    assert origem and all(m["author"] == "sistema" for m in origem)   # nunca como se fosse a pessoa


def test_plano_para_em_etapa_com_conferencia_pendente(v4, tmp_path):
    camp, rot = v4
    _regulamento(tmp_path, camp)
    cid = _conv(camp, "morgana")
    plid = _plano(camp, ["Calcular a multa", "Comunicar"])
    camp.cognicao.mudar_plano(plid, "aprovado", "usuario")
    rot.estruturadas = [_comp(["documento"], ["atraso"])]
    rot.respostas = ["A multa total e\n\n4827 reais.", "A multa total e\n\n4827 reais."]   # numero sem origem
    out = camp.executar_plano(plid, cid, max_etapas=5)
    e1, e2 = camp.cognicao.etapas(plid)
    assert e1["estado"] == "bloqueada" and "numero" in e1["evidencia"]
    assert e2["estado"] == "pendente" and out["plano"]["estado"] == "em_execucao"


# ------------------------------------------------------------------ E4: backup, verificacao, ensaio, restauracao
def test_backup_ensaio_e_restauracao_sem_perda(v4, tmp_path):
    from campanario_nucleo.v4 import migracao
    camp, rot = v4
    _regulamento(tmp_path, camp)
    cid = _conv(camp, "morgana")
    rot.estruturadas = [_comp(["conversa"], pergunta="oi")]
    rot.respostas = ["oi!"]
    camp.send(cid, "oi", lambda *a: None)
    antes = migracao.contagens(camp.root / "campanario.sqlite3")
    b1 = migracao.backup(camp.root, tmp_path / "bk", "teste")
    b2 = migracao.backup(camp.root, tmp_path / "bk", "teste")
    assert b1 != b2 and b1.exists() and b2.exists()                    # nunca sobrescreve
    v = migracao.verificar(b1)
    assert v["ok"] and "campanario.sqlite3" in v["itens"]
    m = json.loads((b1 / "MANIFESTO.json").read_text(encoding="utf-8"))
    assert m["itens"]["campanario.sqlite3"]["tabelas"]["messages"] == antes["messages"]
    ens = migracao.migrar_em_copia(camp.root)
    assert ens["ok"] and not ens["perdas"]
    camp.close()
    destino = tmp_path / "restaurado"
    destino.mkdir()
    (destino / "marca.txt").write_text("conteudo anterior", encoding="utf-8")
    r = migracao.restaurar(b1, destino)
    assert migracao.contagens(destino / "campanario.sqlite3")["messages"] == antes["messages"]
    assert (destino / "marca.txt").exists()                            # o que o backup nao cobre volta
    assert r["anterior_preservado"] and (tmp_path / r["anterior_preservado"].split("/")[-1]).exists()
    (b1 / "campanario.sqlite3").write_bytes(b"corrompido")
    assert not migracao.verificar(b1)["ok"]
    with pytest.raises(ValueError):
        migracao.restaurar(b1, tmp_path / "outro")


def test_rotas_v4(v4, tmp_path):
    from fastapi.testclient import TestClient
    from campanario_nucleo.web import API_VERSION, create_app
    camp, rot = v4
    assert API_VERSION >= 18
    did = _regulamento(tmp_path, camp)
    cl = TestClient(create_app(camp))
    assert cl.get(f"/api/documentos/{did}/estado").status_code == 200
    r = cl.put(f"/api/documentos/{did}/metadados", json={"versao": "3"})
    assert r.status_code == 200 and camp.store.document(did)["meta"]["versao"] == "3"
    assert cl.get("/api/documentos/9999/estado").status_code == 404
    cid = _conv(camp, "morgana")
    rot.estruturadas = [_comp(["conversa"], pergunta="oi")]
    rot.respostas = ["oi!"]
    out = camp.send(cid, "oi", lambda *a: None)
    t = cl.get(f"/api/v4/turnos/{out['id']}")
    assert t.status_code == 200 and t.json()["dados"]["habitantes"]["falantes"] == ["morgana"]
    plid = _plano(camp, ["x"])
    assert cl.post(f"/api/planos/{plid}/executar", json={"conv_id": cid}).status_code == 400


def test_turn_start_abre_cada_fala_inclusive_no_modo_neutro(v4):
    camp, rot = v4
    eventos = []
    cid = _conv(camp)                                   # sem habitantes
    rot.estruturadas = [_comp(["conversa"], pergunta="oi")]
    rot.respostas = ["oi"]
    out = camp.send(cid, "oi", lambda k, d: eventos.append((k, d)))
    ts = [d for k, d in eventos if k == "turn_start"]
    assert len(ts) == 1 and ts[0]["neutro"] and ts[0]["agente"] == "" and ts[0]["de"] == 1
    assert out["author"] == "sistema"
    eventos.clear()
    cid2 = _conv(camp, "morgana")
    rot.estruturadas = [_comp(["conversa"], pergunta="oi")]
    rot.respostas = ["oi"]
    camp.send(cid2, "oi", lambda k, d: eventos.append((k, d)))
    ts = [d for k, d in eventos if k == "turn_start"]
    assert [t["agente"] for t in ts] == ["morgana"] and not ts[0]["neutro"]
