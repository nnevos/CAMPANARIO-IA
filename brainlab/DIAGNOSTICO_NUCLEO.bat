@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Campanario - diagnostico do nucleo
rem Ambiente TECNICO de desenvolvimento/diagnostico (interface da sessao 9). Nao e o produto:
rem para usar o Campanario, abra START.bat. Usa os mesmos dados (campanario_dados).
if not exist ".venv\Scripts\python.exe" (echo Rode SETUP.bat primeiro. & pause & exit /b 1)
echo Diagnostico do nucleo em http://127.0.0.1:8771 (feche esta janela para encerrar)
.venv\Scripts\python.exe -m campanario_nucleo --abrir --porta 8771
pause
