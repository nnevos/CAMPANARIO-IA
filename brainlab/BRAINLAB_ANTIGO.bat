@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Campanario Brain Lab (versao antiga, referencia)
rem Brain Lab: sistema das sessoes 1-8, mantido so como referencia. O Campanario atual abre pelo START.bat.
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado. Rode SETUP.bat primeiro.
  pause & exit /b 1
)

rem Inicia o Ollama se estiver instalado mas parado
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:11434/api/version -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if errorlevel 1 (
  where ollama >nul 2>nul
  if errorlevel 1 (
    echo AVISO: Ollama nao instalado. A interface abre, mas nao podera responder perguntas.
  ) else (
    echo Iniciando o Ollama...
    start "Ollama" /min ollama serve
    timeout /t 5 /nobreak >nul
  )
)

rem Configuracoes locais opcionais (preservadas pelo UPDATE.bat): linhas NOME=valor em brainlab.env
if exist "brainlab.env" for /f "usebackq eol=# tokens=1,* delims==" %%A in ("brainlab.env") do set "%%A=%%B"

.venv\Scripts\python.exe -m campanario_lab.cli doctor
echo.
echo Iniciando o laboratorio (se ja estiver aberto, apenas abre o navegador)...
echo Feche esta janela para encerrar.
.venv\Scripts\python.exe -m campanario_lab.cli web --open
pause
