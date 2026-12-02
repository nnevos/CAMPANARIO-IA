# DEVELOPMENT_PROGRESS — Campanário Brain Lab

> Arquivo de continuidade. Nova sessão: leia **Estado atual** e **Próxima tarefa prioritária**.
> Implementação anterior (R3.23, `src/campanario/`) preservada intacta como referência/legado.

## Estado atual (sessão 1 — 02/12/2026)

| Item | Estado |
|---|---|
| Brain Lab (`brainlab/`) | criado, independente do legado |
| Cognition Brain | **funcional mecanicamente**; **inteligência NÃO medida** (sem modelo real neste ambiente) |
| Execution / Perception / Communication | não iniciados (só a infraestrutura compartilhada está pronta para eles) |
| Testes sem LLM | 9/9 passam (`brainlab/tests`) |
| Eval com modelo real | preparado (`brainlab/evals/run_eval.py`, 8 casos). **Ainda não foi executado.** |
| Personas / Auto Forge | fora do escopo desta etapa (de propósito) |

---

## 1. Auditoria do legado (R3.23)

Escopo lido: documento de conceito V3.1, `AUDIT_PROGRESS.md`, CHANGELOGs, fluxo `chat/service.py::stream_turn`,
`chat/document_intent.py`, `utilities/table_analysis.py`, `model/`. 196 arquivos Python, ~34 mil linhas.
O ZIP enviado é idêntico ao repositório (exceto artefatos de build Android).

### Causa-raiz (comprovada por leitura de código)
**O modelo de linguagem nunca trabalhou com os dados. Ele só redigia o texto final.**

1. `ModelRequest` (`model/protocol.py`) não tem ferramentas; o adaptador Ollama só faz streaming de texto.
   O modelo não pode pedir mais evidências, ler a página vizinha, carregar uma tabela, calcular ou tentar de novo.
2. Toda a "compreensão" fica em heurísticas antes do modelo: `stream_turn` decide o caminho com regex
   (`document_request`, `implicit_document_request`, `web_intent.decide`, `_NO_WEB`, `_QUESTION`,
   `is_data_request`, `standalone_wake_target`, `capability_router.plan`). 15 módulos usam `re.compile`
   para intenção/roteamento.
3. A análise foi codificada à mão: `table_analysis.py` tem um dicionário de adjetivos
   (`'forte' -> ('forca','max')`, 7 temas), e `investigation.py` tem 6 estratégias fixas.
