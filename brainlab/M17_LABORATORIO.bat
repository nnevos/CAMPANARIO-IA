@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
rem M17 (V4): laboratorio experimental. Ollama aberto. Tudo roda numa pasta TEMPORARIA nova: os dados, conversas e
rem configuracoes do usuario nao sao lidos nem alterados.
rem Sem argumentos, na ordem:
rem   1. componentes (deterministico)
rem   2. hardware: contexto 4k..32k (GPU, tokens/s)
rem   3. experimentos A (v3), B (evidencia de gabarito) e C (v4) nos casos dev+val da m168
rem   4. conversas longas m169 indep3 no v4 (compare com o registro do v3 ja enviado)
rem Exemplos:
rem   M17_LABORATORIO.bat --experimento C --so dev_regra_excecao_idade
rem   M17_LABORATORIO.bat --experimento D --modelo qwen3:14b
rem   M17_LABORATORIO.bat --conversas v4 --conjunto indep
rem   M17_LABORATORIO.bat --hardware
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado. Rode SETUP.bat primeiro.
  pause & exit /b 1
)
if "%~1"=="" (
  .venv\Scripts\python.exe viability\m17_laboratorio.py --componentes
  .venv\Scripts\python.exe viability\m17_laboratorio.py --hardware
  for %%E in (A B C) do .venv\Scripts\python.exe viability\m17_laboratorio.py --experimento %%E
  .venv\Scripts\python.exe viability\m17_laboratorio.py --conversas v4 --conjunto indep3
) else (
  .venv\Scripts\python.exe viability\m17_laboratorio.py %*
)
echo.
echo Envie os arquivos docs\validacao\m17_*.jsonl e m169_*.jsonl indicados acima.
pause
