<#
.SYNOPSIS
  Instalador do Campanario para Windows 10/11 (64 bits): de um Windows recem-instalado ate o Campanario aberto.

.DESCRIPTION
  Etapas (todas idempotentes; rodar de novo retoma de onde parou e pula o que ja esta pronto):
    1. sistema     - detecta Windows, CPU, RAM, GPU, VRAM e espaco livre
    2. ferramentas - Git, uv (+ Python 3.12), Ollama e, nos perfis desenvolvimento/completo, Node.js
    3. repositorio - clona o CAMPANARIO-IA (ou usa a pasta que ja existe; nunca sobrescreve)
    4. ambiente    - cria brainlab\.venv e instala as dependencias nas versoes testadas (instalador\restricoes.txt)
    5. configuracao- variaveis do Ollama e pasta de dados
    6. banco       - cria/abre a pasta de dados do nucleo (tabelas e habitantes padrao)
    7. modelos     - baixa so os modelos do perfil que faltam (instalador\manifesto_modelos.json)
    8. voz         - reconhecimento e sintese de fala (perfil completo)
    9. atalhos     - "Campanario" na Area de Trabalho e no Menu Iniciar
   10. verificacao - abre o Campanario numa porta propria e consulta a API

  Nenhum dado pessoal e necessario. Para trazer conversas, memorias e documentos de outro computador, use depois
  instalador\IMPORTAR_BACKUP.bat (mecanismo separado).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File instalar.ps1
  powershell -ExecutionPolicy Bypass -File instalar.ps1 -Perfil completo -Sim
  powershell -ExecutionPolicy Bypass -File instalar.ps1 -Perfil desenvolvimento -ModelosExtras "qwen2.5vl:7b"
#>
[CmdletBinding()]
param(
  [ValidateSet('', 'essencial', 'desenvolvimento', 'completo')][string]$Perfil = '',
  [string]$Destino = '',
  [string]$Repositorio = 'https://github.com/nnevos/CAMPANARIO-IA.git',
  [string]$Ramo = 'refactor/arquitetura-hibrida',
  [string]$ModelosExtras = '',
  [switch]$SemModelos,
  [switch]$VerificarHashModelos,
  [switch]$SemAtalhos,
  [string]$PastaAtalhos = '',
  [ValidateSet('Usuario', 'Processo')][string]$EscopoVariaveis = 'Usuario',
  [string]$DadosNucleo = '',
  [string]$DadosProduto = '',
  [int]$PortaVerificacao = 8795,
  [string]$CodigoLocal = '',
  [string]$PastaEstado = '',
  [switch]$Atualizar,
  [switch]$IgnorarEspaco,
  [switch]$Offline,
  [switch]$Sim
)

$ErrorActionPreference = 'Stop'
$PythonVersao = '3.12.10'
if (-not $Destino) {
  # Documentos sincronizado pelo OneDrive (padrao do Windows 11 novo) nao serve: o ambiente tem ~3 GB e os bancos SQLite
  # ficam abertos enquanto o Campanario roda; nesse caso a pasta fica fora do OneDrive
  $docs = [Environment]::GetFolderPath('MyDocuments')
  if ($docs -match 'OneDrive') { $Destino = Join-Path $env:USERPROFILE 'GitHub\CAMPANARIO-IA' }
  else { $Destino = Join-Path $docs 'GitHub\CAMPANARIO-IA' }
}
if ($Destino -match 'OneDrive') { Write-Host "[aviso] o destino $Destino esta numa pasta do OneDrive: a sincronizacao pode travar os bancos. Prefira -Destino fora dele." -ForegroundColor Yellow }
if ($Offline) { $env:UV_OFFLINE = '1' }
# o ambiente usa sempre o Python que o proprio uv instala (3.12.10), nunca um Python qualquer do sistema que pode ser
# atualizado ou desinstalado depois
if (-not $env:UV_PYTHON_PREFERENCE) { $env:UV_PYTHON_PREFERENCE = 'only-managed' }
$Destino = [IO.Path]::GetFullPath($Destino)
if (-not $PastaEstado) { $PastaEstado = Join-Path $env:LOCALAPPDATA 'CampanarioInstalador' }
New-Item -ItemType Directory -Force -Path $PastaEstado | Out-Null
$Carimbo = Get-Date -Format 'yyyyMMdd_HHmmss'
$Log = Join-Path $PastaEstado "instalacao_$Carimbo.log"
$ArqEstado = Join-Path $PastaEstado 'estado.json'
try { Start-Transcript -Path $Log -Append | Out-Null } catch { }

