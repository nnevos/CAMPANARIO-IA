# Dependências identificadas do Campanário (16/12/2026, versão 4.0.0-rc13)

Este levantamento vem do que o Campanário usa de fato no computador de referência: o ambiente `brainlab\.venv`, o
`config.yaml`, o `START.bat`, o `campanario_nucleo.dependencias` e os modelos do Ollama. Não foi deduzido só da
documentação.

## Computador de referência

| Item | Valor |
|---|---|
| Sistema | Windows 11 Home 22621, 64 bits |
| CPU | AMD Ryzen 5 8600G (com Radeon 760M) |
| GPU | NVIDIA RTX 5060 Ti, 16 GB |
| RAM | 15,1 GB |
| Disco | SSD NVMe de 1 TB |

## Ferramentas do sistema

| Ferramenta | Versão testada | Por que | Perfil | Como o instalador obtém |
|---|---|---|---|---|
| Git | 2.53.0 | clonar e atualizar o repositório | todos | winget `Git.Git` |
| uv | 0.12.5 | Python, ambiente e pacotes (o `START.bat` usa `uv pip`) | todos | winget `astral-sh.uv`, ou o script oficial da versão 0.12.5 |
| Python | 3.12.10 | `requires-python >=3.11,<3.14`; testado em 3.12 | todos | `uv python install 3.12.10` (não depende de um Python do sistema) |
| Ollama | 0.40.22 | todos os modelos locais (conversa, compreensão, visão, embeddings) | todos | winget `Ollama.Ollama`, ou o `OllamaSetup.exe` oficial |
| Node.js | 24.21 (LTS) | só para conferir o JavaScript da interface (`node --check`) | desenvolvimento, completo | winget `OpenJS.NodeJS.LTS` |
| Driver NVIDIA | o do sistema | GPU para o Ollama e o whisper | — | não é instalado (o Windows Update ou a NVIDIA instalam) |

## Python

O ambiente fica em `brainlab\.venv`, com o pacote `brainlab` instalado em modo editável. O produto
(`src\campanario`) roda pelo `PYTHONPATH`, como faz o `START.bat`.

| Grupo | Pacotes principais | Perfil |
|---|---|---|
| base | smolagents, httpx, pydantic, pandas, openpyxl, python-docx, matplotlib, reportlab, pypdf, cryptography, pdfplumber, fastapi, python-multipart, trafilatura, ddgs, uvicorn[standard], pydantic-settings, sqlalchemy, alembic, platformdirs, psutil, websockets | todos |
| `dev` | pytest, pytest-asyncio | desenvolvimento, completo |
| `docling` | docling (traz torch 2.15 e transformers; baixa modelos na primeira leitura) | desenvolvimento, completo |
| `voz` | faster-whisper 1.2.1 (ctranslate2 4.9.1), piper-tts 1.8.0 (onnxruntime 1.32) | completo |
| `gpu` | nvidia-cublas-cu12 12.9.2.10, nvidia-cudnn-cu12 9.29.0.40 | completo, com NVIDIA |
| `desktop` | pywebview | não instalado: opcional, também não está no ambiente de referência |

As versões exatas dos 158 pacotes estão em `restricoes.txt`, tirado do ambiente que passou nos testes. O instalador
usa esse arquivo como restrição (`-c`): só entram os pacotes do perfil, nessas versões.

O `pyproject.toml` e o `uv.lock` da raiz são do pacote antigo do produto e não são usados pelo ambiente atual.

## Modelos de IA (Ollama)

| Modelo | Tamanho | Papel | Categoria |
|---|---|---|---|
| `qwen3:4b-instruct` | 2,5 GB | perfil rápido: compreensão, conversa simples, títulos, rotinas | obrigatório |
| `qwen3.5:9b` | 6,6 GB | especialista (documentos, tarefas, conversa) e visão | obrigatório |
| `bge-m3` | 1,2 GB | embeddings da busca | obrigatório |
| `qwen2.5vl:7b` | 6,0 GB | visão auxiliar (só se o principal não enxergar; o `qwen3.5:9b` já enxerga) | opcional |
| `gpt-oss:20b` | 13 GB | cenário antigo dos testes, reversão | opcional |
| `qwen3.5:27b` | 17 GB | não cabe em 16 GB de VRAM | opcional |
| `embeddinggemma` | 0,6 GB | embeddings alternativos | opcional |

Os obrigatórios são exatamente os que `python -m campanario_nucleo.config` lista (o mesmo comando do `START.bat`).
O instalador confere também essa lista: um modelo novo no `config.yaml` é baixado mesmo que falte no manifesto.

Variáveis do Ollama (usuário): `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_NUM_PARALLEL=1`,
`OLLAMA_MAX_LOADED_MODELS=3`.

## Voz (perfil completo; baixada de huggingface.co na primeira vez)

- Reconhecimento: faster-whisper `large-v3-turbo` com NVIDIA, `small` sem ela. Fica no cache do Hugging Face.
- Síntese: vozes Piper pt-BR `faber`, `cadu` e `jeff` (`.onnx`, ~60 MB cada) em `vozes\` na raiz do repositório,
  que o Git ignora.
- Fora do perfil completo, o instalador grava `CAMPANARIO_PREPARAR_VOZ=0` em `brainlab\brainlab.env`. Assim o
  `START.bat` não baixa a voz (~3 GB com CUDA e o modelo de fala) a cada abertura.

## Dados criados ou lidos (nunca no GitHub)

| Local | Conteúdo |
|---|---|
| `brainlab\campanario_dados\` | núcleo: `campanario.sqlite3`, `conhecimento\knowledge.sqlite3`, documentos, arquivos e configurações. Outra pasta: `CAMPANARIO_NUCLEO_DADOS` |
| `%LOCALAPPDATA%\Campanario\` | produto: trava de instância, `campanario.db` legado, credencial de voz do host. Outra pasta: `CAMPANARIO_DATA_DIR` |
| `%USERPROFILE%\.campanario\` | preferências de voz |
| `%USERPROFILE%\.ollama\` | modelos (~10 GB nos obrigatórios) |
| `.env` (raiz) e `brainlab\brainlab.env` | caminhos e segredos opcionais; o `.env` é ignorado pelo Git |

## Opcionais não instalados pelo instalador

| Item | Situação |
|---|---|
| Wikipédia offline (Kiwix + `.zim`, vários GB) | configurada pelo `.env`; legado e opcional |
| Chave da Brave Search | comentada no `.env` de referência; o `ddgs` funciona sem chave |
| pywebview (janela nativa) | o padrão abre no navegador |
| Modelos do Docling | baixados sozinhos na primeira leitura com o Docling |

Nada exige serviço pago nem API externa. Com as ferramentas, os pacotes e os modelos instalados, tudo funciona
offline. A internet do Campanário é opcional e é ligada por conversa.
