@echo off
setlocal
rem Campanario (sessao 10b): o produto unificado abre pelo brainlab\START.bat (navegador).
rem Sem o ambiente do brainlab, cai na janela nativa antiga com o Python externo (CAMPANARIO-PYTHON).
set "ROOT=%~dp0"
if exist "%ROOT%brainlab\.venv\Scripts\python.exe" (
 call "%ROOT%brainlab\START.bat"
 exit /b %errorlevel%
)
set "PYTHON=%ROOT%..\CAMPANARIO-PYTHON\.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
 echo Ambiente nao encontrado. Rode brainlab\SETUP.bat uma vez e depois este arquivo.
 pause
 exit /b 2
)
set "PYTHONPATH=%ROOT%src;%ROOT%brainlab;%PYTHONPATH%"
cd /d "%ROOT%"
echo CAMPANARIO - inicializando pelo Python externo existente.
"%PYTHON%" -m campanario.app.desktop
if errorlevel 1 (
 echo.
 echo Erro de inicializacao acima. Nenhum ambiente foi reinstalado.
 pause
 exit /b 1
)
exit /b 0
