@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Campanario
rem Abre o Campanario (produto unificado, sessao 10b): servidor do produto + nucleo cognitivo + interface Dark Matter.
rem Diagnostico tecnico do nucleo: DIAGNOSTICO_NUCLEO.bat. Brain Lab antigo (referencia): BRAINLAB_ANTIGO.bat.
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado. Rode SETUP.bat primeiro.
  pause & exit /b 1
)

rem Inicia o Ollama se estiver instalado mas parado
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:11434/api/version -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if errorlevel 1 (
  where ollama >nul 2>nul
  if errorlevel 1 (
    echo AVISO: Ollama nao instalado. A interface abre, mas nao podera responder.
    echo Instale em https://ollama.com e rode este arquivo de novo.
  ) else (
    echo Iniciando o Ollama...
    start "Ollama" /min ollama serve
    timeout /t 5 /nobreak >nul
  )
)

rem Modelo inicial: gpt-oss:20b (cerca de 13 GB). Se faltar, oferece baixar agora (tambem da para baixar pela interface).
where ollama >nul 2>nul
if not errorlevel 1 (
  ollama list 2>nul | findstr /i /c:"gpt-oss:20b" >nul
  if errorlevel 1 (
    if not exist "campanario_dados\configuracoes.json" (
      echo.
      echo O modelo recomendado gpt-oss:20b ainda nao esta instalado.
      choice /c SN /m "Baixar agora (cerca de 13 GB)"
      if not errorlevel 2 ollama pull gpt-oss:20b
    )
  )
)

rem Configuracoes locais opcionais (CAMPANARIO_PORTA etc.) em brainlab.env, preservado pelo UPDATE.bat
if exist "brainlab.env" for /f "usebackq eol=# tokens=1,* delims==" %%A in ("brainlab.env") do set "%%A=%%B"
set "PORTA=%CAMPANARIO_PORTA%"
if "%PORTA%"=="" set "PORTA=8770"

echo.
echo Abrindo o Campanario no navegador (http://127.0.0.1:%PORTA%).
echo Feche esta janela para encerrar.
set "PYTHONPATH=%~dp0..\src;%~dp0;%PYTHONPATH%"
.venv\Scripts\python.exe -m campanario.app.iniciar --porta %PORTA%
pause
