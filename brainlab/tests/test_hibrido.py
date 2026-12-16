"""Arquitetura hibrida (perfis rapido x especialista) — testes deterministicos e SIMULADOS.

Nada aqui mede qualidade ou latencia com modelo real: isso e o `brainlab\\M17_LABORATORIO.bat` com o Ollama.
"""
import json

import pytest

from campanario_nucleo.config import Settings, carregar_yaml
from campanario_nucleo.llm import OllamaBackend, _keep_alive, make_backend
from campanario_nucleo.service import Campanario

from test_m17_v4 import Roteiro, _comp, _conv, _regulamento

YAML = """
roteamento: true
modelos:
  rapido: {nome: rapido:1b, num_ctx: 6000, keep_alive: 30m}
  especialista: {nome: especialista:9b, num_ctx: 12000, raciocinio: alto, keep_alive: 10m}
  embeddings: {nome: bge-m3}
"""


@pytest.fixture()
def sem_env(monkeypatch):
    for k in ("CAMPANARIO_CONFIG", "CAMPANARIO_MODEL", "CAMPANARIO_NUM_CTX", "CAMPANARIO_ROTEAMENTO",
              "CAMPANARIO_EMBED_MODEL"):
        monkeypatch.delenv(k, raising=False)


def test_yaml_e_a_camada_base_e_a_interface_e_o_ambiente_sobrescrevem(tmp_path, monkeypatch, sem_env):
    y = tmp_path / "config.yaml"
    y.write_text(YAML, encoding="utf-8")
    assert carregar_yaml(y)["model_rapido"] == "rapido:1b"
    js = tmp_path / "configuracoes.json"
    js.write_text(json.dumps({"num_ctx": 20000}), encoding="utf-8")
    monkeypatch.setenv("CAMPANARIO_MODEL_RAPIDO", "env:2b")
    s = Settings.load(js, yaml_path=y)
    assert (s.model, s.reasoning, s.embed_model) == ("especialista:9b", "alto", "bge-m3")   # yaml
    assert s.num_ctx == 20000                                                                # interface
    assert s.model_rapido == "env:2b" and s.num_ctx_rapido == 6000                         # ambiente + yaml


def test_yaml_ausente_ou_invalido_nao_impede_abrir(tmp_path, sem_env):
    assert carregar_yaml(tmp_path / "nao_existe.yaml") == {}
    ruim = tmp_path / "ruim.yaml"
    ruim.write_text("modelos: [isto: nao: e: yaml", encoding="utf-8")
    assert carregar_yaml(ruim) == {}
    assert Settings.load(tmp_path / "x.json", yaml_path=ruim).model   # padroes


def test_perfil_rapido_sem_raciocinio_e_contexto_curto():
    s = Settings(model="esp", model_rapido="rap", num_ctx_rapido=8192, keep_alive_rapido="30m").normalized()
    r = s.perfil("rapido")
    assert (r.model, r.num_ctx, r.reasoning, r.keep_alive) == ("rap", 8192, "desligado", "30m")
    b = make_backend(r)
    assert isinstance(b, OllamaBackend) and b._think() is False and b.keep_alive == "30m"
    assert s.perfil("especialista").model == "esp" and s.model == "esp"      # copia: o original nao muda


def test_roteamento_desligado_volta_ao_modelo_unico():
    s = Settings(model="esp", model_rapido="rap", roteamento=False).normalized()
    r = s.perfil("rapido")
    assert r.model == "esp" and r.reasoning == "baixo"


def test_keep_alive_aceita_duracao_e_segundos():
    assert _keep_alive("10m") == "10m" and _keep_alive("-1") == -1 and _keep_alive(None) is None


