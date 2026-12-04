@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
rem M16.6: estudo de documento e cenarios com o modelo real (Ollama aberto, Campanario FECHADO para --estudar)
rem   --estudar capital   estuda o documento nos dados reais (demora: uma chamada ao modelo por parte)
rem   --modelo            roda os cenarios de viability\m166_casos.json numa COPIA dos dados
rem   --atualizacao capital  confere a invalidacao das fichas ao reprocessar (numa COPIA)
rem Exemplo: M166_ESTUDO.bat --estudar capital --modelo
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado. Rode SETUP.bat primeiro.
  pause & exit /b 1
)
.venv\Scripts\python.exe viability\m166_estudo.py %*
echo.
echo Envie os arquivos docs\validacao\m166_*.jsonl indicados acima.
pause
