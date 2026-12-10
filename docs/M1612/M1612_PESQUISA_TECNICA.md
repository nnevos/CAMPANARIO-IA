# M16.12 — Pesquisa técnica

Legenda das referências:
- **[B]** confirmada por busca nesta sessão (2026-12-08);
- **[K]** referência conhecida (arXiv, repositório oficial), não reaberta nesta sessão.

Os números de terceiros não foram reproduzidos aqui.

Para cada solução, os 11 pontos são:
1. o que faz;
2. que problema resolve;
3. como funciona;
4. maturidade;
5. licença;
6. requisitos locais;
7. compatibilidade com o hardware de referência (16 GB VRAM, 16 GB RAM, Windows);
8. riscos;
9. custo de integração;
10. relação com as falhas do Campanário;
11. decisão (reutilizar / adaptar / estudar / descartar).

Nas tabelas eles aparecem condensados.

## 1. Modelo e runtime
**gpt-oss-20b no Ollama** [B]
- O guia oficial da OpenAI recomenda 16 GB ou mais de VRAM. O MXFP4 faz o 20B caber em cerca de 16 GB.
  Fonte: [cookbook gpt-oss + Ollama](https://developers.openai.com/cookbook/articles/gpt-oss/run-locally-ollama).
- Guias da comunidade recomendam cerca de 8k de `num_ctx` em placas de 16 GB e conferir com `ollama ps` se o
  modelo está 100% na GPU. Fonte: [startdebugging, 2026](https://startdebugging.net/2026/11/how-to-run-opencode-with-ollama-on-a-12-16-gb-gpu/).
- Sobre seleção de ferramentas com contexto longo há só relatos anedóticos. Fonte:
  [fórum OpenAI](https://community.openai.com/t/tool-use-differences-between-gpt-oss-20b-and-o3-mini-in-multi-agent-setup/1338110).
- **Relação:** o Campanário usa 32k por padrão; o risco de transbordo não foi medido.
- **Decisão:** medir (E0) antes de qualquer mudança. Testar 16k e 24k contra 32k; deixar o contexto como
  configuração escolhida por número.

**Saída estruturada (Ollama `format` com JSON Schema)** [K]
- O Ollama restringe a geração a um esquema, desde a v0.5.
- **Relação:** o coordenador, a classificação de intenção e as fichas de estudo hoje analisam JSON livre.
- **Decisão: reutilizar** em toda chamada auxiliar.

**Outros modelos locais para comparação** [K]
- Qwen3 (14B denso; 30B-A3B MoE) e Gemma 3 12B rodam em 16 GB, quantizados.
- **Decisão: estudar.** Uma única comparação no conjunto fixo é necessária para separar "modelo" de
  "arquitetura". Não trocar de modelo sem número.

## 2. Ingestão de documentos
| Solução | Licença | Local/HW | Relação | Decisão |
|---|---|---|---|---|
| **Docling** (IBM; arXiv 2408.09869) [B] | MIT; pesos permissivos | CPU ok; GPU opcional | já integrada como opcional; tabelas (TableFormer) e níveis de título | **reutilizar** (já está); medir com o PDF real da pessoa |
| **Marker** [B] | GPL-3.0; pesos sob licença própria (RAIL-M, limites comerciais) | quase exige GPU | concorre com o modelo pela VRAM | **descartar** como dependência |
| **MinerU** (arXiv 2409.18839) [B] | conflitante (AGPL × licença própria) | GPU recomendada | bom para matemática e CJK | **estudar** só se o Docling falhar no PDF real |
| **Unstructured** [K] | Apache-2.0 | CPU | particionamento genérico; menos estrutura que o Docling | **descartar** (redundante) |

Fonte das licenças: [comparação Docling/MinerU/Marker](https://particula.tech/blog/docling-vs-mineru-vs-marker-pdf-parser)
e [jimmysong 2026](https://jimmysong.io/blog/pdf-to-markdown-open-source-deep-dive/). Confira os arquivos LICENSE
antes de adotar.

## 3. Recuperação
**Busca híbrida BM25 + densa com RRF** [K]
- Padrão do LlamaIndex, do Haystack e do RAGFlow.
- **O Campanário já faz isso** (`store.search`). **Preservar.**

**Contextual Retrieval (Anthropic)** [B]
- Prefixa a cada trecho, antes de indexar, um contexto de 50–100 tokens gerado pelo modelo.
- Falhas no top-20 caíram 49%, e 67% com reranker.
- Fonte: [Anthropic](https://www.anthropic.com/engineering/contextual-retrieval). Críticas: a métrica é estreita
  e falta baseline de BM25 puro.
- **Relação:** o Campanário já prefixa o caminho de títulos ("antes:"), que é uma versão determinística e
  barata disso.
- **Decisão: adaptar só se a medição mostrar falha de recuperação.** Hoje a recuperação está em 10/10 nos
  conjuntos da bateria; o gargalo é a falta de consulta.

**Rerankers locais (cross-encoders)** [B]
- bge-reranker-v2-m3 (Apache-2.0, cerca de 568M) e Qwen3-Reranker 0.6B/4B (Apache-2.0).
- Rodam no llama.cpp (`/v1/rerank`) ou no sentence-transformers (CPU). O Ollama **não tem suporte oficial**:
  só builds da comunidade.
- Fontes: [GGUF bge](https://huggingface.co/smarttasks/bge-reranker-v2-m3-GGUF),
  [Qwen3-Reranker GGUF](https://huggingface.co/Voodisss/Qwen3-Reranker-0.6B-GGUF-llama_cpp),
  [pedido no AnythingLLM](https://github.com/Mintplex-Labs/anything-llm/issues/4012).
- **Decisão: estudar e medir.** Tem de ser opcional (CPU, sem dependência obrigatória) e só entra com ganho
  medido no top-k real. A compilação do llama.cpp já foi negada antes: usar sentence-transformers se for adiante.

**BGE-M3** (arXiv 2402.03216) e **ColBERTv2** (arXiv 2112.01488) [K]
- Embeddings multivetor/esparsos.
- **Descartar** por ora: custo de índice sem falha de recuperação medida.

**Recuperação hierárquica e recursiva** [K]
- RAPTOR (arXiv 2401.18059): árvore de resumos por agrupamento.
- LlamaIndex auto-merging e recursive retriever: devolvem a seção pai quando vários filhos batem.
- **Relação:** a compreensão de livro longo é o problema ("O Capital" teve a estrutura inventada).
- O RAPTOR resume resumos, e a M16.6 vetou isso por perder fidelidade. O `estudo.py` faz fichas conferidas e
  agregação determinística, que é mais fiel.
- **Decisão: estudar** o auto-merging (pai a partir dos filhos), que é determinístico e barato. Não adotar o
  RAPTOR.

**ReadAgent** (Google, arXiv 2402.09727) [K]
- "Gist memory": comprime páginas em resumos curtos e relê páginas sob demanda.
- **Relação:** é o que o `estudo.py` quer ser, mas com um fluxo de leitura **conduzido pelo sistema**, não por uma
  ferramenta opcional.
- **Decisão: adaptar a ideia.** Leitura de documento longo como um **fluxo do sistema**: paginar, gerar o gist,
  e no turno escolher as páginas pelo gist e relê-las.

**PaperQA2** (FutureHouse, arXiv 2409.13740; Apache-2.0) [K]
- Busca → **resumo contextual de cada trecho relevante pelo LLM, com nota de relevância** → resposta com citação.
- Supera especialistas em tarefas de literatura científica (segundo os autores).
- **Relação:** é o padrão mais próximo da necessidade do Campanário ("responder fiel a documentos com citação").
  O ponto central é que **a recuperação e a leitura são etapas fixas do pipeline**, não decisões do modelo.
- **Decisão: adaptar o padrão** (evidência → resumo por trecho → resposta), sem a dependência.

**Agentic RAG, CRAG, Self-RAG, Adaptive-RAG** [K]
- Self-RAG (arXiv 2310.11511): modelo treinado para emitir tokens de reflexão. Exige fine-tuning: **descartar**.
- CRAG (arXiv 2401.15884): avaliador da recuperação → correto, ambíguo ou incorreto → refaz ou busca na web.
  **Adaptar** como etapa: se a evidência é fraca, refazer a consulta uma vez antes de responder.
- Adaptive-RAG (arXiv 2403.14403): **roteia por complexidade da pergunta** (sem recuperação / uma recuperação /
  várias). **Adaptar**: é exatamente a decisão que hoje fica implícita no laço.
- Agentic RAG (survey, arXiv 2501.09136): o modelo decide quando buscar. É o desenho atual do Campanário, e os
  registros mostram que falha com um 20B.

**GraphRAG, LightRAG, HippoRAG** [K]
- GraphRAG (Microsoft, arXiv 2404.16130, MIT): grafo de entidades + resumos de comunidades. Indexação muito cara
  (várias chamadas por trecho). Bom para perguntas globais.
- LightRAG (arXiv 2410.05779, MIT): grafo mais leve, com busca dupla.
- HippoRAG / HippoRAG 2 (arXiv 2405.14831, 2502.14802): grafo + PageRank personalizado para multi-hop.
- **Relação:** com um 20B local, a indexação por grafo de um livro inteiro leva horas e a extração de entidades
  é ruidosa.
- **Decisão: estudar.** Não adotar sem falha multi-hop medida; a M16.7 já vetou grafo sem medição.

## 4. Memória
| Solução | O que faz | Licença | Decisão |
|---|---|---|---|
| **Mem0** (arXiv 2504.19413) [K] | extração **pós-turno** de fatos, atualização (ADD/UPDATE/DELETE/NOOP) por LLM | Apache-2.0 | **adaptar o padrão**: extração pelo sistema depois da resposta, com o estado "a confirmar" já existente; sem a dependência |
| **Zep / Graphiti** (arXiv 2501.13956) [K] | grafo temporal de episódios, entidades e fatos com validade | Apache-2.0 (Graphiti); exige Neo4j/FalkorDB | **descartar** a dependência (banco externo); **estudar** a validade temporal dos fatos |
| **MemGPT / Letta** (arXiv 2310.08560) [K] | memória paginada gerida pelo próprio modelo por ferramentas | Apache-2.0 | **descartar**: é o desenho que já falhou aqui (o modelo não chama `lembrar`) |
| **LongMemEval** (arXiv 2410.10813) [K] | benchmark de memória de conversa longa | — | **estudar** as categorias (atualização de conhecimento, raciocínio temporal, abstenção) para o conjunto fixo |

Tipos de memória (literatura CoALA, arXiv 2309.02427 [K]): trabalho, episódica, semântica, procedimental. O
Campanário já tem os tipos no banco. Faltam a **memória de trabalho explícita** (estado verificado do turno e da
tarefa) e a **escrita conduzida pelo sistema**.

## 5. Orquestração e execução
| Solução | Licença | Relação | Decisão |
|---|---|---|---|
| **LangGraph** [K] | MIT | grafo de estados explícito, checkpoint, retomada, humano no laço | **estudar o padrão**; não adotar a dependência: o fluxo do Campanário cabe em cerca de 300 linhas próprias, e o princípio 5 proíbe framework de agente no núcleo |
| **Semantic Kernel** [K] | MIT | plugins + planners; centrado em .NET | descartar |
| **CrewAI** [K] | MIT | papéis e tarefas multiagente por LLM | descartar: multiplica chamadas, que é o problema do coordenador |
| **AutoGen** [K] | MIT | conversa multiagente; em transição para o Microsoft Agent Framework (verificar) | descartar |
| **OpenHands** [K] | MIT | agente de código com sandbox | estudar o sandbox e a condensação de eventos; não adotar |
| **Anthropic, "Building effective agents"** (dez/2024) [K] | — | "workflows" (caminhos de código predefinidos) para tarefas previsíveis; "agents" só quando o caminho não é previsível | **adotar o princípio**: perguntas sobre documentos são previsíveis |

## 6. Engenharia de contexto
- **Prefixo estável e cache** [K]: o Ollama reaproveita o KV do prefixo idêntico entre chamadas
  (llama.cpp cache_prompt). Conteúdo volátil (hora, memória) deve ir para o fim. Não medido no Campanário.
- **Divulgação progressiva de ferramentas** [B] RAG-MCP: oferecer só as ferramentas relevantes. Fonte:
  [arXiv 2505.03275](https://arxiv.org/abs/2505.03275) (13,6% → 43,1% de acerto na seleção; menos 50% de tokens).
  Uma reimplementação informal não reproduziu o ganho em casos simples
  ([memoverflow/rag-mcp](https://github.com/memoverflow/rag-mcp)).
- **Lost in the middle** (arXiv 2307.03172) [K]: evidência no início e no fim do contexto é mais bem usada.
- **Compactação** [K]: resumir preservando o estado estruturado (decisões, fontes lidas, pendências) em vez de
  texto livre (padrão de condensação do OpenHands e das notas estruturadas de agentes de código).
- **Roteamento de modelo e esforço por tipo de chamada** [K]: chamadas auxiliares com raciocínio baixo e saída
  estruturada; a resposta principal com o raciocínio configurado.
- **Verificação de evidência** [K]: conferir que a citação sustenta a afirmação. O Campanário já faz isso
  lexicalmente (`citacoes_sem_sustentacao`), o que é mais barato e mais previsível que NLI por modelo.
  **Preservar.**

## 7. Síntese da pesquisa
1. O padrão maduro para "responder fiel a documentos" com modelo pequeno é um **pipeline fixo** (rotear →
   recuperar → ler/condensar evidência → responder → verificar), não um agente que decide se consulta.
   Referências: PaperQA2, Adaptive-RAG, CRAG e o guia da Anthropic.
2. A memória que funciona em produção é **escrita pelo sistema** depois do turno (Mem0), não pelo modelo durante
   a resposta (MemGPT).
3. Ferramentas e prompt devem ser **mínimos por rota** (RAG-MCP; contexto curto).
4. Grafos, árvores de resumo e frameworks multiagente **não** atacam a causa medida e custam muito no hardware
   local.
5. O que mais falta não é tecnologia: é **medição no hardware real** (VRAM e contexto; conjunto fixo).
