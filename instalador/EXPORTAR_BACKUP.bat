@echo off
setlocal
chcp 65001 >nul
rem Exporta os dados pessoais do Campanario (bancos com copia consistente, documentos, configuracoes) para uma
rem pasta - de preferencia num disco externo. Nada e alterado na origem. Manifesto com SHA-256 de cada arquivo.
set "PY=%~dp0..\brainlab\.venv\Scripts\python.exe"
if not exist "%PY%" (echo Ambiente nao encontrado ^(brainlab\.venv^). & pause & exit /b 1)
set "DESTINO=%~1"
if "%DESTINO%"=="" set /p "DESTINO=Pasta de destino (ex.: E:\BACKUPS): "
"%PY%" "%~dp0backup_pessoal.py" exportar "%DESTINO%" --incluir-legado
set "RC=%errorlevel%"
pause
exit /b %RC%
