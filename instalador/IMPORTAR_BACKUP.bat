@echo off
setlocal
chcp 65001 >nul
rem Importa um backup pessoal (conversas, memorias, documentos, configuracoes) feito por EXPORTAR_BACKUP.bat.
rem Confere o backup inteiro antes; guarda os dados atuais ao lado (nada e apagado). Feche o Campanario antes.
set "PY=%~dp0..\brainlab\.venv\Scripts\python.exe"
if not exist "%PY%" (echo Rode o instalador primeiro ^(INSTALAR_CAMPANARIO.bat^). & pause & exit /b 1)
set "ORIGEM=%~1"
if "%ORIGEM%"=="" set /p "ORIGEM=Pasta do backup (campanario_backup_...): "
"%PY%" "%~dp0backup_pessoal.py" importar "%ORIGEM%"
set "RC=%errorlevel%"
pause
exit /b %RC%
