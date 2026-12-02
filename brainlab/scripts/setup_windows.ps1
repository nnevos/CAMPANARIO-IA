# Campanario Brain Lab - preparo no Windows (PowerShell). Execute a partir da pasta brainlab:
#   powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1 [-Docling] [-Model qwen3:14b]
param([switch]$Docling, [string]$Model = "qwen3:14b", [string]$Embed = "")
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Instalando uv (gerenciador Python)..."
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}
uv venv --python 3.12 .venv
$extras = if ($Docling) { ".[dev,docling]" } else { ".[dev]" }
uv pip install --python .venv\Scripts\python.exe -e $extras

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Ollama nao encontrado. Instale: winget install Ollama.Ollama  (ou https://ollama.com/download)"
} else {
    ollama pull $Model
    if ($Embed) { ollama pull $Embed }
}

Write-Host "`n== Testes sem LLM =="
.venv\Scripts\python.exe -m pytest -q

Write-Host "`n== Proximo passo (modelo real) =="
Write-Host "  `$env:BRAINLAB_MODEL='$Model'"
if ($Embed) { Write-Host "  `$env:BRAINLAB_EMBED_MODEL='$Embed'" }
Write-Host "  .venv\Scripts\python.exe evals\run_eval.py --models $Model,qwen2.5-coder:14b,qwen3:8b"
Write-Host "  .venv\Scripts\python.exe -m campanario_lab.cli web   (http://127.0.0.1:8765)"
Write-Host "  .venv\Scripts\python.exe -m campanario_lab.cli ingest C:\caminho\do\livro.pdf"
Write-Host "  .venv\Scripts\python.exe -m campanario_lab.cli ask `"sua pergunta`" -v"