# ------------------------------------------------------------------------------------------------ mensagens
$Resumo = [ordered]@{}
function Titulo($t) { Write-Host ''; Write-Host "=== $t ===" -ForegroundColor Cyan }
function Ok($t) { Write-Host "  [ok] $t" -ForegroundColor Green }
function Info($t) { Write-Host "  [..] $t" }
function Aviso($t) { Write-Host "  [aviso] $t" -ForegroundColor Yellow }
function Falha($t) { Write-Host "  [erro] $t" -ForegroundColor Red }

function Salvar-Estado($etapa, $situacao) {
  $e = @{}
  if (Test-Path $ArqEstado) { try { $j = Get-Content $ArqEstado -Raw | ConvertFrom-Json; $j.PSObject.Properties | ForEach-Object { $e[$_.Name] = $_.Value } } catch { } }
  $e['destino'] = $Destino; $e['perfil'] = $Perfil; $e['atualizado'] = (Get-Date).ToString('s')
  $e["etapa_$etapa"] = $situacao
  ($e | ConvertTo-Json -Depth 4) | Set-Content -Path $ArqEstado -Encoding UTF8
  $Resumo[$etapa] = $situacao
}

function Etapa($nome, [scriptblock]$bloco) {
  Titulo $nome
  try {
    $r = @(& $bloco)
    if ($r -contains 'aviso') { Salvar-Estado $nome 'pronta com avisos' } else { Salvar-Estado $nome 'pronta' }
  } catch {
    Falha $_.Exception.Message
    Salvar-Estado $nome ('FALHOU: ' + $_.Exception.Message)
    Write-Host ''
    Write-Host "A instalacao parou na etapa '$nome'. Corrija o problema acima e rode o instalador de novo:" -ForegroundColor Red
    Write-Host "o que ja esta pronto e pulado. Registro completo: $Log" -ForegroundColor Red
    try { Stop-Transcript | Out-Null } catch { }
    exit 1
  }
}

function Atualizar-Path {
  $m = [Environment]::GetEnvironmentVariable('Path', 'Machine'); $u = [Environment]::GetEnvironmentVariable('Path', 'User')
  $extra = @("$env:USERPROFILE\.local\bin", "$env:LOCALAPPDATA\Programs\Ollama", "$env:LOCALAPPDATA\Microsoft\WinGet\Links")
  $env:Path = (@($m, $u) + $extra | Where-Object { $_ }) -join ';'
}

