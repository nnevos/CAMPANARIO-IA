@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Campanario - experimento: fluxo completo x fluxo simples
rem Experimento controlado da sessao 7: mesmo modelo, mesmas suites, com e sem plano/requisitos/secoes.
rem Uso: EXPERIMENTO_FLUXO.bat [modelo] [repeticoes] [critico opcional]
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado. Rode SETUP.bat primeiro.
  pause & exit /b 1
)
if exist "brainlab.env" for /f "usebackq eol=# tokens=1,* delims==" %%A in ("brainlab.env") do set "%%A=%%B"
set "MODEL=%~1"
if "%MODEL%"=="" set "MODEL=qwen3.5:9b"
set "REPEAT=%~2"
if "%REPEAT%"=="" set "REPEAT=2"
set "CRITIC="
if not "%~3"=="" set "CRITIC=--critic %~3"
echo Modelo: %MODEL%   Repeticoes: %REPEAT%   Critico: %~3
echo === Suite controlada (completo x simples) ===
.venv\Scripts\python.exe evals\run_eval.py --suite controlada --models %MODEL% --repeat %REPEAT% --variants completo,simples %CRITIC%
echo === Suite geral (completo x simples) ===
.venv\Scripts\python.exe evals\run_eval.py --suite geral --models %MODEL% --repeat %REPEAT% --variants completo,simples %CRITIC%
echo Concluido. Envie as pastas de lab_data\evals\ (ou o ZIP de cada avaliacao) e o "Exportar diagnostico".
pause
