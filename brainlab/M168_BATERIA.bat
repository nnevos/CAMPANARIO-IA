@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
rem M16.8: bateria geral (conhecimento, coordenacao, rotinas) com o modelo real. Ollama aberto.
rem Tudo roda numa pasta TEMPORARIA nova: os dados, conversas e configuracoes do usuario nao sao lidos nem alterados.
rem Sem argumentos: todas as partes, todos os conjuntos (dev, val, final), sementes de m168\casos.json.
rem Exemplos:
rem   M168_BATERIA.bat --coordenacao --rotinas
rem   M168_BATERIA.bat --conhecimento --conjunto dev
rem   M168_BATERIA.bat --conhecimento --estudar        (estuda os documentos antes: mais lento)
rem   M168_BATERIA.bat --rotinas --backend openai --url http://127.0.0.1:8080 --modelo gpt-oss-20b
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado. Rode SETUP.bat primeiro.
  pause & exit /b 1
)
if "%~1"=="" (
  .venv\Scripts\python.exe viability\m168_bateria.py --componentes --coordenacao --rotinas --conhecimento
) else (
  .venv\Scripts\python.exe viability\m168_bateria.py %*
)
echo.
echo Envie os arquivos docs\validacao\m168_*.jsonl indicados acima.
pause
