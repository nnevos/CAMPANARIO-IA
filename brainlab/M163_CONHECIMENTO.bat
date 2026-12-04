@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
rem M16.3: diagnostico do conhecimento local (so leitura) e, opcionalmente:
rem   --reprocessar todos   refaz a extracao dos documentos (feche o Campanario antes)
rem   --modelo              roda os casos fixos com o modelo real numa COPIA dos dados (Ollama aberto)
rem Exemplo completo: M163_CONHECIMENTO.bat --reprocessar todos --modelo
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado. Rode SETUP.bat primeiro.
  pause & exit /b 1
)
.venv\Scripts\python.exe viability\m163_conhecimento.py %*
echo.
echo Envie os arquivos docs\validacao\m163_*.jsonl indicados acima.
pause
