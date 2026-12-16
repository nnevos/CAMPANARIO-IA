# Instalador do Campanário (Windows 10/11, 64 bits)

Prepara um Windows recém-instalado até o Campanário abrir, com Morgana e Todd prontos. Ele instala:
- as ferramentas;
- o repositório;
- o ambiente Python;
- o banco inicial;
- os modelos de IA;
- a voz;
- os atalhos.

Os dados pessoais não fazem parte da instalação e são trazidos depois, por um mecanismo separado (seção 6). O que
foi testado de fato está em [RELATORIO_TESTE_INSTALADOR.md](RELATORIO_TESTE_INSTALADOR.md).

## 1. Num Windows novo, passo a passo

1. **Entre com a sua conta e conecte à internet.** A primeira instalação baixa cerca de 13 GB no perfil essencial
   e 18 GB no completo (pacotes ~3,5 GB, modelos ~10 GB, voz ~1,8 GB, instalador do Ollama ~2 GB).
2. **Atualize o Windows** (Configurações › Windows Update) e instale o **driver da placa de vídeo**: NVIDIA App ou
   GeForce Game Ready. O instalador não instala driver.
3. **Confira o winget:** abra o PowerShell e digite `winget --version`. Se não existir, instale o "Instalador de
   Aplicativo" (App Installer) pela Microsoft Store.
4. **Baixe o instalador:** só o arquivo `INSTALAR_CAMPANARIO.bat`, no GitHub (ramo `refactor/arquitetura-hibrida`,
   botão "Raw" › Salvar como). Dê dois cliques nele.
   - Se o Windows mostrar "O Windows protegeu o computador", clique em **Mais informações › Executar assim mesmo**.
   - O Windows pode pedir confirmação (UAC) ao instalar o Git e o Node.js. Não é preciso abrir como administrador.
   - Alternativa pelo PowerShell:
     ```powershell
     Invoke-WebRequest -UseBasicParsing https://raw.githubusercontent.com/nnevos/CAMPANARIO-IA/refactor/arquitetura-hibrida/instalador/instalar.ps1 -OutFile $env:TEMP\instalar_campanario.ps1; powershell -ExecutionPolicy Bypass -File $env:TEMP\instalar_campanario.ps1
     ```
5. **Escolha o perfil** (seção 2) e, se quiser, modelos extras. No fim aparece o resumo de cada etapa. A mensagem
   final só sai depois de o Campanário abrir numa porta de teste e de Morgana e Todd responderem na lista de
   habitantes.
6. **Reinicie o computador uma vez.** O Ollama passa a abrir sozinho com as configurações certas.
7. **Abra o Campanário** pelo atalho "Campanário" (Área de Trabalho ou Menu Iniciar).
8. **Traga os seus dados**, se tiver um backup: atalho "Campanário - importar backup" (seção 6).

**Onde fica:** o repositório é clonado em `Documentos\GitHub\CAMPANARIO-IA`. Se a pasta Documentos estiver no
OneDrive (padrão no Windows 11), ele vai para `%USERPROFILE%\GitHub\CAMPANARIO-IA`: o OneDrive travaria os bancos
SQLite e o ambiente de ~3 GB. Outro lugar: `-Destino D:\Campanario`.

Com o repositório já clonado, `INSTALAR_CAMPANARIO.bat` na própria pasta instala ou repara ali mesmo.

## 2. Perfis

| Perfil | Para quê | Python (extras) | Ferramentas | Modelos | Voz |
|---|---|---|---|---|---|
| `essencial` | usar o Campanário | base | Git, uv + Python 3.12.10, Ollama | os 3 obrigatórios (~10,3 GB) | não |
| `desenvolvimento` | usar e desenvolver | `dev`, `docling` | + Node.js | os 3 obrigatórios | não |
| `completo` | tudo | `dev`, `docling`, `voz` (+ `gpu` com NVIDIA) | + Node.js | os 3 obrigatórios | sim (~1,8 GB: modelo de fala e 3 vozes) |

- Nenhum perfil baixa modelos opcionais. Para escolher extras: `-ModelosExtras`, ou a lista que aparece sem `-Sim`.
- Fora do perfil completo, o `START.bat` não prepara a voz, por causa de `CAMPANARIO_PREPARAR_VOZ=0` em
  `brainlab\brainlab.env`. Para ter voz depois, rode o instalador de novo com `-Perfil completo`.

## 3. Etapas (todas podem ser repetidas; o que está pronto é conferido e pulado)