@pytest.fixture()
def hibrido(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    backends: dict[str, Roteiro] = {}

    def factory(s):
        return backends.setdefault(s.model, Roteiro())

    c = Campanario(tmp_path / "dados", backend_factory=factory)
    c.update_settings({"embed_model": "off", "pdf_engine": "pdfplumber", "motor": "v4", "auto_titles": False,
                       "reflexao": False, "memoria_automatica": False, "roteamento": True,
                       "model": "especialista", "model_rapido": "rapido"})
    c.rotinas.candidatas_conversa = lambda: []
    rap, esp = factory(c.settings.perfil("rapido")), factory(c.settings)
    yield c, rap, esp
    c.close()


def test_conversa_fica_no_perfil_rapido(hibrido):
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    rap.estruturadas = [_comp(["conversa"], pergunta="oii")]
    rap.respostas = ["Oi! Como posso ajudar?"]
    out = camp.send(cid, "oii", lambda *a: None)
    assert out["content"] == "Oi! Como posso ajudar?"
    assert out["meta"]["v4"]["rota"] == "rapido" and out["meta"]["model"] == "rapido"
    assert esp.chamadas == []                                    # o especialista nem foi carregado


def test_documento_vai_ao_especialista_e_a_compreensao_fica_no_rapido(hibrido, tmp_path):
    camp, rap, esp = hibrido
    doc = _regulamento(tmp_path, camp)
    cid = _conv(camp, "morgana")
    rap.estruturadas = [_comp(["documento"], consultas=["atraso"], pergunta="Qual a regra de atraso?")]
    esp.respostas = [f"Dois dias sem retirar livros por dia de atraso [d{doc}:c1]."]
    out = camp.send(cid, "Qual a regra de atraso?", lambda *a: None)
    assert out["meta"]["v4"]["rota"] == "especialista" and out["meta"]["model"] == "especialista"
    assert [c for c in rap.chamadas if c["formato"] is not None]          # compreensao no rapido
    assert [c for c in esp.chamadas if c["formato"] is None]              # resposta no especialista


def test_compreensao_que_falhou_fica_no_especialista(hibrido):
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    rap.estruturadas = ["isto nao e json"]
    esp.respostas = ["Resposta conservadora."]
    out = camp.send(cid, "oii", lambda *a: None)
    assert out["meta"]["v4"]["rota"] == "especialista" and esp.chamadas


# ---- 4.0.0-rc3: travas por perfil, raciocinio "baixo", rascunho, revisao ancorada e persona ------------------------

def test_raciocinio_baixo_desliga_o_think_em_modelos_sem_nivel():
    assert OllamaBackend("qwen3.5:9b", "http://x", reasoning="baixo")._think() is False
    assert OllamaBackend("qwen3.5:9b", "http://x", reasoning="medio")._think() is True
    assert OllamaBackend("gpt-oss:20b", "http://x", reasoning="baixo")._think() == "low"   # gpt-oss tem esforco


def test_trava_por_perfil_so_separa_com_roteamento(hibrido):
    camp, _rap, _esp = hibrido
    assert camp.trava("rapido") is camp.trava_rapida and camp.trava("especialista") is camp.gpu_lock
    camp.update_settings({"roteamento": False})
    assert camp.trava("rapido") is camp.gpu_lock                 # modelo unico: uma geracao por vez


def test_conversa_nao_espera_o_especialista_ocupado(hibrido):
    """Estudo ou resposta documental longa segura a trava do especialista; a saudacao roda no rapido."""
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    rap.estruturadas = [_comp(["conversa"], pergunta="oii")]
    rap.respostas = ["Oi!"]
    eventos = []
    with camp.gpu_lock:                                          # especialista ocupado (ex.: estudo)
        out = camp.send(cid, "oii", lambda k, d: eventos.append((k, d)))
    assert out["content"] == "Oi!"
    assert not [d for k, d in eventos if k == "status" and "Aguardando" in str(d.get("text"))]


def test_sem_rascunho_segura_o_texto_e_mantem_o_resto():
    from campanario_nucleo.v4.motor import sem_rascunho
    vistos = []
    f = sem_rascunho(lambda k, d: vistos.append((k, d)))
    f("thinking", {"delta": "hmm"})
    f("text", {"delta": "Rascunho "})
    f("text", {"delta": "errado"})
    f("retry", {"reason": "citacoes"})
    f("text", {"delta": "Certo"})
    tipos = [k for k, _ in vistos]
    assert "text" not in tipos and tipos.count("status") == 3 and "thinking" in tipos and "retry" in tipos


def test_especialista_nao_transmite_rascunho_e_conversa_transmite(hibrido, tmp_path):
    camp, rap, esp = hibrido
    doc = _regulamento(tmp_path, camp)
    cid = _conv(camp, "morgana")

    def com_texto(backend):                                       # o Roteiro passa a transmitir o texto
        orig = backend.chat

        def chat(messages, tools=None, on_delta=None, cancel=None, formato=None):
            r = orig(messages, tools=tools, on_delta=on_delta, cancel=cancel, formato=formato)
            if formato is None and on_delta and r.content:
                on_delta("text", r.content)
            return r
        backend.chat = chat
    com_texto(rap), com_texto(esp)
    rap.estruturadas = [_comp(["documento"], consultas=["atraso"], pergunta="Qual a regra de atraso?"),
                        _comp(["conversa"], pergunta="valeu")]
    esp.respostas = [f"Dois dias por dia de atraso [d{doc}:c1]."]
    rap.respostas = ["De nada!"]
    ev1, ev2 = [], []
    camp.send(cid, "Qual a regra de atraso?", lambda k, d: ev1.append(k))
    camp.send(cid, "valeu", lambda k, d: ev2.append(k))
    assert "text" not in ev1 and "done" in ev1
    assert "text" in ev2


def test_revisao_cita_o_pedido_original_e_proibe_narrar():
    from campanario_nucleo.agent import _pedido_original, mensagem_de_revisao
    msgs = [{"role": "system", "content": "s"},
            {"role": "user", "content": "Resuma o capitulo 2\n\n<<evidencia recuperada pelo sistema>>\n[d1:c1] ..."}]
    pedido = _pedido_original(msgs, len(msgs))
    assert pedido == "Resuma o capitulo 2"
    msg = mensagem_de_revisao(["d1:c9"], [], pedido)
    assert "«Resuma o capitulo 2»" in msg and "revisado" in msg


def test_persona_compacta_sem_linhas_vazias_e_sem_texto_duplicado(hibrido):
    camp, _rap, _esp = hibrido
    fala = "Jeito de falar\n\nInformal e direta.\n\nHumor seco, sem bordoes."
    slug = camp.personas.create({"nome": "Teste", "valores": "Um.\n\n\nDois.\n\nTres.", "fala": fala,
                                 "inspiracao": fala + "\n\nInspiracao: uma detetive."})["slug"]
    bloco = camp.personas.prompt_block(slug)
    assert "Valores: Um.\nDois.\nTres." in bloco and "\n\n\n" not in bloco
    assert bloco.count("Humor seco") == 1 and "uma detetive" in bloco


def test_rota_de_conversa_abre_com_a_identidade(hibrido):
    camp, rap, _esp = hibrido
    cid = _conv(camp, "morgana")
    rap.estruturadas = [_comp(["conversa"], pergunta="oii")]
    rap.respostas = ["Oi!"]
    camp.send(cid, "oii", lambda *a: None)
    sistema = [c for c in rap.chamadas if c["formato"] is None][-1]["messages"][0]["content"]
    assert sistema.startswith("## Persona ativa") and "[d1:c4]" not in sistema   # sem regras de citacao


@pytest.mark.parametrize("comuns, rota", [(1, "rapido"), (3, "rapido"), (5, "especialista")])
def test_sondagem_so_muda_conversa_valida_com_termos_suficientes(hibrido, tmp_path, comuns, rota):
    """Saudacao reescrita ("Ola! Como vai?") casa 1-3 termos de um romance da biblioteca: fica conversa."""
    camp, rap, esp = hibrido
    _regulamento(tmp_path, camp)
    camp.motor_v4.rec.sondagem_termos = lambda texto, docs=None: (1.0, comuns)
    cid = _conv(camp, "morgana")
    rap.estruturadas = [_comp(["conversa"], pergunta="Ola! Como vai?")]
    rap.respostas = esp.respostas = ["Oi!"]
    out = camp.send(cid, "oiee", lambda *a: None)
    assert out["meta"]["v4"]["rota"] == rota


def test_rota_de_conversa_so_com_a_voz_e_regras_no_fim(hibrido):
    camp, rap, _esp = hibrido
    slug = camp.personas.create({"nome": "Vox", "resumo": "Analitica.", "fala": "Informal, ironia leve.",
                                 "interesses": "Jogos de logica.\nCyberpunk.", "identidade": "Pode iniciar conversas."})["slug"]
    cid = _conv(camp, slug)
    rap.estruturadas = [_comp(["conversa"], pergunta="oii")]
    rap.respostas = ["Oi!"]
    camp.send(cid, "oii", lambda *a: None)
    sistema = [c for c in rap.chamadas if c["formato"] is None][-1]["messages"][0]["content"]
    assert "Informal, ironia leve." in sistema and "Jogos de logica" not in sistema and "iniciar conversas" not in sistema
    from campanario_nucleo.prompts import prompt   # rc7: a ultima frase mudou; o que importa e a ordem
    assert sistema.rstrip().endswith(prompt("sistema_conversa").rstrip())        # regras da conversa por ultimo
    assert "Jogos de logica" in camp.personas.prompt_block(slug)                # especialista: bloco completo


def test_temperatura_do_perfil_rapido():
    s = Settings(model="esp", model_rapido="rap", roteamento=True, temperatura_rapido="0.4").normalized()
    assert s.perfil("rapido").temperature == 0.4 and s.perfil("especialista").temperature is None
