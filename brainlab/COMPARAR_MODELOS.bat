@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Campanario - comparacao de modelos
rem Compara modelos JA INSTALADOS nas duas suites controladas (nada e baixado: modelos ausentes sao pulados).
rem Uso: COMPARAR_MODELOS.bat [modelos separados por virgula] [repeticoes]
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado. Rode SETUP.bat primeiro.
  pause & exit /b 1
)
if exist "brainlab.env" for /f "usebackq eol=# tokens=1,* delims==" %%A in ("brainlab.env") do set "%%A=%%B"
set "MODELS=%~1"
if "%MODELS%"=="" set "MODELS=qwen3.5:9b,qwen3:14b,qwen2.5-coder:14b"
set "REPEAT=%~2"
if "%REPEAT%"=="" set "REPEAT=2"
echo Modelos: %MODELS%   Repeticoes: %REPEAT%
echo Isto pode levar varias horas. Os resultados parciais ficam em lab_data\evals\ e na aba de avaliacoes.
echo.
echo === Suite controlada ===
.venv\Scripts\python.exe evals\run_eval.py --suite controlada --models %MODELS% --repeat %REPEAT%
echo.
echo === Suite geral (dominios variados) ===
.venv\Scripts\python.exe evals\run_eval.py --suite geral --models %MODELS% --repeat %REPEAT%
echo.
echo Concluido. Abra o laboratorio (START.bat) e veja "Avaliacoes anteriores", ou lab_data\evals\.
pause
