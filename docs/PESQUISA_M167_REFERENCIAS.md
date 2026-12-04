# M16.7 — Pesquisa comparativa: leitura, compreensão e retenção de documentos longos

Data: 04/12/2026 · Versão do Campanário comparada: 3.2.5 (antes do estudo) e 3.2.6 (com o estudo da M16.6) ·
Decisões: `ARCHITECTURE_REVIEW.md` §29.

## 0. Método e limites desta pesquisa

- **Código lido de verdade.** Cada repositório foi clonado em modo esparso (só os arquivos do mecanismo) e lido no
  código. A tabela abaixo registra o commit lido. Onde só a documentação foi lida, isso está dito.
- **Artigos científicos não abertos.** O `arxiv.org` está bloqueado na rede desta sessão (o subagente de leitura recebeu
  `ENOTFOUND`). Os identificadores abaixo foram conferidos nos READMEs dos próprios repositórios. **Nenhum número de
  artigo é citado aqui, exceto o que a página do ReadAgent publica no próprio repositório** (`read-agent.github.io`,
  `index.html`).
- **Nenhum outro projeto foi executado.** Sem GPU, sem Ollama e sem o PDF de O Capital neste ambiente, não houve
  "teste comparativo entre projetos" com modelo. A comparação é **por código**.
- **Medição antes/depois com documentos reais.** Usei os dois documentos reais do usuário que já estavam no ambiente
  (livro de regras em TXT e romance em DOCX), só localmente e sem guardar conteúdo no repositório (§6).

## 1. Projetos examinados

| Projeto | Repositório (commit lido) | Arquivos lidos | Por que entrou |
|---|---|---|---|
| ReadAgent (Google DeepMind) | `read-agent/read-agent.github.io` (página + `assets/read_agent_demo.ipynb`); artigo arXiv 2402.09727 | prompts de paginação, de *gist* e de consulta | o problema é o mesmo: ler um texto longo, lembrar a essência e voltar ao original |
| RAPTOR | `parthsarthi03/raptor` (7da1d48, 2024-09-03); arXiv 2401.18059 | `cluster_tree_builder.py`, `SummarizationModels.py`, `tree_retriever.py` | árvore de resumos; recuperação "collapsed tree" |
| RAGFlow | `infiniflow/ragflow` (89a4237, 2026-12-04) | `internal/ingestion/component/knowledge_compiler/tree/{claims,raptor}.go`, `structure/*`, `wiki/*` | compilador de conhecimento com **afirmações e evidência literal localizada** |
| LlamaIndex | `run-llama/llama_index` (abf5e30, 2026-12-02) | `HierarchicalNodeParser`, `AutoMergingRetriever`, `SentenceWindowNodeParser`, `DocumentSummaryIndex`, `TreeSummarize`, `Refine` | fragmentação hierárquica, janela de contexto, índice de resumos |
| LightRAG | `HKUDS/LightRAG` (85eb478, 2026-12-05); arXiv 2410.05779 | `lightrag/prompt.py`, `lightrag.py` | extração de entidades e relações por trecho, com caminho de seção |
| GraphRAG (Microsoft) | `microsoft/graphrag` (ad2c4f3, 2026-11-30); arXiv 2404.16130 | listagem de `extract_graph`, `summarize_communities`, prompts `global_search_map/reduce` | relatórios de comunidade + busca global map-reduce |
| HippoRAG | `OSU-NLP-Group/HippoRAG` (d5c8329, 2026-10-06); arXiv 2405.14831 e 2502.14802 | `src/hipporag/HippoRAG.py` | grafo de OpenIE + PageRank personalizado |
| PaperQA2 | `Future-House/paper-qa` (c692d0d, 2026-10-25); arXiv 2409.13740 | `core.py`, `prompts.py` | evidência resumida por trecho com nota de relevância (RCS) |
| Docling (core) | `docling-project/docling-core` (24ee022, 2026-12-04) | `transforms/chunker/{hybrid,hierarchical}_chunker.py`, `base.py` | trecho com títulos no texto indexado (`contextualize`) |
| Unstructured | `Unstructured-IO/unstructured` (1c30326, 2026-12-03) | `chunking/title.py` | `chunk_by_title`, junção de seções pequenas |
| Marker | `datalab-to/marker` (ea06463, 2026-12-03) | `builders/structure.py` (só listado) | PDF → Markdown com hierarquia |
| Graphiti (Zep) | `getzep/graphiti` (736cc2a, 2026-12-01) | `utils/maintenance/edge_operations.py`, `prompts/*` | invalidação temporal sem apagar |
| Mem0 | `mem0ai/mem0` (cae3d8c, 2026-11-27) | `configs/prompts.py`, `memory/main.py` | memória por ADD/UPDATE/DELETE/NONE |
| Open WebUI | `open-webui/open-webui` (926f826, 2026-11-25) | `retrieval/utils.py`, `config.py` | híbrida BM25 + vetores + reranker; "full context" |
| Kotaemon | `Cinnamon/kotaemon` (9ad3e4e, 2026-05-30) | `indices/qa/citation*.py`, `utils.py` | citação: o modelo extrai a evidência, que é localizada por `SequenceMatcher` |
| AnythingLLM | `Mintplex-Labs/anything-llm` (b014470, 2026-11-24) | `server/utils/chats/stream.js` | vetores com limiar e topN; documentos "fixados" inteiros |
| BooookScore | `lilakk/BooookScore` (094bf69, 2024-10-01); arXiv 2310.00785; FABLES arXiv 2404.01261 | README, `summ.py` | resumo de livro: atualização incremental × fusão hierárquica |
| Letta (MemGPT) | `letta-ai/letta` (8816d3a, 2026-10-18) | **nenhum código**: o ramo padrão tem só 12 arquivos de política e documentação | memória de agente; **não foi possível examinar o código** |

