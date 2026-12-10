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

rem Dependencias: depois de uma atualizacao (git pull / ZIP) o ambiente pode nao ter os pacotes novos.
rem Confere e, se faltar algo, instala sozinho (mesmo comando do UPDATE.bat). Dados nao sao tocados.
.venv\Scripts\python.exe -c "import platformdirs, sqlalchemy, alembic, pydantic_settings, psutil, websockets, fastapi, smolagents, trafilatura, ddgs, matplotlib, reportlab" >nul 2>nul
if not errorlevel 1 goto deps_ok
echo Instalando as dependencias novas desta versao (uma vez so)...
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
where uv >nul 2>nul
if errorlevel 1 (
  echo ERRO: o instalador uv nao foi encontrado. Rode SETUP.bat uma vez e depois START.bat.
  pause & exit /b 1
)
set "EXTRAS=dev"
.venv\Scripts\python.exe -c "import docling" >nul 2>nul && set "EXTRAS=dev,docling"
.venv\Scripts\python.exe -c "import faster_whisper" >nul 2>nul && set "EXTRAS=%EXTRAS%,voz"
.venv\Scripts\python.exe -c "import nvidia.cublas" >nul 2>nul && set "EXTRAS=%EXTRAS%,gpu"
call uv pip install --python .venv\Scripts\python.exe -e ".[%EXTRAS%]"
if errorlevel 1 (
  echo ERRO ao instalar dependencias. Rode UPDATE.bat e envie a mensagem acima.
  pause & exit /b 1
)
:deps_ok

rem Voz (sessao 12): instala faster-whisper/Piper, as bibliotecas CUDA (se houver placa NVIDIA), o modelo de
rem reconhecimento e as vozes pt-BR que faltarem. So age quando falta algo; nunca impede a abertura.
.venv\Scripts\python.exe -c "import faster_whisper, piper" >nul 2>nul
if errorlevel 1 goto prep_voz
if not exist "..\vozes\*.onnx" goto prep_voz
where nvidia-smi >nul 2>nul
if errorlevel 1 goto voz_ok
.venv\Scripts\python.exe -c "import nvidia.cublas, nvidia.cudnn" >nul 2>nul
if errorlevel 1 goto prep_voz
goto voz_ok
:prep_voz
echo Preparando a conversa por voz (uma vez so; pode levar alguns minutos)...
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
.venv\Scripts\python.exe -m campanario_nucleo.dependencias
:voz_ok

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

rem Arquitetura hibrida: modelos dos perfis rapido/especialista/embeddings (config.yaml + Configuracoes).
rem Se algum faltar, oferece baixar agora (tambem da para baixar pela interface).
where ollama >nul 2>nul
if errorlevel 1 goto modelos_ok
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
for /f "usebackq delims=" %%M in (`.venv\Scripts\python.exe -m campanario_nucleo.config 2^>nul`) do (
  ollama list 2>nul | findstr /i /b /c:"%%M" >nul
  if errorlevel 1 (
    echo.
    echo O modelo %%M ainda nao esta instalado.
    choice /c SN /m "Baixar agora"
    if not errorlevel 2 ollama pull %%M
  )
)
:modelos_ok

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
