@echo off
setlocal
rem Campanario - checkpoint local antes de experimentos (sessao 13).
rem Copia para BACKUP_CAMPANARIO_<data>\ (pasta ignorada pelo git; NUNCA envie ao GitHub):
rem   - dados do nucleo: conversas, memorias, agentes, perfis, biblioteca (brainlab\campanario_dados ou CAMPANARIO_NUCLEO_DADOS)
rem   - dados do Campanario anterior (%LOCALAPPDATA%\Campanario)
rem   - configuracoes locais (.env), versao do codigo (git), pacotes do Python (pip freeze)
rem   - identificacao do modelo no Ollama (ollama list, Modelfile e template do gpt-oss:20b)
rem Os pesos do modelo NAO sao copiados: o gpt-oss:20b original nunca e alterado; variantes usam outro nome.
set "ROOT=%~dp0"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HHmm"') do set "STAMP=%%i"
set "DEST=%ROOT%BACKUP_CAMPANARIO_%STAMP%"
mkdir "%DEST%" 2>nul
echo Criando checkpoint em %DEST%

set "NUCLEO=%CAMPANARIO_NUCLEO_DADOS%"
if "%NUCLEO%"=="" set "NUCLEO=%ROOT%brainlab\campanario_dados"
if exist "%NUCLEO%" robocopy "%NUCLEO%" "%DEST%\nucleo_dados" /E /R:1 /W:1 /NFL /NDL /NJH /NP >nul
if exist "%LOCALAPPDATA%\Campanario" robocopy "%LOCALAPPDATA%\Campanario" "%DEST%\legado_dados" /E /R:1 /W:1 /NFL /NDL /NJH /NP >nul
if exist "%ROOT%.env" copy /y "%ROOT%.env" "%DEST%\env.txt" >nul
if exist "%ROOT%brainlab\.env" copy /y "%ROOT%brainlab\.env" "%DEST%\brainlab_env.txt" >nul

git -C "%ROOT%." rev-parse HEAD > "%DEST%\git_commit.txt" 2>nul
git -C "%ROOT%." branch --show-current >> "%DEST%\git_commit.txt" 2>nul
if exist "%ROOT%brainlab\.venv\Scripts\python.exe" "%ROOT%brainlab\.venv\Scripts\python.exe" -m pip freeze > "%DEST%\pip_freeze.txt" 2>nul

where ollama >nul 2>nul
if not errorlevel 1 (
 ollama list > "%DEST%\ollama_list.txt" 2>nul
 ollama show gpt-oss:20b --modelfile > "%DEST%\gpt-oss-20b.Modelfile" 2>nul
 ollama show gpt-oss:20b --template > "%DEST%\gpt-oss-20b.template.txt" 2>nul
)

echo.
echo Checkpoint pronto: %DEST%
echo Para restaurar: feche o Campanario, copie nucleo_dados de volta para a pasta de dados
echo e volte o codigo com:  git checkout checkpoint-s12-estavel
pause