**Critério de seleção.** Entraram projetos com código público que tratam de pelo menos uma das perguntas do pedido:
- como guardar o que foi lido;
- como ligar partes distantes;
- como provar a origem;
- como recuperar.

Popularidade não foi critério. O ReadAgent e o RAGFlow pesaram mais porque o mecanismo deles corresponde diretamente
ao problema observado. Quivr e Dify não foram examinados: são plataformas cujo núcleo de recuperação repete o que
Open WebUI e AnythingLLM já mostram (vetor e reranker).

## 2. A arquitetura real do Campanário (reconstruída do código, 3.2.6)

1. **Ingestão** (`conhecimento/ingest.py`):
   - PDF com Docling, se instalado; sem ele, leitura por colunas, com títulos detectados pelo tamanho da fonte e
     caminho de seção (`leitura_pdf = 3`);
   - DOCX, TXT com títulos pela tipografia, MD, HTML, EPUB e JSON;
   - trechos de cerca de 1.200 caracteres, que juntam parágrafos da mesma seção, com cabeçalho que inclui a seção
     anterior ("antes:");
   - `PageLabels` do PDF guardados.
2. **Índice** (`conhecimento/store.py`):
   - SQLite FTS5 (BM25, sem acento, prefixo para flexão);
   - **embeddings opcionais** pelo Ollama, fundidos por RRF. Só funcionam se já houver um modelo de embedding instalado,
     que é procurado pelo nome; sem ele, a busca é só lexical;
   - `outline` (seções), `neighbors`, `page`.
3. **Laço único** (`agent.run_turn`), com as ferramentas:
   - `buscar_documentos` (6 resultados);
   - `ler_documento` (até cerca de 7 mil caracteres, contíguos);
   - `listar_documentos` (sumário, fichas e conceito);
   - `estudar_documento`.
4. **Estudo** (`conhecimento/estudo.py`, M16.6): unidades de até 6 mil caracteres, uma chamada por unidade, ficha
   em JSON conferida item a item, agregação determinística, invalidação ao reprocessar.
5. **Conferência da resposta** (`agent.py`): citação sem leitura, sustentação lexical e numérica, citação literal entre
   aspas. Uma única revisão; nunca bloqueia.
