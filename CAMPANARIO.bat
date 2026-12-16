@echo off
setlocal
rem Campanario: abre o produto pelo brainlab\START.bat (ambiente unico em brainlab\.venv).
set "ROOT=%~dp0"
if not exist "%ROOT%brainlab\.venv\Scripts\python.exe" (
 echo Ambiente nao encontrado. Rode INSTALAR_CAMPANARIO.bat uma vez e depois este arquivo.
 pause
 exit /b 2
)
call "%ROOT%brainlab\START.bat"
exit /b %errorlevel%
