"""Configuracao do Campanario: pasta de dados (variavel de ambiente) + preferencias editaveis pela interface
(gravadas em `configuracoes.json` dentro da pasta de dados). Tudo local."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

DEFAULT_MODEL = "gpt-oss:20b"


def data_dir() -> Path:
    d = Path(os.environ.get("CAMPANARIO_DATA_DIR", "").strip() or "./campanario_dados").resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class Settings:
    backend: str = "ollama"                 # ollama | openai (llama.cpp, LM Studio, vLLM)
    url: str = ""                           # vazio = padrao do backend
    model: str = DEFAULT_MODEL
    num_ctx: int = 32768                    # janela de contexto enviada ao servidor (o Ollama trunca em silencio)
    reasoning: str = "medio"                # baixo | medio | alto | desligado (o gpt-oss nao desliga)
    temperature: float | None = None        # None = padrao do modelo (o gpt-oss recomenda 1.0, ja no Modelfile)
    max_steps: int = 24                     # chamadas ao modelo por resposta (protecao contra laco infinito)
    user_instructions: str = ""             # preferencias do usuario (tom, formato); nao e persona
    embed_model: str = "auto"               # auto (usa um modelo *embed* instalado, se houver) | off | nome
    pdf_engine: str = "auto"                # auto | docling | pdfplumber
    # Internet (opcional, sessao 10). Desligada por padrao: cada conversa liga/desliga pelo botao no chat.
    internet_default: bool = False          # novas conversas comecam com internet ligada?
    search_provider: str = "duckduckgo"     # duckduckgo (ddgs, sem chave) | searxng (instancia propria)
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
    estudo_automatico: bool = True          # V4: pedido de visao geral inicia o estudo do documento em segundo plano
    backup_v4: bool = True                  # V4: backup consistente dos bancos antes da primeira escrita da V4

    @classmethod
    def load(cls, path: Path) -> Settings:
        s = cls()
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                known = {f.name for f in fields(cls)}
                s = cls(**{k: v for k, v in raw.items() if k in known})
            except (ValueError, TypeError):
                pass
        for f in fields(cls):                # variaveis de ambiente CAMPANARIO_<CAMPO> tem prioridade
            env = os.environ.get(f"CAMPANARIO_{f.name.upper()}")
            if env:
                cur = getattr(s, f.name)
                setattr(s, f.name, type(cur)(env) if cur is not None and not isinstance(cur, bool) else env)
        return s.normalized()

    def normalized(self) -> Settings:
        self.num_ctx = max(4096, min(int(self.num_ctx or 32768), 262144))
        self.max_steps = max(2, min(int(self.max_steps or 24), 60))
        if self.reasoning not in ("baixo", "medio", "alto", "desligado"):
            self.reasoning = "medio"
        if self.motor not in ("v3", "v4"):
            self.motor = "v4"
        self.debate_falas = max(2, min(int(self.debate_falas or 4), 10))
        if self.backend not in ("ollama", "openai"):
            self.backend = "ollama"
        if self.search_provider not in ("duckduckgo", "searxng"):
            self.search_provider = "duckduckgo"
        for name in ("internet_default", "web_allow_private", "auto_titles"):
            v = getattr(self, name)
            setattr(self, name, v if isinstance(v, bool) else str(v).lower() in ("1", "true", "sim", "on"))
        if isinstance(self.fontes_rss, str):
            self.fontes_rss = [u.strip() for u in self.fontes_rss.replace(",", "\n").splitlines() if u.strip()]
        self.fontes_rss = [str(u).strip() for u in (self.fontes_rss or []) if str(u).strip().startswith(("http://", "https://"))][:30]
        self.fuso = str(self.fuso or "").strip()
        if self.temperature in ("", None):
            self.temperature = None
        else:
            self.temperature = max(0.0, min(float(self.temperature), 2.0))
        return self

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

    def update(self, values: dict) -> Settings:
        known = {f.name for f in fields(self)}
        for k, v in values.items():
            if k in known:
                setattr(self, k, v)
        return self.normalized()