6. **Memória** (`memoria.py`): tipos, dono, origem; "confirme antes de afirmar" para memória importada.
7. **Grupo** (`coletivo.py`): coordenador e falas; as fichas pertencem ao Campanário, e o que um agente afirma nunca
   vira fonte.

## 3. Comparação por componente

### 3.1 Ingestão e estrutura
- **Docling** grava a hierarquia de títulos em cada trecho e a põe no texto indexado (`BaseChunker.contextualize`
  junta `meta` com o texto). **Unstructured** `chunk_by_title` junta seções pequenas (`combine_text_under_n_chars`).
  **Marker** reconstrói a hierarquia de títulos do PDF.
- **Campanário:** tem o equivalente do `contextualize` (cabeçalho com caminho de seção e seção anterior, M16.3.1 e
  M16.4). **Lacuna medida:** num TXT real, os títulos saem todos no **mesmo nível** (439 seções planas, profundidade
  1). A tipografia do TXT não diz o nível. Não há perda de texto; há perda de **hierarquia**.

### 3.2 Organização do conhecimento
- **LlamaIndex:**
  - `HierarchicalNodeParser`: trechos de 2048, 512 e 128 tokens, ligados pai e filho;
  - `AutoMergingRetriever`: devolve o pai quando muitos filhos dele são recuperados;
  - `DocumentSummaryIndex`: um resumo por documento, buscado antes dos trechos.
