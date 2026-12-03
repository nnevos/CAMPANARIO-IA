@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Campanario - experimento de viabilidade
rem Experimento de viabilidade (ARCHITECTURE_REVIEW.md, secao 8). Usa SO modelos ja instalados (nada e baixado).
rem Uso: VIABILIDADE.bat [modelos separados por virgula] [bracos] [repeticoes]
rem   bracos: bare (so o modelo), contexto (documentos no prompt), nucleo (laco minimo), brainlab (sistema atual)
rem gpt-oss no Ollama: o braco brainlab (CodeAgent) e incompativel com o formato harmony; use bare,contexto,nucleo
rem Para um servidor llama.cpp/LM Studio:  .venv\Scripts\python.exe viability\run.py --backend openai --url http://127.0.0.1:8080 --models NOME --arms bare,contexto,nucleo
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado. Rode SETUP.bat primeiro.
  pause & exit /b 1
)
if exist "brainlab.env" for /f "usebackq eol=# tokens=1,* delims==" %%A in ("brainlab.env") do set "%%A=%%B"
set "MODELS=%~1"
if "%MODELS%"=="" set "MODELS=qwen3.5:9b"
set "ARMS=%~2"
if "%ARMS%"=="" set "ARMS=bare,contexto,nucleo,brainlab"
set "REPEAT=%~3"
if "%REPEAT%"=="" set "REPEAT=1"
echo Modelos: %MODELS%
echo Bracos:  %ARMS%   Repeticoes: %REPEAT%
echo Modelos instalados:
ollama list
echo.
echo Cerca de 1 hora por modelo com os 4 bracos. Resultados parciais em lab_data\viabilidade\ (report.md).
echo.
.venv\Scripts\python.exe viability\run.py --models %MODELS% --arms %ARMS% --repeat %REPEAT%
echo.
echo Depois: abra avaliacao_cega.md, preencha notas.csv e rode
echo   .venv\Scripts\python.exe viability\run.py --consolidar lab_data\viabilidade\PASTA
echo Para recalcular a pontuacao de uma pasta antiga sem rerodar:
echo   .venv\Scripts\python.exe viability\run.py --repontuar lab_data\viabilidade\PASTA
echo Envie a pasta inteira em ZIP (report.md, report.json, runs, notas.csv).
pause
