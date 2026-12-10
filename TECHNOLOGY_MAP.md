# TECHNOLOGY_MAP — Campanário


> **M17 (V4):**
> - saída estruturada pelo parâmetro `format` (JSON Schema) do Ollama e `response_format` json_schema no backend
>   compatível com OpenAI: **D** (documentação), **E** só com backend roteirizado;
> - backup pela API `sqlite3.Connection.backup`: **E**;
> - leitura de fórmulas e valores em cache com openpyxl (`data_only` False/True): **E**.
>
> Nenhuma dependência nova.
Nível de evidência de cada item:
- **E** = executado neste projeto (com teste ou execução real)
- **C** = código-fonte inspecionado (baixado do PyPI e lido)
- **D** = avaliado só pela documentação ou pelo conhecimento público do projeto

Nenhum modelo de linguagem foi executado até agora (o ambiente de desenvolvimento não alcança ollama.com nem
huggingface.co).

## 1. Em uso no Brain Lab

| Tecnologia | Licença | Evid. | Papel | Observação crítica |
|---|---|---|---|---|
| smolagents 1.26 (CodeAgent) | Apache-2.0 | E+C | motor do laço cognitivo, atrás de `ReasoningEngine` | ver §3 |
| Ollama (API nativa `/api/chat`, `/api/tags`, `/api/ps`, `/api/embed`) | MIT | E (contrato HTTP contra servidor falso) | servidor de modelos | `num_ctx` só pela API nativa |
| SQLite + FTS5 (`unicode61 remove_diacritics`) | domínio público | E | base de conhecimento, busca lexical | sem servidor; suficiente para o volume pessoal |
| pdfplumber | MIT | E | tabelas de PDF digital | perde a ordem fina texto×tabela; tabelas sem borda falham |
| Docling | MIT | D (wheel baixado, é metapacote) | extração preferencial (layout, TableFormer, OCR) | instalação pesada (torch); modelos baixados na 1ª execução |
| python-docx, openpyxl, pandas | MIT/BSD | E | DOCX, XLSX, análise | — |
| FastAPI + uvicorn | MIT/BSD | E | interface do laboratório | — |
| pydantic | MIT | E | contrato da resposta | — |

## 2. Projetos investigados

| Projeto | Licença | Evid. | O que foi verificado | Uso proposto |
|---|---|---|---|---|
| **Khoj** 1.42 | AGPL-3.0 | C | `routers/research.py`: laço de pesquisa iterativa (`apick_next_tool`, `KHOJ_RESEARCH_ITERATIONS` = 5); ferramentas: busca em documentos, busca online, leitura de páginas, `run_code`; execução de código em **sandbox externo** (Terrarium/Pyodide ou E2B), não no processo | confirma o padrão laço + ferramentas; referência para a ferramenta de pesquisa web. AGPL: não copiar código para um núcleo de licença diferente |
| **mem0** 2.2 | Apache-2.0 | C | `configs/prompts.py`: memória por **extração de fatos** + decisão **ADD/UPDATE/DELETE/NONE** comparando com memórias existentes; `memory/main.py`: histórico de alterações em SQLite | padrão adotado no desenho da consolidação de memória; avaliar uso direto da biblioteca na fase de memória |
| **Graphiti** 0.32 | Apache-2.0 | C | `edges.py`: fatos com `valid_at` / `invalid_at` (validade temporal; contradição invalida em vez de apagar) | padrão adotado para memória semântica; a biblioteca exige Neo4j/FalkorDB, então adiado |
| **GPT Researcher** 0.17 | Apache-2.0 | C (estrutura) | `skills/researcher.py`: `plan_research` → subperguntas → `conduct_research` → relatório; retrievers plugáveis (inclui SearXNG) | candidato a **ferramenta** de pesquisa web profunda (chamada pelo laço), com saída entrando no ledger |
| **OpenHands** 1.11 | MIT | C (só metadados/estrutura do servidor) | pacote do app-servidor; o runtime fica em Docker | candidato a motor de execução do Auto Forge (como ferramenta) |
| Letta (MemGPT) | Apache-2.0 | D | o pacote no PyPI é agora um cliente (`letta_code`); conceito de blocos de memória editáveis pelo agente | conceito de "memória como ferramenta" adotado |
| Pydantic AI | MIT | D (wheel baixado, não lido) | agentes com saída tipada, tool-calling | alternativa de motor se o tool-calling JSON vencer nas avaliações |
| LangGraph | MIT | D (wheel baixado, não lido) | grafos de estado explícitos | útil para fluxos **fixos** (consolidação de memória, pipeline do Auto Forge); não para raciocínio aberto |
| Open Interpreter 0.4 | AGPL-3.0 | D | execução de código local com aprovação | referência de UX de aprovação; AGPL |
| AnythingLLM | MIT | D | workspaces, conectores de documentos, agentes simples, API | referência de gestão de workspaces e conectores; o RAG em um passo não serve como núcleo |
| Open WebUI | BSD-3 + cláusula de marca | D (não está no PyPI com esse nome) | interface madura, usuários, modelos Ollama, *pipelines*, memória simples | candidata a **interface de conversa futura**, ligada ao núcleo por API compatível com OpenAI |
| RAGFlow | Apache-2.0 | D | entendimento profundo de documentos, chunking por template | pesado (Docker, ES/Infinity); o Docling cobre a extração |
| Thoth, JARVIS, MemoryWebAssistant, LocalMind (conceito V3.1) | — | não localizados | — | — |
| Kiwix/ZIM (legado) | GPL | C (código do legado) | Wikipédia offline | futura ferramenta de conhecimento offline |
| faster-whisper, Piper, Wyoming | MIT | D | STT/TTS locais, protocolo de satélites de voz | família Comunicação / terminal RPi |
| Tailscale/WireGuard, MQTT (Mosquitto) | BSD/GPL/EPL | D | acesso remoto privado; dispositivos | fase 7 |