| Etapa | O que faz |
|---|---|
| sistema | Windows, CPU, RAM, GPU, VRAM e espaço livre. Para se faltar espaço |
| variáveis | `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=3` no usuário, antes de instalar o Ollama |
| ferramentas | Git, uv 0.12.5, Python 3.12.10 (pelo uv, sempre o gerenciado), Ollama 0.40.22 e Node.js LTS. Pelo winget (`--source winget`); sem ele, pelos scripts oficiais do uv e do Ollama. Mantém o que já existe |
| repositório | `git clone --branch refactor/arquitetura-hibrida`. Nunca sobrescreve. `-Atualizar` faz `git pull --ff-only` só sem alterações locais |
| ambiente | `brainlab\.venv` + `uv pip install -e brainlab[extras] -c instalador\restricoes.txt` (as 158 versões testadas) |
| configuração | pasta de dados e `brainlab\brainlab.env` (só a linha `CAMPANARIO_PREPARAR_VOZ`) |
| banco | o próprio Campanário cria as tabelas e os habitantes Morgana e Todd. Confere a integridade dos dois SQLite. Banco existente: só abre e confere |
| modelos | lê `manifesto_modelos.json` e o `config.yaml`. Baixa só o que falta: o Ollama retoma o download e confere o SHA-256. Confere cada camada no disco (`-VerificarHashModelos` recalcula o SHA-256) |
| voz | (completo) faster-whisper, Piper, CUDA com NVIDIA, o modelo de fala e as vozes pt-BR |
| atalhos | "Campanário" na Área de Trabalho e no Menu Iniciar, mais "Campanário - importar backup" no Menu |
| verificação | importa os pacotes do perfil, confere os modelos e abre o Campanário numa porta própria. Exige `/api/whoami` e Morgana e Todd em `/api/personas` |

