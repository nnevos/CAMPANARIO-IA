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
