# Relatório do teste do instalador (16/12/2026)

Testado no computador de referência: Windows 11 Home 22621, RTX 5060 Ti 16 GB, 15,1 GB de RAM. O teste rodou num
**ambiente isolado**, e a instalação atual não foi tocada: depois do teste, as variáveis, os dados, o Ollama real e
os atalhos continuavam iguais.

## Como foi isolado

| Componente | Isolamento |
|---|---|
| Python 3.12.10 | `UV_PYTHON_INSTALL_DIR` numa pasta vazia: baixado de novo pelo uv. `UV_PYTHON_PREFERENCE=only-managed` impede usar o Python do sistema |
| Pacotes Python | `UV_CACHE_DIR` vazio: os ~160 pacotes foram baixados de novo do PyPI |
| Modelo de fala e vozes | `HF_HOME` vazio. As vozes Piper vão para `vozes\` do clone, que o Git ignora; vieram do Hugging Face |
| Ollama | segundo servidor (`OLLAMA_HOST=127.0.0.1:11435`) com `OLLAMA_MODELS` vazio. Os modelos obrigatórios foram baixados de verdade (9,6 GB no disco). O Campanário usou esse servidor (`CAMPANARIO_URL`) |
| Dados | pasta de dados do núcleo dentro do clone, e a do produto (`CAMPANARIO_DATA_DIR`) numa pasta temporária |
| Variáveis, atalhos e estado | escopo do processo e pastas temporárias |
| Repositório | **clonado pelo instalador** de um repositório local, que é o ramo publicado no GitHub mais as correções desta etapa num commit descartável, só na pasta temporária. O clone direto do GitHub (819d437) foi feito à parte e tem `instalador/` e `INSTALAR_CAMPANARIO.bat` |

## O que foi comprovado

| Etapa | Resultado | Evidência |
|---|---|---|
| Instalação das ferramentas | **parcial** | Git 2.53, uv 0.12.5, Ollama 0.40.22 e Node 24.21 já existiam e foram detectados. **O uv pelo script oficial** (caminho alternativo) foi instalado do zero numa pasta isolada e respondeu `uv 0.12.5`. As versões fixadas existem no winget (`Ollama.Ollama 0.40.22`, `astral-sh.uv 0.12.5`). O instalador alternativo do Ollama 0.40.22 existe no GitHub (HTTP 200, 2,0 GB) |
| Python | ok | 3.12.10 baixado para a pasta isolada. O `pyvenv.cfg` do ambiente aponta para ela |
| Clonagem do repositório | ok | `git clone --branch refactor/arquitetura-hibrida` pelo instalador. Clone direto do GitHub conferido |
| Ambiente e dependências | ok | essencial: 83 pacotes; completo: mais 77 (docling, torch, faster-whisper, piper, CUDA), nas versões de `restricoes.txt` |
| Configuração do Ollama | ok | o registro do servidor isolado mostra `OLLAMA_FLASH_ATTENTION:true`, `OLLAMA_KV_CACHE_TYPE:q8_0`, `OLLAMA_NUM_PARALLEL:1` e `OLLAMA_MAX_LOADED_MODELS:3` |
| Modelos obrigatórios | ok | `qwen3:4b-instruct`, `qwen3.5:9b` e `bge-m3` baixados e conferidos camada por camada (tamanho). Nenhum modelo opcional foi baixado |
| Bancos iniciais | ok | `campanario.sqlite3` (35 tabelas) e `conhecimento/knowledge.sqlite3` (21), com `PRAGMA quick_check` ok |
| Inicialização do Campanário | ok | pela verificação do instalador (`/api/whoami` → API 21), pelo `iniciar` direto e **pelo `CAMPANARIO.bat` → `START.bat`**, o caminho do atalho. No perfil essencial, o `START.bat` não tentou preparar a voz nem reinstalar pacotes |
| Morgana e Todd | ok, com **modelo real** | `/api/personas`: os dois habilitados. Conversa real: Morgana se apresentou (19 s, primeira carga dos modelos). Todd respondeu "É 391." a "quanto é 17 vezes 23" (certo, 4 s). Ambos `autor agente:<slug>`, status ok |
| Voz (completo) | ok | as 3 vozes Piper (60 MB cada) e o `large-v3-turbo` (1,6 GB) baixados. O Piper sintetizou uma frase, e o motor do Campanário (`fala.MotorFala`) a transcreveu **na GPU (cuda, float16)** palavra por palavra |
| Repetição (idempotência) | ok | a 2ª execução sobre a mesma instalação só conferiu e pulou |
| Reinstalação offline | ok | `-Offline` (uv sem rede, Hugging Face offline, nenhum download de modelo): 23 s, terminou com a verificação final |

Tempos com a conexão do teste:
- **essencial do zero:** 3 min 22 s, incluindo ~10 GB de modelos;
- **de essencial para completo:** 2 min 1 s;
- **offline:** 23 s.

## O que não foi testado, e por quê

| Etapa | Por quê |
|---|---|
| Instalar Git, Ollama e Node.js pelo winget, e o Ollama pelo `OllamaSetup.exe` | instalaria ou reinstalaria programas no Windows atual. O Windows 11 Home não tem Windows Sandbox nem Hyper-V para uma máquina limpa. Foram conferidos os ids e as versões no winget e a URL do instalador do Ollama |
| Ollama abrindo sozinho depois do primeiro login, com as variáveis | depende do instalador do Ollama e de reiniciar. As variáveis são gravadas no usuário antes de instalar o Ollama, mas o efeito no servidor da bandeja não foi observado |
| Destino fora do OneDrive | não há OneDrive configurado aqui. A regra (Documentos no OneDrive → `%USERPROFILE%\GitHub`) foi só lida no código |
| Perfil desenvolvimento isolado | é um subconjunto do completo, que foi testado |
| Máquina sem NVIDIA, ou com menos VRAM ou RAM | não disponível. Os avisos e o modelo de fala `small` na CPU foram só lidos no código |
| Clone direto do GitHub pelo instalador, com estas correções | as correções não estão no GitHub (sem commit, como pedido). O clone do ramo publicado foi conferido à parte |

**Conclusão:**
- **Comprovado com modelo real**, num ambiente isolado com Python, pacotes, modelos e voz baixados do zero: a
  partir das ferramentas instaladas, o instalador prepara o Campanário completo e Morgana e Todd conversam.
- **Não comprovado:** a instalação das próprias ferramentas pelo winget num Windows limpo.
- **Para valer no computador novo:** as correções desta etapa precisam ir para o GitHub, com commit e push
  autorizados.
