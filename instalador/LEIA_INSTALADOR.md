# Instalador do Campanário (Windows 10/11, 64 bits)

Prepara um Windows recém-instalado até o Campanário abrir: ferramentas, repositório, ambiente Python, banco inicial,
modelos de IA, voz e atalhos. Os dados pessoais não fazem parte da instalação: eles são trazidos depois, por um
mecanismo separado (seção 5).

## 1. Num computador novo

1. Baixe só o arquivo `INSTALAR_CAMPANARIO.bat` do repositório no GitHub (botão "Raw" → salvar).
2. Dê dois cliques nele. Ele baixa `instalador/instalar.ps1`, pergunta o perfil e faz o resto.
   - Também funciona pelo PowerShell:
     ```powershell
     Invoke-WebRequest -UseBasicParsing https://raw.githubusercontent.com/nnevos/CAMPANARIO-IA/refactor/arquitetura-hibrida/instalador/instalar.ps1 -OutFile $env:TEMP\instalar_campanario.ps1; powershell -ExecutionPolicy Bypass -File $env:TEMP\instalar_campanario.ps1
     ```
3. O repositório é clonado em `Documentos\GitHub\CAMPANARIO-IA`; outro lugar: `-Destino D:\Campanario`.

Com o repositório já clonado, rode `INSTALAR_CAMPANARIO.bat` da própria pasta: instala ou repara ali mesmo.

O Windows pode pedir confirmação (UAC) ao instalar Git, Node.js ou Ollama pelo winget. O instalador não precisa ser
aberto como administrador.

## 2. Perfis

| Perfil | Para quê | Python (extras) | Ferramentas | Modelos | Voz |
|---|---|---|---|---|---|
| `essencial` | usar o Campanário | base | Git, uv + Python 3.12.10, Ollama | obrigatórios (~10,3 GB) | não (o `START.bat` prepara depois, se usada) |
| `desenvolvimento` | usar e desenvolver | `dev`, `docling` | + Node.js | obrigatórios | não |
| `completo` | tudo | `dev`, `docling`, `voz` (+ `gpu` com NVIDIA) | + Node.js | obrigatórios + recomendados que cabem na VRAM | sim |

Sem `-Perfil`, o instalador pergunta. Com `-Sim`, nada é perguntado: o padrão é `essencial` e nenhum modelo opcional.

## 3. O que cada etapa faz (todas podem ser repetidas)

| Etapa | Faz | Se já estiver pronto |
|---|---|---|
| sistema | Windows, CPU, RAM, GPU, VRAM, espaço livre; para se faltar espaço | — |
| ferramentas | Git, uv 0.12.5, Python 3.12.10 (pelo uv), Ollama 0.40.22, Node.js LTS. Pelo winget; sem winget, scripts oficiais do uv e do Ollama | mantém a versão instalada (não atualiza) |
| repositório | `git clone --branch refactor/arquitetura-hibrida` | não sobrescreve; `-Atualizar` faz `git pull --ff-only`, e só sem alterações locais |
| ambiente | `brainlab\.venv` + `uv pip install -e brainlab[extras] -c instalador\restricoes.txt` (versões testadas) | o uv só confere |
| configuração | variáveis do Ollama (`OLLAMA_FLASH_ATTENTION`, `KV_CACHE_TYPE`, `NUM_PARALLEL`, `MAX_LOADED_MODELS`) no usuário e a pasta de dados | não muda o que já está igual |
| banco | o próprio Campanário cria as tabelas e os habitantes padrão; confere a integridade dos dois SQLite | só abre e confere |
| modelos | lê `manifesto_modelos.json` e o `config.yaml`, baixa só o que falta (o Ollama retoma o download e confere o SHA-256), confere cada camada no disco | pula os presentes; `-VerificarHashModelos` recalcula o SHA-256 |
| voz | `campanario_nucleo.dependencias`: faster-whisper, Piper, CUDA com NVIDIA, modelo de fala e vozes pt-BR | pula |
| atalhos | "Campanário" na Área de Trabalho e no Menu Iniciar (com "importar backup") | recria |
| verificação | importa os pacotes do perfil, confere os modelos e abre o Campanário numa porta própria (`/api/whoami`) | — |

Progresso e erros aparecem como `[ok]`, `[..]`, `[aviso]` e `[erro]`. Se uma etapa falhar, a instalação para,
diz o que fazer e grava tudo em `%LOCALAPPDATA%\CampanarioInstalador\instalacao_<data>.log`. O estado das etapas
fica em `estado.json` na mesma pasta. Rodar de novo retoma de onde parou.

## 4. Parâmetros

