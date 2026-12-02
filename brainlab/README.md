# Campanário Brain Lab

Ambiente para desenvolver e validar cada cérebro do Campanário de forma independente.
Primeiro cérebro: **Cognition Brain** (compreensão, investigação, análise e verificação sobre documentos locais).

Decisões, auditoria e progresso: [`../DEVELOPMENT_PROGRESS.md`](../DEVELOPMENT_PROGRESS.md).

## Instalação e uso (Windows)

1. **`SETUP.bat`** (duplo clique): instala tudo o que é necessário. Docling, Ollama e modelos são opcionais e
   perguntados durante a instalação. Pode ser repetido sem problemas.
2. **`START.bat`** (duplo clique): inicia o Ollama, se necessário, e abre o laboratório em http://127.0.0.1:8765.
   Se o laboratório já estiver aberto, só abre o navegador; se a porta estiver ocupada por outro programa, usa a
   próxima livre (nada é encerrado).
3. **`UPDATE.bat`** (atualizar sem reinstalar): com git, faz `git pull`; sem git, arraste o ZIP novo sobre o
   `UPDATE.bat` (ou informe o caminho). Preserva `.venv`, `lab_data` (documentos, registros, avaliações) e
   `brainlab.env`; reinstala dependências e roda os testes.
4. **`COMPARAR_MODELOS.bat [modelos] [repetições]`**: benchmark das suítes controlada e geral com os modelos já
   instalados.
5. **`EXPERIMENTO_FLUXO.bat [modelo] [repetições] [crítico]`**: experimento controlado, fluxo completo × simples.
6. **`VIABILIDADE.bat [modelos] [braços] [repetições]`** (sessão 8; ver `ARCHITECTURE_REVIEW.md`): experimento de
   viabilidade com modelos reais. Braços: `bare` (só o modelo), `contexto` (documentos no prompt), `nucleo` (laço
   mínimo de tool-calling nativo) e `brainlab` (sistema atual). Usa 30 casos, gerais e de documentos. Gera
   `report.md` e uma **avaliação cega** (`avaliacao_cega.md`, a preencher em `notas.csv`). Depois, consolide as notas:
   ```bash
   .venv\Scripts\python.exe viability\run.py --consolidar lab_data\viabilidade\PASTA
   ```
   Livro real: `--docs-dir PASTA --cases viability\casos_livro_real.json`.
   llama.cpp ou LM Studio: `--backend openai --url http://127.0.0.1:8080`.

A versão em execução aparece no painel (código `xxxxxxxxxx`). Ela identifica os arquivos carregados mesmo quando a
atualização foi feita por ZIP sobre um clone git: nesse caso o commit do git aparece como "alterado".
Para enviar conversas do chat, use **Exportar diagnóstico completo** (o ZIP da avaliação não tem as conversas).

Configurações locais: copie `brainlab.env.example` para `brainlab.env` (linhas `NOME=valor`), lido pelo START.

Nenhum modelo específico é obrigatório: a interface lista os modelos instalados no Ollama e permite instalar
outros. Verificação do ambiente a qualquer momento: `.venv\Scripts\python.exe -m campanario_lab.cli doctor`.
O Docling baixa seus modelos de layout na primeira execução e depois funciona offline.
(Alternativa antiga em PowerShell: `scripts\setup_windows.ps1`.)

## Uso

```powershell
.venv\Scripts\python.exe -m campanario_lab.cli check
.venv\Scripts\python.exe -m campanario_lab.cli ingest C:\livros\manual.pdf C:\planilhas
.venv\Scripts\python.exe -m campanario_lab.cli docs
.venv\Scripts\python.exe -m campanario_lab.cli ask "Qual a arma mais forte?" -v --model qwen3:14b --docs 1,2
.venv\Scripts\python.exe -m campanario_lab.cli web  # laboratório em http://127.0.0.1:8765
.venv\Scripts\python.exe evals\run_eval.py --models qwen3.5:9b,qwen3:14b --suite geral --repeat 2
.venv\Scripts\python.exe -m pytest -q                 # testes de mecânica (sem LLM)
```

Variáveis: `BRAINLAB_MODEL` (padrão `qwen3:14b`), `BRAINLAB_NUM_CTX` (16384), `BRAINLAB_EMBED_MODEL`
(`auto` = usa um modelo de embedding instalado, ex. embeddinggemma; `off` = só BM25; ou o nome),
`BRAINLAB_DATA_DIR` (`./lab_data`), `BRAINLAB_MAX_STEPS` (12), `BRAINLAB_EXTRA_STEPS` (4, usados só enquanto há
progresso), `BRAINLAB_PDF_ENGINE` (`auto` | `pdfplumber`), `BRAINLAB_AUTO_CONTINUE` (1: uma continuação automática quando a resposta fica parcial com progresso; 0 desliga), `BRAINLAB_OLLAMA_URL`.
Documentos importados antes de haver modelo de embedding: painel "Busca semântica" → "gerar para N trechos".

Na interface: a importação roda em segundo plano com etapas, progresso, tempo e botão cancelar (o OCR do Docling
só é usado nas páginas sem camada de texto); o envio de perguntas fica bloqueado até o documento estar disponível;
a investigação mostra ao vivo o modelo, o código executado e as ferramentas; o benchmark mostra o progresso por
pergunta e modelo, grava os resultados a cada caso e oferece downloads (Markdown, JSON, ZIP) e o histórico.

Resposta incompleta: aparece como **parcial**, com a lista do que falta e o botão **"continuar o que falta"**, que
retoma o plano, as seções e as evidências sem repetir o que já foi entregue. Entregáveis longos (fichas, relatórios)
são escritos por seções. Em "fontes, tipos de afirmação e verificação": como o pedido foi entendido, a lista de
requisitos e a avaliação da entrega.

Cada pergunta gera um registro em `lab_data/runs/*.json` com o código executado, as observações, os erros, as
ferramentas usadas e a resposta verificada. Envie esses arquivos quando algo der errado.

## Tipos de afirmação na resposta
`FATO DOCUMENTADO` (citação literal verificada) · `CÁLCULO` (valor impresso por código executado) · `INFERÊNCIA`
(conclusão com base e raciocínio, sem citação literal) · `ESTIMATIVA` (com premissas) · `HIPÓTESE` ·
`DESCONHECIDO` (só depois de investigar).

## Estrutura
`core/` contratos neutros · `engines/` motor (smolagents) · `sandbox/` execução isolada · `cognition/` documentos,
busca, ferramentas, verificação, crítico · `shared/` configuração e modelos · `web/` laboratório · `evaluation.py`.
Segurança: o código gerado roda num processo separado, sem acesso a arquivos ou rede e com tempo limitado; ainda não
é isolamento de SO completo (ver ARCHITECTURE.md §9).
