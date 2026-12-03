@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Campanario Brain Lab - Instalacao
echo ============================================================
echo  Campanario Brain Lab - instalacao (pode ser repetida)
echo ============================================================

rem --- 1. uv (instala o Python 3.12 automaticamente; nao precisa de Python previo)
where uv >nul 2>nul
if errorlevel 1 (
  echo [1/5] Instalando o gerenciador uv...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
)
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
where uv >nul 2>nul
if errorlevel 1 (
  echo ERRO: nao foi possivel instalar o uv. Veja https://docs.astral.sh/uv/
  pause & exit /b 1
)
echo [1/5] uv OK

rem --- 2. ambiente Python isolado nesta pasta
if not exist ".venv\Scripts\python.exe" (
  echo [2/5] Criando ambiente Python 3.12...
  uv venv --python 3.12 .venv || (echo ERRO ao criar o ambiente & pause & exit /b 1)
)
echo [2/5] Ambiente OK

rem --- 3. dependencias (Docling opcional)
set "EXTRAS=dev"
echo.
echo Docling melhora muito a leitura de PDFs (tabelas complexas, OCR), mas baixa ~2-3 GB.
choice /c SN /m "[3/5] Instalar Docling"
if errorlevel 2 (set "EXTRAS=dev") else (set "EXTRAS=dev,docling")
echo Instalando dependencias (%EXTRAS%)...
uv pip install --python .venv\Scripts\python.exe -e ".[%EXTRAS%]" || (echo ERRO na instalacao das dependencias & pause & exit /b 1)
echo [3/5] Dependencias OK

rem --- 4. Ollama (servidor de modelos locais)
where ollama >nul 2>nul
if errorlevel 1 (
  echo.
  echo [4/5] Ollama nao encontrado.
  choice /c SN /m "Instalar Ollama agora via winget"
  if not errorlevel 2 winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
  echo Se o Ollama foi instalado agora, feche esta janela e rode SETUP.bat novamente.
) else (
  echo [4/5] Ollama encontrado
  echo Modelos instalados:
  ollama list
  echo.
  echo Voce pode usar os modelos ja instalados. Instalar outro e opcional
  echo ^(tambem e possivel pela interface web^). Recomendado: gpt-oss:20b  (outros: qwen3:14b  qwen3:8b)
  set "MODEL="
  set /p "MODEL=Nome do modelo para instalar agora (Enter para pular): "
  call :pull
)

rem --- 5. verificacao e testes
echo.
echo [5/5] Verificando o ambiente...
.venv\Scripts\python.exe -m campanario_lab.cli doctor
echo.
echo Rodando testes de infraestrutura (sem modelo de linguagem; nao medem inteligencia)...
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
if errorlevel 1 (
  echo.
  echo ============================================================
  echo  ATENCAO: a instalacao terminou, mas HA TESTES REPROVADOS.
  echo  O laboratorio pode abrir, porem algo nao funciona como esperado.
  echo  Copie as linhas FAILED acima e envie junto com o diagnostico.
  echo ============================================================
  pause
  exit /b 2
)
echo.
echo Instalacao concluida e testes de infraestrutura aprovados. Para usar: START.bat
pause
exit /b 0

:pull
if "%MODEL%"=="" exit /b 0
ollama pull %MODEL%
exit /b 0