4. Consequência, e isso explica os **dois** sintomas:
   - quando a heurística não reconhece a pergunta → o modelo responde com o que já sabe → **invenção**
     (caso do Ocultista; achado #6 do AUDIT: `model_calls=1`, resposta inventada);
   - quando reconhece, mas não sabe analisar → o portão de evidência bloqueia → **recusa**
     (caso da "arma mais forte": `compare_items` → "0 itens comparáveis" → `DocumentLookupFailure`).
   Cada correção (R3.16 → R3.23) acrescentou mais um caso especial. Isso não generaliza para documentos inéditos.

### Outros problemas comprovados
- `chat/service.py` tem 1741 linhas; um único turno passa por wake word, web, ZIM, documento, dados, cérebros,
  guarda, auditoria e personas. É difícil saber qual camada produziu uma resposta.
- Validação com modelos simulados: 23 arquivos de teste usam `FakeModelProvider`. O próprio AUDIT declara que
  nunca houve medição com Ollama real nem com o livro real.
- O escopo cresceu (Ren'Py factory, mapas, Android, voz) antes do núcleo factual ser validado.

### Hipóteses verificadas e descartadas
- *Truncamento por `num_ctx`*: o adaptador legado envia `num_ctx` quando `model_context_window` está
  configurado (`config.py:148`). Não é a causa provável; o Brain Lab envia esse valor sempre.

### Hipóteses NÃO verificadas (dependem do PDF real)
- O PDF real de Ordem Paranormal pode ter tabelas como imagem ou com um layout que `pypdf` desmonta.
  O legado extraía só texto (`pypdf`). Para testar, ingerir o livro com Docling no Brain Lab (`brainlab docs`)
  e conferir se a tabela de progressão aparece estruturada.

### Inventário (destino no novo sistema)
| Componente legado | Classificação | Destino |
|---|---|---|
| Roteamento por regex (`document_intent`, `web_intent`, `data_intent`, `agents/router`) | introduz o problema | **descartar** da cognição (no máximo um atalho opcional para comandos como `/pesquisar`) |
| `table_analysis.py` / `investigation.py` (estratégias fixas) | parcial, não generaliza | **substituído** por pandas + agente; a ideia de tabelas tipadas continua |
| Busca FTS5/BM25 com stemming leve | funciona | **reimplementado** de forma compacta em `brainlab/.../store.py` |
| `action_claims.py`, `chat/trace.py` | boa ideia | conceito reaproveitado: ledger de evidências + registro JSON por execução |
| Adaptador Ollama (`think` no nível superior, `num_ctx`) | funciona | conhecimento reaproveitado em `shared/llm.py` |
| Kiwix/ZIM (Wikipedia offline), Meilisearch, SearXNG | não auditados a fundo | **futuras ferramentas** do Cognition Brain (busca externa/offline) |
| Voz, mapas, Android, Field PWA, Ren'Py | fora do núcleo | Perception/Communication/Apps; reavaliar depois das fases 1–3 |
| Agentes Morgana/Todd (`agents/`) | personas | fase 6; o núcleo não depende delas |

---

## 2. Open source: por que se reconstruía tudo e o que reutilizar

**Diagnóstico:** o legado tentou *imitar resultados* dos projetos externos (busca, citações, guardas) com
código próprio, sem adotar o princípio comum a todos eles: **o LLM opera num laço com ferramentas**
(raciocinar → agir → observar → repetir). Faltando esse laço, cada competência exigia mais código especial.

Análise por arquitetura (baseada na documentação pública e no conhecimento dos projetos; a engenharia reversa em
código-fonte nesta sessão foi feita **só no smolagents**, instalado e inspecionado):

| Projeto | Licença | O que faz bem | Decisão |
|---|---|---|---|
| **smolagents** (HF) | Apache-2.0 | CodeAgent: o modelo age escrevendo Python que chama ferramentas e manipula dados; interpretador AST restrito; `final_answer_checks`; memória de passos | **ADOTADO como motor** do Cognition Brain |
| **Docling** (IBM) | MIT | layout de PDF, tabelas estruturadas (TableFormer), OCR, DOCX/PPTX/HTML | **ADOTADO** como extrator preferencial (opcional; baixa modelos na 1ª execução) |
| **pdfplumber** | MIT | tabelas em PDF digital, leve | **ADOTADO** como alternativa quando o Docling não está instalado |
| Pydantic AI | MIT | saída tipada, ferramentas tipadas | não adotado agora (pydantic já valida o contrato); candidato se trocarmos o laço para tool-calling JSON |
| GPT Researcher | Apache-2.0 | planejador → subperguntas → pesquisa paralela → relatório | **referência** para a ferramenta de pesquisa web (próximas etapas) |
| Open Interpreter / OpenHands | AGPL-3.0 / MIT | execução de código, agente de engenharia em sandbox | referência para o Execution Brain e o Auto Forge (OpenHands: sandbox Docker + edição + testes) |
| RAGFlow | Apache-2.0 | "deep document understanding", chunking por template | pesado (Docker, ES/Infinity); ideia já coberta pelo Docling |
| AnythingLLM / Open WebUI / Khoj | MIT / BSD-3* / AGPL-3.0 | produtos completos (UI + RAG + agentes) | não usar como núcleo: o RAG deles é "recupera trechos → responde" de uma só vez, que é justamente o padrão que falhou. Open WebUI pode servir de **interface** futura via API |

\* Open WebUI tem cláusula de marca nas versões recentes; confira antes de redistribuir.

---

## 3. Arquitetura do Brain Lab

```
brainlab/
  campanario_lab/
    shared/        infraestrutura comum aos 4 cérebros: config, adaptadores de modelo (Ollama nativo)
    cognition/
      ingest.py    PDF(Docling→pdfplumber) DOCX XLSX CSV MD → blocos de texto + TABELAS (DataFrame)
      store.py     SQLite: trechos (FTS5 sem acentos) + tabelas (CSV) + embeddings opcionais; busca híbrida RRF
      tools.py     ferramentas reais do agente + EvidenceLedger (tudo que foi lido de fato)
      answer.py    contrato epistêmico + verificação mecânica
      brain.py     CodeAgent (smolagents) + instruções de método + registro JSON por execução
    cli.py         ingest | docs | ask | check
  evals/           fixtures inéditas geradas + 8 casos + run_eval.py (modelo real)
  tests/           testes sem LLM (mecânica, não inteligência)
```

**Fluxo de uma pergunta:** pergunta → CodeAgent decide (sem regex) → `list_documents`/`list_tables`/
`search_documents`/`read_context`/`read_page`/`load_table` → código pandas executado de verdade → observações →
novas buscas ou cálculos, se necessário → `final_answer(dict)` → **verificação**:
- `documented` exige fonte **lida nesta execução** e `quote` literal presente nela;
- `computed` exige código executado sem erro;
- `inferred` exige fontes; `hypothesis`/`unknown` são permitidos;
- responder só "desconhecido" sem ≥2 buscas ou sem carregar tabela é **rejeitado** (contra a recusa preguiçosa).
Se a verificação reprovar, o erro volta ao agente, que corrige (testado). Se o limite de passos acabar, a resposta
sai marcada como `[NAO VERIFICADO]`.

**Decisões técnicas**
- *CodeAgent em vez de tool-calling JSON*: analisar dados exige compor operações (filtrar, converter notação,
  ordenar). Em código isso é natural; em JSON exigiria uma ferramenta para cada operação, e voltaríamos às
  heurísticas.
- *API nativa `/api/chat` do Ollama* (adaptador próprio de cerca de 40 linhas) em vez do endpoint compatível com
  OpenAI: só a nativa aceita `num_ctx`. Sem isso, o Ollama corta o prompt sem avisar.
- *Nenhum classificador de intenção.* Palavras funcionais (stopwords) só ajudam o BM25.
- *Personas ausentes por construção*: as instruções são neutras; uma persona futura só mudará a expressão da
  resposta já verificada.
- *Preparado para o Auto Forge*: o registro JSON de cada execução (código, observações, erros, ferramentas) e os
  evals reprodutíveis formam a base para comparar uma versão com a anterior.

**Dependências:** smolagents 1.26, pandas, openpyxl, python-docx, pypdf, pdfplumber, httpx, pydantic;
opcional: docling. Dev: pytest, reportlab. Modelo: Ollama (`qwen3:14b` sugerido para 16 GB; alternativa
`qwen2.5-coder:14b`); embeddings opcionais `nomic-embed-text` ou `bge-m3`.

---

## 4. Resultados de testes (sessão 1, Linux, Python 3.12, sem GPU/Ollama)

`python -m pytest -q` → **9 passed**
- ingestão real de PDF (pdfplumber), DOCX, XLSX e MD com tabelas como DataFrames (colunas e linhas conferidas);
- deduplicação por hash; busca sem acento e com flexão;
- ferramentas registram evidências; a verificação rejeita fonte não lida, citação inventada, "desconhecido" sem
  investigação e `computed` sem código;
- laço completo com `ScriptedModel`: list_tables → load_table → cálculo pandas executado → resposta com fonte falsa
  **rejeitada** → corrigida → `status=ok`;
- contrato HTTP do adaptador Ollama contra um servidor falso (`num_ctx`, `stop`, papéis).

**Não validado:** competência com modelo real (este ambiente não tem acesso a ollama.com nem a huggingface.co);
o caminho Docling (não instalável aqui: torch + modelos do HF); embeddings.

---

## 5. Limitações conhecidas
- O executor local do smolagents restringe imports e operações, mas **não é um sandbox de SO**. Ele serve para
  analisar dados no Lab. Executar código arbitrário (Execution Brain) exige um sandbox de verdade (Docker/WSL ou
  processo isolado).
- pdfplumber: o texto de cada página fica antes das tabelas da página (a ordem fina se perde) e tabelas sem bordas
  podem não ser detectadas. Docling resolve melhor.
- PDFs escaneados exigem Docling com OCR.
- Busca semântica: implementada, mas não medida. Cosseno em Python puro (adequado até dezenas de milhares de
  trechos).
- Ainda não há memória persistente nem pesquisa web no Cognition Brain.

---

## 6. Próxima tarefa prioritária
1. **No Windows:** `powershell -ExecutionPolicy Bypass -File brainlab\scripts\setup_windows.ps1 -Docling`
   e depois `python evals\run_eval.py`. Envie `report.md` e os JSON de `lab_data/evals/<data>/runs/`
   dos casos que falharem.
2. Ingerir o **livro real** (`brainlab ingest livro.pdf`, depois `brainlab docs`) e fazer as duas perguntas
   históricas (o que o Ocultista recebe com 20% de NEX; qual a arma mais forte). Comparar com o legado.
3. Com base nos resultados: ajustar as instruções e as ferramentas (não o roteamento), testar 2 modelos
   (qwen3:14b × qwen2.5-coder:14b) e ligar os embeddings se a cobertura da busca for baixa.
4. Depois: ferramenta de pesquisa web/offline (SearXNG / Kiwix) com o mesmo ledger; memória persistente;
   e então o Execution Brain com sandbox real.
