@echo off
setlocal
rem Instalador do Campanario. Funciona de dois jeitos:
rem  - dentro do repositorio (este arquivo ao lado de instalador\): instala/repara nesta pasta;
rem  - sozinho (baixado do GitHub num Windows novo): baixa o instalador e clona o repositorio em Documentos\GitHub.
rem Parametros extras sao repassados (ex.: INSTALAR_CAMPANARIO.bat -Perfil completo -Sim).
set "PS1=%~dp0instalador\instalar.ps1"
if exist "%PS1%" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" -Destino "%~dp0." %*
) else (
  echo Baixando o instalador do GitHub...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -UseBasicParsing 'https://raw.githubusercontent.com/nnevos/CAMPANARIO-IA/refactor/arquitetura-hibrida/instalador/instalar.ps1' -OutFile \"$env:TEMP\instalar_campanario.ps1\""
  if errorlevel 1 (echo Nao foi possivel baixar o instalador. Confira a internet. & pause & exit /b 1)
  powershell -NoProfile -ExecutionPolicy Bypass -File "%TEMP%\instalar_campanario.ps1" %*
)
set "RC=%errorlevel%"
pause
exit /b %RC%
