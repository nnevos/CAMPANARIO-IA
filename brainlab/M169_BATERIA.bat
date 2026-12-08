@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
rem M16.9: conversas longas com documentos (Morgana e Todd), com o MODELO REAL. Ollama aberto.
rem Tudo roda numa pasta TEMPORARIA nova: os dados, conversas e configuracoes do usuario nao sao lidos nem alterados.
rem Sem argumentos: componentes (deterministico) e conversas dos quatro conjuntos (dev, indep, indep2, indep3). Demora:
rem sao 123 turnos com o gpt-oss:20b; para testar antes, use --ate 3. indep3 (M16.10): conjunto novo, so mede.
rem Exemplos:
rem   M169_BATERIA.bat --conversas --conjunto indep
rem   M169_BATERIA.bat --conversas --conjunto dev --ate 3
rem   M169_BATERIA.bat --conversas --conjunto indep2 --backend openai --url http://127.0.0.1:8080 --modelo gpt-oss-20b
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado. Rode SETUP.bat primeiro.
  pause & exit /b 1
)
if "%~1"=="" (
  for %%C in (dev indep indep2 indep3) do (
    .venv\Scripts\python.exe viability\m169_bateria.py --componentes --conjunto %%C
    .venv\Scripts\python.exe viability\m169_bateria.py --conversas --conjunto %%C
  )
) else (
  .venv\Scripts\python.exe viability\m169_bateria.py %*
)
echo.
echo Envie os arquivos docs\validacao\m169_*.jsonl indicados acima.
pause