**Por que o legado "reconstruía o que já existe":** ele imitava os *resultados* desses projetos (citações, busca,
guardas) com código próprio, sem adotar o mecanismo comum a todos (Khoj, GPT Researcher, OpenHands, smolagents):
**um modelo operando num laço com ferramentas**. Sem o laço, cada competência pedia mais código especial.

## 3. smolagents: avaliação crítica

**A favor:**
- o CodeAgent compõe operações em Python (filtrar, converter notações, calcular). É o que análise de dados exige
  sem criar uma ferramenta para cada operação;
- é pequeno e legível;
- tem `final_answer_checks`, que permitiu a correção guiada pela verificação;
- é independente de provedor (Ollama via adaptador próprio).

**Limitações encontradas (comprovadas):**
1. O executor local **não é sandbox**: leitura e gravação de arquivos via pandas/numpy funcionaram (teste
   reproduzido). Corrigido com o `SubprocessExecutor` próprio.
2. O timeout em thread não mata o código (está na documentação do próprio smolagents). Resolvido pelo kill do
   processo.
3. Executores remotos oficiais (Docker/E2B/Modal) executam **as ferramentas dentro do container**. Ferramentas que
   dependem da base local precisariam ser serializadas ou receber montagens. Por isso foi escolhido o RPC para o
   processo pai.
4. Prompt do sistema extenso: cerca de 3,2 mil tokens no início, crescendo de 300 a 500 por passo (medido com
   modelo roteirizado).
5. **Dependência alta da competência do modelo:** o modelo precisa escrever Python válido, seguir o formato
   `Thought/<code>` e decidir bem. Modelos pequenos (≤4B) tendem a falhar no formato (hipótese a medir).
6. A API evolui rápido (nomes de executores, tags de código). Mitigado: só `engines/smolagents_engine.py` depende
   dela.

**Alternativas e quando trocar:**

| Alternativa | Vantagem | Desvantagem | Gatilho de troca |
|---|---|---|---|
| Tool-calling JSON (ToolCallingAgent, Ollama `tools`, Pydantic AI) | formato mais simples, robusto em modelos menores | cada operação de dados vira ferramenta (volta das heurísticas) ou exige uma ferramenta `python` genérica | modelos que cabem no hardware falharem no formato de código em ≥30% dos passos |
| LangGraph (grafo explícito) | controle e reprodutibilidade | o raciocínio aberto precisa ser modelado à mão | usar só em fluxos fixos |
| Laço próprio | controle total | reinventar o que o smolagents já faz | só se a API do smolagents travar o projeto |

**Veredito:** manter o smolagents **como implementação substituível** do `ReasoningEngine`, compartilhada por todo
o sistema. Ele **não** é o orquestrador do sistema: quem orquestra (contexto, memória, permissões, persona) é o
núcleo.

## 4. Modelos locais (para RTX 5060 Ti 16 GB + Ryzen 5 8600G)

Características que o laço exige, por ordem de impacto (hipótese a validar):
1. gerar Python correto e curto;
2. seguir o formato e as instruções;
3. raciocinar em várias etapas e decidir a próxima ação;
4. interpretar observações (inclusive erros) e corrigir;
5. compreensão semântica do português;
6. contexto efetivo ≥16k.

| Candidato | VRAM estimada (Q4, ctx 16k)* | Hipótese |
|---|---|---|
| qwen3:14b | ~10–11 GB | equilíbrio código/raciocínio; candidato principal |
| qwen2.5-coder:14b | ~10 GB | forte em código; pode ser fraco em interpretar texto |
| gpt-oss:20b | ~13–14 GB | raciocínio forte; latência a medir |
| mistral-small3.2:24b | ~15 GB | no limite; risco de transbordar para a RAM |
| gemma3:12b | ~9 GB | multimodal (útil para Percepção); código mais fraco |
| qwen3:8b / qwen3:4b | ~6 / ~3,5 GB | piso de competência; crítico barato |
| nomic-embed-text / bge-m3 | ~0,3 / ~1,2 GB | embeddings |
| qwen2.5vl:7b | ~6 GB | visão/OCR difícil (Percepção) |

\* Estimativas por tamanho de pesos + cache KV. **Medir com `/api/ps`** (a avaliação já registra VRAM/RAM). Maior
não é necessariamente melhor: o laço faz de 5 a 12 chamadas por pergunta, então a latência multiplica.
Especialização com ganho concreto provável: embeddings dedicados e um crítico menor que o modelo principal; a
confirmar.
