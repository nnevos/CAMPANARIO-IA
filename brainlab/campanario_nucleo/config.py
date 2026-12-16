"""Configuracao do Campanario. Precedencia (cada camada sobrescreve a anterior):

1. padroes deste arquivo;
2. `config.yaml` na raiz do repositorio (versionado: modelos, roteamento, contextos) — ou `CAMPANARIO_CONFIG`;
3. `configuracoes.json` na pasta de dados (o que a pessoa ajusta pela interface);
4. variaveis de ambiente `CAMPANARIO_<CAMPO>`.

Arquitetura hibrida: o perfil "especialista" (`model`) cuida de documentos, evidencia, dados e tarefas; o perfil
"rapido" (`model_rapido`) faz a compreensao estruturada (que tambem decide a rota), a conversa simples e as chamadas
auxiliares (titulos, coordenacao, memoria, reflexao). Ver `Settings.perfil`."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path

DEFAULT_MODEL = "qwen3.5:9b"
DEFAULT_MODEL_RAPIDO = "qwen3:4b-instruct"   # "qwen3:4b" e a variante thinking: ignora think=false
CONFIG_YAML = Path(__file__).resolve().parents[2] / "config.yaml"

# config.yaml (aninhado, legivel) -> campos de Settings (planos)
_YAML_CAMPOS = {
    ("modelos", "especialista", "nome"): "model",
    ("modelos", "especialista", "num_ctx"): "num_ctx",
    ("modelos", "especialista", "raciocinio"): "reasoning",
    ("modelos", "especialista", "keep_alive"): "keep_alive",
    ("modelos", "rapido", "nome"): "model_rapido",
    ("modelos", "rapido", "num_ctx"): "num_ctx_rapido",
    ("modelos", "rapido", "keep_alive"): "keep_alive_rapido",
    ("modelos", "rapido", "temperatura"): "temperatura_rapido",
    ("modelos", "conversa", "nome"): "model_conversa",
    ("modelos", "conversa", "temperatura"): "temperatura_conversa",
    ("modelos", "embeddings", "nome"): "embed_model",
    ("roteamento",): "roteamento",
    ("interface", "transmitir_rascunho"): "transmitir_rascunho",
    ("servidor", "backend"): "backend",
    ("servidor", "url"): "url",
}


def carregar_yaml(path: Path | None = None) -> dict:
    """Le o config.yaml e devolve {campo_de_Settings: valor}. Arquivo ausente ou invalido = {} (padroes)."""
    p = Path(os.environ.get("CAMPANARIO_CONFIG", "").strip() or (path or CONFIG_YAML))
    if not p.is_file():
        return {}
    try:
        import yaml
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 - configuracao quebrada nunca impede o app de abrir
        return {}
    out = {}
    for chave, campo in _YAML_CAMPOS.items():
        v = raw
        for k in chave:
            v = v.get(k) if isinstance(v, dict) else None
        if v is not None:
            out[campo] = str(v) if campo.startswith("keep_alive") else v
    return out


def data_dir() -> Path:
    d = Path(os.environ.get("CAMPANARIO_DATA_DIR", "").strip() or "./campanario_dados").resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class Settings:
    backend: str = "ollama"                 # ollama | openai (llama.cpp, LM Studio, vLLM)
    url: str = ""                           # vazio = padrao do backend
    model: str = DEFAULT_MODEL              # perfil especialista
    num_ctx: int = 16384                    # janela do especialista (o Ollama trunca em silencio); cabe em 16 GB
    keep_alive: str = "10m"                 # quanto tempo o especialista fica carregado apos usar
    # Perfil rapido (roteador + conversa + auxiliares). roteamento=False = tudo no especialista (comportamento antigo)
    model_rapido: str = DEFAULT_MODEL_RAPIDO
    num_ctx_rapido: int = 8192
    keep_alive_rapido: str = "30m"
    # Conversa no modelo pequeno: 0.4 tirou quase todos os ganchos inventados num "oii" (padrao do qwen3: 0.7).
    temperatura_rapido: float | None = 0.4
    # rc5: quem ESCREVE a resposta da rota de conversa (a compreensao continua no rapido). Vazio = o proprio rapido.
    # A/B real (10/12): o 4b inventava ceu/clima em ~10/12 saudacoes; o 9b sem raciocinio, em nenhuma.
    model_conversa: str = ""
    temperatura_conversa: float | None = None   # None = temperatura_rapido
    roteamento: bool = True
    # Rota do especialista: False = a resposta aparece uma vez, ja conferida (sem rascunho que some na revisao de
    # citacoes); o raciocinio, as ferramentas e o status continuam visiveis durante o trabalho.
    transmitir_rascunho: bool = False
    reasoning: str = "medio"                # baixo | medio | alto | desligado (o gpt-oss nao desliga)
    temperature: float | None = None        # None = padrao do modelo (o gpt-oss recomenda 1.0, ja no Modelfile)
    max_steps: int = 24                     # chamadas ao modelo por resposta (protecao contra laco infinito)
    user_instructions: str = ""             # preferencias do usuario (tom, formato); nao e persona
    embed_model: str = "bge-m3"             # nome | auto (um modelo *embed* instalado) | off
    pdf_engine: str = "auto"                # auto | docling | pdfplumber
    # Internet (opcional, sessao 10). Desligada por padrao: cada conversa liga/desliga pelo botao no chat.
    internet_default: bool = False          # novas conversas comecam com internet ligada?
    search_provider: str = "duckduckgo"     # duckduckgo (ddgs, sem chave) | searxng (instancia propria) | google
    # google: Custom Search JSON API com a chave da pessoa (CAMPANARIO_GOOGLE_API_KEY e CAMPANARIO_GOOGLE_CSE_ID so no
    # .env, nunca aqui). Limite local de consultas por dia (100 = cota gratis): o Campanario nao gera cobranca sozinho.
    google_limite_dia: int = 100
    searxng_url: str = ""
    search_region: str = "br-pt"
    fontes_rss: list = field(default_factory=list)  # sessao 15: feeds RSS/Atom escolhidos pela pessoa (noticias)
    local_clima: str = ""                   # sessao 15: cidade padrao para o clima (rotinas e perguntas sem local)
    web_allow_private: bool = False         # so para testes: permite acessar enderecos locais
    auto_titles: bool = True                # titulos das conversas gerados pelo modelo, em segundo plano
    vision_model: str = "auto"              # percepcao: auto (modelo instalado com capacidade de visao) | off | nome
    stt_model: str = "auto"                 # fala: auto (GPU: large-v3-turbo; CPU: small) | tiny/base/small/medium/turbo
    stt_device: str = "auto"                # fala: auto | cuda | cpu (falha de CUDA cai para CPU sozinha)
    coletivo_falas: int = 3                 # grupo: falas de agentes por mensagem da pessoa (sem pedido de debate)
    coletivo_discussao: int = 8             # grupo: limite quando a pessoa pede que os agentes debatam
    fuso: str = ""                          # sessao 15: fuso IANA (ex. America/Sao_Paulo); vazio = fuso local do sistema
    coletivo_seguranca: int = 6             # sessao 15: teto de seguranca de falas encadeadas (anti-ciclo), nao uma cota
    reflexao: bool = True                   # agentes refletem sobre conversas reais e guardam o que formaram
    stt_beam: int = 5                       # fala: feixe da transcricao (1 = mais rapido, 5 = mais preciso)
    # M17 (V4): motor de turno. v4 = o sistema conduz o procedimento (compreensao estruturada, busca pelo sistema,
    # verificacao); v3 = laco livre + coordenador (mantido para comparacao e reversao).
    motor: str = "v4"
    respondente_padrao: str = "morgana"     # V4: quem responde quando ninguem e chamado (se for integrante ativo)
    debate_falas: int = 4                   # V4: falas de um debate pedido pela pessoa
    memoria_automatica: bool = True         # V4: propor memorias da pessoa (a confirmar) depois da resposta
    aprendizado: bool = True                # M16.11: aprender instrucoes/correcoes da pessoa por atividade e recuperar
    # M17: Cerebro Executor. executor_pastas = pastas extras onde ele atua sem aprovacao (alem da pasta de trabalho e
    # das pastas pessoais); executor_nivel_livre = maior nivel sem aprovacao (0 leitura, 1 criacao, 2 modificacao e
    # midia); 3 e 4 sempre pedem aprovacao da pessoa.
    executor: bool = True
    executor_pastas: list = field(default_factory=list)
    executor_nivel_livre: int = 2
    estudo_automatico: bool = True          # V4: pedido de visao geral inicia o estudo do documento em segundo plano
    backup_v4: bool = True                  # V4: backup consistente dos bancos antes da primeira escrita da V4
    # rc7 (experimental, autorizado em 11/12): conferencia semantica por modelo, so registra (nao corrige). Desligada.
    conferencia_semantica: bool = False

    @classmethod
    def load(cls, path: Path, yaml_path: Path | None = None) -> Settings:
        known = {f.name for f in fields(cls)}
        valores = {k: v for k, v in carregar_yaml(yaml_path).items() if k in known}
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                valores.update({k: v for k, v in raw.items() if k in known})
            except (ValueError, TypeError):
                pass
        try:
            s = cls(**valores)
        except TypeError:
            s = cls()
        for f in fields(cls):                # variaveis de ambiente CAMPANARIO_<CAMPO> tem prioridade
            env = os.environ.get(f"CAMPANARIO_{f.name.upper()}")
            if env:
                cur = getattr(s, f.name)
                setattr(s, f.name, type(cur)(env) if cur is not None and not isinstance(cur, bool) else env)
        return s.normalized()

    def normalized(self) -> Settings:
        self.num_ctx = max(4096, min(int(self.num_ctx or 16384), 262144))
        self.num_ctx_rapido = max(2048, min(int(self.num_ctx_rapido or 8192), 262144))
        self.model_rapido = str(self.model_rapido or "").strip()
        self.keep_alive, self.keep_alive_rapido = str(self.keep_alive or "10m"), str(self.keep_alive_rapido or "30m")
        for nome in ("roteamento", "transmitir_rascunho"):
            v = getattr(self, nome)
            if not isinstance(v, bool):
                setattr(self, nome, str(v).lower() in ("1", "true", "sim", "on"))
        self.max_steps = max(2, min(int(self.max_steps or 24), 60))
        if self.reasoning not in ("baixo", "medio", "alto", "desligado"):
            self.reasoning = "medio"
        if self.motor not in ("v3", "v4"):
            self.motor = "v4"
        self.debate_falas = max(2, min(int(self.debate_falas or 4), 10))
        if self.backend not in ("ollama", "openai"):
            self.backend = "ollama"
        if self.search_provider not in ("duckduckgo", "searxng", "google"):
            self.search_provider = "duckduckgo"
        self.google_limite_dia = max(1, min(int(self.google_limite_dia or 100), 10000))
        for name in ("internet_default", "web_allow_private", "auto_titles", "conferencia_semantica", "aprendizado",
                     "memoria_automatica", "executor"):
            v = getattr(self, name)
            setattr(self, name, v if isinstance(v, bool) else str(v).lower() in ("1", "true", "sim", "on"))
        self.executor_nivel_livre = max(0, min(2, int(self.executor_nivel_livre if self.executor_nivel_livre is not None
                                                       else 2)))
        if isinstance(self.executor_pastas, str):
            self.executor_pastas = [x.strip() for x in self.executor_pastas.split(";") if x.strip()]
        self.executor_pastas = [str(x) for x in (self.executor_pastas or [])][:30]
        if isinstance(self.fontes_rss, str):
            self.fontes_rss = [u.strip() for u in self.fontes_rss.replace(",", "\n").splitlines() if u.strip()]
        self.fontes_rss = [str(u).strip() for u in (self.fontes_rss or []) if str(u).strip().startswith(("http://", "https://"))][:30]
        self.fuso = str(self.fuso or "").strip()
        if self.temperature in ("", None):
            self.temperature = None
        else:
            self.temperature = max(0.0, min(float(self.temperature), 2.0))
        self.model_conversa = str(self.model_conversa or "").strip()
        if self.temperatura_conversa in ("", None):
            self.temperatura_conversa = None
        else:
            self.temperatura_conversa = max(0.0, min(float(self.temperatura_conversa), 2.0))
        if self.temperatura_rapido in ("", None):
            self.temperatura_rapido = None
        else:
            self.temperatura_rapido = max(0.0, min(float(self.temperatura_rapido), 2.0))
        return self

    def perfil(self, nome: str) -> Settings:
        """Copia das configuracoes para um perfil de modelo.

        - "especialista": o proprio `model`, com o raciocinio configurado;
        - "rapido": `model_rapido`, sem raciocinio (think=false), contexto curto. Com `roteamento` desligado ou sem
          modelo rapido, devolve o especialista com raciocinio baixo (o comportamento anterior das auxiliares).
        """
        if nome == "conversa":
            # resposta da rota de conversa: sem raciocinio. Sem modelo proprio = o perfil rapido de antes. Mesmo modelo
            # do especialista = mesma janela e keep_alive (num_ctx diferente faria o Ollama recarregar o modelo a cada
            # troca de rota) e a mesma vez na GPU (Service.trava).
            if not self.roteamento or not self.model_conversa or self.model_conversa == self.model_rapido:
                return self.perfil("rapido")
            temp = self.temperatura_conversa if self.temperatura_conversa is not None else self.temperatura_rapido
            mesmo = self.model_conversa == self.model
            return replace(self, model=self.model_conversa, reasoning="desligado",
                           num_ctx=self.num_ctx if mesmo else self.num_ctx_rapido,
                           keep_alive=self.keep_alive if mesmo else self.keep_alive_rapido,
                           temperature=temp if temp is not None else self.temperature)
        if nome == "rapido":
            if not self.roteamento or not self.model_rapido:
                return replace(self, reasoning="baixo")
            return replace(self, model=self.model_rapido, num_ctx=self.num_ctx_rapido,
                           keep_alive=self.keep_alive_rapido, reasoning="desligado",
                           temperature=self.temperatura_rapido if self.temperatura_rapido is not None else self.temperature)
        return replace(self)

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

    def update(self, values: dict) -> Settings:
        known = {f.name for f in fields(self)}
        for k, v in values.items():
            if k in known:
                setattr(self, k, v)
        return self.normalized()


def modelos_necessarios(s: Settings) -> list[str]:
    """Modelos do Ollama que a configuracao atual usa (rapido, especialista, embeddings), sem repeticao."""
    nomes = [s.model_rapido if s.roteamento else "", s.model, s.model_conversa if s.roteamento else "",
             "" if s.embed_model in ("off", "auto") else s.embed_model]
    return list(dict.fromkeys(n for n in nomes if n))


if __name__ == "__main__":   # usado pelo START.bat: um modelo por linha
    print("\n".join(modelos_necessarios(Settings.load(data_dir() / "configuracoes.json"))))