Progresso e erros aparecem como `[ok]`, `[..]`, `[aviso]` e `[erro]`. Se uma etapa falhar, a instalação para e diz
o que fazer. Tudo fica registrado em `%LOCALAPPDATA%\CampanarioInstalador\`:
- `instalacao_<data>.log`;
- `estado.json`, com a situação de cada etapa;
- `ollama_serve.log`, quando o instalador abre o Ollama.

## 4. Parâmetros

| Parâmetro | Uso |
|---|---|
| `-Perfil essencial\|desenvolvimento\|completo` | perfil (sem ele, o instalador pergunta) |
| `-Destino <pasta>` | onde fica o repositório |
| `-Repositorio <url ou pasta>` `-Ramo <ramo>` | outra origem (padrão: GitHub, `refactor/arquitetura-hibrida`) |
| `-ModelosExtras "gpt-oss:20b"` | modelos além do perfil |
| `-SemModelos` | não baixa modelos (para usar a pasta de modelos de um backup) |
| `-VerificarHashModelos` | recalcula o SHA-256 de cada camada dos modelos |
| `-Offline` | não usa a rede (seção 5) |
| `-DadosNucleo <pasta>` | pasta de dados fora do repositório (grava `CAMPANARIO_NUCLEO_DADOS`) |
| `-Atualizar` | `git pull --ff-only`, se não houver alterações locais |
| `-SemAtalhos`, `-PastaAtalhos <pasta>` | atalhos |
| `-Sim` | sem perguntas: perfil essencial e nenhum extra |
| `-IgnorarEspaco` | segue mesmo com pouco espaço |
| `-EscopoVariaveis Processo` `-CodigoLocal <pasta>` `-DadosProduto <pasta>` `-PastaEstado <pasta>` `-PortaVerificacao <n>` | testes isolados (seção 8) |

O instalador respeita `OLLAMA_HOST` e `OLLAMA_MODELS` (variáveis do próprio Ollama). Para que o Campanário use outro
servidor, defina `CAMPANARIO_URL`.

## 5. Sem internet

- **Depois de instalado, tudo funciona offline:** conversa, documentos, voz e modelos. A internet do Campanário é
  opcional e é ligada por conversa.
- **Reparar ou conferir sem rede:**
  ```powershell
  INSTALAR_CAMPANARIO.bat -Offline
  ```
  Com `-Offline`:
  - o uv não acessa a rede (`UV_OFFLINE`) e usa o próprio cache;
  - nenhum modelo é baixado: faltar um modelo obrigatório é erro, e a mensagem diz o que copiar;
  - a voz só é conferida;
  - não há clone nem `git pull`.
- **Instalação nova sem internet:** não é coberta por um pacote pronto. Para evitar downloads grandes, copie antes de
  rodar o instalador:
  - `%USERPROFILE%\.ollama\models`, os modelos (cerca de 10 GB);
  - a pasta `vozes\` do repositório;
  - o cache do Hugging Face (`%USERPROFILE%\.cache\huggingface`).

  O instalador confere o que encontrar e pula. Python e pacotes continuam precisando de internet na primeira vez.

## 6. Dados pessoais (separado do instalador)

**No computador antigo:**
```powershell
instalador\EXPORTAR_BACKUP.bat E:\BACKUPS
```
Use de preferência um disco externo. O backup é a pasta `campanario_backup_<data>\`, com:
- os bancos, numa cópia consistente pela API de backup do SQLite;
- documentos, anexos e arquivos das conversas;
- `.env`, `brainlab.env` e `%USERPROFILE%\.campanario`;
- as variáveis `CAMPANARIO_*` e `OLLAMA_*`;
- os dados do produto antigo;
- `MANIFESTO.json`, com o SHA-256 de cada arquivo;
- `SEGREDOS.txt`, que diz quais arquivos têm credenciais, sem os valores.

**No computador novo, depois do instalador:** feche o Campanário e use o atalho "Campanário - importar backup", ou:
```powershell
instalador\IMPORTAR_BACKUP.bat <pasta do backup>
```
A importação:
- confere o backup inteiro antes de começar;
- guarda os dados atuais como `campanario_dados.antes_importacao_<data>` (nada é apagado);
- nunca sobrescreve um `.env` existente;
- avisa os caminhos do `.env` que não existem no computador novo.

Para só conferir um backup:
```powershell
python instalador\backup_pessoal.py verificar <pasta>
```

### O que depende de backup externo (o GitHub não tem e o instalador não recria)

| O quê | Onde fica no computador antigo | Como levar |
|---|---|---|
| Conversas, memórias, aprendizado, documentos e estudos | `brainlab\campanario_dados\` (ou `CAMPANARIO_NUCLEO_DADOS`) | `EXPORTAR_BACKUP.bat` |
| Backups antigos dos dados | `brainlab\campanario_dados_backups\` | copiar a pasta |
| Configurações locais e segredos opcionais | `.env` (raiz), `brainlab\brainlab.env` | `EXPORTAR_BACKUP.bat` |
| Preferências de voz | `%USERPROFILE%\.campanario\` | `EXPORTAR_BACKUP.bat` |
| Produto antigo: banco legado, modelos auxiliares, credencial de voz do host | `%LOCALAPPDATA%\Campanario\` | `EXPORTAR_BACKUP.bat` (vai em `legado/`) |
| Wikipédia offline (`.zim`) e outros arquivos grandes | a pasta apontada no `.env` (`CAMPANARIO_ZIM_DIR`) | copiar a pasta |
| Modelos já baixados (opcional, evita ~10 GB de download) | `%USERPROFILE%\.ollama\models` | copiar a pasta |
| Alterações ainda não enviadas ao GitHub | o próprio repositório (`git status`) | commit e push, ou copiar os arquivos |

## 7. Arquivos

| Arquivo | O que é |
|---|---|
| `INSTALAR_CAMPANARIO.bat` (raiz) | entrada: usa o instalador ao lado ou baixa do GitHub |
| `instalador/instalar.ps1` | instalador principal (PowerShell 5.1, sem dependências) |
| `instalador/preparar.py` | etapas em Python, só com a biblioteca padrão: `modelos`, `banco`, `voz`, `verificar`, `hardware` |
| `instalador/config_instalacao.json` | repositório, ramo, ferramentas (ids do winget e versões), extras por perfil, variáveis |
| `instalador/manifesto_modelos.json` | modelos obrigatórios e opcionais, com tamanho e VRAM |
| `instalador/restricoes.txt` | as versões de pacotes testadas, usadas como restrição do uv (também pelo `START.bat` e pelo `UPDATE.bat`) |
| `instalador/backup_pessoal.py`, `EXPORTAR_BACKUP.bat`, `IMPORTAR_BACKUP.bat` | dados pessoais |
| `instalador/DEPENDENCIAS_IDENTIFICADAS.md` | o que o Campanário usa de fato |
| `instalador/RELATORIO_TESTE_INSTALADOR.md` | o que foi testado e o que não foi |

**Manutenção:**
- Ao mudar um modelo no `config.yaml`, atualize `manifesto_modelos.json`. Se esquecer, o instalador baixa o modelo
  mesmo assim e avisa.
- Ao atualizar pacotes de propósito, gere de novo o `restricoes.txt` a partir do ambiente testado, tirando a linha
  `-e` do resultado e mantendo o cabeçalho:
  ```powershell
  uv pip freeze --python brainlab\.venv\Scripts\python.exe
  ```

## 8. Teste isolado (sem tocar na instalação atual)

O teste do relatório usou `-EscopoVariaveis Processo` e pastas próprias:
- Python, cache do uv e cache do Hugging Face;
- um segundo Ollama em `OLLAMA_HOST=127.0.0.1:11435`, com `OLLAMA_MODELS` vazio e `CAMPANARIO_URL` apontando para ele;
- dados, atalhos e estado.

`-CodigoLocal <pasta>` copia uma árvore de trabalho em vez de clonar, sem `.venv`, dados, `.env` e caches.
