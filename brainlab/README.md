# Campanário Brain Lab

Ambiente para desenvolver e validar cada cérebro do Campanário de forma independente.
Primeiro cérebro: **Cognition Brain** (compreensão, investigação, análise e verificação sobre documentos locais).

Decisões, auditoria e progresso: [`../DEVELOPMENT_PROGRESS.md`](../DEVELOPMENT_PROGRESS.md).

## Instalação (Windows)

```powershell
cd brainlab
powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1 -Docling -Model qwen3:14b
```

Requisitos: [Ollama](https://ollama.com/download) instalado. O Docling baixa seus modelos de layout na primeira
execução e depois funciona offline.

## Uso

```powershell
.venv\Scripts\python.exe -m campanario_lab.cli check
.venv\Scripts\python.exe -m campanario_lab.cli ingest C:\livros\manual.pdf C:\planilhas
.venv\Scripts\python.exe -m campanario_lab.cli docs
.venv\Scripts\python.exe -m campanario_lab.cli ask "Qual a arma mais forte?" -v
.venv\Scripts\python.exe evals\run_eval.py            # avaliação com modelo real
.venv\Scripts\python.exe -m pytest -q                 # testes de mecânica (sem LLM)
```

Variáveis: `BRAINLAB_MODEL` (padrão `qwen3:14b`), `BRAINLAB_NUM_CTX` (16384), `BRAINLAB_EMBED_MODEL`
(vazio = só BM25; ex. `nomic-embed-text`), `BRAINLAB_DATA_DIR` (`./lab_data`), `BRAINLAB_MAX_STEPS` (12),
`BRAINLAB_OLLAMA_URL`.

Cada pergunta gera um registro em `lab_data/runs/*.json` com o código executado, as observações, os erros, as
ferramentas usadas e a resposta verificada. Envie esses arquivos quando algo der errado.

## Tipos de afirmação na resposta
`FATO DOCUMENTADO` (citação literal verificada) · `CÁLCULO` (código executado) · `INFERÊNCIA` (conclusão com
fontes) · `HIPÓTESE` · `DESCONHECIDO` (depois de investigar).