function Tem($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

# versao de um programa sem deixar o stderr virar erro do PowerShell (o ollama avisa no stderr quando o servidor esta parado)
function Versao($exe) {
  $linhas = @(cmd /c "`"$((Get-Command $exe).Source)`" --version 2>nul") | Where-Object { $_ -and $_ -notmatch 'could not connect' }
  return (($linhas -join ' ') -replace 'Warning: client version is', 'ollama version is').Trim()
}

# variaveis do Ollama: gravadas ANTES de instalar o Ollama, para o servidor que o instalador dele abre ja nascer com elas
function Variaveis-Padrao {
  $vars = [ordered]@{ OLLAMA_FLASH_ATTENTION = '1'; OLLAMA_KV_CACHE_TYPE = 'q8_0'; OLLAMA_NUM_PARALLEL = '1'; OLLAMA_MAX_LOADED_MODELS = '3' }
  $arq = Join-Path $Destino 'instalador\config_instalacao.json'
  if (Test-Path $arq) {
    $c = Get-Content $arq -Raw -Encoding UTF8 | ConvertFrom-Json
    $vars = [ordered]@{}; $c.variaveis_ambiente.PSObject.Properties | ForEach-Object { $vars[$_.Name] = [string]$_.Value }
  }
  return $vars
}

# uma chave do brainlab\brainlab.env (configuracao local, fora do Git): troca so a linha dela, o resto fica igual
function Definir-Env-Local($arquivo, $chave, $valor) {
  $linhas = @(); if (Test-Path $arquivo) { $linhas = @(Get-Content $arquivo -Encoding UTF8) }
  $achou = $false
  $novas = foreach ($l in $linhas) { if ($l -match "^\s*$chave\s*=") { $achou = $true; "$chave=$valor" } else { $l } }
  if (-not $achou) { $novas = @($novas) + "$chave=$valor" }
  if (($linhas -join "`n") -ne ($novas -join "`n")) { Set-Content -Path $arquivo -Value $novas -Encoding ASCII; return $true }
  return $false
}

function Executar($exe, [string[]]$argumentos, $mensagem) {
  & $exe @argumentos | Out-Host
  if ($LASTEXITCODE -ne 0) { throw "$mensagem (codigo $LASTEXITCODE)" }
}

function Winget-Instalar($id, $versao) {
  if ($Offline -or -not (Tem 'winget')) { return $false }
  $a = @('install', '-e', '--id', $id, '--source', 'winget', '--accept-package-agreements', '--accept-source-agreements', '--silent', '--disable-interactivity')
  if ($versao) { $a += @('--version', $versao) }
  Info "winget install $id $versao"
  & winget @a | Out-Host
  if ($LASTEXITCODE -ne 0 -and $versao) {
    Aviso "a versao $versao de $id nao esta disponivel no winget; instalando a versao atual"
    & winget install -e --id $id --source winget --accept-package-agreements --accept-source-agreements --silent --disable-interactivity | Out-Host
  }
  Atualizar-Path
  return ($LASTEXITCODE -eq 0 -or $LASTEXITCODE -eq -1978335189)   # -1978335189 = ja instalado
}

# ------------------------------------------------------------------------------------------------ inicio
Write-Host 'Campanario - instalador' -ForegroundColor Cyan
Write-Host "Destino: $Destino"
Write-Host "Registro: $Log"
if (-not $Perfil) {
  if ($Sim) { $Perfil = 'essencial' }
  else {
    Write-Host ''
    Write-Host 'Perfis:'
    Write-Host '  1) essencial       - executar o Campanario (modelos obrigatorios, ~11 GB de modelos)'
    Write-Host '  2) desenvolvimento - executar e desenvolver (testes, Docling para PDFs, Node.js)'
    Write-Host '  3) completo        - tudo do desenvolvimento + voz (ouvir e falar)'
    $op = Read-Host 'Escolha 1, 2 ou 3 [1]'
    $Perfil = @{ '2' = 'desenvolvimento'; '3' = 'completo' }[$op]
    if (-not $Perfil) { $Perfil = 'essencial' }
  }
}
Write-Host "Perfil: $Perfil"

$HW = @{}
Etapa 'sistema' {
  $os = Get-CimInstance Win32_OperatingSystem
  if (-not [Environment]::Is64BitOperatingSystem) { throw 'o Campanario precisa de Windows 64 bits' }
  if ([int]$os.BuildNumber -lt 19041) { throw "Windows muito antigo (build $($os.BuildNumber)); use Windows 10 2004+ ou 11" }
  Ok "$($os.Caption) ($($os.Version))"
  $cpu = (Get-CimInstance Win32_Processor | Select-Object -First 1).Name
  $ram = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
  Ok "CPU: $cpu; RAM: $ram GB"
  $HW.ram = $ram; $HW.vram = 0
  $gpus = (Get-CimInstance Win32_VideoController | ForEach-Object Name) -join '; '
  Ok "Placas de video: $gpus"
  if (Tem 'nvidia-smi') {
    $l = (& nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits) | Select-Object -First 1
    $HW.vram = [math]::Round([double](($l -split ',')[1].Trim()) / 1024, 1)
    Ok "NVIDIA: $($l.Split(',')[0].Trim()) com $($HW.vram) GB de VRAM"
    if ($HW.vram -lt 10) { Aviso 'menos de 10 GB de VRAM: o qwen3.5:9b roda em parte na CPU (mais lento)' }
  } else { Aviso 'nenhuma placa NVIDIA (nvidia-smi) encontrada: os modelos vao rodar na CPU, bem mais devagar' }
  if ($ram -lt 16) { Aviso "RAM de $ram GB: o recomendado e 16 GB ou mais" }
  $drive = [IO.Path]::GetPathRoot($Destino)
  $livre = [math]::Round((Get-PSDrive -Name $drive.Substring(0, 1)).Free / 1GB, 1)
  $min = @{ essencial = 20; desenvolvimento = 28; completo = 40 }[$Perfil]
  if ($SemModelos) { $min = $min - 11 }
  Ok "Espaco livre em ${drive}: $livre GB (minimo para o perfil $Perfil`: ~$min GB)"
  if ($livre -lt $min) {
    if ($IgnorarEspaco) { Aviso 'espaco abaixo do minimo; seguindo por -IgnorarEspaco' }
    else { throw "espaco insuficiente: $livre GB livres, o perfil $Perfil precisa de ~$min GB (libere espaco ou use -SemModelos)" }
  }
  $HW.livre = $livre
}

Etapa 'variaveis' {
  $mudou = $false
  $vars = Variaveis-Padrao
  foreach ($k in $vars.Keys) {
    $atual = if ($EscopoVariaveis -eq 'Usuario') { [Environment]::GetEnvironmentVariable($k, 'User') } else { [Environment]::GetEnvironmentVariable($k, 'Process') }
    Set-Item -Path "Env:$k" -Value $vars[$k]
    if ($atual -ne $vars[$k]) {
      if ($EscopoVariaveis -eq 'Usuario') { [Environment]::SetEnvironmentVariable($k, $vars[$k], 'User') }
      $mudou = $true
      Ok "$k=$($vars[$k]) ($EscopoVariaveis)"
    } else { Ok "$k ja configurada" }
  }
  if ($mudou -and $EscopoVariaveis -eq 'Usuario' -and (Get-Process ollama -ErrorAction SilentlyContinue)) {
    Aviso 'o Ollama ja estava aberto: feche-o (icone perto do relogio) e abra de novo para as variaveis valerem'
    'aviso'
  }
}

Etapa 'ferramentas' {
  Atualizar-Path
  $avisos = $false
  # Git
  if (Tem 'git') { Ok (Versao 'git') }
  elseif ((Winget-Instalar 'Git.Git' $null) -and (Tem 'git')) { Ok (Versao 'git') }
  else { throw 'Git nao instalado e o winget nao esta disponivel. Instale o "App Installer" pela Microsoft Store (traz o winget) ou o Git de https://git-scm.com e rode de novo.' }
  # uv (e o Python 3.12 por ele)
  if (-not (Tem 'uv')) {
    if ($Offline) { throw 'modo offline: o uv nao esta instalado' }
    if (-not (Winget-Instalar 'astral-sh.uv' '0.12.5') -or -not (Tem 'uv')) {
      Info 'instalando o uv pelo script oficial (astral.sh)'
      powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/0.12.5/install.ps1 | iex" | Out-Host
      Atualizar-Path
    }
  }
  if (-not (Tem 'uv')) { throw 'nao foi possivel instalar o uv (https://docs.astral.sh/uv/)' }
  Ok (Versao 'uv')
  Executar 'uv' @('python', 'install', $PythonVersao) "o uv nao conseguiu instalar o Python $PythonVersao"
  Ok "Python $PythonVersao disponivel pelo uv"
  # Ollama
  if (-not (Tem 'ollama')) {
    if ($Offline) { throw 'modo offline: o Ollama nao esta instalado' }
    if (-not (Winget-Instalar 'Ollama.Ollama' '0.40.22') -or -not (Tem 'ollama')) {
      Info 'baixando o instalador oficial do Ollama 0.40.22 (github.com/ollama, ~2 GB)'
      $inst = Join-Path $env:TEMP 'OllamaSetup-0.40.22.exe'
      $ProgressPreference = 'SilentlyContinue'
      Invoke-WebRequest -UseBasicParsing 'https://github.com/ollama/ollama/releases/download/v0.40.22/OllamaSetup.exe' -OutFile $inst
      Start-Process -FilePath $inst -ArgumentList '/VERYSILENT', '/NORESTART', '/SUPPRESSMSGBOXES' -Wait
      Atualizar-Path
    }
  }
  if (-not (Tem 'ollama')) { throw 'nao foi possivel instalar o Ollama (https://ollama.com/download)' }
  Ok (Versao 'ollama')
  # Node.js (so desenvolvimento/completo)
  if ($Perfil -ne 'essencial') {
    if (-not (Tem 'node')) { [void](Winget-Instalar 'OpenJS.NodeJS.LTS' $null) }
    if (Tem 'node') { Ok "Node.js $(Versao 'node')" }
    else { Aviso 'Node.js nao instalado (usado so para conferir o JavaScript da interface)'; $avisos = $true }
  }
  if ($avisos) { 'aviso' }
}

Etapa 'repositorio' {
  if ($CodigoLocal) {
    # teste isolado: copia a arvore de trabalho atual (com as alteracoes nao commitadas), sem ambiente e sem dados
    $origem = [IO.Path]::GetFullPath($CodigoLocal)
    if (Test-Path (Join-Path $Destino 'brainlab\pyproject.toml')) { Ok "codigo ja copiado em $Destino" }
    else {
      Info "copiando o codigo de $origem (sem .venv, dados, .env e caches)"
      robocopy $origem $Destino /E /NFL /NDL /NJH /NJS /NP /R:1 /W:1 /XD .venv campanario_dados campanario_dados_backups __pycache__ .pytest_cache node_modules dist build test_reports /XF .env *.pyc | Out-Null
      if ($LASTEXITCODE -ge 8) { throw "robocopy falhou (codigo $LASTEXITCODE)" }
      Ok "codigo copiado para $Destino"
    }
  } elseif (Test-Path (Join-Path $Destino '.git')) {
    Ok "repositorio ja existe em $Destino (nada foi sobrescrito)"
    $ramoAtual = (& git -C $Destino rev-parse --abbrev-ref HEAD).Trim()
    Info "ramo atual: $ramoAtual"
    if ($Atualizar -and -not $Offline) {
      $sujo = (& git -C $Destino status --porcelain --untracked-files=no)
      if ($sujo) { Aviso 'ha alteracoes locais: a atualizacao (git pull) foi pulada para nao mexer nelas'; 'aviso' }
      else { Executar 'git' @('-C', $Destino, 'pull', '--ff-only') 'git pull falhou'; Ok 'repositorio atualizado' }
    }
  } elseif ((Test-Path $Destino) -and (Get-ChildItem -Force $Destino | Select-Object -First 1)) {
    throw "a pasta $Destino existe, nao esta vazia e nao e um repositorio Git. Escolha outro -Destino (nada foi alterado)."
  } else {
    if ($Offline) { throw "modo offline: o repositorio nao esta em $Destino (copie a pasta do repositorio para la ou rode com internet)" }
    New-Item -ItemType Directory -Force -Path (Split-Path $Destino) | Out-Null
    Info "clonando $Repositorio (ramo $Ramo)"
    Executar 'git' @('clone', '--branch', $Ramo, $Repositorio, $Destino) 'git clone falhou (confira a internet e o endereco do repositorio)'
    Ok "repositorio clonado em $Destino"
  }
  if (-not (Test-Path (Join-Path $Destino 'brainlab\pyproject.toml'))) { throw "a pasta $Destino nao tem brainlab\pyproject.toml: nao parece o CAMPANARIO-IA" }
}

# a partir daqui le a configuracao do proprio repositorio
$Cfg = $null
$ArqCfg = Join-Path $Destino 'instalador\config_instalacao.json'
if (Test-Path $ArqCfg) { $Cfg = Get-Content $ArqCfg -Raw -Encoding UTF8 | ConvertFrom-Json }
$Venv = Join-Path $Destino 'brainlab\.venv'
$Py = Join-Path $Venv 'Scripts\python.exe'
$Preparar = Join-Path $Destino 'instalador\preparar.py'
if (-not $DadosNucleo) { $DadosNucleo = Join-Path $Destino 'brainlab\campanario_dados' }

Etapa 'ambiente' {
  if (-not (Test-Path $Py)) {
    Info "criando o ambiente Python $PythonVersao em brainlab\.venv"
    Executar 'uv' @('venv', '--python', $PythonVersao, $Venv) 'nao foi possivel criar o ambiente virtual'
  }
  $v = (& $Py --version) -join ' '
  Ok "ambiente: $v"
  $extras = @()
  if ($Cfg) { $extras = @($Cfg.extras_python.$Perfil) } else { $extras = @{ essencial = @(); desenvolvimento = @('dev', 'docling'); completo = @('dev', 'docling', 'voz') }[$Perfil] }
  if ($Perfil -eq 'completo' -and (Tem 'nvidia-smi')) { $extras += 'gpu' }
  $alvo = '.'
  if ($extras.Count) { $alvo = ".[$($extras -join ',')]" }
  $restr = Join-Path $Destino 'instalador\restricoes.txt'
  $a = @('pip', 'install', '--python', $Py, '-e', $alvo)
  # caminho RELATIVO de proposito: o uv 0.12.5 le errado um -c absoluto com espaco (ex.: C:\Users\Steam Deck)
  if (Test-Path $restr) { $a += @('-c', '..\instalador\restricoes.txt') } else { Aviso 'instalador\restricoes.txt ausente: versoes nao fixadas' }
  Info "instalando as dependencias ($alvo) nas versoes testadas; a primeira vez pode levar varios minutos"
  Push-Location (Join-Path $Destino 'brainlab')
  try { Executar 'uv' $a 'a instalacao das dependencias Python falhou' } finally { Pop-Location }
  Ok 'dependencias Python instaladas'
}

Etapa 'configuracao' {
  # as variaveis do Ollama ja foram gravadas na etapa 'variaveis'; aqui so a pasta de dados e o lancador
  $padrao = Join-Path $Destino 'brainlab\campanario_dados'
  if ([IO.Path]::GetFullPath($DadosNucleo) -ne [IO.Path]::GetFullPath($padrao)) {
    if ($EscopoVariaveis -eq 'Usuario') { [Environment]::SetEnvironmentVariable('CAMPANARIO_NUCLEO_DADOS', $DadosNucleo, 'User') }
    $env:CAMPANARIO_NUCLEO_DADOS = $DadosNucleo
    Ok "CAMPANARIO_NUCLEO_DADOS=$DadosNucleo ($EscopoVariaveis)"
  }
  # o START.bat prepara a voz sozinho; fora do perfil completo ele nao baixa nada disso (~3 GB) a cada abertura
  $voz = if ($Perfil -eq 'completo') { '1' } else { '0' }
  $envLocal = Join-Path $Destino 'brainlab\brainlab.env'
  if (Definir-Env-Local $envLocal 'CAMPANARIO_PREPARAR_VOZ' $voz) { Ok "brainlab.env: CAMPANARIO_PREPARAR_VOZ=$voz" } else { Ok "brainlab.env ja configurado (CAMPANARIO_PREPARAR_VOZ=$voz)" }
  New-Item -ItemType Directory -Force -Path $DadosNucleo | Out-Null
  Ok "pasta de dados: $DadosNucleo"
}

Etapa 'banco' {
  Executar $Py @($Preparar, 'banco', '--dados', $DadosNucleo) 'a preparacao do banco falhou'
}

if ($SemModelos) { Titulo 'modelos'; Aviso 'pulado (-SemModelos)'; Salvar-Estado 'modelos' 'pulada' }
else {
  if (-not $ModelosExtras -and -not $Sim -and (Test-Path (Join-Path $Destino 'instalador\manifesto_modelos.json'))) {
    $man = Get-Content (Join-Path $Destino 'instalador\manifesto_modelos.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $opc = @($man.ollama | Where-Object { $_.perfis -notcontains $Perfil })
    if ($opc.Count) {
      Write-Host ''
      Write-Host 'Modelos adicionais (opcionais; Enter para nenhum):'
      for ($i = 0; $i -lt $opc.Count; $i++) { Write-Host ("  {0}) {1,-22} {2,5} GB  {3}" -f ($i + 1), $opc[$i].nome, $opc[$i].tamanho_gb, $opc[$i].categoria) }
      $esc = Read-Host 'Numeros separados por virgula'
      $ModelosExtras = (($esc -split ',') | ForEach-Object { $n = 0; if ([int]::TryParse($_.Trim(), [ref]$n) -and $n -ge 1 -and $n -le $opc.Count) { $opc[$n - 1].nome } }) -join ','
    }
  }
  Etapa 'modelos' {
    $a = @($Preparar, 'modelos', '--perfil', $Perfil)
    if ($ModelosExtras) { $a += @('--extras', $ModelosExtras) }
    if ($VerificarHashModelos) { $a += '--verificar-hash' }
    if ($Offline) { $a += '--offline' }
    & $Py @a | Out-Host
    if ($LASTEXITCODE -eq 1) { throw 'modelos obrigatorios nao ficaram prontos (veja acima); rode de novo para retomar o download' }
    if ($LASTEXITCODE -eq 2) { 'aviso' }
  }
}

if ($Perfil -eq 'completo') {
  Etapa 'voz' {
    $a = @($Preparar, 'voz'); if ($Offline) { $a += '--offline' }
    Executar $Py $a 'a preparacao da voz falhou'
  }
} else { Titulo 'voz'; Info "nao faz parte do perfil $Perfil (para ter voz depois, rode o instalador com -Perfil completo)"; Salvar-Estado 'voz' 'fora do perfil' }

if ($SemAtalhos) { Titulo 'atalhos'; Aviso 'pulado (-SemAtalhos)'; Salvar-Estado 'atalhos' 'pulada' }
else {
  Etapa 'atalhos' {
    $sh = New-Object -ComObject WScript.Shell
    $desktop = [Environment]::GetFolderPath('Desktop')
    $pastas = if ($PastaAtalhos) { @($PastaAtalhos) } else { @($desktop, (Join-Path ([Environment]::GetFolderPath('Programs')) 'Campanario')) }
    $icone = Join-Path $Destino 'packaging\campanario.ico'
    foreach ($p in $pastas) {
      New-Item -ItemType Directory -Force -Path $p | Out-Null
      $itens = @(@{ n = 'Campanario'; alvo = Join-Path $Destino 'CAMPANARIO.bat'; desc = 'Abre o Campanario' })
      if ($p -ne $desktop) { $itens += @{ n = 'Campanario - importar backup'; alvo = Join-Path $Destino 'instalador\IMPORTAR_BACKUP.bat'; desc = 'Importa conversas, memorias e documentos de um backup' } }
      foreach ($it in $itens) {
        $lnk = $sh.CreateShortcut((Join-Path $p ($it.n + '.lnk')))
        $lnk.TargetPath = $it.alvo; $lnk.WorkingDirectory = (Split-Path $it.alvo); $lnk.Description = $it.desc
        if (Test-Path $icone) { $lnk.IconLocation = $icone }
        $lnk.Save()
        Ok "atalho: $(Join-Path $p ($it.n + '.lnk'))"
      }
    }
  }
}

Etapa 'verificacao' {
  $a = @($Preparar, 'verificar', '--perfil', $Perfil, '--dados', $DadosNucleo, '--porta', $PortaVerificacao)
  if ($DadosProduto) { $a += @('--dados-produto', $DadosProduto) }
  Executar $Py $a 'a verificacao final encontrou problemas (veja acima)'
}

Titulo 'resumo'
foreach ($k in $Resumo.Keys) { Write-Host ("  {0,-13} {1}" -f $k, $Resumo[$k]) }
Write-Host ''
Write-Host "Campanario instalado em $Destino (perfil $Perfil)." -ForegroundColor Green
Write-Host 'Abra pelo atalho "Campanario" ou por CAMPANARIO.bat.'
Write-Host 'Para trazer seus dados de outro computador: instalador\IMPORTAR_BACKUP.bat.'
Write-Host "Registro: $Log"
try { Stop-Transcript | Out-Null } catch { }
exit 0
