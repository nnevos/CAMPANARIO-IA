@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
rem O proprio UPDATE.bat pode ser substituido durante a atualizacao (git pull / copia do ZIP), e o cmd le o
rem arquivo .bat enquanto executa: por isso ele roda a partir de uma copia temporaria (sem "call", nao volta).
if /i not "%~1"=="--from-temp" (
  copy /y "%~f0" "%TEMP%\brainlab_update_run.bat" >nul
  "%TEMP%\brainlab_update_run.bat" --from-temp "%~dp0" "%~1"
)
set "HERE=%~2"
set "ARGZIP=%~3"
cd /d "%HERE%"
title Campanario - Atualizacao
echo ============================================================
echo  Atualizacao do Campanario
echo  Preserva: .venv (ambiente), campanario_dados (conversas, documentos,
echo  memoria), lab_data (Brain Lab) e brainlab.env (configuracoes locais).
echo ============================================================
set "ROOT=%HERE%.."

rem --- Caminho 1: pasta clonada pelo Git (GitHub Desktop)
if exist "%ROOT%\.git" (
  where git >nul 2>nul
  if not errorlevel 1 (
    echo Atualizando pelo Git...
    git -C "%ROOT%" pull --ff-only || (echo ERRO no git pull. Resolva no GitHub Desktop e rode de novo. & pause & exit /b 1)
    goto deps
  )
  echo Pasta do Git detectada, mas o git nao esta no PATH. Use "Fetch/Pull" no GitHub Desktop
  echo e depois rode este UPDATE.bat novamente, ou informe um ZIP abaixo.
)

rem --- Caminho 2: ZIP da nova versao (arraste o ZIP sobre este arquivo ou informe o caminho)
set "ZIP=%ARGZIP%"
if "%ZIP%"=="" set /p "ZIP=Caminho do ZIP da nova versao (Enter para so reinstalar dependencias): "
if "%ZIP%"=="" goto deps
set "ZIP=%ZIP:"=%"
if not exist "%ZIP%" (echo ZIP nao encontrado: %ZIP% & pause & exit /b 1)
set "TMPX=%TEMP%\brainlab_update_%RANDOM%"
echo Extraindo...
powershell -NoProfile -Command "Expand-Archive -LiteralPath '%ZIP%' -DestinationPath '%TMPX%' -Force" || (echo ERRO ao extrair & pause & exit /b 1)
set "SRC="
if exist "%TMPX%\brainlab\pyproject.toml" set "SRC=%TMPX%"
if not defined SRC for /d %%D in ("%TMPX%\*") do if exist "%%D\brainlab\pyproject.toml" set "SRC=%%D"
if not defined SRC (echo O ZIP nao contem a pasta brainlab. & rmdir /s /q "%TMPX%" & pause & exit /b 1)
echo Copiando arquivos novos (sem apagar .venv, lab_data e configuracoes)...
robocopy "%SRC%\brainlab" "%HERE%." /E /XD .venv lab_data campanario_dados __pycache__ .pytest_cache /XF brainlab.env /NFL /NDL /NJH /NJS /NP
if errorlevel 8 (echo ERRO na copia & pause & exit /b 1)
robocopy "%SRC%" "%ROOT%" *.md *.json *.bat *.toml /NFL /NDL /NJH /NJS /NP >nul
rem Produto oficial (sessao 10b): interface e servidor em src\ (sem apagar arquivos locais do usuario)
if exist "%SRC%\src" robocopy "%SRC%\src" "%ROOT%\src" /E /XD __pycache__ .pytest_cache /NFL /NDL /NJH /NJS /NP >nul
if exist "%SRC%\tests" robocopy "%SRC%\tests" "%ROOT%\tests" /E /XD __pycache__ .pytest_cache /NFL /NDL /NJH /NJS /NP >nul
rmdir /s /q "%TMPX%"

:deps
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado: executando SETUP.bat...
  call SETUP.bat
  exit /b !errorlevel!
)
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
set "EXTRAS=dev"
.venv\Scripts\python.exe -c "import docling" >nul 2>nul && set "EXTRAS=dev,docling"
.venv\Scripts\python.exe -c "import faster_whisper" >nul 2>nul && set "EXTRAS=%EXTRAS%,voz"
.venv\Scripts\python.exe -c "import nvidia.cublas" >nul 2>nul && set "EXTRAS=%EXTRAS%,gpu"
echo Atualizando dependencias (%EXTRAS%)...
rem versoes testadas (instalador\restricoes.txt); caminho relativo porque o uv le errado um -c absoluto com espaco
set "RESTR="
if exist "..\instalador\restricoes.txt" set "RESTR=-c ..\instalador\restricoes.txt"
uv pip install --python .venv\Scripts\python.exe -e ".[%EXTRAS%]" %RESTR% || (echo ERRO nas dependencias & pause & exit /b 1)
echo Rodando testes de infraestrutura...
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
if errorlevel 1 (
  echo ATENCAO: atualizacao aplicada, mas ha testes reprovados. Envie as linhas FAILED.
  pause & exit /b 2
)
echo Atualizacao concluida. Use START.bat.
pause
exit /b 0