- **RAPTOR:** agrupa embeddings e resume cada grupo ("Write a summary of the following, including as many key details
  as possible"), recursivamente até a raiz.
- **RAGFlow:** "knowledge compiler" com quatro variantes (tree/RAPTOR, structure, wiki, mindmap). Na variante tree,
  as **afirmações extraídas com evidência literal** são o material dos resumos (`BuildClaimContent`).
- **LightRAG e GraphRAG:** entidades e relações por trecho, descrições fundidas pelo modelo
  (`summarize_entity_descriptions`) e relatórios de comunidade.
- **ReadAgent:** episódios → *gist* (resumo curto) de cada página. **Todos os gists ficam no contexto** e o modelo
  escolhe as páginas a reler.
- **Campanário 3.2.6:** fichas por unidade e agregação determinística (sumário, fichas, índice de conceitos). Tem o
  equivalente de "gist por página" e "voltar ao original" do ReadAgent. **Diferença comprovada:** a visão do documento
  inteiro **não continha todos os gists**: com mais de 80 grupos, ela mostrava 1 a cada N; o assunto só aparecia quando a
  unidade começava no primeiro trecho do grupo (§6). Sem resumo de resumo (decisão da M16.6, mantida; ver §5).

### 3.3 Recuperação
- **Open WebUI:** `BM25Retriever` + vetores + reranker; `RAG_FULL_CONTEXT` manda o documento inteiro (limiar de
  50.000 caracteres).
- **AnythingLLM:** só vetores (`similarityThreshold`, `topN`) e documentos fixados inteiros no contexto.
- **RAPTOR:** "collapsed tree" busca **ao mesmo tempo** nos trechos e nos resumos de todos os níveis; é o padrão
  (`collapse_tree=True` em `tree_retriever.retrieve`).
- **LightRAG:** uma chamada extra ao modelo por pergunta para extrair palavras-chave de alto e baixo nível
  (`keywords_extraction`).
- **PaperQA2:** uma chamada **por trecho** recuperado para resumir a evidência e dar uma nota de 0 a 10.
- **HippoRAG:** PageRank personalizado sobre um grafo de OpenIE.
- **Campanário:**
  - busca híbrida (BM25 + embeddings, RRF) **quando há modelo de embedding no Ollama**;
  - sem reranker;
  - trecho contíguo na leitura (equivale à janela do `SentenceWindow`).
  - **Lacuna (mal integrado):** as fichas do estudo só eram alcançadas por `listar_documentos(secao|conceito)`, ou seja,
    só se o agente decidisse usá-las; a busca que ele mais usa (`buscar_documentos`) não as via.
  - O índice de conceitos casava só por nome (substring).

### 3.4 Compreensão (processamento por etapas)
- **Map-reduce:** GraphRAG `global_search_map/reduce`; LangChain e LlamaIndex `TreeSummarize`.
- **Refinamento:** LlamaIndex `Refine`.
- **Atualização incremental:** BooookScore `inc`.
- **Fusão hierárquica:** BooookScore `hier`, RAPTOR.
- **Leitura com memória:** ReadAgent.
- **Campanário:** leitura progressiva com o assunto da parte anterior (próximo do incremental, mas sem reescrever uma
  memória global) + fichas + agregação sem modelo. Map-reduce na hora da pergunta **não** foi adotado: para um livro,
  seriam centenas de chamadas por pergunta.

### 3.5 Retenção e memória
- **Graphiti:** arestas com `valid_at`/`invalid_at` e `expired_at`; contradição **invalida** a aresta, sem apagar.
- **Mem0:** o modelo decide ADD/UPDATE/DELETE/NONE sobre fatos extraídos da conversa; a memória é reescrita pelo
  modelo.
- **Campanário:**
  - fichas desatualizadas ao reprocessar (como no Graphiti: fica histórico, sai do uso);
  - memória com dono e origem;
  - nada que vem de conversa entra nas fichas.
  - O modelo do Mem0 (reescrever fatos a partir da conversa) **não** foi adotado: é exatamente "armazenar
    interpretação como fato", que o pedido proíbe.

### 3.6 Fundamentação e citações
- **RAGFlow** (`tree/claims.go`):
  - cada afirmação extraída traz `evidence.quote`, "CONTIGUOUS verbatim substring" do trecho citado;
  - `LocateEvidence` normaliza espaços e procura o texto;
  - se a citação estiver em outro trecho do lote, o id é corrigido;
  - modo `soft` (padrão): a afirmação fica, sem evidência; modo `hard`: a afirmação é descartada.
- **Kotaemon:** o modelo extrai frases de evidência, localizadas por `SequenceMatcher` (`find_start_end_phrase`) para
  destacar.
- **PaperQA2:** resumo da evidência por trecho, com nota.
- **Campanário 3.2.6:**
  - resposta: sustentação lexical e numérica + citação literal (M16.5);
  - **fichas: só lexical**. Uma paráfrase errada com o vocabulário do trecho passava.
  - **Lacuna:** a ficha não tinha âncora literal.

### 3.7 Agentes e conhecimento compartilhado
- **Letta:** o código não está mais no ramo padrão (só documentação e políticas); não foi examinado.
- **Nos outros projetos**, o conhecimento documental é sempre do **sistema**, e os agentes o consultam por ferramentas.
  É o que o Campanário já faz (fichas do Campanário, agentes consultam).
- Nada a mudar na coordenação por causa desta pesquisa.

## 4. Matriz de diferenças

| Capacidade | Referência | Como funciona lá | Campanário (antes) | Diferença | Impacto | Classe |
|---|---|---|---|---|---|---|
| Visão do documento inteiro | ReadAgent | todos os gists no contexto; o modelo escolhe o que reler | 3.2.5: 60 primeiras seções. 3.2.6: 1 a cada N grupos; assunto só no início de grupo | a essência do meio e do fim não chega ao modelo | resumo integral e estrutura: o modelo completa de memória | **Incorreto** (comprovado, §6) |
| Unidades de estudo em estrutura plana | Unstructured `combine_text_under_n_chars` | junta seções pequenas | cada seção plana fechava a unidade: 582 unidades para 1.032 trechos | uma chamada a cada ~1,8 trecho | custo do estudo; fichas com pouco contexto | **Incorreto** (comprovado, §6) |
| Âncora literal das fichas | RAGFlow `claims.go` | citação literal localizada no trecho; id corrigido; `soft` | conferência lexical da paráfrase | paráfrase errada com vocabulário igual passava | fidelidade e precisão de citação | **Incompleto** |
| Síntese na mesma busca dos trechos | RAPTOR collapsed tree; LlamaIndex DocumentSummaryIndex | os níveis de síntese são recuperados junto com os trechos | fichas só via `listar_documentos` | as fichas dependiam de iniciativa do agente | relação entre capítulos; retenção | **Mal integrado** |
| Conceito por nome aproximado | LightRAG (palavras-chave por modelo), vetores | consulta semântica | substring do nome | "valores de troca" não achava "valor de troca" | diferenciação e relação | **Incompleto** (corrigido sem modelo extra) |
| Hierarquia de títulos em TXT | Docling, Marker | estrutura do formato de origem | TXT: todos os títulos no mesmo nível | o mapa não agrupa capítulos | navegação | **Limitação do formato** (TXT não tem nível); mitigada pelo mapa sem amostragem |
| Busca semântica | Open WebUI, AnythingLLM, RAGFlow | vetores sempre | opcional: só com modelo de embedding no Ollama | pode estar desligada no PC de referência | perguntas com outras palavras | **Incompleto / não medido**; o roteiro agora registra |
| Reranker | Open WebUI, RAGFlow | cross-encoder | não há | — | ordem do top-6 | **Limitação de recursos** (Ollama não serve reranker; PaperQA usaria 1 chamada por trecho) |
| Grafo de entidades | LightRAG, GraphRAG, HippoRAG | extração por trecho + fusão por modelo | índice de conceitos por unidade, sem fusão | sem descrição fundida | relações entre partes distantes | **Ausente por decisão** (custo; fusão por modelo = resumo de resumo) |
| Resumos hierárquicos | RAPTOR, RAGFlow tree | resumo por grupo, recursivo | agregação determinística | sem síntese por capítulo | resumo integral | **Ausente por decisão**; medir antes (§5) |
| Verificação semântica | (MiniCheck, NLI) | modelo de verificação | lexical + literal | não pega paráfrase errada | fidelidade | **Limitação do modelo/recursos** e regra §27 (sem segunda revisão) |
| Invalidação temporal | Graphiti | `invalid_at` sem apagar | desatualizado sem apagar | equivalente | — | **Já funciona**: preservado |
| Trecho com contexto de títulos | Docling `contextualize` | títulos no texto indexado | cabeçalho com caminho e "antes:" | equivalente | — | **Já funciona**: preservado |
| Leitura contígua | LlamaIndex SentenceWindow/AutoMerging | devolve vizinhança | `ler_documento` contíguo até 7 mil caracteres | equivalente | — | **Já funciona** |

## 5. Decisões (detalhe em `ARCHITECTURE_REVIEW.md` §29)

Adotado:
1. **Mapa do documento inteiro sem amostragem** (do ReadAgent):
   - o nível de agrupamento é o mais raso que separa o documento em pelo menos 5 partes;
   - acima de 80 linhas, seções **consecutivas** dividem a linha;
   - cada linha junta a primeira frase dos assuntos de **todas** as unidades que a cruzam, dentro de um orçamento de
     cerca de 14 mil caracteres.
   - Custo: zero chamadas ao modelo.
2. **Unidades de estudo em documentos planos** (do Unstructured): seções pequenas consecutivas se juntam; uma seção
   com ao menos 800 caracteres abre a própria unidade (o sumário não se mistura ao capítulo).
3. **Evidência literal em cada conceito e afirmação da ficha** (do RAGFlow):
   - até 12 palavras copiadas;
   - localizada no trecho com a mesma conferência literal da M16.5;
   - achada em outro trecho da **mesma** unidade, o id é corrigido;
   - não achada: o item fica "a conferir", sem a evidência (modo `soft`);
   - a evidência aparece na ficha («...»).
4. **Fichas na mesma busca dos trechos** (do RAPTOR e do LlamaIndex):
   - tabela FTS5 das linhas de ficha;
   - `buscar_documentos` acrescenta até 4 linhas "Do estudo do documento";
   - só itens conferidos liberam citação;
   - fichas antigas são indexadas sem novo estudo;
   - conceito sem nome exato mostra os registros próximos.

Não adotado:
- Resumo hierárquico por modelo (RAPTOR, RAGFlow tree, GraphRAG):
  - a M16.6 rejeitou resumo de resumo;
  - o próprio RAGFlow, para reduzir distorção, passou a resumir a partir de afirmações com evidência, não do texto;
  - a FABLES (citada no README do BooookScore) estuda justamente a fidelidade de resumos de livros (o artigo não foi
    aberto aqui).
  - Decisão: só depois de o cenário 1 com modelo real mostrar que as fichas agregadas não bastam.
- Grafo de entidades (LightRAG, GraphRAG, HippoRAG):
  - uma ou mais chamadas por trecho (LightRAG ainda faz "gleaning");
  - para cerca de 2.700 trechos, milhares de chamadas;
  - a fusão de descrições é feita pelo modelo.
  - O índice de conceitos cobre a pergunta "onde o conceito aparece" sem isso.
- Reranker e PaperQA RCS: sem reranker no Ollama; RCS custa uma chamada por trecho e por pergunta.
- Palavras-chave por modelo (LightRAG): uma chamada extra por pergunta; o pedido proíbe aumentar chamadas
  indiscriminadamente.
- Mem0: reescrever memória a partir da conversa = interpretação vira fato.
- `RAG_FULL_CONTEXT` (Open WebUI): um livro não cabe em 32 mil tokens.
- Bibliotecas novas: nenhuma. Os mecanismos adaptados são pequenos e foram reimplementados sobre o SQLite e o FTS5 que
  já existem (licenças dos projetos de referência: não houve cópia de código).

## 6. Medição antes/depois (determinística, documentos reais)

Mesmo banco de dados, mesma função de medição, código de cada versão (`git archive` de 580f134 = 3.2.5,
f077283 = 3.2.6, e a árvore atual). O estudo usado na medição é **simulado**: o "modelo" devolve um assunto
numerado por parte, só para contar cobertura; a qualidade das fichas não entra aqui. Documentos do usuário processados
só neste ambiente; nada do conteúdo foi gravado no repositório.

| Documento | Versão | Seções visíveis no sumário sem filtro | Partes de estudo (chamadas) | Assuntos visíveis | Tamanho do sumário |
|---|---|---|---|---|---|
| Livro de regras (TXT, 1.032 trechos, 439 seções planas) | 3.2.5 | 70 de 439* | sem estudo | — | ~730 tokens |
| | 3.2.6 | 94 de 439* | 582 | 74 de 582 | ~1,8 mil tokens |
| | **3.2.7** | **439 de 439** | **436** | **217 de 436**** | ~4 mil tokens |
| Romance (DOCX, 257 trechos, 37 seções) | 3.2.5 | 37 de 37 | sem estudo | — | ~480 tokens |
| | 3.2.6 | 37 de 37 | 62 | 37 de 62 | ~820 tokens |
| | **3.2.7** | 37 de 37 | 62 | **62 de 62** | ~950 tokens |

\* contagem pelos 16 primeiros caracteres do título (a 3.2.6 mostrava 74 grupos inteiros; o resto aparece por
coincidência de prefixo).
\** o mapa cabe em ~14 mil caracteres: com 436 partes, os assuntos são encurtados e parte deles não cabe. Nenhuma
**seção** some; os assuntos completos ficam a uma chamada (`secao=`).

Limite: estudar o livro de regras de verdade continua custando 436 chamadas ao modelo (antes, 582).

## 7. O que ainda não foi testado

- Com modelo real: tudo da qualidade (fichas, evidências copiadas pelo gpt-oss, uso espontâneo das fichas pelo
  agente, resumo integral). Roteiro: `brainlab\M166_ESTUDO.bat` (cenários de O Capital, incluindo os novos
  `1b_estrutura`, `11_fonte_e_externo` e `12_precisao_citacoes`) e
  `--casos m167_casos_genericos.json --documento <nome>` para um segundo documento.
- Comparação executada com outros projetos: não houve (sem GPU nem modelo neste ambiente).
- Busca semântica no PC de referência: o roteiro agora registra `embedding_coverage` em cada turno para saber se ela
  estava ligada.