| Parâmetro | Uso |
|---|---|
| `-Perfil essencial\|desenvolvimento\|completo` | perfil |
| `-Destino <pasta>` | onde fica o repositório |
| `-Repositorio <url>` `-Ramo <ramo>` | outra origem (padrão: GitHub, `refactor/arquitetura-hibrida`) |
| `-ModelosExtras "gpt-oss:20b,qwen2.5vl:7b"` | modelos além do perfil (sem isso e sem `-Sim`, o instalador oferece a lista) |
| `-SemModelos` | não baixa modelos (ex.: para copiar a pasta `.ollama` de um backup) |
| `-VerificarHashModelos` | recalcula o SHA-256 de cada camada dos modelos |
| `-DadosNucleo <pasta>` | pasta de dados fora do repositório (grava `CAMPANARIO_NUCLEO_DADOS`) |
| `-Atualizar` | `git pull --ff-only`, se não houver alterações locais |
| `-SemAtalhos`, `-PastaAtalhos <pasta>` | atalhos |
| `-EscopoVariaveis Processo` | não grava variáveis no usuário (testes) |
| `-CodigoLocal <pasta>` `-DadosProduto <pasta>` `-PastaEstado <pasta>` `-PortaVerificacao <n>` | teste isolado (seção 7) |
| `-IgnorarEspaco`, `-Sim` | sem parar por espaço; sem perguntas |

## 5. Dados pessoais (separado do instalador)

- **No computador antigo:** `instalador\EXPORTAR_BACKUP.bat E:\BACKUPS`, de preferência num disco externo. Gera
  `campanario_backup_<data>\` com:
  - os bancos, numa cópia consistente pela API de backup do SQLite;
  - documentos, anexos e arquivos das conversas;
  - `.env`, `brainlab.env` e a configuração de voz;
  - as variáveis `CAMPANARIO_*` e `OLLAMA_*`;
  - os dados do produto antigo;
  - `MANIFESTO.json` (SHA-256 de cada arquivo) e `SEGREDOS.txt`, que lista quais arquivos têm credenciais, sem os
    valores.
- **No computador novo, depois do instalador:** feche o Campanário e rode o atalho "Campanário - importar backup" ou
  `instalador\IMPORTAR_BACKUP.bat <pasta do backup>`. A importação:
  1. confere o backup inteiro antes;
  2. guarda os dados atuais como `campanario_dados.antes_importacao_<data>` (nada é apagado);
  3. nunca sobrescreve um `.env` existente;
  4. avisa os caminhos do `.env` que não existem no computador novo.
- `python instalador\backup_pessoal.py verificar <pasta>` só confere um backup.
- **Modelos:** o backup pessoal não leva os modelos, que o instalador baixa de novo. Para não baixar: copie
  `%USERPROFILE%\.ollama` do backup e rode o instalador; os modelos presentes são conferidos e pulados.

## 6. Arquivos

| Arquivo | O que é |
|---|---|
| `INSTALAR_CAMPANARIO.bat` (raiz) | entrada: usa o instalador ao lado ou baixa do GitHub |
| `instalador/instalar.ps1` | instalador principal (PowerShell 5.1, sem dependências) |
| `instalador/preparar.py` | etapas em Python (só biblioteca padrão): `modelos`, `banco`, `voz`, `verificar`, `hardware` |
| `instalador/config_instalacao.json` | repositório, ramo, ferramentas (ids do winget e versões), extras por perfil, variáveis |
| `instalador/manifesto_modelos.json` | modelos obrigatórios, recomendados e opcionais, com tamanho e VRAM |
| `instalador/restricoes.txt` | as 158 versões de pacotes testadas (restrição do uv) |
| `instalador/backup_pessoal.py`, `EXPORTAR_BACKUP.bat`, `IMPORTAR_BACKUP.bat` | dados pessoais |
| `instalador/DEPENDENCIAS_IDENTIFICADAS.md` | relatório do que o Campanário usa de fato |

Ao mudar um modelo no `config.yaml`, atualize `manifesto_modelos.json`. Se esquecer, o instalador baixa o modelo
mesmo assim e avisa. Ao atualizar pacotes de propósito, gere de novo o `restricoes.txt` a partir do ambiente
testado:

```powershell
uv pip freeze --python brainlab\.venv\Scripts\python.exe
```

Tire do resultado a linha `-e` e mantenha o cabeçalho.

## 7. Teste isolado (sem tocar na instalação atual)

```powershell
powershell -ExecutionPolicy Bypass -File instalador\instalar.ps1 -Perfil completo -Sim -Destino $env:TEMP\camp_teste\CAMPANARIO-IA -CodigoLocal . -EscopoVariaveis Processo -PastaAtalhos $env:TEMP\camp_teste\atalhos -DadosProduto $env:TEMP\camp_teste\produto -PastaEstado $env:TEMP\camp_teste\estado -PortaVerificacao 8796
```

`-CodigoLocal` copia a árvore de trabalho atual, incluindo o que não foi commitado, mas sem `.venv`, dados, `.env` e
caches, em vez de clonar. Os modelos do Ollama são compartilhados: os presentes são só conferidos.

## 8. Limites

- **O que o GitHub tem:** o instalador clona o que está publicado. Até o `instalador/` e o trabalho atual serem
  commitados e enviados ao ramo, um clone novo não tem esses arquivos. Faça o push antes de formatar.
- **Windows Sandbox:** o Windows 11 Home não tem. O teste isolado foi feito numa pasta temporária, com Git, uv,
  Ollama e Node já instalados. A instalação das ferramentas pelo winget num Windows limpo não foi executada aqui.
- **Wikipédia offline (Kiwix + arquivo `.zim`, vários GB):** não é instalada. Ela é opcional e configurada pelo
  `.env` (`CAMPANARIO_ZIM_*`).
- **Modelos do Docling:** baixados na primeira leitura de um PDF com o Docling.
