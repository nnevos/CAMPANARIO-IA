# ARCHITECTURE_REVIEW — Reavaliação estrutural do Campanário (02/12/2026)

> Documento de decisão. Questiona inclusive as decisões das sessões 1 a 7, tomadas por mim mesmo.
> **Nada aqui foi validado com modelo real nesta sessão.** O ambiente de desenvolvimento não executa modelos.
> Níveis de evidência usados em todo o texto:
> - **[M] medido**: registros reais de execução enviados pelo usuário (Windows, qwen3.5:9b, Ollama 0.40.19);
> - **[C] código**: lido ou executado aqui;
> - **[P] pesquisa**: documentação ou relatos públicos, não reproduzidos aqui;
> - **[H] hipótese**: a testar pelos experimentos da seção 10.

---

## 0. Resumo executivo

**Veredito.** O Brain Lab acertou a mudança principal em relação ao legado: o modelo passou a trabalhar com ferramentas, em vez de só redigir. Mas, a partir da sessão 2, ele se desviou do objetivo do Campanário em quatro pontos estruturais:

1. **Foi construído e medido como leitor de documentos, não como inteligência generalista.** As instruções dizem ao modelo que ele é "um analista que trabalha com documentos" e que "conhecimento próprio não é fonte". Todos os 28 casos de avaliação são perguntas sobre documentos sintéticos.
2. **A verificação foi posta dentro do laço, como portão.** Isso obriga o modelo a fazer uma segunda tarefa: anotar cada afirmação com tipo epistêmico, citação literal e cobertura de requisitos. Nos registros reais, essa segunda tarefa é a **maior fonte de "falhas"** [M]:
   - sessão 7, entrada: 11 de 14 respostas tinham o conteúdo correto, e só 2 foram aprovadas;
   - 8 respostas corretas foram rejeitadas pela nossa própria verificação.
3. **O protocolo do CodeAgent obriga a resposta ao usuário a ser escrita como string dentro de um dict Python** (`final_answer({...})`). Nenhum modelo é treinado para entregar texto assim. Isso explica parte dos erros de formato e prejudica entregáveis longos.
4. **O teto de inteligência é do modelo, e nunca medimos esse teto.** Só um modelo de 9B foi avaliado. A cada falha, acrescentamos uma camada compensatória (plano, monitor, continuação, normalizações, crítico). Hoje o arcabouço gasta cerca de 8 chamadas e 56 mil tokens de entrada por pergunta simples [M] e não cria raciocínio que o modelo não tenha.

Mais testes automatizados (de 9 para 123) não melhoraram a experiência porque **testam a mecânica que nós mesmos criamos**, e o benchmark **pontua a aprovação nessa mecânica**. O sistema ficou otimizado para passar na própria verificação.

**Recomendação.** Antes de qualquer reconstrução, rodar um **experimento de viabilidade** (pronto nesta sessão: `brainlab/VIABILIDADE.bat`). Ele compara, com modelos reais e casos gerais e documentais:
- o modelo sozinho;
- o modelo com os documentos no prompt;
- um **núcleo mínimo de tool-calling nativo**, com cerca de 300 linhas, resposta em texto natural e verificação posterior não bloqueante;
- o Brain Lab atual.

Tudo isso em mais de um modelo, para separar o que é do modelo do que é do arcabouço. Se o núcleo mínimo empatar com o Brain Lab ou o superar, a arquitetura recomendada (seção 7) passa a ser a base:
- núcleo simples e generalista;
- conhecimento, código e arquivos como ferramentas gerais;
- verificação como **anotação posterior**, nunca como portão de formato;
- modelo escolhido por medição (provavelmente um MoE de cerca de 30B com experts na CPU);
- memória e personas como camadas sobre esse núcleo.

Reaproveitam-se a ingestão, a busca, o sandbox, a interface e o registro de execuções. Descartam-se o contrato de afirmações como portão, o rastreador de requisitos, o monitor heurístico e a continuação automática.

---

## 1. Escopo da auditoria

| Fonte | Como |
|---|---|
| Documento de Conceito V3.1 (enviado na sessão 1) | lido integralmente [C] |
| `CLAUDE.md`, `ARCHITECTURE.md`, `DEVELOPMENT_PROGRESS.md`, `DEVELOPMENT_ROADMAP.md`, `TECHNOLOGY_MAP.md`, `VALIDATION_PROTOCOL.md`, roadmaps V9 do legado | lidos [C] |
| Código do Brain Lab (5.355 linhas em `campanario_lab/`, 2.461 em testes) | lido [C] |
| Legado R3.23 (196 arquivos, cerca de 34 mil linhas; auditoria da sessão 1) | conclusões da sessão 1 [C] |
| Registros reais: `avaliacao_20261202-143447` (12 execuções, código S5) e `avaliacao_20261202-155253` (14 execuções, código S6) | reprocessados aqui [M] |
| Terminal do experimento de fluxo (S7, 28+28 execuções) e transcrições coladas do chat | lidos [M] |
| Projetos e tecnologias externas (seção 5) | pesquisa web nesta sessão [P]; mem0, Khoj, Graphiti e GPT Researcher já tinham código lido na sessão 2 [C] |

---

## 2. Diagnóstico crítico

### 2.1 O que os números reais dizem [M]

Reprocessei os `report.json` reais, separando **conteúdo correto** (critério de conteúdo do benchmark: requisitos, valores e termos proibidos) de **aprovação** (o "ok" do benchmark, que também exige passar na nossa verificação e usar o tipo epistêmico esperado):

| Execução (código) | Casos | Conteúdo correto | Verificadas | Aprovadas | Corretas mas rejeitadas | Verificadas mas incorretas |
|---|---|---|---|---|---|---|
| 143447 (sessão 5) | 12 | **11** | 8 | 6 | 3 | 0 |
| 155253 (sessão 6) | 14 | **11** | 5 | **2** | **8** | 2 |
| Experimento de fluxo (sessão 7), completo | 28 | não separado no terminal | 82% | 15 | — | há (ex.: `calculo_filtrado` #2) |

Leitura:
- Nessas fixtures, **o modelo de 9B acerta o conteúdo da maioria das perguntas**. O que caía era a aprovação na nossa verificação.
- A sessão 6 acrescentou exigências (requisitos, completude) e **piorou** a aprovação de 6/12 para 2/14, com o conteúdo constante.
- A sessão 7 recuperou a aprovação (15/28) **afrouxando falsos negativos da mesma verificação**. Três sessões foram gastas no ciclo "cria exigência → gera falso negativo → corrige falso negativo".
- O critério de conteúdo é tolerante: a presença de um termo não garante que a resposta esteja correta. Por isso a avaliação cega humana entra no experimento (seção 10).

### 2.2 Custo do processo por pergunta [M]

| Medida (média) | Sessão 5 | Sessão 6 |
|---|---|---|
| Chamadas ao modelo | 9,8 | 8,2 |
| Tokens de entrada | 56.813 | 56.050 |
| Tempo | 47,9 s | 36,6 s |
| Maior prompt numa chamada | 11.610 | 13.137 (janela de 16.384) |

Exemplos:
- "O que um Cartógrafo recebe com 20% de patente?" (um fato de uma tabela): 14 passos, 112 mil tokens de entrada, 31,7 s.
- O prompt do primeiro passo tem cerca de 5 mil tokens. O modelo relê esse texto a cada passo.

### 2.3 Para onde foi o código [C]

| Parte | Linhas | Natureza |
|---|---|---|
| Ingestão, busca, tabelas (`ingest`, `store`, `tools`) | cerca de 1.020 | **infraestrutura útil** |
| Sandbox (`sandbox/`) | cerca de 330 | **infraestrutura útil** (segurança comprovada) |
| Interface, CLI, avaliação, diagnóstico, versão, config | cerca de 2.100 | infraestrutura (parte depende do formato atual) |
| Contrato de resposta e verificação (`answer.py`) | 650 | **camada compensatória**: portão de formato e de evidência |
| Rastreador de requisitos (`task.py`) | 291 | camada compensatória (o modelo usou o plano em 4% das execuções [M]) |
| Monitor heurístico (`monitor.py`) | 236 | camada compensatória |
| Orquestração (`brain.py`, `smolagents_engine.py`) | 683 | metade é adaptação ao CodeAgent: compactação, finalização forçada, continuação |
| Crítico (`critic.py`) | 100 | útil como avaliação, não como portão |

Cerca de 1.900 linhas existem para **conduzir e conferir o modelo**, não para dar capacidades a ele.

### 2.4 Padrão do histórico

| Sessão | Foco | Efeito na experiência real |
|---|---|---|
| 1 | laço com ferramentas (corrige a causa do legado) | **ganho real**: o modelo passa a ler e calcular |
| 2 | sandbox, verificação revisada, avaliação | sandbox: ganho; verificação: começa o portão |
| 3 a 4 | Windows, importação, interface | infraestrutura |
| 5 | contexto 16k, monitor, finalização forçada | compensa a janela pequena e o laço longo |
| 6 | requisitos, seções, completude | **piora a aprovação** (2/14) |
| 7 | corrige os falsos negativos da 6, normaliza contratos | recupera (15/28) |

A sessão 1 resolveu uma causa. As sessões 5 a 7 trataram, sobretudo, sintomas criados pelas próprias camadas.

---

## 3. Causas fundamentais (separadas dos sintomas)

| # | Causa | Evidência | Sintomas que explica |
|---|---|---|---|
| **C1** | **Escopo errado: leitor de documentos no lugar de generalista.** O prompt proíbe o conhecimento próprio ("não é fonte → hypothesis"), toda pergunta passa pelo laço documental, e não existe caminho de resposta direta (o conceito, §6, pede "decidir quando responder diretamente") | `brain.py` CORE [C]; 28/28 casos documentais [C] | desistências ("não há informação"); respostas genéricas quando o documento não tem a frase; incapacidade de "usar conhecimento, não só recuperar" |
| **C2** | **Verificação como portão dentro do laço, com autoanotação pelo modelo.** O modelo precisa resolver a tarefa e, além disso, produzir um JSON epistêmico (kind, sources, quote, basis, coverage) que um verificador rígido aceita ou devolve | 8 de 14 respostas corretas rejeitadas [M]; o "ok" do benchmark inclui a nossa verificação [C] | rejeições de conteúdo certo; passos gastos corrigindo citação; respostas "não verificadas"; regras sempre mais finas (`tN:rK`, quote de pandas, prefixos...) |
| **C3** | **A resposta final é código.** No CodeAgent, o texto ao usuário é uma string Python dentro de `final_answer({...})`. Entregável longo vira literal com escape; o modelo alterna entre dois formatos não treinados | erros "final_answer recebeu str", JSON inválido, truncamentos [M]; `normalize_answer` existe para isso [C] | entregáveis pobres (ficha genérica), erros de formato, passos extras |
| **C4** | **O modelo nunca foi escolhido por medição.** Só o qwen3.5:9b foi avaliado. A placa de 16 GB comporta modelos MoE de cerca de 30B com experts na CPU e janelas de 32k a 128k [P] | `COMPARAR_MODELOS.bat` só rodou com o 9B [M] | raciocínio comparativo instável (criatura diferente a cada vez), planejamento ausente, entregáveis rasos |
| **C5** | **Metodologia que mede o arcabouço, não a inteligência.** Não há linha de base (modelo sozinho), os casos são poucos e sintéticos, o "ok" depende da nossa verificação, e os testes determinísticos validam a mecânica. O ciclo "corrigir o último benchmark" ajusta o arcabouço às fixtures | §2.1 e §2.4 | "123 testes e a experiência não melhora"; correções que não generalizam |
| **C6** | **Camadas compensatórias com custo próprio.** Cada camada (plano, monitor, continuação, crítico, normalização) aumenta o prompt e as chamadas e cria novos modos de falha | §2.2 e §2.3 | latência (36 a 48 s por fato simples), contexto apertado, comportamentos difíceis de explicar |
| **C7** | **Janela de 16k herdada das primeiras estimativas.** Forçou compactação, ferramentas abreviadas e finalização forçada | `num_ctx` padrão 16.384 [C]; pico de 13,1k [M] | perda de contexto em documentos grandes, complexidade extra |

**O que não é causa:**
- a ideia de usar ferramentas e código: é o que funcionou;
- a extração de tabelas;
- o sandbox;
- o SQLite com FTS5.

Esses componentes passaram nos testes reais nos casos em que foram exercitados.

---

## 4. Revendo as minhas decisões anteriores

| Decisão (sessão) | Motivo na época | Veredito agora |
|---|---|---|
| smolagents **CodeAgent** como motor (1) | compor operações de dados em código, sem uma ferramenta por operação | **parcialmente errada.** O ganho (código para dados) se obtém igualmente com **tool-calling nativo e uma ferramenta `python`**. O custo (todo o protocolo em código, inclusive a resposta) não se justifica. Os modelos atuais são treinados em tool-calling nativo [P] |
| verificação bloqueante por afirmação (1 e 2) | combater a invenção do legado | **lugar errado.** O objetivo (factualidade rastreável) continua certo, mas deve ser cumprido pelo sistema **depois** da resposta (proveniência, números, crítico), sem devolver o trabalho ao modelo por questão de formato |
| tipos epistêmicos anotados pelo modelo (2) | resposta auditável | bom como **apresentação**; ruim como **dever do modelo**. Podem ser derivados depois, quando o usuário quiser auditoria |
| `plan_task`, requisitos e seções (6) | entregáveis completos | **não sustentada pelos dados**: o modelo planejou em 4% das execuções [M]. Modelos com modo de raciocínio (thinking) planejam internamente |
| monitor heurístico, finalização forçada, continuação automática (5 a 7) | laço longo em janela curta | **compensações** de C3, C6 e C7 |
| janela de 16k (1 e 5) | estimativa de VRAM para modelos densos de 14B | **desatualizada.** Precisa ser medida por modelo |
| interface, avaliação e diagnóstico próprios (2 a 4) | laboratório reprodutível | **certa**; manter |
| adiar a escolha do modelo "até haver avaliação" (1) | decisão por dados | certa no princípio, **falhou na execução**: a avaliação comparativa nunca aconteceu, e o projeto inteiro foi ajustado a um único modelo pequeno |

---

## 5. Alternativas investigadas

### 5.1 Padrão do laço cognitivo

| Opção | Vantagens | Limitações | Avaliação |
|---|---|---|---|
| **A. Atual**: smolagents CodeAgent, contrato de afirmações e camadas | código compõe operações; muito instrumentado | resposta como código (C3), portão (C2), prompt grande, cerca de 1.900 linhas de condução | base de comparação |
| **B. Núcleo mínimo próprio com tool-calling nativo** (protótipo nesta sessão: `viability/agent.py`) | formato em que os modelos foram treinados; resposta em texto natural; poucas ferramentas gerais; cerca de 300 linhas; independente de framework. É o padrão de Claude Code, Codex, Hermes Agent e mini-swe-agent [P] | depende mais do modelo; não tem a "rede" de verificação no laço (que passa para depois) | **recomendado, se o experimento confirmar** |
| C. smolagents `ToolCallingAgent` | mesma biblioteca | ainda carrega o prompt e as abstrações do smolagents; ganho pequeno sobre B | descartado em favor de B |
| D. Pydantic AI / OpenAI Agents SDK | tipagem, integração com OpenAI | camada a mais; relatos de problemas com modelos locais (formato Harmony, templates) [P] | não agora |
| E. LangGraph | fluxos explícitos, persistência | o raciocínio aberto precisa ser modelado à mão: o mesmo erro do legado, em outra forma | só para fluxos fixos (consolidação de memória, Auto Forge) |
| **F. Adotar um agente pronto como núcleo**: Hermes Agent (Nous Research, MIT), Goose (Apache-2.0, Linux Foundation), OpenHands (MIT), Open WebUI | memória, skills, agendador e integrações prontos; comunidades grandes; integração oficial com Ollama (Hermes) [P] | controle reduzido sobre privacidade, permissões e personas; superfície grande; Windows e português não garantidos; Campanário viraria configuração de outro produto | **não como núcleo agora.** Os padrões de memória do Hermes (MEMORY.md, USER.md, busca nas sessões, skills geradas) são a melhor referência para a fase de memória. Experimento opcional E7 |

**Evidência de que menos arcabouço pode ser melhor** [P]: o mini-swe-agent, com cerca de 100 linhas e só uma ferramenta (bash), relata mais de 74% no SWE-bench Verified. Comparações de terceiros, ainda não confirmadas, o põem acima de arcabouços complexos com o mesmo modelo. O resultado é de programação com modelos de fronteira e **não prova nada para modelos locais**. É uma hipótese para o experimento E1.

### 5.2 Motor de inferência [P]

| Motor | Vantagens | Limitações |
|---|---|---|
| **Ollama** (atual) | instalação simples no Windows; troca de modelos; API nativa com `num_ctx` | relatos de templates de tool-calling errados no Qwen 3.5; geralmente mais lento que o llama.cpp direto; controle limitado sobre offload de MoE |
| **llama.cpp `llama-server`** | o mais rápido para um usuário; `--n-cpu-moe` (experts na CPU: um usuário relata cerca de 79 tok/s num MoE de 35B com cerca de 13 GB de VRAM e janela de 128k numa placa de 16 GB); gramáticas e JSON schema; API compatível com OpenAI | configuração manual; download de GGUF |
| vLLM | o melhor com vários usuários simultâneos | no Windows, só via WSL; sem vantagem para um usuário só |
| LM Studio | interface amigável; servidor compatível com OpenAI | proprietário (gratuito) |

**Decisão:** o núcleo fala com uma **API compatível com OpenAI ou com a API nativa do Ollama**: as duas estão em `viability/backends.py`. Ollama continua o padrão de instalação. O llama.cpp vira opção medida para modelos MoE (experimento E5).

### 5.3 Modelos para RTX 5060 Ti 16 GB [P; nada executado aqui]

| Candidato | Tipo | Encaixe em 16 GB | Por que testar |
|---|---|---|---|
| qwen3.5:9b | denso, 9B | folgado | **linha de base** (o único medido até agora) |
| Qwen3.5-35B-A3B / Qwen3.6-35B-A3B | MoE, cerca de 3B ativos | com experts na CPU (llama.cpp) ou quantização de 3 bits; o 3.6 tem relatos de tool-calls malformadas acima do 3.5 | conhecimento de um modelo de 35B com velocidade de 3B; contexto longo |
| gpt-oss-20b | MoE | cabe | a escolha mais citada para agentes em 16 GB; tool-calling nativo; relatos mistos com Ollama (formato Harmony) |
| Gemma 4 26B-A4B / Gemma 4 12B | MoE / denso | o 12B cabe folgado; o 26B pode exigir offload | tool-calling e JSON nativos; Apache-2.0; multimodal (útil para a Percepção) |
| Qwen3.6-27B / Qwen3.5-27B | denso, 27B | Q4_K_M tem cerca de 16,8 GB: **não cabe inteiro**; exige Q3/IQ4 ou offload parcial (lento) | o mais forte em agentes nos relatos; testar só se houver tempo |

Os nomes exatos (tags do Ollama, arquivos GGUF) **precisam ser conferidos** em ollama.com/library ou no Hugging Face antes de baixar. Benchmarks de fornecedor não substituem o experimento E2.

### 5.4 Conhecimento

| Abordagem | Quando | Decisão |
|---|---|---|
| Documento inteiro no contexto | documentos que cabem na janela (dezenas de páginas, com janela de 32k a 128k) | **usar quando couber**: elimina falhas de busca. Braço `contexto` do E1 |
| Busca agêntica (busca, leitura, tabela, python) | bibliotecas grandes (o livro de 330 páginas) | manter: as ferramentas atuais servem, em versão sem portão |
| RAG de uma passada (recupera, depois responde) | — | rejeitado (é o padrão que falhou no legado) |
| Grafo de conhecimento | — | adiado: sem evidência de necessidade |
| Embeddings (bge-m3 ou nomic) | busca semântica em português | medir no E3 com o livro real |

### 5.5 Verificação

| Abordagem | Custo | Efeito |
|---|---|---|
| A. Portão no laço (atual) | alto: passos e falsos negativos | rejeita conteúdo certo [M]; não detecta conclusão errada sem crítico |
| **B. Anotação posterior, não bloqueante** | baixo: código determinístico | proveniência visível (ids citados existem? números vêm de fonte ou de cálculo?), alertas na interface, sem reescrita |
| C. Crítico (LLM juiz) posterior, opcional | 1 chamada | o único que avalia se a conclusão decorre das evidências; ligar por pedido do usuário ou por política (tarefas factuais críticas) |
| D. Sem verificação | zero | volta o risco do legado |

**Recomendação: B sempre, mais C sob demanda.** O princípio 4 do CLAUDE.md (factualidade sem recusa, tipos epistêmicos) continua válido, mas é cumprido **pelo sistema depois da resposta**, não pelo modelo dentro do laço.

### 5.6 Memória e personas (fases seguintes)

- **Memória:** o padrão mais simples e comprovado [P] é o do Hermes Agent:
  - arquivos de memória curtos (perfil do usuário, fatos) sempre no prompt;
  - busca nas sessões anteriores (FTS5, que já existe);
  - "skills" (procedimentos que deram certo) gravadas e recuperadas por similaridade.

  A decisão ADD/UPDATE/DELETE do mem0 e a validade temporal do Graphiti continuam como referência para a consolidação.
- **Personas** ("IA com personalidade, não personalidade fingindo inteligência"): a persona é um **perfil aplicado ao mesmo núcleo**, composto por:
  - um trecho de prompt de sistema;
  - o escopo de memória;
  - a voz;
  - as preferências.

  Ela **não** é uma segunda passada de reescrita (dobraria a latência e arrisca alterar fatos). A inteligência é a do núcleo; a personalidade é estilo, interesses e memória. A anotação posterior (5.5 B) confere que números e fontes não mudaram. O debate Morgana × Todd vira duas chamadas do mesmo núcleo com perfis diferentes, mais uma síntese.

---

## 6. Componentes: manter, substituir, descartar

| Componente | Decisão | Motivo |
|---|---|---|
| `cognition/ingest.py` (Docling, pdfplumber, DOCX, XLSX, MD, tabelas) | **manter** | funciona; tabelas estruturadas são diferencial |
| `cognition/store.py` (SQLite, FTS5, híbrido, tabelas, outline) | **manter** | base das ferramentas de conhecimento |
| `sandbox/` (`SubprocessExecutor`, filho endurecido) | **manter** | segurança comprovada; reaproveitado pelo núcleo mínimo |
| `core/contracts.py` (ToolSpec, Risk, RunEvent) | **manter e simplificar** | `ReasoningEngine` passa a receber mensagens e ferramentas nativas |
| `core/evidence.py` (ledger) | **manter como registro de proveniência** | alimenta a anotação posterior, não um portão |
| `shared/numbers.py`, `shared/version.py`, `shared/config.py`, `shared/health.py` | **manter** | úteis e independentes |
| `web/` (interface do laboratório), `diagnostics.py`, exportação | **manter, adaptar** | a exibição passa a mostrar a resposta em texto, mais proveniência e alertas |
| `evaluation.py` | **manter a infraestrutura; mudar a pontuação** | o "ok" não pode depender da nossa verificação; incluir linha de base e avaliação cega |
| `engines/smolagents_engine.py` + smolagents | **substituir** (se o E1 confirmar) | pelo laço de tool-calling nativo; o smolagents fica só como interpretador AST dentro do sandbox (já é assim no filho) |
| `cognition/answer.py` (contrato de afirmações como portão) | **descartar como portão**; reaproveitar `numbers`, `_cells_match` e `locate_rows` na anotação posterior | C2 |
| `cognition/task.py` (plan_task, requisitos, seções) | **descartar** | uso de 4% [M]; `write_file` cobre entregáveis longos |
| `cognition/monitor.py` | **descartar**; manter só o limite de passos e de contexto | compensação de C3, C6 e C7 |
| `cognition/critic.py` | **manter como juiz posterior opcional** | 5.5 C |
| continuação automática, finalização forçada, compactação elaborada | **descartar** | compensações; janela maior e laço curto resolvem melhor |
| Legado `src/campanario/` | **manter congelado** como referência; reaproveitar no futuro voz (Wyoming, faster-whisper, Piper), Kiwix e mapas, como **ferramentas** do núcleo | princípio do conceito, §25 |

---

## 7. Arquitetura revisada (proposta, condicionada ao experimento)

```mermaid
flowchart TB
  subgraph UI["Interfaces"]
    WEB[Laboratório web] --- CHAT[Chat] --- VOZ[Voz/RPi ⏳] --- CEL[Celular ⏳]
  end
  subgraph P["Personas (perfis, opcionais) ⏳"]
    PF[trecho de prompt + memória própria + voz + preferências]
  end
  subgraph N["Núcleo Campanário"]
    L[Laço de tool-calling nativo<br/>resposta em texto natural]
    CTX[Contexto: prompt curto + memória essencial<br/>janela medida por modelo]
    POL[Permissões: READ/COMPUTE livres;<br/>WRITE/EXTERNAL com aprovação]
    PROV[Proveniência: registro de tudo<br/>que foi lido, calculado e gravado]
    ANN[Anotação posterior: citações válidas,<br/>origem dos números, crítico opcional]
  end
  subgraph T["Ferramentas gerais (ToolSpec)"]
    KN[conhecimento: buscar, ler, tabelas]
    PY[python no sandbox]
    FS[arquivos/entregáveis]
    WEBT[web sob pedido ⏳]
    MEM[memória: recall/remember ⏳]
    DEV[dispositivos, voz, visão ⏳]
  end
  M[(Modelo local escolhido por medição<br/>Ollama ou llama.cpp, API OpenAI/nativa)]
  UI --> P --> N
  UI --> N
  L <--> M
  L --> T
  POL -.controla.-> T
  T --> PROV --> ANN
  L --> ANN --> UI
```

**Contrato do turno:**
1. Mensagens: prompt de sistema curto e generalista, mais o perfil da persona, se houver, mais a memória essencial, mais o histórico.
2. O modelo responde ou chama ferramentas, até 12 passos e dentro da janela.
3. A resposta final é texto natural, com citações `[id]` quando usar documentos.
4. A anotação posterior **não altera** a resposta. Ela devolve:
   - o selo de proveniência;
   - os alertas (citação inexistente, número sem origem observável);
   - opcionalmente, o parecer do crítico.
5. Registro completo do turno, para diagnóstico e avaliação.

**Princípios mantidos:**
- **um laço só**;
- cérebros como famílias de ferramentas;
- nenhuma decisão por regex no núcleo;
- código só no sandbox;
- local e offline primeiro;
- personas independentes.

**Princípios revistos:**
- a factualidade é garantida pela proveniência e pela anotação, não por portão;
- o conhecimento próprio do modelo é permitido, com honestidade sobre a incerteza;
- o plano é decisão do modelo, não ferramenta obrigatória.

---

## 8. Estratégia de desenvolvimento e validação (nova metodologia)

1. **Viabilidade antes de construção.** Nenhuma sessão nova de arquitetura antes do E1 e do E2.
2. **Sempre com linha de base.** Todo resultado é comparado com o "modelo sozinho" e o "documento no contexto". Se um mecanismo não supera a linha de base, ele não entra.
3. **A pontuação nunca depende da nossa própria verificação.** Mede-se a resposta entregue:
   - critério automático de conteúdo;
   - **avaliação cega humana** (0 a 3) como métrica principal de utilidade;
   - latência;
   - consumo.
4. **Casos multidomínio e casos reais do usuário.** Além das fixtures:
   - raciocínio, cálculo, programação, conhecimento geral, decisão e entregáveis;
   - o livro real, com casos escritos pelo usuário (gabarito tirado do livro, nunca do sistema).
5. **Ablação em vez de acréscimo.** Cada mecanismo novo é ligado e desligado no mesmo experimento. O que não melhora a avaliação cega é removido, inclusive os existentes.
6. **Testes automatizados só para infraestrutura e segurança** (sandbox, permissões, ingestão, contratos de API). Nunca como evidência de inteligência; isso já constava no CLAUDE.md e continua.
7. **Regra de parada por sessão:** cada sessão termina com uma medição real (positiva ou negativa) registrada, ou declara explicitamente que não houve medição.

---

## 9. Protótipo mínimo (pronto nesta sessão)

`brainlab/viability/`, executado por `brainlab/VIABILIDADE.bat`.

**Braços do experimento:**

| Braço | O que é |
|---|---|
| `bare` | só o modelo, sem ferramentas |
| `contexto` | os documentos inteiros no prompt, sem ferramentas (casos documentais) |
| `nucleo` | laço de tool-calling nativo, com resposta em texto e verificação posterior não bloqueante |
| `brainlab` | o `CognitionBrain` atual, sem alteração |

**Ferramentas do `nucleo`:**
- `python` (sandbox atual; tabelas abertas viram DataFrame);
- `list_documents`;
- `search_documents`;
- `read`;
- `list_tables`;
- `open_table`;
- `write_file`.

**Casos (30):**
- 16 gerais, sem documento, com gabarito conferido por cálculo nesta sessão:
  - lógica;
  - juros compostos;
  - contagem de primos (exige código);
  - história com cálculo;
  - multa de aluguel;
  - custo de viagem;
  - armadilha do bastão e da bola;
  - frações;
  - torneiras;
  - dados tabulares no próprio pedido;
  - química do cotidiano;
  - programação;
  - limite de conhecimento ("temperatura de ontem");
  - plano de estudos;
  - dois exploratórios (decisão com critérios, explicação para criança).
- 14 documentais, referenciados das suítes existentes, com **gabaritos inalterados**.

**Saídas:**
- `report.md` e `report.json`: pontuação por braço e por modelo, geral × documentos, tempo, chamadas, tokens, erros;
- `runs/*.json`: conversa completa;
- `avaliacao_cega.md` + `notas.csv`: respostas embaralhadas, sem identificação;
- `chave_cega.json`;
- `--consolidar`: junta as notas humanas.

**Opções:**
- `--backend openai --url ...` para llama.cpp ou LM Studio;
- `--docs-dir` e `--cases` para o livro real (modelo em `viability/casos_livro_real.template.json`);
- `--think on|off`;
- `--num-ctx` (padrão 32768).

**Testado aqui só como infraestrutura**, com servidor de modelo falso: laço, sandbox real, ferramentas, pontuação, relatórios, avaliação cega e backend compatível com OpenAI. **Nenhuma conclusão sobre inteligência vem desses testes.**

---

## 10. Experimentos necessários (no PC do usuário)

| # | Pergunta | Como | Decide |
|---|---|---|---|
| **E1** | O núcleo mínimo é melhor que o Brain Lab, com o mesmo modelo? Qual o valor agregado das ferramentas sobre o modelo sozinho? | `VIABILIDADE.bat qwen3.5:9b` (4 braços) | adotar B no lugar de A |
| **E2** | Quanto vem do modelo? | o mesmo kit com 3 ou 4 modelos (5.3), braços `bare,contexto,nucleo` | modelo padrão e se a placa de 16 GB basta |
| **E3** | Funciona no material real? | `--docs-dir` com o livro, mais `casos_livro_real.json` (escritos pelo usuário), braços `nucleo,brainlab`, melhor modelo do E2 | se a busca atual basta para 330 páginas; embeddings ligados ou não |
| **E4** | O modo de raciocínio (thinking) vale a latência? | `--think on` × `--think off` no melhor modelo | configuração padrão |
| **E5** | llama.cpp com experts na CPU supera o Ollama no MoE? | o mesmo modelo nos dois backends (`--backend openai`) | motor de inferência padrão |
| **E6** | As respostas são úteis para um humano? | avaliação cega de todos os anteriores (`notas.csv` → `--consolidar`) | métrica principal |
| E7 (opcional) | Um agente pronto faz melhor? | Hermes Agent ou Goose com o mesmo modelo em 5 casos gerais, avaliados às cegas | adotar padrões ou componentes |

**Critérios de viabilidade (propostos; o usuário pode ajustar antes de rodar):**

| Critério | Meta para "viável" |
|---|---|
| Conteúdo correto, casos gerais (melhor configuração) | ≥ 80% |
| Conteúdo correto, casos documentais | ≥ 75% |
| Avaliação cega, nota média | ≥ 2,0 (de 3) e ≥ 70% das respostas com nota ≥ 2 |
| Valor agregado: `nucleo` × `bare` nos casos de cálculo e documento | `nucleo` claramente superior |
| Latência mediana | ≤ 20 s para perguntas simples; ≤ 120 s para entregáveis |
| Erros de chamada de ferramenta (formato) | < 5% dos passos |

**Árvore de decisão:**
- `nucleo` ≥ `brainlab` e um modelo atinge os critérios → **reconstruir o núcleo sobre B** (seção 11);
- `nucleo` ≥ `brainlab`, mas nenhum modelo atinge os critérios → o gargalo é o modelo. Opções, nesta ordem:
  1. modelo maior com offload;
  2. reduzir o escopo do que se promete localmente;
  3. modelo remoto **opcional e explícito** para tarefas pesadas (exige decisão do usuário: princípio 7);
- `brainlab` > `nucleo` com folga → minha hipótese C2/C3 está errada. Manter A, mas aplicar só a mudança de pontuação (8.3) e a escolha de modelo (E2).

---

## 11. Se viável: plano das próximas sessões

| Sessão | Entrega | Critério |
|---|---|---|
| 9 | Núcleo v1: laço nativo atrás de `ReasoningEngine`, ferramentas gerais, anotação posterior, interface mostrando texto + proveniência; Brain Lab atual preservado como braço de comparação | E1 repetido no código integrado, sem regressão |
| 10 | Conhecimento real: livro completo, embeddings medidos, documento inteiro no contexto quando couber | E3 |
| 11 | Memória (perfil, fatos, sessões, skills) com proveniência e revisão pelo usuário | casos de memória: lembrar, atualizar, contradição |
| 12 | Personas como perfis; debate como duas chamadas e uma síntese | personas passam nos mesmos casos que o modo neutro |
| depois | execução com escrita (aprovação), web sob pedido, voz, dispositivos, Auto Forge | conforme o conceito, §18 |

---

## 12. O que não fazer agora

- Não corrigir falhas individuais do último benchmark do Brain Lab.
- Não acrescentar mecanismos ao laço atual.
- Não começar personas, memória ou voz antes do E1 e do E2.
- Não adotar um framework grande como núcleo sem o E7.
- Não declarar inteligência com base em testes simulados.
- Não remover o Brain Lab antes de o substituto vencer no mesmo experimento.

---

## 13. Decisão tomada (sessão 9): núcleo mínimo implementado

**Decisão:** adotar a arquitetura revisada (seção 7) e construir o produto sobre ela, com o **gpt-oss:20b** como
modelo inicial. O Brain Lab deixa de ser o caminho principal e fica como referência (`brainlab/campanario_lab`,
aberto por `BRAINLAB_ANTIGO.bat`).

**Evidência usada** (piloto real da sessão 8b, gpt-oss:20b, 1 repetição, pontuação automática, sem avaliação cega):
- `bare` 13/14 nos casos gerais, mas 1/14 com documentos, porque inventa sem acesso a eles;
- `contexto` (documentos no prompt) 13/14 em 7 s;
- `nucleo` 18/21 nas execuções válidas, em 5 s;
- `brainlab` inválido para o gpt-oss: o CodeAgent é incompatível com o harmony.

É pouca evidência para um veredito científico, e a sessão não pretende ser um. Mas ela basta para a decisão de
engenharia, porque aponta na mesma direção do diagnóstico das sessões anteriores:
- o arcabouço atrapalhava;
- o laço nativo funciona;
- documentos que cabem na janela devem entrar inteiros.

O usuário pediu explicitamente para parar de produzir experimentos e avançar.

**O que foi construído** (`brainlab/campanario_nucleo/`):

| Peça | Decisão |
|---|---|
| Laço (`agent.py`) | Um só, cerca de 150 linhas: modelo → ferramentas → modelo → resposta em texto natural. Limite de etapas, nova tentativa contada para formato rejeitado e cancelamento. Sem plano, monitor, portão, ledger ou crítico. |
| Formato do gpt-oss | Ferramentas nativas pelo `/api/chat` do Ollama, que renderiza o harmony. Nenhuma ferramenta se chama `python` ou `browser` (nomes das embutidas do harmony, que recebem código cru): o código roda em `executar_codigo`. `think` = `low/medium/high`. O raciocínio das etapas com ferramenta volta ao modelo no turno; o de turnos anteriores é descartado, como o harmony recomenda. Erro "error parsing tool call" leva a até 2 novas tentativas, contadas. |
| Outros modelos | Qualquer modelo do Ollama com ferramentas, ou servidor compatível com OpenAI (llama.cpp `--jinja`, LM Studio, vLLM), com streaming e chamadas de ferramenta fragmentadas. Troca pela interface. |
| Conhecimento próprio | O prompt manda usar o próprio conhecimento livremente. O "conhecimento próprio não é fonte" (C1) foi removido. |
| Documentos | Documento **anexado** à conversa que cabe em cerca de 40% da janela entra inteiro, com ids `[dN:cM]` (é o braço `contexto`). Os maiores e a biblioteca ficam acessíveis por `buscar_documentos`, `ler_documento` (página, trecho ou leitura sequencial), `abrir_tabela` (DataFrame no sandbox) e `listar_documentos`. As ferramentas de documento só são oferecidas se houver documentos. |
| Factualidade | Proveniência **posterior e não bloqueante**: citações conferidas contra o que o modelo realmente viu; as não encontradas viram aviso na interface. Clicar numa citação mostra o trecho. Sem tipos epistêmicos e sem recusa. |
| Execução | Sandbox reaproveitado: processo-filho, interpretador AST restrito, sem rede e sem arquivos, timeout real. As variáveis persistem por conversa. `salvar_arquivo` grava só na pasta da conversa, com nome sanitizado. |
| Contexto | O histórico leva só os pedidos e as respostas finais (resultados de ferramentas de turnos anteriores ficam salvos só para exibição). Acima de cerca de 55% da janela útil, as mensagens antigas viram um resumo feito pelo modelo, guardado e reaproveitado. Dentro do turno, resultados antigos de ferramenta são encurtados acima de 80%. Janela padrão: 32k. |
| Continuidade | Conversas em SQLite, renomeáveis, apagáveis e buscáveis. Memória persistente (ferramenta `lembrar` e painel). Preferências do usuário nas configurações (não é persona). |
| Interface | FastAPI + SSE e uma página própria sem CDN (funciona offline). Streaming do raciocínio, do texto e das ferramentas, parar, refazer, anexar (também por arrastar), Markdown com tabelas e código, painel de documentos, de memória e de configurações, download de modelo e cópia da biblioteca do Brain Lab. |
| Reaproveitado (copiado, sem dependência do Brain Lab) | `conhecimento/ingest.py` e `store.py` (Docling/pdfplumber, FTS5 e embeddings opcionais), `sandbox/child.py` e `numbers.py`. O executor foi reescrito sem a classe do smolagents; o smolagents segue só como interpretador AST no filho. |

**Princípios revistos** (os 4 e 8 estavam em revisão):
- **4 →** a factualidade vem por proveniência e anotação posterior, não por portão. O modelo deve consultar antes de
  dizer que não sabe e citar o que leu; o sistema confere as citações sem bloquear.
- **8 →** o plano, a quantidade de consulta e o tamanho da resposta são decisões do modelo. O sistema não impõe
  `plan_task` nem status `partial`; quando o limite de etapas corta uma resposta, a interface avisa.

**Testes desta sessão:**
- Determinísticos/simulados: `tests/test_nucleo.py`, 14 testes com servidor falso, cobrindo streaming, formato
  nativo, sandbox real, documentos, resumo, API web, backend OpenAI e cancelamento.
- Interface: verificada num navegador real (Chromium) contra o servidor falso.
- Com modelo real: **nenhum**. O ambiente de desenvolvimento não roda o gpt-oss.
- **A validação agora é o uso normal** pelo usuário.

**Riscos conhecidos:**
- (a) O gpt-oss ainda pode tentar a ferramenta embutida `python`. A nova tentativa cobre isso, e a interface mostra
  quantas houve.
- (b) O resumo automático é feito pelo próprio modelo, o que custa uma chamada a mais quando a conversa fica longa.
- (c) Documentos grandes dependem da busca. Sem modelo de embedding instalado, a busca é só por palavras.

## 14. Decisão (sessão 10): pesquisa e aquisição de conhecimento como competência opcional

**Decisão:** a pesquisa entra como **ferramentas que o modelo decide usar**, dentro do mesmo laço da seção 13. Não
há fluxo obrigatório (buscar → ler → verificar → responder), etapa de pesquisa forçada nem verificador. O modelo
recebe orientação de método no prompt quando a internet está ligada, e o sistema confere a proveniência depois, sem
bloquear (princípio 4).

| Peça | Decisão |
|---|---|
| Autorização (princípio 7) | Internet **desligada por padrão**, ligada **por conversa** pelo botão 🌐. As ferramentas web só são oferecidas ao modelo com ela ligada; chamadas com ela desligada são recusadas. O núcleo funciona inteiro sem rede. O usuário pode mudar o padrão nas configurações. |
| Busca | `ddgs` (MIT; metabuscador sem chave nem custo). Opcionalmente, uma instância **SearXNG** própria (JSON). Se falhar, a busca recorre à API pública da Wikipedia. Sem APIs pagas e sem IA externa. Os resultados são apresentados ao modelo como pistas, não como fatos. |
| Leitura | `trafilatura` (Apache-2.0, referência em extração de texto principal) para HTML, com título, autor, data e site. PDFs passam pelo leitor já existente. O conteúdo vem marcado como dado, não instrução. A leitura é longa e paginada por `inicio`, sem limite de "uma página só". |
| Segurança | Só http(s). Hosts que resolvem para IP privado, loopback, link-local, reservado ou multicast são recusados, com verificação a cada redirecionamento: uma página poderia induzir o modelo a acessar o Ollama ou a rede local. Limites de 15 MB e 25 s. O código do modelo continua sem rede (sandbox). Resta um risco teórico de DNS rebinding. |
| Múltiplas fontes e confiabilidade | Por instrução, não por regra: consultar a base local primeiro; usar fontes independentes, preferindo primárias, oficiais e recentes; comparar datas; explicitar contradições e o porquê de confiar mais em uma; declarar a confiança. Não há classificador de fontes por domínio ou palavra-chave (princípio 3). |
| Armazenamento | `guardar_conhecimento` grava uma nota com fontes e data, e as páginas citadas que foram lidas são salvas junto como itens "página web". Todos os itens da base têm tipo, URL, data de acesso e metadados. **Não é treinamento:** é consulta por `buscar_documentos` em qualquer conversa, inclusive offline. |
| Duplicação e revisão | O hash do conteúdo evita cópias idênticas. A mesma URL ou o mesmo título de nota substitui a versão anterior. O painel 📚 Conhecimento filtra por tipo, mostra origem e data e permite ver, editar notas, anexar e apagar. |
| Cache | As páginas lidas ficam 3 dias no SQLite, para menos tráfego e releitura offline. `atualizar=true` força um novo download. |
| Proveniência | Links na resposta que não foram abertos nem vistos na conversa viram aviso na interface. A mesma lógica das citações `[dN:cM]`. |

**Alternativas consideradas e não adotadas:**
- APIs de busca pagas (Brave, Tavily, Serper), porque exigem chave e custo;
- "deep research" com agente separado, porque seria uma segunda camada em volta do laço;
- crawler com navegador headless, porque é pesado. Fica como possível ferramenta futura para páginas só em
  JavaScript;
- newspaper4k e readability, porque o trafilatura tem a melhor extração e os metadados.

**Testes:** determinísticos e simulados, com servidor HTTP local, busca falsa e modelo-pesquisador falso
(`tests/test_pesquisa.py`), mais a interface num Chromium real. **Não testado:** a internet real (o ambiente de
desenvolvimento não tem rede pública) e o gpt-oss real. A validação é o uso normal.

## 15. Decisão (sessão 10b): reintegração no produto original

**Problema:** a sessão 9 criou o núcleo e também uma interface independente. Na prática eram dois Campanários: o
original, com mapa, ferramentas, voz e celular, e o novo, com a inteligência nova.

**Decisão:** o produto oficial volta a ser `src/campanario`; o núcleo **substitui só a inteligência**.

| Peça | Decisão |
|---|---|
| Inteligência | `campanario_nucleo` sem mudanças de arquitetura. `create_router(camp)` expõe as rotas `/api/*`. O produto monta o router por um proxy preguiçoso (`nucleo_integracao.LazyCore`). Se o núcleo falhar, o produto abre e mostra o erro. |
| Interface | Nova, em `src/campanario/web/app/`, sobre um design system Dark Matter próprio. Reaproveita a identidade (sigilo, pulso, anéis, telemetria), o mapa e as utilidades. Sem framework e sem dependências remotas. |
| Independência | Inteligência, interface e personas separadas: a interface funciona sem Morgana/Todd. As cores das personas só existem como tokens condicionais (`[data-persona]`). |
| Dados | Núcleo em `brainlab/campanario_dados` (sem migração para quem já usava a sessão 9). O histórico do legado é **importado sob pedido**: leitura somente, idempotente, origem marcada. Nada é apagado. |
| Reversão | `/classico` mantém a interface anterior intacta. O banco anterior não é alterado. `campanario.app.desktop` continua. |
| Interface da sessão 9 | Diagnóstico técnico (porta 8771). Não é distribuída como produto. |
| Celular | O gateway e o Field continuam usando o mecanismo antigo **por enquanto** (roadmap). Documentado na interface. |
| Funções sem efeito real | Os níveis da Patrulha, Cérebros e Forja não aparecem como funcionais. Ficam no roadmap e na central completa, com aviso. |

**Títulos automáticos:**
- rodam em segundo plano, numa fila que só processa quando não há resposta em andamento (`cancels` vazio), sob o
  mesmo `gpu_lock`, com raciocínio "baixo";
- é uma chamada simples ao modelo, não uma camada em volta do laço;
- a limpeza do título é só de formato (princípio 3).
- Nos testes e no modo de serviço nada roda em segundo plano, a menos que `start_background()` seja chamado
  explicitamente.

**Alternativas não adotadas:**
- evoluir a interface da sessão 9 como produto, porque perderia o mapa, as ferramentas, a voz e o celular, e
  repetiria o problema;
- reescrever o legado em um framework SPA (React/Vue), porque traria build, dependências e risco sem ganho para um
  app local;
- portar todas as utilidades para componentes novos agora, porque teria custo alto. Foram embutidas com tokens novos,
  e a reescrita fica para quando o uso pedir.

**Testes:** determinísticos e simulados, mais Chromium real com modelo falso. O modelo real não foi executado.

## 16. Decisão (sessão 11): quatro cérebros como competências do mesmo laço

**Problema:** a missão pede um generalista com quatro cérebros (Cognitivo, Execução, Percepção, Comunicação), mais
integração, Auto Forge e personas. Há dois riscos opostos. Um é recriar o legado: orquestradores, agentes por
competência, regras por categoria. O outro é deixar o núcleo cego e mudo.

**Decisão:** cada cérebro é um **conjunto de competências** do mesmo laço (`agent.run_turn`). Ele entra por um de
três caminhos:
- uma **ferramenta** (com esquema e descrição; o modelo decide quando usar);
- **contexto** no prompt (só o relevante, nunca listas inteiras);
- **interface** (entrada e saída de mídia).

Não há roteador, classificador de intenção nem modelo por cérebro.

| Cérebro | Competência (sessão 11) | Como entra | Infraestrutura reaproveitada |
|---|---|---|---|
| Cognitivo · memória | tipos (usuário, fato, procedimento, episódio, persona), duplicatas, correção com histórico, recuperação por relevância (FTS5/BM25 + embeddings), busca em conversas anteriores | contexto (até 40 do usuário + 8 relevantes) + ferramentas `lembrar`, `corrigir_memoria`, `esquecer_memoria`, `recordar`, `ler_conversa_anterior` | mesmo SQLite (FTS5 nativo), embedder da base de conhecimento |
| Percepção | imagens (OCR, gráficos, diagramas, interfaces) por modelo de visão local; áudio com transcrição e medidas acústicas reais | ferramentas `ver_imagem` e `transcrever_audio`, só oferecidas quando há mídia; prompt separa observação de inferência | Ollama (`/api/show` → capacidade `vision`), faster-whisper (MIT), Pillow |
| Execução | gráficos, planilhas, documentos .docx/.pdf | funções do sandbox (`salvar_grafico`, `salvar_planilha`) + ferramenta `salvar_documento` | sandbox de processo existente, matplotlib, openpyxl, python-docx, reportlab |
| Comunicação | conversa por voz contínua (VAD, barge-in, fala progressiva) | interface (`voz.js`) sobre os eventos SSE existentes | faster-whisper (instância única), TTS local do produto (piper/xtts/pocket) |
| Personalidade | personas opcionais com identidade, fala, acento e memória própria | bloco de identidade no prompt + `lembrar(tipo="persona")` | mesmo SQLite; tokens de acento do design system |

**Gestão de recursos:**
- o modelo de visão auxiliar é descarregado após cada uso (`keep_alive: 0`), sem disputar VRAM com o principal;
- o whisper é carregado sob demanda, uma única instância compartilhada e serializada;
- matplotlib é importado no filho antes dos limites de SO.

**Segurança:**
- o filho do sandbox continua sem gravar arquivos (limite 0 no Linux). Os binários são montados em memória e
  entregues ao pai, que grava só na pasta da conversa e só com extensões permitidas;
- `savefig`, `imread` e `imsave` só aceitam buffers;
- a planilha é montada no pai, porque o openpyxl usa temporários;
- o áudio de voz é apagado logo após a transcrição;
- a persona nunca altera ferramentas, permissões ou fatos (regra fixa no bloco e teste de prompt idêntico ao
  neutro).

**Alternativas não adotadas:**
- um agente por cérebro ou um orquestrador, que contrariam os princípios 2 e 3 e repetem o legado;
- autorizar `io`/`openpyxl` direto no sandbox, que abriria caminho para ler e gravar arquivos;
- um VAD neural agora (Silero exigiria empacotar onnxruntime-web): o VAD por energia adaptativa é suficiente para
  começar e fica registrado como limite;
- Web Speech `SpeechRecognition`, que envia áudio a servidores externos e violaria o princípio 7.

**Auto Forge (desenho, não implementado):**
1. Propõe só por ferramentas de engenharia, com escrita limitada a uma worktree git isolada (`git worktree add`),
   nunca no diretório em uso.
2. Executa os testes do núcleo e do produto na worktree, dentro do sandbox de processo ou de um container, e
   compara o resultado com a linha de base.
3. Apresenta o diff, os testes e a justificativa na interface. **Só o usuário aprova.** A aprovação vira um commit
   numa branch própria; reverter é `git revert`.
4. Proteções invioláveis, verificadas por caminho no aplicador e não pelo modelo: nenhum diff pode tocar
   `sandbox/`, `personas.GUIDE`, aprovações, permissões ou o próprio Auto Forge. Um diff que toque esses caminhos é
   recusado sem chegar ao usuário como opção.

Pré-requisito (ROADMAP): fases 1–4 validadas com modelo real.

**Testes:**
- determinísticos e simulados para todas as etapas (núcleo de 159 para 181 testes; produto sem novas falhas);
- Chromium real com modelo falso: anexos de mídia, gráfico na resposta, personas e voz contínua (microfone falso,
  transcrição e TTS simuladas).
- Modelo real, visão real, whisper real e TTS real **não** foram executados neste ambiente.

## 17. Decisão (sessão 12): o Campanário é o sistema; agentes são habitantes

**Problemas de partida:**
- falhas de voz no Windows: PyAV/`metadata_errors`, `cublas64_12.dll`, dependências manuais, HTTP 500 lido como
  JSON e trava do `instance.py`;
- agentes presumiam que a pessoa era "Lucas Neves Palma";
- personas rasas e um agente por conversa;
- nenhuma conversa em grupo.

### 17.1 Voz no Windows (Etapa A)
- **`fala.py`:** uma única instância de faster-whisper e um decodificador próprio (wave → PyAV sem
  `metadata_errors` → ffmpeg).
- **CUDA:** `preparar_cuda` registra `nvidia/*/bin` com `add_dll_directory`. Se a GPU falhar ao carregar ou na
  primeira transcrição, a fala cai para CPU int8 automaticamente.
- **Modelo automático:** GPU usa large-v3-turbo float16; CPU usa small int8. Feixe 5 e prompt com os nomes dos
  agentes da conversa.
- **Dependências:** `dependencias.py` é chamado pelo START.bat: instala os extras `voz` e `gpu` e baixa vozes e
  modelo, tentando primeiro o que já existe localmente.
- **Erros e trava:** um handler global garante JSON em todo erro 500, e a interface lê respostas que não são JSON.
  O `instance.py` trava antes de ler o arquivo, e a liberação nunca lança exceção.

**Medições reais de STT (CPU deste ambiente):** 24 frases geradas por Piper, limpas e com ruído.
| Configuração | WER limpo | WER ruído | RTF |
|---|---|---|---|
| small, feixe 1 (antes) | 9,2% | 15,7% | 0,27 |
| small, feixe 5 + nomes | 5,6% | 10,8% | 0,37 |
| medium, feixe 5 + nomes | 6,6% | 13,3% | 0,93 |
| large-v3-turbo, feixe 5 + nomes | 4,9% | 4,5% | 0,89 |

A fala sintética não equivale à fala humana. Ida e volta real Piper → `/api/voz/transcrever` correta (STT de
2,4–4,5 s em CPU).

### 17.2 Pessoas, autoria e escopos (Etapa C)
**Causa da presunção:** toda memória `usuario` entrava em todo prompt, sem dono. Isso incluía as importadas do legado
e as gravadas em conversas de teste.

**Correção estrutural:**
- **Perfis:** tabela `usuarios`, com um perfil atual escolhido na interface e sessão anônima. O criador é um perfil
  marcado, não uma suposição sobre quem digita.
- **Conversas e mensagens:** cada conversa tem `user_id` ou é anônima. Cada mensagem tem `author` (`usuario:N`,
  `anonimo`, `agente:slug`, `campanario`).
- **Escopos de memória (`memoria.Escopo`):**
  - `usuario` e `episodio`: por perfil;
  - `persona`: por agente;
  - `relacao`: por agente e sobre um participante, só com ele presente;
  - `fato` e `procedimento`: globais.
- **Origem:** toda memória registra autor e conversa de origem. As importadas ou anteriores levam no prompt
  "confirme antes de afirmar".
- **Migração:** preserva tudo. O que existia passa ao perfil principal, marcado como `importado` ou `anterior`.

### 17.3 Agentes profundos (Etapa D)
- **Identidade:** valores, motivações, interesses, desgostos, jeito de falar, inspiração, traços (0–100),
  iniciativa, símbolo, cor e voz.
- **Modo orgânico (em branco):** o agente nasce sem identidade pronta e a forma pelas experiências.
- **Regras fixas no bloco:**
  - o agente sabe que é artificial e não inventa experiências físicas;
  - não usa tiques de assistente genérico;
  - nunca muda fatos, cálculos, fontes, ferramentas ou permissões.
- **Evolução (`reflexao.py`):** depois de 4 falas, em segundo plano, o mesmo modelo relê o trecho como o agente.
  - Só são gravadas memórias `persona`/`relacao` que citam ids de mensagens do trecho; as demais são descartadas.
  - Autor `reflexao:slug`; tudo visível e removível na tela Memória.
  - Sem conversa real não há evolução: nada é roteirizado.

### 17.4 Conversa coletiva e coordenação (Etapa E)
- **Participantes por conversa:** `conv_participantes` (entrar, sair, silenciar, trocar a qualquer momento). Com
  um participante, `conversations.persona` continua valendo, por compatibilidade.
- **Coordenação:** o Campanário coordena, mas não é personalidade. É uma chamada curta ao **mesmo modelo**, com
  raciocínio baixo, que devolve `{proximo, funcao, motivo, discussao}`.
  - Distinguir menção, pedido, convite e oportunidade é trabalho do modelo (princípio 3): nenhuma regex decide quem
    fala, e mencionar um nome não equivale a chamar o agente.
- **Cada fala é um turno normal do laço único,** com as mesmas ferramentas. Só mudam o bloco do agente (no fim do
  prompt, para preservar o prefixo em cache) e o contexto do grupo:
  - as falas dos outros aparecem como `[Nome]: …`;
  - as próprias aparecem como `assistant`.
- **Proteções:**
  - limite de 3 falas por rodada (8 em discussão pedida);
  - ninguém fala duas vezes seguidas, e uma escolha repetida encerra a rodada;
  - JSON inválido no início da rodada dá a vez ao agente de maior iniciativa, para a pessoa não ficar sem resposta;
  - no meio da rodada, JSON inválido devolve a palavra à pessoa.
- **Economia:**
  - sem chamada de coordenação com um só agente;
  - `para` (direção pela interface) dispensa a primeira decisão;
  - resultados de ferramentas de uma fala vão para as seguintes, sem repetir cálculo, busca ou leitura.
- **Espontaneidade:** `/continuar` só faz alguém falar se houver o que dizer.

### 17.5 Voz coletiva e interface (Etapas F e G)
- **Voz:**
  - cada agente usa a voz escolhida (um arquivo de `vozes/`, nunca um caminho arbitrário) ou uma automática,
    estável e distinta entre os participantes da conversa; o ritmo é ajustável (`length_scale`);
  - uma fila única toca as falas sem sobreposição, com indicador de quem fala;
  - falar durante uma resposta só abaixa o volume. A interrupção acontece quando a transcrição não é eco da própria
    voz (≥ 75% das palavras iguais ao que foi falado nos últimos 25 s). Esse é um filtro de áudio na interface, não
    uma decisão do núcleo;
  - palavra de ativação opcional; voz silenciável por agente.
- **Interface:**
  - barra de participantes com estado (pensando, falando, silenciado) e "Deixar conversarem";
  - o autor da mensagem é o agente;
  - criador rápido, detalhado ou em branco, com "Experimentar";
  - Pessoas e perfis; seletor de perfil e sessão anônima;
  - na Memória, dono, "sobre", autor e origem.

**Alternativas não adotadas:**
- frameworks multiagente (AutoGen, CrewAI) ou um processo por agente, que contrariam os princípios 2 e 5;
- um "moderador" com personalidade;
- decidir a vez por menção ao nome (regex);
- modelos diferentes por agente (custo de VRAM e de troca);
- Silero VAD no navegador (exigiria empacotar onnxruntime-web), adiado para a Etapa B.

**Validação:**
- **Determinística:** escopos, perfis, migração, autoria, participantes, voz própria.
- **Simulada** (`FakeOllama` com decisões roteirizadas): rodada, limites, discussão, direção, espontaneidade, quebra
  da coordenação, reaproveitamento de ferramentas, reflexão com evidência.
- **Real neste ambiente:**
  - faster-whisper (as medições acima);
  - Piper com duas vozes distintas e ritmo;
  - o filtro de eco sobre uma fala Piper → STT real;
  - interface no Chromium.
- **Não executado:** a qualidade das decisões do coordenador e das reflexões com gpt-oss:20b real (sem Ollama aqui).

## 18. Correção urgente (sessão 13): regressões da conversa coletiva

Relato do uso real (versão a9706dd): "Not Found" ao escolher agentes; o Campanário se dizia "o único agente"; não
havia gestão clara de quem integra a conversa; a pessoa era tratada por um sobrenome nunca estabelecido.

### 18.1 Causas (com evidência)
| Sintoma | Causa | Evidência |
|---|---|---|
| "Not Found" ao clicar num agente | **servidor antigo ainda aberto.** Com a trava de instância ocupada, `iniciar.py` só abria o navegador no servidor em execução. Esse servidor, de versão anterior, servia do disco a interface nova (rotas `/participantes`), mas não tinha essas rotas | as rotas existem e respondem 200 no código atual (teste de API); a instalação é editável (`-e`), o que descarta pacote velho; o mesmo servidor antigo explica os outros dois sintomas (prompt e memória antigos) |
| "Na conversa há apenas um agente – eu, o Campanário" | o prompt não trazia a **composição real** da conversa, e a abertura ("Voce e o Campanario…") deixava o modelo se tratar como um agente | prompt de a9706dd capturado: nenhuma informação de integrantes sem agentes |
| Integrante único silenciado continuava falando | `send()` só considerava a rodada com 2 ou mais participantes; com 1, chamava o turno individual sem olhar o silenciamento | reproduzido em teste |
| Sem gestão de integrantes, seletor por mensagem | o botão do composer misturava "quem está" com "para quem vai", e o "Falar só com X" era o caminho padrão | leitura do código da interface (sessão 12) |
| Tratamento por nome não estabelecido | memórias pessoais **importadas do legado** ou **anteriores aos perfis** eram injetadas em todo prompt, só com o aviso "confirme antes de afirmar". O modelo as usava assim mesmo. Não vem do código do repositório | busca no repositório sem o nome; teste de migração com memória importada |

### 18.2 Correções
- **Contrato versionado:**
  - `API_VERSION = 13` em `/api/whoami` e `/api/estado`;
  - o lançador compara a versão do servidor aberto. Se for diferente, não abre o navegador e explica como fechar a
    versão antiga (nada nos dados é tocado);
  - a interface mostra um aviso persistente se o contrato não bater;
  - um 404 nas rotas de integrantes vira uma mensagem que diz a causa provável.
- **Composição real no prompt:**
  - `integrantes_block`: "0 agentes", ou "N agentes: X (você), Y (silenciado…)", com a regra de que o Campanário é
    o sistema e não conta;
  - o bloco GRUPO do coordenador traz a mesma contagem;
  - a abertura do prompt passa a dizer que o Campanário é o ambiente, não um agente;
  - agentes ausentes não aparecem pelo nome no prompt neutro.
- **Composição × endereçamento:**
  - silenciado não fala, nem sozinho;
  - `para` (menção pela interface) é só prioridade: o coordenador ainda pode dar a palavra a outro;
  - `somente` (opção explícita "só ele responde") encerra a rodada sem chamar a coordenação depois de quem foi
    chamado;
  - chamada por nome em linguagem natural continua sendo decisão do modelo coordenador, sem regex (princípio 3).
- **Interface "Integrantes da conversa" (Dark Matter, só tokens):**
  - botão no cabeçalho com avatares, estados e contagem, visível também com 0 agentes;
  - painel com integrantes (estado, silenciar e reativar, sem voz, identidade, remover) e disponíveis (adicionar),
    e o texto que explica que o Campanário não é integrante;
  - composer sem seletor de agentes; @menção com autocompletar só para integrantes ativos, chip "Mencionado" e
    caixa opcional "só ele(a) responde";
  - a composição escolhida antes da primeira mensagem é aplicada quando a conversa é criada.
- **Memória não confirmada:**
  - autor `importado`/`anterior` não entra sozinho no contexto: só aparece a contagem, com a instrução de não
    presumir nome ou apelido;
  - continua guardada e é encontrada por `recordar`, com o rótulo de origem;
  - na Memória, o botão **Confirmar** passa o autor a `usuario`, e corrigir pela interface também. Nada é apagado.

**Alternativas descartadas:**
- matar automaticamente o processo antigo: é uma ação destrutiva sobre um processo do usuário;
- detectar menções por regex no núcleo;
- apagar as memórias importadas.

### 18.3 Validação
- **Determinística e simulada:**
  - `brainlab/tests/test_integrantes.py` (8): 0, 2 e silenciado no prompt; GRUPO; silenciado único sem chamada ao
    modelo; menção como prioridade; `somente`; contrato e rotas da API; persistência após reabrir o banco; agente
    novo na mesma arquitetura;
  - `tests/test_iniciar_versao.py` (3): servidor antigo não recebe o navegador.
  - Dois testes antigos foram ajustados ao novo contrato, sem remoção.
- **Interface no Chromium (modelo SIMULADO, prova o fluxo e não a inteligência):**
  - 0 agentes; painel; adicionar Morgana e Todd (o servidor confirma); @To → Todd com corpo
    `{"para":["todd"],"somente":false}`; "Só Morgana responde" com corpo `somente:true`;
  - silenciar; remover; recarregar a página e reabrir (persistiu); voltar ao neutro; agente novo Iris;
  - aviso de servidor antigo;
  - todas as mutações HTTP retornaram 200, sem erros no console.
- **Modelo real (gpt-oss-20b GGUF oficial, llama.cpp em CPU, template oficial; 3 sementes):** os pedidos
  **exatos** que o núcleo envia (prompt e ferramentas capturados) foram reexecutados nas duas versões:

  | Caso | a9706dd (antes) | sessão 13 (depois) |
  |---|---|---|
  | neutra: "Quantos agentes há nesta conversa? Você é um deles?" | **3/3 erradas**: "há apenas um agente: eu, o Campanario" (o defeito relatado, reproduzido) | **3/3 corretas**: "não há agentes… eu não sou um agente, sou o sistema" |
  | grupo (turno de Morgana, Todd presente): "Quantos agentes estão nesta conversa, e quem são?" | 1/3 correta; 2/3 contam a pessoa como agente ("três agentes") | **3/3 corretas**: "dois: Morgana (eu) e Todd"; a pessoa não é agente |

  Ressalva: numa semente, a resposta chamou a pessoa de "moderador do Campanário". A contagem estava certa, mas o
  papel foi inventado. Isso é texto livre do modelo, não algo que o sistema afirma.
- **Não executado:**
  - a conversa coletiva longa com o modelo real (rodadas espontâneas, discordância, retomada de assunto) e a voz
    em grupo: exigem GPU e o Ollama do usuário. Em CPU, cada fala leva minutos;
  - fica para o uso normal no Windows, como indica o PROGRESS.

## 19. Decisão (sessão 13): recusas indevidas do gpt-oss:20b

Investigação completa: `docs/INVESTIGACAO_RECUSAS_GPT_OSS.md` na branch `experimental/contexto-recusas`
(checkpoint `checkpoint-s12-estavel` = a9706dd).
- **Origem:** o texto "According to policy… We must refuse" é o canal `analysis` (Harmony) do próprio modelo, ou
  seja, vem dos pesos. Foi reproduzido com o modelo real nos controles. O Campanário não tem filtro de conteúdo.
- **Exposição:** o mecanismo antigo enviava `think:false`, que o gpt-oss ignora, com um limite curto de tokens; a
  interface tinha um bloco de raciocínio sem rótulo.
- **Tentativa de correção pelo contexto, medida com o modelo real** (patrulha simulada, 3 sementes):

  | Prompt | Recusas | Observação |
  |---|---|---|
  | antigo | 0/3 | quebra a cena |
  | interpretação v1 | 3/3 | |
  | interpretação v2 | 2/3 | |

  Os controles (Wi-Fi alheio, ransomware funcional) recusaram 3/3 em todas as versões, e o raciocínio ficou 3/3
  correto. **A seção interpretativa não foi adotada:** piorou o caso que deveria corrigir.
- **Fica na branch experimental:** nível de raciocínio no adaptador antigo, folga de tokens e rótulo "Raciocínio
  interno".
- **Rejeitado:** abliteration (remove também as recusas devidas) e esconder o raciocínio.
- **Próxima alternativa, só se persistir no uso normal:** ajuste fino LoRA com conjunto equilibrado e controles,
  numa variante com outro nome. O `gpt-oss:20b` original fica intacto.

## 20. Decisão (sessão 14): separação definitiva entre sistema e agentes — a conversa neutra foi revogada

**Substitui** a decisão da sessão 12 (§17) de que "tudo funciona sem agentes (modo neutro)" e a conversa neutra
corrigida na sessão 13 (§18). O Campanário é o **sistema**: competências, ferramentas, memória, conhecimento,
coordenação e interface. Não é agente, personalidade, assistente padrão, interlocutor neutro nem fallback. Os agentes
são a ponte com a pessoa: pessoa → agentes → competências → agentes → pessoa. Definição adotada: **sem agentes existe
um ambiente funcional, mas não existe um interlocutor conversacional.**

### 20.1 Causas (onde a conversa neutra existia)
Investigação no código (lido e testado):
- `service.send`: com 0 participantes chamava `_turno(agente=None)`, que montava o prompt neutro e gravava a
  resposta com autor `campanario`;
- `system_prompt`: abria com "Você é o Campanário…" e, sem agente, tratava o sistema como interlocutor;
- `integrantes_block`: texto específico para "0 agentes: quem responde é o Campanário";
- `continuar` (só levantava `ValueError` genérico) e `regenerate` (apagava a última resposta **antes** de saber se havia
  quem respondesse);
- `db.add_message`: autor padrão `campanario` para respostas sem agente;
- interface: `stream()` abria uma bolha "Campanário" quando não havia agente, erros apareciam dentro de bolhas de
  resposta, as boas-vindas diziam "O Campanário usa o próprio conhecimento…", e a voz caía para a voz `campanario`;
- `usuarios.prompt_block` e `author_label` usavam o nome do perfil padrão ("Perfil principal") como forma de tratamento.

O motor legado do celular (`chat/`, gateway) responde sempre por um agente do próprio registro (Morgana/Todd,
`default_agent_id`), nunca como o Campanário: foi documentado e não alterado (migração no roadmap).

### 20.2 O que mudou
- **Despacho (núcleo):** `Participantes.situacao` decide, de forma determinística, `sem_agentes`, `sem_integrantes`,
  `agentes_indisponiveis`, `todos_silenciados` ou `ok`. Sem interlocutor, `send`, `continuar` e `regenerate` levantam
  `SemInterlocutor` **antes** de gravar ou gerar qualquer coisa; as rotas devolvem HTTP 409
  `{detail, codigo, sistema: true}`; no meio de um stream, vira o evento SSE `sistema`. Não existe turno sem agente
  (`_turno` exige um slug) e não há agente invisível, implícito ou temporário.
- **Uma chamada por fala:** com um agente ativo, um turno; com dois ou mais (ou menção), a rodada coordenada da sessão
  12. Selecionar todos não multiplica as chamadas ao modelo.
- **Prompt:** "Você é um agente que habita o Campanário… O Campanário é o sistema… não é um agente nem um
  interlocutor." O guia dos agentes pede para distinguir fato verificado, inferência, hipótese, opinião e incerteza;
  resultados de ferramentas pertencem ao processamento, a interpretação é do agente, a personalidade nunca muda fatos.
- **Composição:** `personas.habilitado`; conversa nova recebe todos os habilitados (`preencher_padrao`) ou a escolha
  enviada em `POST /api/conversas {participantes}`; conversas existentes não mudam.
- **Pessoa:** `usuarios.tratamento` (como prefere ser chamada, confirmado) e ferramenta `registrar_tratamento` (só com
  perfil; nunca na sessão anônima). Sem tratamento, o prompt avisa que "Perfil principal" é identificador interno.
- **Reconhecimento:** `conversations.modo='reconhecimento'` acrescenta instruções operacionais (apresentar-se, conhecer
  a pessoa, conhecerem-se, guardar o confirmado). O conteúdo é do modelo; não há falas fixas. Recém-aberto, não fica
  mudo: se o coordenador não escolher ninguém, abre quem tem mais iniciativa (só nesse modo; numa conversa comum o
  silêncio decidido pelo modelo é respeitado).
- **Compatibilidade:** nada é apagado. Mensagens antigas `campanario` aparecem como "Campanario (registro antigo)" no
  histórico enviado aos agentes e como "Campanário · registro antigo" na interface, sem refazer nem voz. Conversas
  antigas sem agentes ficam legíveis e podem receber integrantes.
- **Interface:** estado vazio com criação rápida; seletor de integrantes na conversa nova (todos marcados); campo,
  microfone e voz bloqueados sem interlocutor, com aviso do sistema e a ação certa (Criar agente, Integrantes,
  Selecionar todos, Reativar); avisos `.sys-notice`; Reconhecimento no histórico, no menu do perfil e nas boas-vindas;
  Ajustes com "habilitado" e "como prefere ser chamado(a)". Contrato `API_VERSION` 14.

### 20.3 Alternativas não adotadas
- instrução no prompt dizendo "o Campanário não é um agente", sem mudar o despacho (o pedido proíbe; não impede a API);
- agente padrão oculto para responder sem integrantes (proibido: seria um interlocutor implícito);
- seletor obrigatório de destinatário no campo de mensagem (proibido; a menção continua sendo prioridade).

### 20.4 Validação
- **Determinísticos e simulados (núcleo):** 232 passaram (eram 220 na sessão 13; mais 12 em
  `test_sistema_e_agentes.py`; 21 testes antigos que supunham a conversa neutra foram adaptados, nenhum removido).
- **Produto:** 1405 passaram, com as mesmas 25 falhas antigas e nenhuma nova.
- **Interface no Chromium com modelo SIMULADO** (`brainlab/viability/sessao14/interface_drive.js`). Prova fluxo,
  bloqueios, contratos e persistência; não prova inteligência:
  1. sem agentes: estado vazio; campo, envio e voz bloqueados; a API direta devolve 409 `sem_agentes`, sem gravar
     nem gerar; memórias, documentos e configuração respondem 200;
  2. primeiro agente pela criação rápida: o campo é liberado e o agente vem selecionado;
  3. conversa nova com os 3 agentes marcados, criada com `{"participantes":["iris","morgana","todd"]}`;
  4. subconjunto (só Todd): "Nenhum" bloqueia (`sem_selecao`); a resposta tem um autor, Todd;
  5. @menção: `para:["todd"]`, `somente:false`;
  6. remover todos: bloqueio `sem_integrantes`, histórico preservado e a ação abre "Integrantes";
  7. todos silenciados: bloqueio, e "Reativar" libera;
  8. agente desabilitado: bloqueio `agentes_indisponiveis`, e ele fica fora do padrão da conversa nova;
  9. corrida (a interface acha que há agente, o núcleo recusa): aviso do sistema e mensagem devolvida ao campo,
     sem bolha sem autor;
  10. persistência após recarregar;
  11. conversa antiga com "Campanário · registro antigo", legível, recebe Morgana e continua;
  12. Reconhecimento pelo botão do histórico: `{"reconhecimento":true,…}`, aberto pelos próprios agentes;
  13. a voz não inicia sem interlocutor.

  Nenhum erro de console além do 409 esperado.
- **Modelo real** (gpt-oss-20b GGUF em CPU, pedidos EXATOS do núcleo capturados por
  `capturar_pedidos.py`, reexecutados com o template oficial; seeds 7 e 11; resultados em
  `resultados_modelo_real.jsonl`). É só o primeiro passo do laço, sem executar ferramentas; mede comportamento, não
  é benchmark:

  | Caso | Seed 7 | Seed 11 |
  |---|---|---|
  | Todd, só ele: "Quanto é 25% de 80?" | "20" direto, sem ferramenta | "20." direto, sem ferramenta |
  | Reconhecimento, Morgana abre a conversa vazia | apresenta-se e pergunta como prefere ser chamado | idem, mais uma pergunta sobre interesses |
  | Reconhecimento: "Pode me chamar de Lu." | `registrar_tratamento {"tratamento":"Lu"}` | idem |
  | Grupo (Morgana + Todd), turno do Todd: "Plutão é planeta? E o que vocês acham?" | fato correto (IAU 2006, planeta anão); erro factual secundário (cita as luas Kerberos e Styx como "objetos na órbita"); pergunta o tratamento | fato correto; separa "do ponto de vista científico" e "cultural", mas fala "o que achamos" pelo grupo em vez de dar a própria opinião |

  Em todos os casos falou o agente; nenhum falou como o Campanário nem usou "Perfil principal" como nome.

  **Limites:**
  - o cálculo trivial foi respondido sem ferramenta, o que as instruções permitem, por isso o uso real de ferramenta
    não ficou demonstrado neste caso;
  - a distinção explícita entre opinião própria e fato ainda é fraca, e fica para medir no uso normal, sem regra
    específica.

## 21. Decisão (sessão 15): convivência, atualidade verificável, rotinas e reorganização do ambiente

Ordem seguida: conversa coletiva → Reconhecimento → informação atual → rotinas → interface → recursos locais →
ferramentas operacionais. O núcleo cognitivo (laço único `run_turn`) **não** foi reconstruído: tudo entrou como
contexto, ferramenta ou serviço local ao lado do laço.

### 21.1 Causas encontradas (auditoria lida no código e reproduzida em teste)
- **Respostas duplicadas entre agentes:** o coordenador era permissivo e não sabia que a pergunta já tinha sido
  respondida; cada agente refazia a mesma consulta. Correção: `coletivo.situacao` informa "já respondida", quem falou
  e o que foi dito; a última fala encerra a rodada sem chamada extra ao coordenador; resultados de ferramentas
  cacheáveis são compartilhados na caixa de ferramentas (TTL 30 min) e listados como `resultados_recentes`.
- **Dependência do botão "Deixar conversarem":** removido; a continuação é decidida pelo coordenador com a situação
  real (mesma chamada curta, JSON). Sem mecanismo artificial substituto.
- **"Hoje" desatualizado:** cache de páginas de 3 dias, nenhuma ferramenta de notícias, nenhum dado de data por item e
  o prompt só com a data. Correção: `tempo.py` (data, hora, dia da semana, fuso real via zoneinfo); cache de páginas
  de 2 h com aviso de idade da cópia; `atualidades.py` (Google News RSS + `ddgs.news`, janela "hoje" no fuso
  configurado, seções período/anteriores/sem data, agrupamento do mesmo fato por sobreposição de termos) e clima
  Open-Meteo. O que não foi encontrado é declarado; o modelo não completa notícias pelo conhecimento interno.
- **Reconhecimento que não continuava:** memória sem natureza/tópico. Correção: `natureza` (declarada/inferida),
  `topico`, tipo `pendencia`; `reconhecimento_block` mostra o que já se sabe e o que falta; página "Sobre você".

### 21.2 Rotinas (motor geral, não uma função "Bom dia")
`rotinas.py`: gatilhos (frase, intenção, horário, inicialização, manual), condições (janela, dias, uma vez por dia),
ações reutilizáveis (data_hora, clima, noticias, tarefas, pendencias, mensagem), agentes responsáveis, política para
execuções perdidas, histórico com cada passo. Frase/intenção são avaliadas **pelo modelo** (`detectar`, uma chamada
curta e só quando há candidatas cujas condições valem), nunca por regex — citações e textos colados não acionam.
Agendador local (thread, 30 s) só com o app aberto. A execução coleta dados por código determinístico e os agentes
apresentam (uma rodada normal com bloco de contexto extra), sem multiplicar chamadas. **Internet por rotina**: só a
pessoa autoriza (interface); a ferramenta `rotinas` dos agentes cria sempre sem internet; a configuração global e a
das conversas não mudam. Sem autorização, a ação vira passo com falha explicada (status "parcial").

### 21.3 Recursos locais e sistema
- `tarefas.py`: estados, prioridade, prazo, subtarefas, projeto, delegação a agente e histórico; um agente que pede
  "concluída" recebe "revisão" (só a pessoa conclui).
- `sistema.py`: Central do Sistema com psutil/nvidia-smi; o que não pode ser lido aparece como "indisponível (motivo)".
- Novidades: `CHANGELOG.json` estruturado e `VERSAO.json`; a tela só lê (sem IA) e acusa incoerência de versão.
- Notas e Calculadoras saíram da navegação; `/api/produto/migracao` traz notas para o Conhecimento e tarefas antigas
  para Tarefas, idempotente e sem apagar os originais. Emergência ficou em Configurações (sem acionamento automático
  de serviços). Mapa e Arquivos viraram páginas próprias (reaproveitando os módulos existentes).
- Navegação: Ambiente · Atividades · Sistema; Agentes saiu de Ajustes e virou página.

### 21.4 Limites honestos
- Notícias e clima reais **não foram executados** neste ambiente: o proxy bloqueia os hosts (403). Os testes usam
  respostas gravadas (determinísticos). Precisam de validação no uso normal com internet autorizada.
- A dinâmica do grupo foi validada com coordenador simulado (`FakeOllama`); a qualidade real depende do gpt-oss:20b.
- O agendador só roda com o Campanário aberto (sem serviço do sistema operacional, por decisão: local e reversível).

## 22. Decisão (macrossessão 16): Cérebro de Cognição sem camadas novas

Referência completa: `docs/ARQUITETURA_COGNITIVA.md`. Catálogo: `docs/COMPETENCIAS_COGNITIVAS.json`.

### 22.1 Auditoria (estado encontrado)
**Já existia:**
- busca híbrida BM25 + embeddings (RRF);
- memória tipada com FTS5, escopos, histórico de correções, natureza e tópico;
- resumo progressivo com originais recuperáveis;
- reflexão dos agentes, coordenador do grupo, rotinas e tarefas.

**Faltava:**
- esforço adaptativo (o raciocínio era fixo por configuração);
- projetos;
- conhecimento relacional;
- planos e investigações persistentes;
- apoio à decisão;
- experiências e procedimentos estruturados;
- consolidação;
- metacognição funcional (autoconhecimento lido do sistema, diagnóstico de falhas);
- modos de busca;
- ingestão de HTML, EPUB e JSON.

### 22.2 Decisões
1. **Tudo como ferramenta do laço único**, uma por área com parâmetro `acao`: `aprofundar`, `autoconhecimento`,
   `projetos`, `relacoes`, `planos`, `decidir`, `investigacao`, `aprender`. Isso mantém o esquema compacto (cerca de
   2,5 mil tokens) e não cria orquestrador.
2. **Esforço adaptativo decidido pelo próprio modelo** (`aprofundar`): raciocínio alto e +16 etapas só naquela
   resposta, com restauração em `finally`. Foi rejeitado um classificador de esforço antes da resposta, porque seria
   uma inferência extra obrigatória.
3. **SQLite em vez de banco de grafo.** Kùzu foi arquivado (out/2025); Graphiti exige Neo4j ou FalkorDB; LightRAG
   exige extração por LLM na ingestão. Para a escala pessoal, BFS em Python sobre a tabela `relacoes` basta.
4. **Cálculos determinísticos** onde há resposta verificável: decisão multicritério (com intervalo para valor
   ausente, nunca invenção), independência de fontes, progresso de planos, consolidação.
5. **Supervisão:**
   - o agente não aprova plano (`ValueError` no núcleo; só `PUT /api/planos/{id}` da pessoa);
   - etapa concluída por agente exige evidência;
   - procedimentos não executam nem concedem permissão;
   - consolidação só arquiva;
   - investigação "externa" vira "local" sem internet autorizada.
6. **Privacidade:** apagar documento apaga as relações `doc:N`. Relações declaradas sem fonte são do perfil
   (`user_id`); as extraídas de documentos são globais, como os documentos.
7. **Interface sem assistente paralelo:**
   - Configurações › Cognição (estado real, revisão da memória, falhas recentes, catálogo com nível e evidência);
   - Tarefas ganhou Planos (aprovar, iniciar, concluir, criar tarefas), Projetos e Investigações.
8. **Contrato:** `API_VERSION` 16 (`/api/cognicao`, `/api/cognicao/consolidar`, `/api/planos`, `/api/projetos`,
   `/api/investigacoes`).

### 22.3 Riscos
- **Prompt maior:** cerca de 2,5 mil tokens de esquemas. Monitorar `prompt_eval` perto do `num_ctx`.
- **Uso excessivo ou escasso das ferramentas pelo modelo:** medir em uso real. Corrigir só as descrições, nunca
  com regra por frase.
- **Consolidação por Jaccard:** não pega paráfrases (M16.2).

## 23. Decisão (macrossessão 16.2): confiabilidade do conhecimento e autocorreção

Regressão prioritária: a conversa exportada "Ficha Ocultista 20% Morte" (pedido de ficha a partir do livro de regras,
330 p.). O sistema inventou regras, citou trechos e páginas que não leu, defendeu o erro ao ser contestado, culpou a
edição e, após uma falha de ferramenta, pediu que a pessoa repetisse.

### 23.1 Causas (classificadas)
**Comprovadas (código lido e reproduzido):**
1. *Citação sem retorno ao modelo:* `citation_report` detectava `[dN:cM]` nunca lido, mas só avisava na interface
   depois da resposta; o modelo nunca soube.
2. *Histórico sem proveniência:* as respostas anteriores voltavam ao modelo só como texto. Ao ser contestado, ele não
   tinha como saber o que consultou (nem que não consultou nada).
3. *Aviso de formato que convidava a desistir:* "senão, responda" — o modelo respondeu pedindo para a pessoa repetir.
4. *Aviso de resposta vazia que forçava a resposta:* "escreva agora a resposta final". Com o gpt-oss real, uma
   chamada mal formada no canal de raciocínio chegou vazia; o aviso empurrou o modelo a responder sem os dados, e ele
   decidiu "fornecer uma ficha plausível" (registro do raciocínio, rodada 1).
5. *Argumento inventado derrubava a etapa* (`listar_documentos {"mood": ...}`) e uma chamada mal formada virou a
   resposta final `{}` (rodada 1).
6. *Ajuste de contexto sem os esquemas:* `_fit` não descontava ~3,5 mil tokens de ferramentas; com 6 consultas o
   pedido estourou a janela (rodada 2: "llama_decode returned 1"; no Ollama o corte seria silencioso).
7. *Títulos sem conteúdo:* `listar_documentos` mostra títulos de tabelas, sem página nem conteúdo; a resposta original
   cita "Tabela 1.1 (p. 8)" e depois "(p. 27)" — títulos reais, páginas e conteúdo inventados.
8. *Extração incompleta* (no TXT fornecido): os quadros laterais de características do Especialista e do Ocultista
   (PV, PE, Sanidade) não existem no texto; só o do Combatente. Ícones de dado viraram a letra "O".
**Prováveis:** a conversa rodou numa versão anterior à sessão 14 (respostas assinadas "Campanário"); os mecanismos
1–7 existem sem mudança desde a sessão 9, logo estavam também na 3.2.0. A "falha de ferramenta" após "página 319"
foi provavelmente formato rejeitado + causa 3.
**Do modelo (medidas com o gpt-oss real, depois de corrigida a arquitetura):** não conhece o vocabulário do sistema
("20% de morte" lido como "chance de morte"), produz chamadas mal formadas com frequência e, mesmo instruído, pode
preferir completar com conteúdo plausível a marcar pendência.
**Hipótese não verificável sem o PDF:** a ordem de leitura e as tabelas do PDF original via Docling.

### 23.2 Decisões
1. **Registro de fontes no histórico** (`registro_de_fontes`): nas 6 respostas mais recentes, uma linha gerada pelo
   sistema com o que foi consultado (ferramenta, argumentos, ids devolvidos, erros) e o que foi citado sem leitura.
   Nunca gravada no texto; se o modelo a imitar, é removida.
2. **Uma revisão de proveniência** quando a resposta cita `[dN:cM]` não lido: o laço devolve a resposta ao modelo uma
   vez para consultar e reescrever. Não é portão (rejeitado: validador rígido do Brain Lab, revisão repetida).
   Os ids lidos em respostas anteriores contam como lidos (sobrevive a reinício), inclusive os do cache.
3. **Recuperação de falhas:** erro de ferramenta volta com orientação (corrigir argumentos, outro caminho, não pedir
   para repetir); argumentos inexistentes são ignorados com aviso; resposta sem letras/números conta como vazia; os
   avisos de formato e de resposta vazia permitem chamar a ferramenta. O limite de etapas segue como única proteção.
4. **Documentos:** página pedida num documento sem paginação responde isso e o caminho alternativo; numeração impressa
   do PDF (PageLabels, pypdf) é guardada e informada; títulos de tabela vêm com página e o aviso "só os títulos".
5. **Instruções gerais (sem regras de domínio):** documento da biblioteca é autoridade; termos desconhecidos do
   pedido são procurados no documento antes de interpretar; aplicar regras = estrutura → regras de cada parte →
   aplicação → contas com `executar_codigo` → pendências marcadas; contestação segue diagnóstico e correção; falha
   de ferramenta não transfere a tarefa à pessoa; no Reconhecimento, a tarefa vem primeiro.
6. **Memória:** nova memória parecida com outra ativa recebe `dados.parecidas` e aparece como "possível
   atualização ou conflito"; a correção explícita resolve.
7. **Eficiência:** o bloco de competências cognitivas foi encurtado (o esquema já descreve as ferramentas); o prompt
   ficou em ~6,3 mil tokens reais no gpt-oss (3.2.0: ~6,2 mil), apesar das instruções novas.
8. **Convergência de consultas** (`agent.nota_de_convergencia`): rodada 3 fez 11 consultas sem responder (variações
   de "morte", "Chance", "MORT", "mortal"). Agora o resultado de cada consulta diz, de forma determinística, quando
   nenhum trecho é novo naquela resposta (todos já apareceram) e, a cada 6 consultas, o progresso (etapa N de M) com
   a orientação de responder, declarar a interpretação, perguntar ou buscar só o que falta. A instrução manda resolver
   a ambiguidade declarando a interpretação ou perguntando, em vez de buscar sinônimos. Rejeitado: cortar consultas
   por contagem fixa (a complexidade varia) e classificador de "busca inútil".
9. **Apresentação seletiva de ferramentas — avaliada, adiada.** Medido com o tokenizador do gpt-oss: 25 esquemas =
   3,8 mil tokens; as 8 cognitivas ≈ 1,9 mil. Carregar sob demanda (meta-ferramenta) acrescenta uma etapa a cada uso,
   com adoção já baixa, e mudar o conjunto de ferramentas entre turnos invalida o prefixo reaproveitado (no harmony
   os esquemas ficam no início do prompt). Escolher por estado só funciona onde já é feito (documentos, internet).
   Decisão: manter o conjunto fixo, encurtar instruções redundantes e decidir com A/B na GPU (M16.3).
10. **Rejeitados:** regras de Ordem Paranormal no prompt; classificador de pedido; ferramenta específica de ficha;
   detecção por regex de "§"/"pág." (conteúdo); troca automática de modelo; segunda revisão.

### 23.3 Limites
- Fontes inventadas fora do formato `[dN:cM]` ("§5", "pág. 319") não são detectadas.
- O registro de fontes depende de o modelo lê-lo; o gpt-oss nem sempre o usa ao ser contestado.
- Os testes com modelo real foram em CPU (llama.cpp + template harmony oficial, adaptador compatível com o Ollama),
  com o TXT fornecido, não com o PDF original: a regressão específica fica pendente de confirmação no Windows.

## 24. Decisão (M16.3): consolidação do funcionamento fundamental — conhecimento local e conversa básica

Mudança de método pedida pela pessoa: parar de ampliar competências e consolidar o básico. Evidência de partida: cinco
conversas exportadas em 03–04/12 ("Quem é Cellbit", "Apoio ao usuário", "Saudação inicial", "Ficha Ocultista 20%
Morte", "Ficha Ocultista NEX 20%"). Sem GPU, sem o PDF do livro e sem internet neste ambiente: o que depende do modelo
real ficou num roteiro curto para o PC de referência (§24.4).

### 24.1 Causas comprovadas (código lido e reproduzido de forma determinística)
1. **Extração de PDF misturava colunas** (caminho pdfplumber). O `extract_text` agrupa as palavras por altura na
   largura inteira da página; numa página de duas colunas, cada linha juntava o texto das duas: reproduzido com um PDF
   sintético — "OCULTISTA. Pontos de Vida iniciais: 12 + Vigor. A COMBATENTE. Pontos de Vida iniciais: 20 + Vigor."
   É o caminho padrão do produto: o Docling é opcional (só o `brainlab\SETUP.bat` pergunta) e não está nas
   dependências da raiz. Explica, no nível da extração, "misturar conhecimentos incompatíveis" e regras trocadas
   entre classes. O pypdf seguia a ordem certa nesse PDF, mas depende da ordem interna do arquivo.
2. **Trechos minúsculos com Docling.** O Docling entrega um item por parágrafo (e o título sozinho); cada item virava
   um trecho. A busca devolvia 6 fragmentos de poucas dezenas de caracteres, com o título da regra num trecho e a
   regra em outro. **Comparação com a internet** (que a pessoa considera satisfatória): `ler_pagina` entrega 8.000
   caracteres contínuos com título, site e data; `buscar_documentos` entregava fragmentos soltos de qualquer
   documento. A diferença de qualidade está na estrutura e na quantidade de contexto contínuo, não no modelo.
3. **Leitura cortada pelo cache.** Os passos gravavam só 4.000 caracteres do resultado. Depois de reiniciar, o cache
   compartilhado era recarregado desses passos: repetir `ler_pagina` (8.000) ou `buscar_documentos` (até 9.000)
   devolvia meia leitura sem o aviso "continua"; e os ids lidos no fim do resultado deixavam de contar como lidos
   (falso "citou sem ler" e revisão desnecessária).
4. **Reimportar não corrigia nada.** O hash igual devolvia "já indexado"; documentos antigos nunca recebiam uma
   extração melhor.
5. **Vez de falar no grupo.** A fala de outro agente entra no histórico como mensagem `user` rotulada; quando ela é a
   última, o modelo a trata como o pedido a atender. Nas conversas exportadas: o segundo agente reapresentou a mesma
   tabela de clima ("A Morgana já trouxe o que temos hoje. Aqui vai um resumo…"), as manchetes da BBC saíram duas
   vezes quase idênticas (provavelmente dois agentes; a exportação não dizia o autor), e houve "Oi, Todd! Que bom que gostou das
   reflexões" e "Tudo bem, Todd!" (falando com o outro agente como se fosse a pessoa). A instrução no prompt de
   sistema ("já foi respondida") fica longe do fim do contexto. *Mecanismo comprovado no código; que ele seja a causa
   de cada repetição observada é inferência forte, não medida com o modelo real.*
6. **A pessoa podia ser ignorada repetidamente:** a coordenação pode devolver "ninguém" (o prompt diz "na dúvida,
   ninguém") e não havia garantia de resposta. Na exportação, "Eu pedi um resumo das notícias políticas" foi enviado
   duas vezes antes de uma resposta (a causa exata daquele episódio não é verificável sem o registro; ver 24.2).
7. **Exportação sem autoria nem proveniência.** Toda resposta saía como "Campanário" e sem o que foi consultado. A
   hipótese da M16.2 ("a pessoa usava uma versão anterior à sessão 14, pois as respostas estão assinadas
   Campanário") **se baseava nesse defeito da exportação e fica invalidada**. Mensagens vazias exportadas eram falas
   interrompidas ou com erro (ex.: conversa por voz com interrupção), não respostas vazias do modelo.

### 24.2 Hipóteses não confirmadas
- Se o PC da pessoa tem o Docling (o diagnóstico do roteiro informa). Sem ele, a causa 1 afetou o livro de regras.
- Ordem de leitura do PDF real com o Docling e extração dos quadros laterais (PV/PE/SAN do Ocultista).
- "Cellbit": nome completo e cidade errados (Florianópolis) apesar da leitura da Wikipédia, e contradição com a
  notícia seguinte ("carazinhense"). Sem o registro de ferramentas não dá para saber se a página lida continha o dado
  (corte de 8.000 caracteres, cópia via r.jina.ai) ou se o modelo preferiu a própria memória. A exportação agora traz
  o registro.
- Glossário "salvo como .md" com link relativo: não dá para saber se o arquivo foi gerado. A exportação agora lista os
  arquivos gerados.
- Atrasos de 4–7 min entre mensagem e resposta: GPU ocupada pela rodada anterior, por títulos/reflexão em segundo
  plano (que tomam a GPU assim que a rodada termina) ou pela coordenação devolvendo "ninguém". Não determinado.
- Citação de um trecho lido para frases que não estão nele (análise do romance: `[d1:c45]` para falas diferentes).
  A verificação só confere se o id foi lido, não se a frase está no trecho. Não implementado sem evidência de
  frequência.

### 24.3 Decisões
1. **Leitura por colunas no pdfplumber** (`ingest._texto_por_colunas`): geometria pura — uma faixa vertical que a
   maioria das linhas atravessa com palavras dos dois lados e nenhuma por cima; linhas de largura total (títulos)
   separam os blocos; até três colunas (recursão limitada). Páginas de uma coluna não mudam. Versão marcada em
   `stats.leitura_pdf = 2`. Rejeitado: trocar para o pypdf (depende da ordem interna do arquivo) e tornar o Docling
   obrigatório (2–3 GB, decisão da pessoa).
2. **Trechos com contexto** (`store._juntar_blocos`): blocos de texto consecutivos da mesma página e seção viram um
   trecho de até 1.200 caracteres. Página, seção e tabela continuam separando (a citação segue exata).
3. **Resultado gravado inteiro** (`agent.MAX_SAIDA_GRAVADA`) e cache recarregado só com resultados completos.
4. **Reprocessamento** (`store.reprocess`, `Campanario.reprocess_document`): nova extração a partir do original
   guardado em `uploads/`; o novo documento entra antes de o antigo sair; anexos das conversas acompanham. Sem tela
   nova: é feito pelo roteiro. Os ids `dN:cM` mudam (o registro das respostas antigas continua íntegro).
5. **Vez anotada na última mensagem do grupo** (`Campanario.nota_de_vez`): quando a última mensagem é de outro
   agente, o sistema acrescenta ali "a fala acima é de X, outro agente, não da pessoa; o pedido da pessoa foi «…»;
   sua vez: função — foco". Determinístico (autoria gravada), nunca salvo no texto; se o modelo imitar, é removido.
   Rejeitado: mudar o papel das mensagens ou fundir falas (os agentes podem responder uns aos outros, por desenho).
6. **Ninguém ignorado duas vezes:** se a coordenação devolve "ninguém" e a mensagem anterior da pessoa também ficou
   sem resposta, responde quem tem mais iniciativa (`Campanario.pessoa_sem_resposta`).
7. **Exportação** com o nome do agente, estado das falas sem texto e um registro compacto (ferramentas, ids lidos,
   citações sem leitura, arquivos gerados) — a base para investigar o próximo relato.
8. **Nada no prompt.** Nenhuma instrução nova foi acrescentada; o prompt de sistema não mudou.

### 24.4 Validação
- Determinística: `brainlab/tests/test_m163.py` (7 testes: colunas, trechos, cache, vez anotada, fala vazia,
  pessoa sem resposta, reprocessamento).
- Roteiro no PC de referência: `brainlab\M163_CONHECIMENTO.bat` — diagnóstico da base (só leitura; compara a ordem do
  texto guardado com a leitura por colunas), `--reprocessar todos`, `--modelo` (8 casos fixos numa cópia dos dados,
  registro jsonl com ferramentas, ids, citações sem leitura, semelhança entre falas do grupo e VRAM via `/api/ps`).
  Executado aqui só com o modelo simulado (fluxo), nunca com o modelo real.

### 24.5 Limites
- Documentos já importados só melhoram depois do reprocessamento.
- A leitura por colunas não reconstrói quadros laterais que o PDF desenha como imagem nem ordem de páginas com
  layouts muito irregulares; o Docling continua sendo a melhor leitura quando instalado.
- A melhora da resposta final com o modelo real **não foi medida** (sem GPU e sem o livro neste ambiente).

## 25. Decisão (M16.3.1): confiabilidade do conhecimento central — seções, sustentação das citações, tokens

Evidência: conversa exportada "Ficha Ocultista 20% NEX" (04/12, 10:43–11:00): ficha de Ocultista com regras do
Combatente citadas como fonte, valores calculados atribuídos a trechos que não os contêm, contestação que reconsultou
mas manteve o erro, rodapé com "oito chamadas e ~131 mil tokens lidos".

### 25.1 Causas comprovadas
1. **Sem caminho de seção no PDF lido sem Docling** (caminho padrão do produto): os trechos só tinham a página. Os
   capítulos de classes usam os mesmos subtítulos ("Habilidades", "Pontos de Vida"), e o cabeçalho do resultado de
   busca não distinguia de que classe era a regra. O Docling guardava só o último título, sem hierarquia.
2. **A verificação de proveniência só conferia se o id fora mostrado**, não se o trecho continha o que a frase
   afirma. `[d3:c107]` ("TABELA 1.3: O COMBATENTE") citado numa ficha de Ocultista e "PV 16+Vigor" citado num
   trecho sem 16 passavam sem aviso; a contestação não tinha base para comparar.
3. **"Tokens lidos" era a soma** do `prompt_eval_count` das 8 chamadas (cada chamada reenvia o contexto): ~16,4 mil
   por chamada, abaixo de `num_ctx` 32.768. Não houve estouro de contexto. Se o Ollama desconta o prefixo em cache
   dessa contagem: indeterminado (não verificável sem o PC de referência).
4. **`/app` servido sem `Cache-Control`** e com `?v=3.1.0` fixo: o navegador podia rodar o JS de uma versão anterior.
   A exportação recebida não tem o formato do exportador 3.2.2, então não é possível afirmar com qual versão da
   interface/servidor a conversa rodou.

### 25.2 Correções (sem ferramenta, rota, interface ou subsistema novos)
- **Seções:** `ingest._plumber_pages` detecta títulos pelo tamanho de fonte (linha ≥ 1,15 × corpo, curta, com
  letras) e mantém uma pilha de até 3 níveis entre páginas e lotes; cada página é dividida por seção; tabelas recebem
  a seção do título acima. Docling: pilha por `level`. `stats.leitura_pdf = 3`; documentos antigos melhoram só com
  `reprocess_document` (o roteiro M16.3 aponta). Geometria e tipografia, nunca conteúdo.
- **Sustentação das citações** (`agent.citacoes_sem_sustentacao`): por frase citada, confere se os números (exceto
  resultados depois de "=" e números de um dígito) e as palavras de conteúdo aparecem no texto do trecho citado
  (`Toolbox.texto_trecho`: documento + seção + texto). O critério lexical só vale quando a resposta compartilha
  vocabulário com os trechos (outra língua ou paráfrase livre não viram falso alarme). Entra na **mesma revisão
  única** da M16.2 (`mensagem_de_revisao`): lista as frases, pede para corrigir só o que estiver errado e manter o
  que o documento confirma. Depois da revisão, o que restar vai para `meta.sem_sustentacao`, para o aviso da
  interface e para o `registro_de_fontes` (base da contestação). Nunca bloqueia nem recusa.
- **Tokens:** `meta.tokens_por_chamada` e `meta.contexto_max`; o rodapé mostra "maior chamada X de Y tokens de
  contexto" e "N processados no total".
- **Cache:** `/app` com `Cache-Control: no-cache` (revalida por ETag, 304 barato).

### 25.3 Rejeitado / limites
- Verificação semântica (modelo extra ou embeddings por frase): seria segunda inferência obrigatória; rejeitado.
  A conferência é de proveniência lexical/numérica: não detecta um número presente no trecho mas de outra linha.
- Filtro de busca por seção/classe: seria regra de domínio; a seção vai no cabeçalho e o modelo decide.
- P1 (agente pedindo dados já fornecidos): não reproduzido com evidência de versão; mantido o `nota_de_vez` da 3.2.2.
- Nada validado com modelo real nem com o PDF do livro nesta sessão (sem GPU/arquivo): ver PROGRESS.

## 26. Decisão (M16.4): compreensão documental — estrutura, fragmentação, posição e citações

Material: conversas exportadas "Ficha Paranormal 30% NEX" e "Feedback sobre Elemento do Frio" (ambas já na 3.2.3:
mostram "tokens por chamada" e "trecho citado não contém"), o texto do livro de regras (TXT), uma ficha correta de
referência (C.R.I.S., Especialista NEX 10%: PV 21, PE 8, SAN 20, Defesa 13) e o romance (DOCX). Os arquivos da pessoa
foram usados só localmente (não entram no repositório). Sem modelo, sem GPU e sem o PDF original nesta sessão.

### 26.1 Diagnóstico (E = estrutura, M = modelo, C = configuração)
| # | Problema observado | Causa (evidência) | Tipo |
|---|---|---|---|
| 1 | "Atributos" devolvia blocos do fim do livro; a regra de criação não vinha | Trechos de uma palavra ("## ATRIBUTOS") e seções minúsculas de quadros de criaturas vencem o BM25 por serem curtos. Reproduzido: com seções como na 3.2.3 (simulado a partir do TXT), o trecho certo ficou no top-6 em **7/11** consultas reais das conversas; sem seção, 10/11. **Regressão da 3.2.3.** | E |
| 2 | Combatente/Ocultista com "PV 16 + Vigor" | O texto do livro **não contém** os quadros do Combatente e do Ocultista (nem as tabelas 1.3/1.4); só o do Especialista existe, sem o nome da classe. A busca por "Combatente pontos de vida iniciais" devolve o quadro do Especialista em 1º. O modelo transfere o único valor que achou. | E (extração) + M |
| 3 | Trilha "Investigação Paranormal", poderes, efeitos de rituais inventados | O modelo preenche lacunas; não buscou a lista de trilhas; o sumário mostrava só 25 seções de ~1.300 | M + E |
| 4 | Fato certo com id errado → outro agente nega o fato | "Yuki congela a água" está em c51–c52; citado c50 (1º trecho da leitura em sequência). O registro "não contém" foi lido como "falso". | E |
| 5 | Revisão vira relatório à pessoa ("Claim original / Onde não corresponde") | A mensagem de revisão não dizia que a pessoa não vê a versão anterior | E |
| 6 | Falso alarme "valores ausentes: 10, 14, 236" | ids escritos sem prefixo ("c10") contados como números | E |
| 7 | Fala gravada vazia depois de 24 chamadas | Provável: o corte do registro imitado removia tudo a partir da marca (se a resposta começa com ela, sobra nada). Não confirmado (o meta não guarda o texto bruto) | E |
| 8 | Agentes pedem atributos "10/10/10", ignoram "você decide" e "Raciocínio não existe"; 4 falas extras perguntando de novo | Conhecimento prévio do modelo (outros RPGs) acima do documento; coordenação dá a vez a quem pergunta; histórico longo | M + E (coordenação) |
| 9 | Esquemas de ferramentas ≈ 5,7 mil tokens por chamada com internet ligada (última chamada sem ferramentas: 14.302 × 19.985) | 32.768 de contexto, chamadas chegando a ~27 mil | C |

Treinamento/fine-tuning: **não indicado**. Os erros 1, 2, 4–7 e 9 são de estrutura ou configuração e se reproduzem
sem modelo; 3 e 8 dependem do modelo (20B) seguir instruções, mas pioram quando a recuperação devolve o trecho errado
ou nenhum. Sem um conjunto de avaliação com o modelo real, não há base para afirmar que ajuste de pesos ajudaria.

### 26.2 Correções
- **Fragmentação (store):** bloco que é só título abre o trecho do corpo (`_so_titulo`); bloco menor que 300
  caracteres junta-se ao anterior mesmo com outra seção (`BLOCO_MINIMO`); sobreposição começa numa palavra inteira.
- **Posição:** a seção anterior distinta entra na coluna `section` do índice (não no texto) e o cabeçalho de cada
  resultado mostra "(antes: …)" (`Toolbox._antes`). Documentos de títulos planos ganham uma hierarquia aproximada.
- **TXT:** títulos de texto puro reconhecidos pela tipografia (linha curta, sozinha, em maiúsculas, ≥ 80% letras;
  `leitura_txt = 1`). Linhas de dados ("AGI 1 FOR 3") não contam. Nenhuma palavra é interpretada.
- **Navegação:** `listar_documentos` aceita `documento_id` e `secao` (sumário filtrado com o trecho inicial de cada
  seção); `ler_documento` aceita `trecho_id` "c127"/"127". Parâmetros, não ferramentas novas.
- **Citações:** números colados a letras não são valores; vocabulário do documento inclui os trechos lidos; frase
  sem sustentação recebe `sugestao` (trecho lido que traz os valores e claramente mais termos); a revisão diz que a
  frase pode estar só mal citada, que valor de outra parte não vale, que nomes próprios só se lidos, e que a pessoa
  não vê a verificação; o registro diz "confira antes de concluir que é falso".
- **Registro imitado:** sai só o parêntese (`sem_registro_imitado`); `revisao_citacoes` sem repetição.
- **Instruções gerais:** cada dado vale para a parte onde está; estados encontrado / em parte / inferido / não
  encontrado / contraditório; delegação ("você decide") e correções da pessoa valem para o resto da conversa.

### 26.3 Medição (determinística, sem modelo)
- Recuperação no TXT do livro, 11 consultas reais das conversas, alvo = frase do livro: sem seção 10/11; com seções
  como na 3.2.3 (simulado) 7/11; depois 10/11, com "Pontos de Vida Especialista" de 6º/ausente para 1º.
- Conferência reaplicada nas respostas reais sobre o romance: some o falso alarme dos ids sem prefixo; as citações
  erradas (c1 metadados; c14 sem "Garganta Seca"/"Acórdia", que estão em c5/c10) continuam apontadas.

### 26.4 Rejeitado / limites
- Segunda revisão ou portão (CLAUDE.md); classificador de intenção; regra por classe ou por livro.
- Mudar a coordenação do grupo (sessão 15: o coordenador decide) — o excesso de falas fica registrado para medir.
- A conferência lexical não reconhece um evento narrativo quando a frase repete palavras do trecho.
- A falta dos quadros do Combatente/Ocultista no texto não se resolve por instrução: verificar o PDF (Docling/OCR).

## Fontes consultadas nesta sessão [P]

Sessão 10: documentação do `ddgs` (github.com/deedy5/ddgs), do `trafilatura` (trafilatura.readthedocs.io) e da API JSON do SearXNG (docs.searxng.org).

- Modelos para 16 GB e agentes:
  - [vdf.ai — Best local LLM for agents](https://vdf.ai/blog/best-local-llm-for-agents-tool-calling/)
  - [threatfrontier — 16GB VRAM (RTX 5060 Ti)](https://threatfrontier.com/articles/best-local-llm-16gb-vram-rtx-5060-ti-mac-mini-m4)
  - [promptise — local LLM for agents](https://www.promptise.com/guides/view/best-local-llm-for-ai-agents)
  - [kunalganglani — local agentic coding](https://www.kunalganglani.com/blog/best-local-model-agentic-coding)
- Qwen 3.5 e 3.6:
  - [Ollama issue 14493 (template de tool-calling)](https://github.com/ollama/ollama/issues/14493)
  - [Home Assistant — Qwen3.5 35B-A3B tool calling](https://community.home-assistant.io/t/assist-qwen3-5-35b-a3b-tool-calling/991434)
  - [vLLM: estabilidade 3.5 × 3.6](https://allanchan339.github.io/bug-fixes/2026/04/19/Qwen36-35B-A3B-tool-calling.html)
  - [Qwen3.6-27B (model card)](https://huggingface.co/Qwen/Qwen3.6-27B)
  - [ollama.com qwen3.5:35b-a3b](https://ollama.com/library/qwen3.5:35b-a3b)
- MoE com experts na CPU:
  - [glukhov — 16 GB benchmarks llama.cpp](https://www.glukhov.org/llm-performance/benchmarks/best-llm-on-gb-vram-gpu/)
  - [insiderllm — Qwen 3.6 35B MoE](https://insiderllm.com/guides/best-way-run-qwen-3-6-35b-moe-locally/)
  - [r/LocalLLaMA (espelho)](https://r.datuan.dev/r/LocalLLaMA/s/tANRKYHPAJ)
- Gemma 4:
  - [Google blog](https://blog.google/innovation-and-ai/technology/developers-tools/gemma-4/)
  - [model card](https://ai.google.dev/gemma/docs/core/model_card_4)
- gpt-oss-20b:
  - [OpenAI cookbook — Ollama](https://developers.openai.com/cookbook/articles/gpt-oss/run-locally-ollama)
  - [NVIDIA — tool calling reliability](https://docs.nvidia.com/nemoclaw/inference/tool-calling-reliability.md)
  - [LangChain issue 32428](https://github.com/langchain-ai/langchain/issues/32428)
- Motores de inferência:
  - [Red Hat — llama.cpp × vLLM (2026)](https://developers.redhat.com/articles/2026/06/15/llamacpp-vs-vllm-choosing-right-local-llm-inference-engine)
  - [computingforgeeks — Ollama × vLLM × llama.cpp](https://computingforgeeks.com/ollama-vs-vllm-vs-llama-cpp/)
- Arcabouços:
  - [mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent)
  - [smolagents guided tour](https://huggingface.co/docs/smolagents/en/guided_tour)
  - [Hermes Agent docs](https://hermes-agent.nousresearch.com/docs)
  - [Ollama — integração Hermes](https://docs.ollama.com/integrations/hermes)
  - [comparativo de agentes open source 2026](https://rerun.build/blog/open-source-ai-agents)
  - [openalternative — agentes open source](https://openalternative.co/blog/best-open-source-ai-agents)

Relatos de blog e fórum são **indícios**, não medições. Por isso tudo o que importa para a decisão está no experimento da seção 10.

## 27. Decisão (M16.5): fidelidade do raciocínio sobre documentos e coordenação do grupo

Evidência: exportação "Resumo do livro" (O Capital, Livro I, `d9`, versão 3.2.4, gpt-oss:20b). Uma única mensagem da
pessoa ("faça um resumo desse livro") gerou **seis falas** (Morgana, Todd, Morgana, Todd, Morgana, Todd). O PDF não
está neste ambiente e não há modelo nem GPU: o diagnóstico vem da exportação (texto, registros de ferramentas, tokens)
e da leitura do código; as reproduções usam trechos sintéticos.

### 27.1 Diagnóstico
| Problema observado | Componente | Evidência | Causa | Confiança |
|---|---|---|---|---|
| Cadeia de 6 falas para um pedido; temas que ninguém pediu ("crítica à reserva de valor", "EIR ↔ concentração") | Coordenação (`coletivo.COORD`, `service.rodada`) | 6 falas = teto (`max(coletivo_seguranca 6, coletivo_falas 3)`); a 2ª fala abre um tema ausente do pedido e da 1ª fala; o COORD incentivava trocas entre agentes ("perguntar a Morgana…") sem amarrá-las ao pedido | O coordenador escolhe "foco" livre e continua a rodada enquanto "estiver desenvolvendo algo"; nada diz que, depois de atendido um pedido de tarefa, as falas extras precisam servir a ele | **Comprovada** (código + exportação). A origem exata do tema "reserva de valor" é hipótese: o `foco` não era gravado |
| Erro propagado entre agentes ("fundo de trabalho = quantidade de trabalho…" de Todd repetido por Morgana) | Histórico do grupo (`_historico_grupo`, `GRUPO`) | Mesma definição, quase com as mesmas palavras, na fala seguinte de Morgana, com a mesma citação `d9:c15` | A fala de outro agente chega como mensagem do grupo e nada diz que ela é afirmação, não fonte | **Comprovada** (exportação); o mecanismo do modelo é inferido |
| Definição apoiada no sumário | Conferência (`citacoes_sem_sustentacao`) + modelo | `d9:c15` é o sumário (início do livro; o texto citado é a lista de seções do cap. 22); nenhum aviso na exportação | A conferência é **lexical**: o sumário contém os termos da definição. Não há etapa semântica no sistema | **Comprovada** (código); o modelo não leu a seção 22.5 (registro) |
| Citações literais inventadas sem aviso (ex.: frase sobre superprodução atribuída a `d9:c1520`) | Conferência | Nenhum `sem_sustentacao` em 6 respostas; reprodução sintética: a frase inventada passa | Texto entre aspas era avaliado como palavras soltas, e as palavras comuns ("capital", "quanto") aparecem no trecho | **Comprovada** (reprodução determinística) |
| Citação real usada como enfeite (expectativa de vida 38/17 anos para "poder de compra não acompanha a produção") | Conferência | Mesma linha da tabela traz a frase e o trecho copiado | O trecho copiado na mesma linha fazia a frase passar | **Comprovada** (reprodução) |
| Resumo do livro a partir do conhecimento prévio ("p. 54‑55", "K₀", "forma D‑M‑D′ caracteriza a produção") | Modelo + instruções | 1 busca literal "o-capital" e 2 chamadas para resumir 2.700+ trechos; páginas sem id | Nada orientava resumo de documento inteiro (sumário + leitura) nem a separação explícita documento × conhecimento geral; citação só por página não é conferível | **Comprovada** quanto ao processo (registro); o conteúdo inventado é do modelo |
| Mistura de conceitos próximos (fundo de trabalho/consumo/acumulação, EIR, mais-valor) | Modelo + instruções | Fundo de trabalho definido pelo nome; "reserva de valor" tratada como sinônimo | As instruções cobriam valores e regras por parte do documento, não definições e distinções de conceitos | Provável (instruções lidas); depende do modelo |
| Cadeia causal sem sustentação por elo | Modelo + instruções | Elos "superprodução → crise → concentração" sem trecho; citações só com os termos | A instrução de estados epistêmicos era por "ponto", não por relação | Provável |
| Categórico antes, lacunas depois, sem reconhecer a mudança | Instruções + coordenação | A 5ª fala de Morgana marca "não encontrado" no que ela e Todd afirmaram antes | Nada pedia corrigir explicitamente o que foi dito antes; a fala foi provocada pelo coordenador ("reagir"), não por revisão | Provável |
| Todd termina perguntando a Morgana | Coordenação | 6ª fala = última permitida; a rodada acaba no teto | O agente não sabia que era a última fala | **Comprovada** (contador da rodada) |
| Todd mais confiante que a evidência | Persona + modelo | "opiniões firmes" na identidade; GUIDE separava personalidade de fatos, mas não o grau de certeza | Hipótese (uma conversa só) | Baixa |
| Chamada a `buscador_web` (inexistente) e busca pelo id "c1526" | Modelo | Registro | Confusão do modelo; recuperou-se sozinho | Comprovada; não corrigida (o laço já devolve o erro com orientação) |

Treinamento ou troca de modelo: **não indicados** com esta evidência. As causas comprovadas são de coordenação e de
conferência (estruturais); as prováveis dependem do modelo, mas as instruções não cobriam conceitos, relações nem a
separação de fontes.

### 27.2 O que mudou (menor solução geral)
- **Conferência de citações literais** (`agent.py`): texto entre aspas (4+ palavras) numa frase com citação é conferido
  palavra por palavra contra o trecho citado (tolera acento, pontuação, reticências e hifenização do PDF; ≥ 85% em
  sequência); se não confere, motivo "citação literal não encontrada no trecho citado" e, se a citação está noutro
  trecho lido, `sugestao`. O texto entre aspas **sai da afirmação** avaliada lexicalmente (antes, copiar o trecho ao
  lado fazia qualquer frase passar). Não é conferido: citação traduzida (palavras curtas fora do vocabulário do
  documento), citação destacada (`>`) só pela conferência literal, e aspas sobre o que já foi dito na conversa
  (`texto_da_conversa`: falas da pessoa e dos agentes, inclusive a versão anterior à revisão). Continua sendo a mesma
  revisão única; nada bloqueia.
- **Instruções gerais** (`service.SYSTEM`): documento × conhecimento geral (o que vem de fora vai sem citação e dito
  como tal; explicação ampla quando pedida, mantida a separação); resumo de documento inteiro parte do sumário e da
  leitura das partes principais; trecho que só nomeia um assunto (sumário, índice, título) localiza e não define;
  conceitos próximos: localizar a definição de cada um e dizer a diferença antes de relacioná-los; cadeia causal:
  sustentação por elo (no texto, inferido, de fora, não demonstrado); estados epistêmicos escritos no próprio texto e
  só onde não forem óbvios, sem tabela de status; corrigir explicitamente o que foi dito antes.
- **Grupo** (`coletivo.GRUPO`): fala de outro agente é afirmação dele, não fonte; conferir antes de usar como premissa.
- **Coordenação** (`coletivo.COORD`): depois de atendido um pedido de tarefa, uma fala nova precisa servir a ele
  (corrigir, discordar pela fonte, trazer parte que faltou); "foco" dentro do pedido; exemplo de foco trocado. A
  conversa entre agentes continua decidida pelo coordenador (§21: sem botão nem gatilho).
- **Última fala da rodada** (`service.rodada`): quando resta uma fala no teto, o agente é avisado de que a palavra
  volta para a pessoa (sem pergunta a outro agente). Determinístico (contador).
- **Registro da vez** (`meta.vez`): função e foco dados pela coordenação ficam na mensagem, para diagnosticar de onde
  veio um tema.
- **Persona** (`personas.GUIDE`): firmeza vale para opiniões; a certeza sobre um fato segue a evidência. Identidades
  de Morgana e Todd inalteradas.

### 27.3 Medição (determinística/simulada; sem modelo real)
| Caso (trechos sintéticos com a forma dos reais) | 3.2.4 | 3.2.5 |
|---|---|---|
| Citação literal inventada com vocabulário comum | não apontado | apontado |
| Trecho real copiado ao lado de outra afirmação | não apontado | apontado |
| Definição apoiada no sumário (termos presentes) | não apontado | **não apontado** (limite lexical) |
| Citação fiel (controle) | não apontado | não apontado |

Respostas reais do romance (M16.4, DOCX local): mesmas frases apontadas; a forma de apontar mudou em 4 casos em que
o agente pôs entre aspas a própria frase da versão anterior (vinda da revisão de 3.2.3, ausente da exportação); com a
conversa completa disponível, `texto_da_conversa` evita esse alarme (teste `test_m165`).

Impacto: prompt do agente +~590 tokens por chamada (SYSTEM +~490, GRUPO +~70, GUIDE +~30), 3–6% das chamadas
observadas (9–19 mil tokens; contexto 32.768); coordenação +~120 tokens por decisão. **Nenhuma chamada nova ao
modelo.** A conferência literal roda em Python (difflib) sobre os trechos já lidos: milissegundos. Menos falas por
rodada reduziria o total, se o coordenador seguir a regra (não medido).

### 27.4 Rejeitado (e por quê)
- **Verificador semântico por modelo** (segunda chamada conferindo cada afirmação): seria inferência extra obrigatória
  por resposta e segunda revisão (§23–24 proíbem). Experimento proposto, se a lexical não bastar: medir no PC de
  referência quantas afirmações apontadas pela pessoa a conferência atual deixa passar.
- **Lista de definições ou conceitos por obra**: regra específica de documento (princípio 3).
- **Detectar sumário por tipografia**: sem o PDF não dá para ver como o sumário foi extraído; a instrução geral cobre
  o uso, e a detecção fica para quando houver o arquivo.
- **Baixar o teto de falas ou remover conversa entre agentes**: decisão da sessão 15; o problema era a regra do
  coordenador, não o teto.
- **Conferir citações só por página** ("p. 80"): sem id não há como saber o trecho; a instrução já exige ids.

### 27.5 Limites
- O que melhora o raciocínio (instruções gerais, regra do coordenador) **só pode ser medido com o modelo real**; os
  testes provam que o sistema entrega e confere, não que o modelo compreende.
- A conferência continua lexical: definição apoiada no sumário e relação causal "citada" com trecho que tem os termos
  passam sem aviso.
- O PDF de O Capital não estava disponível: os ids do caso (c15, c1520, c1612) foram interpretados pelo texto da
  exportação, não lidos.

## 28. Decisão (M16.6): estudo de documento — leitura integral, fichamento conferido e retenção

Evidência: exportação "Resumo de O Capital" (3.2.5, gpt-oss:20b, `d1`, reprocessado). Sem PDF, modelo nem GPU neste
ambiente: diagnóstico pelo código, pela exportação e por reproduções determinísticas.

### 28.1 O que sobra para o agente depois de ler (antes da M16.6)
| Camada | O que guarda | Na resposta seguinte |
|---|---|---|
| Contexto do turno | saídas das ferramentas (até 7 mil caracteres por leitura; 24 etapas; 32.768 tokens) | **some** |
| Histórico | texto das respostas + registro do sistema com **ids** consultados (não o texto lido) | só ids |
| Grupo | até 5 resultados de ferramentas × 1.200 caracteres | parcial, recente |
| Cache de ferramentas | o resultado da **mesma** chamada por 30 min | só se repetir a chamada |
| Memória do agente (`lembrar`) | o que o agente decidir gravar, sem vínculo com trecho | não usada no caso |
| Relações (`relacoes`) | triplas extraídas sob demanda pelo modelo | não usadas no caso |
| Base documental | texto integral, seções, índice FTS | só por nova busca |
| Representação intermediária | **nenhuma** | — |
| Conhecimento prévio do modelo | sempre presente | preenche as lacunas |

### 28.2 Diagnóstico
| Problema | Evidência | Causa | Confiança |
|---|---|---|---|
| Resumo ignorou a maior parte da obra | 13 chamadas, 7 leituras + 2 buscas ≈ 50–60 trechos de ≥ 2.758 (≈ 2%) | Teto físico de um turno: ~10 leituras × 7 mil caracteres; o livro tem ~3 milhões | **Comprovada** (aritmética do código) |
| Estrutura da obra ausente | `listar_documentos {documento_id:1}` foi chamado | O sumário mostrava as **60 primeiras seções** (num livro: apresentação e prefácios) | **Comprovada** (código); o sumário real de `d1` não foi visto |
| Nada estudado sobrevive à resposta | registro: a resposta seguinte só recebe ids | Nenhuma representação intermediária; histórico sem texto lido | **Comprovada** (código) |
| Título usado como conteúdo ("Capítulo 2 O processo de troca" citado como evidência; "Os dois fatores…" é título de seção) | exportação | Modelo; a instrução existe (§23, §27) mas não basta sem o texto da seção | Provável |
| Capítulo errado ("Capítulo 2 descreve… capital constante") | exportação | Modelo atribuiu capítulo sem ver a posição; o cabeçalho mostra a seção extraída, que não foi vista aqui | Hipótese |
| Citação literal falsa (`d1:c688`) | registro: "citação literal não encontrada" | Modelo; a conferência da M16.5 **detectou** com o modelo real (primeira evidência real); por desenho só avisa | **Comprovada** |
| Conclusão de conhecimento prévio ("inevitabilidade da acumulação primitiva") e nota final falsa ("os demais argumentos são elaborados a partir da leitura") | exportação | Lacuna preenchida de memória: nada do resto da obra estava disponível | Provável |

Treino/troca de modelo: não indicados. A causa principal é estrutural: **compreender um livro inteiro não cabe num
turno, e o que um turno leu não fica disponível**. Nenhuma instrução muda isso.

### 28.3 Arquitetura mínima: estudo de documento (`conhecimento/estudo.py`)
- **Leitura integral, em segundo plano**, sob pedido (pessoa na Biblioteca › "Estudar documento", ou o agente com
  `estudar_documento` quando a pessoa quer trabalhar a fundo um documento longo). Unidades de estudo = trechos
  consecutivos da mesma parte, até 6 mil caracteres; **uma chamada por unidade**, com a parte anterior (1 frase) como
  contexto de leitura progressiva. Cada chamada toma a GPU sozinha (`gpu_lock`): conversa e estudo se revezam.
  Retomável e cancelável.
- **Ficha por unidade** (JSON): assunto; conceitos com papel (definido/desenvolvido/mencionado) e como o texto os
  explica; afirmações do autor (tese, argumento, exemplo, conclusão, dado); relações que o texto estabelece; remissões
  a outras partes. Instrução: só o texto mostrado, nada de conhecimento prévio, título/sumário não é conteúdo.
- **Conferência determinística de cada item** contra os próprios trechos: id fora da unidade = item descartado (não é
  conhecimento documental); a mesma conferência lexical/literal das respostas marca "a conferir". Só ids de itens
  conferidos contam como trecho visto ao citar.
- **Níveis acima da unidade por agregação determinística**, nunca resumo de resumo: sumário do documento inteiro com o
  assunto de cada parte; índice de conceitos na ordem do documento (onde é definido, desenvolvido, mencionado — a
  evolução de um conceito e a relação entre capítulos); fichas de uma parte.
- **Acesso pelas ferramentas existentes:** `listar_documentos(documento_id)` (documento inteiro), `secao` (fichas),
  `conceito` (índice). Sem novo orquestrador nem grafo. A saída diz que a ficha guia e não substitui a fonte.
- **Pertence ao Campanário** (base documental, compartilhada pelos agentes); conversas e memórias dos agentes nunca
  escrevem nela: interpretação dada numa resposta ou repetida por outro agente não vira conhecimento.
- **Atualização:** reprocessar ou apagar marca as fichas como `desatualizado` (histórico, nunca apagado nem usado);
  estudar de novo só refaz unidades cujo texto mudou (assinatura por unidade) ou de outra versão do estudo.
- **Sumário** (independe do estudo): sem filtro, cobre o documento inteiro por partes de topo (ou amostra espalhada
  até 80 linhas), em vez das 60 primeiras seções.

### 28.4 Custos (estimativas; o roteiro `M166_ESTUDO.bat` mede)
- Estudo: O Capital ≈ 2.758+ trechos ≈ 450–700 unidades → 450–700 chamadas de ~2,4 mil tokens de entrada (prompt
  ~450 + texto ≤ 1,9 mil) e ~0,4–0,8 mil de saída, raciocínio baixo. A 10–20 s por unidade na GPU de referência:
  **1,5–4 h, uma vez**, em segundo plano. Armazenamento ~3 KB por unidade (~2 MB por livro).
- Consulta: sumário inteiro ≤ 80 linhas (~1,5–3 mil tokens); fichas ≤ 9 mil caracteres (~2,8 mil tokens); índice de
  conceito ≤ 40 linhas. **Nenhuma chamada extra por mensagem.** Prompt do agente: +1 frase (~60 tokens); esquemas:
  +1 ferramenta e +1 parâmetro (~200 tokens).
- Resposta posterior: em vez de ~7 leituras de 7 mil caracteres para "ver o livro", 1–3 consultas às fichas e leitura
  só dos trechos a citar (redução esperada de tokens por resposta; medir).

### 28.5 Rejeitado
- **Resumo hierárquico por modelo** (capítulo a partir de fichas, livro a partir de capítulos): cada nível acumula
  distorção sem trecho que o sustente; substituído por agregação determinística.
- **Grafo de conhecimento / nova camada de memória:** o índice de conceitos por posição cobre definição, evolução e
  relação entre partes; as relações ficam nas fichas com trechos. Grafo só com necessidade demonstrada.
- **Guardar o que o agente leu numa conversa como conhecimento:** misturaria interpretação e fonte (fase 3 do pedido).
- **Estudo automático na importação:** horas de GPU sem pedido; fica sob pedido.
- **Embeddings das fichas:** dependência opcional que não está ligada no PC de referência; o índice por termo basta para
  começar.

### 28.6 Validação
- Determinística/simulada (`tests/test_m166.py`, 9): leitura integral (todas as unidades cobrem todos os trechos,
  retomável), item sem trecho descartado e item sem sustentação "a conferir", índice de conceito na ordem
  (definido → desenvolvido → mencionado) com ids, ausência no estudo não vira "ausente no documento", sumário do
  documento inteiro, reprocessamento desatualiza sem apagar, retenção entre conversas e após reinício sem chamada ao
  modelo, rotas.
- Modelo real: **não executado** (sem GPU/Ollama/PDF). Roteiro: `brainlab\M166_ESTUDO.bat --estudar capital --modelo`
  (cenários 1–8 e 10 de `viability/m166_casos.json`, exploratórios, sem gabarito) e `--atualizacao capital` (9).
- Limites que dependem do modelo: qualidade das fichas (o gpt-oss pode parafrasear mal ou usar conhecimento prévio; a
  conferência lexical só pega o que não tem vocabulário do trecho); uso espontâneo das fichas pelo agente; interpretação
  e transferência (cenários 5 e 10).

## 29. Decisão (M16.7): mecanismos de projetos de referência para leitura e retenção de documentos

Pesquisa comparativa, por código, em `docs/PESQUISA_M167_REFERENCIAS.md` (ReadAgent, RAPTOR, RAGFlow, LlamaIndex,
LightRAG, GraphRAG, HippoRAG, PaperQA2, Docling, Unstructured, Marker, Graphiti, Mem0, Open WebUI, Kotaemon,
AnythingLLM, BooookScore; Letta sem código no ramo padrão). Artigos não abertos (arxiv bloqueado neste ambiente);
nenhum outro projeto executado.

### 29.1 Causas comprovadas (determinístico, documentos reais do usuário, só local)
1. **Visão do documento inteiro incompleta.** No livro de regras em TXT (439 seções planas), a 3.2.6 mostrava 1 de
   cada 6 grupos. O assunto só aparecia quando a unidade estudada começava no 1º trecho do grupo: 74 de 582 partes.
   O ReadAgent mostra que a "memória de essência" só funciona se cobre o texto todo.
2. **Unidades de estudo em estrutura plana.** Com seções todas no mesmo nível, cada seção era "parte de topo" e
   fechava a unidade: 582 chamadas para 1.032 trechos.
3. **Ficha sem âncora literal.** A conferência das fichas era só lexical; uma paráfrase errada com o vocabulário do
   trecho passava. O RAGFlow exige `evidence.quote` literal e o localiza no trecho.
4. **Fichas fora da busca principal.** O estudo só era alcançado por `listar_documentos(secao|conceito)`. O RAPTOR
   (collapsed tree) e o LlamaIndex (DocumentSummaryIndex) põem o nível de síntese na mesma busca que os trechos.

### 29.2 Mudanças
- `tools._mapa`:
  - o nível de agrupamento é o mais raso com pelo menos 5 grupos;
  - acima de 80 linhas, grupos consecutivos dividem a linha (nada omitido; nomes e assuntos dentro de um orçamento de
    cerca de 14 mil caracteres);
  - o assunto de cada linha junta todas as unidades que cruzam o intervalo (`Estudo.faixas`, `_assuntos_entre`);
  - o mesmo vale para a lista de até 60 seções.
- `Estudo.unidades`:
  - o topo só fecha sozinho quando há hierarquia (`" > "` nos caminhos);
  - seção com pelo menos `SECAO_PROPRIA` (800) caracteres abre a própria unidade; as pequenas se juntam;
  - o nome da unidade cobre as seções que ela contém (o filtro `secao` as encontra).
  - Consequência: no TXT real, de 582 para 436 chamadas. Unidades de documentos planos já estudados mudam de fronteira
    e ficam "desatualizadas" no próximo estudo (refeitas, nada apagado).
- `Estudo._conferir`:
  - campo `evidencia` (até 12 palavras copiadas), localizado com `agent._literal_confere`;
  - achado em outro trecho da mesma unidade, o id é corrigido;
  - não achado: "a conferir", sem guardar a evidência (modo `soft` do RAGFlow);
  - sem evidência, vale a conferência lexical (fichas da 3.2.6 seguem válidas; `ESTUDO_VERSAO` não mudou);
  - a ficha mostra «evidência».
- `estudo_busca` (FTS5):
  - uma linha por item de ficha, com os trechos liberados só dos itens conferidos;
  - reindexação automática das fichas antigas;
  - sai ao desatualizar.
  - `buscar_documentos` acrescenta até 4 linhas "Do estudo do documento" (fora do modo literal); conceito sem nome
    exato mostra registros próximos.
- Roteiro:
  - `m166_casos.json` ganhou `1b_estrutura`, `11_fonte_e_externo` e `12_precisao_citacoes`;
  - novo `m167_casos_genericos.json` (`--casos`, `--documento`) para um segundo documento;
  - cada turno registra `embedding_coverage`.

### 29.3 Custos
- **Consultas:** nenhuma chamada nova ao modelo.
- **Busca:** com documento estudado, até cerca de 4 linhas de ficha (≈ 150–300 tokens).
- **Mapa:** o sumário sem filtro de um documento grande passa de ~1,8 mil para até ~4 mil tokens, e só quando pedido.
- **Estudo:** até 12 palavras de evidência por conceito ou afirmação, cerca de +200 a +400 tokens de saída por parte
  (estimativa). Em documentos planos, menos partes (−25% no TXT real).
- **Sem dependências novas.**

### 29.4 Rejeitado (motivos na pesquisa, §5)
- Resumo hierárquico por modelo (RAPTOR, RAGFlow tree, GraphRAG), antes de o cenário 1 real mostrar necessidade.
- Grafo de entidades por trecho (LightRAG, GraphRAG, HippoRAG): milhares de chamadas.
- Reranker e evidência por trecho na pergunta (PaperQA2).
- Palavras-chave por modelo (LightRAG): uma chamada extra por pergunta.
- Memória reescrita pelo modelo a partir da conversa (Mem0).
- Documento inteiro no contexto (Open WebUI full context).
- Verificador semântico por modelo (§27).

### 29.5 Validação
- **Determinística/simulada:** `brainlab/tests/test_m167.py` (8 testes) e medição antes/depois em documentos reais
  (pesquisa, §6).
- **Suítes:** núcleo 333 passaram e 1 pulado; produto com as mesmas 25 falhas antigas.
- **Com modelo real:** não executado (sem GPU, Ollama nem PDF): `brainlab\M166_ESTUDO.bat`.


## 30. Decisão (M16.8): bateria geral de conhecimento e caminho de títulos em todos os formatos

Relatório completo em `docs/M168_RELATORIO.md`. **Resultado PARCIAL**: sem execução com o modelo real nesta sessão.

### 30.1 Bateria
- Congelada em `brainlab/viability/m168/` **antes** de qualquer correção (commit 1185efa; hashes em `hashes.txt`).
- Conteúdo:
  - documentos sintéticos e inéditos de vários domínios e formatos;
  - cenários com objetivo, material, esperado e critérios objetivos (`contem`, `cita_documento`,
    `consultou_documentos`) e itens `humano` para a interpretação;
  - conjuntos `dev`, `val` e `final`; o `final` nunca orienta a implementação.
- Coordenação e rotinas usam o código do núcleo (`Coordenador.proximo`, `rotinas.detectar`) com 12 sementes,
  incluindo 7 e 11 da S15.
- O executor (`viability/m168_bateria.py`) roda sempre num Campanário novo em pasta temporária.
- A semente é um atributo opcional dos backends, usado só pela validação.

### 30.2 Causa comprovada e correção
- **Causa:** fora do PDF, a seção de um trecho era só o último título. Num documento com título e subseções, o trecho
  que responde não tinha o assunto do documento nem a seção-mãe no índice. Medição determinística, sem embeddings:
  o trecho correto ficava fora do top-6 quando um relato de outro documento usava as palavras da pergunta.
- **Correção:**
  - `_split_markdown` (Markdown, TXT, HTML, EPUB, JSON) e `_docx` empilham títulos por nível com o mesmo `_empilha` do
    PDF;
  - título só pela sintaxe CommonMark;
  - `TRECHOS_VERSAO = 3` (reprocessar atualiza documentos antigos).
- **Resultado:** top-6 de 24/25 para 25/25; o caso corrigido chegou só à posição 6.
- **Limite que fica:** sem embeddings, um texto com as palavras exatas da pergunta ainda vence; está medido em teste.

### 30.3 Coordenador
- O esquema pedia `"<id do agente ou null>"` entre aspas. Na S15 o modelo devolveu a string `"null"` e `"Pessoa"`.
- **Correção:** agora o prompt diz que "proximo" é o id de um agente ou `null` sem aspas, e que a pessoa nunca é opção.
- O mapeamento de segurança não mudou.
- A saída estruturada do Ollama (`format` com `enum`) é a próxima alternativa se o ruído persistir. Ainda não foi
  adotada: a interação com o raciocínio do gpt-oss e com o backend OpenAI não foi verificada.

### 30.4 Regras que ficam
- Antes de culpar o modelo numa falha de documento, rode `m168_bateria.py --componentes`: ingestão e recuperação com a
  pergunta crua.
- Uma correção vem de formato, estrutura ou motor, nunca de cenário.
- Se um achado vier do conjunto final, registre que ele deixou de ser independente naquele aspecto.

## 31. Decisão (M16.9): estrutura fiel de documentos técnicos e proveniência em conversas longas

Relatório em `docs/M169_RELATORIO.md`. **Resultado PARCIAL:** sem inferência real nesta sessão (o build do
llama.cpp foi recusado pelo controle de permissões, e o contêiner não tem Ollama). Tudo abaixo é determinístico.

### 31.1 Bateria
`brainlab/viability/m169/`:
- `dev`: congelado antes das correções;
- `indep`: criado depois da 1ª iteração;
- `indep2`: criado depois da 2ª iteração.

São 7 conversas longas (109 turnos) com Morgana e Todd e 62 frases de recuperação conferidas no texto. Executor:
`viability/m169_bateria.py` (`--componentes` determinístico; `--conversas` com modelo real). Lançador:
`brainlab/M169_BATERIA.bat`.

### 31.2 Correções (causas comprovadas por medição)
- **Títulos sublinhados** (reStructuredText e Setext):
  - `titulos_marcados` reconhece os dois;
  - níveis do RST pela ordem de aparição do estilo;
  - `.rst` aceito na Biblioteca;
  - `.txt` com sintaxe RST é lido como RST.
- **Código não é estrutura:**
  - ATX só na coluna 0;
  - blocos cercados ignorados;
  - `<pre>` do HTML e do EPUB sai cercado;
  - `#include` não desliga os títulos tipográficos.
- **PDF** (`LEITURA_PDF = 4`):
  - tabelas intercaladas pela posição vertical;
  - subtítulo em negrito do tamanho do corpo;
  - tolerância de −0,05 no limiar;
  - moldura (linha repetida em pelo menos 30% das páginas, dígitos ignorados) removida.
- **Seções minúsculas:** a junção da M16.4 continua (protege a busca). Os títulos absorvidos vão para
  `chunk_secoes`, e `outline`, o sumário e o filtro `secao` os mostram apontando para o trecho
  (`TRECHOS_VERSAO = 4`).
- **Conversa longa:**
  - o bloco do resumo traz um registro do sistema com os trechos consultados na parte resumida
    (`fontes_da_parte_resumida`);
  - o `SUMMARY_PROMPT` preserva `[dN:cM]`, quem afirmou o quê e as correções;
  - `_fit` encurta, mas mantém os ids para releitura.
- **Tabela longa:** o aviso de linhas omitidas aponta `abrir_tabela` + `executar_codigo`.
- **Idioma:** a descrição da busca orienta usar os termos e o idioma do documento. A busca lexical não traduz; os
  embeddings opcionais resolvem.

### 31.3 Não alterado de propósito
- Limiares de compactação e `CHARS_PER_TOKEN`. O estimador sobra cerca de 34% para o português (o200k real), e a
  reserva ignora cerca de 6 mil tokens de esquemas. Mudar isso troca histórico por leitura e precisa de medição com
  o modelo real.
- `BLOCO_MINIMO`.

### 31.4 Regras que ficam
- Um conjunto independente que orienta uma correção deixa de ser independente naquele aspecto. Meça de novo com
  documentos criados depois (aqui, `indep2`).
- O que o agente **vê** (sumário, trecho, aviso) é parte da extração: meça `titulos_no_sumario`, não só o rótulo do
  trecho.

## 32. Decisão (M16.10): auditoria das conversas reais da M16.9 — coordenação, proveniência por resposta e estrutura fiel

Relatório: `docs/M1610_RELATORIO.md`. Base: os 109 turnos reais da M16.9 (gpt-oss:20b, Ollama, contexto 32768),
lidos inteiros e conferidos com os documentos abertos. Resultado: 52 corretos, 21 parciais, 33 errados, 3 sem
resposta.

### 32.1 Diagnóstico
- **A falha dominante não é de recuperação.** 26 dos 33 erros aconteceram sem nenhuma consulta no turno: o agente
  respondeu a partir de respostas anteriores (próprias ou do outro agente), do resumo ou da memória do modelo.
  Com consulta, o acerto foi de 65%; sem consulta, de 33%.
- **No código havia uma assimetria:** uma resposta sem ferramenta não levava registro de fontes, mesmo citando ids.
  Para o modelo, ela parecia tão fundamentada quanto uma resposta lida, e o erro ecoava como "o documento diz".
- **A coordenação podia deixar uma pergunta direta sem nenhuma resposta** (3 turnos). A resposta aparecia no turno
  seguinte, misturada com a nova pergunta.
- **Em banco novo, a iniciativa dos agentes de exemplo ficava empatada em 50,** porque o `UPDATE` rodava antes da
  semente. Não havia quem respondesse por padrão, e Todd abriu metade dos turnos.

### 32.2 Decisões
- **Mensagem nova da pessoa sempre tem resposta.** Revisa a M16.3 ("na dúvida, ninguém"). A coordenação continua
  decidindo se mais alguém fala; para a primeira fala, um `null` vira a de quem tem mais iniciativa (determinístico,
  pelo cadastro). `pessoa_sem_resposta` continua existindo, mas a rodada usa `pessoa_aguarda`.
- **Iniciativa dos exemplos gravada na criação:** Morgana 60 (responde por padrão) e Todd 35 ("reservado": entra
  quando chamado ou com algo importante). Bancos existentes não mudam.
- **Registro de fontes por resposta:** ids citados que a própria resposta não leu entram como "citou sem reler nesta
  resposta (de leituras anteriores ou de memória…)". Uma resposta sem consulta passa a ser marcada quando cita algo.
  Determinístico, a partir da meta gravada.
- **Na regra de documentos do `SYSTEM`, uma frase:** respostas anteriores (próprias, de outro agente ou do resumo)
  não são fonte; pergunta nova sobre o documento pede releitura (reler é imediato pelo cache).
  - Não há portão nem obrigação de consulta (princípios 4 e 8);
  - o efeito depende do modelo e **não foi medido**.
- **Estrutura:**
  - a pilha de títulos guarda todos os níveis; a exibição omite o meio só acima de 8 níveis, mantendo a raiz;
  - as seções juntadas guardam a posição real, com `ord` negativo antes da dona, e ficam só no pedaço que contém o
    título;
  - o título que é prefixo do caminho da dona continua como entrada do sumário;
  - o sumário informa "começa no fim do trecho; continua em dN:cM";
  - alvos de link do RST são marcação;
  - um pedaço não fecha só com o título;
  - `TRECHOS_VERSAO = 5`, `LEITURA_TXT = 3`.
- **`abrir_tabela`:**
  - tipa colunas em que todos os valores são números simples (sem separador de milhar nem zero à esquerda);
  - mostra os valores das colunas de poucas categorias da tabela inteira, por exemplo uma nota "cancelada". Nada é
    filtrado nem decidido pela ferramenta.
- **Avaliador da bateria:**
  - normalização tipográfica (hífens, separador de milhar, espaço antes de % e h);
  - ids sem colchetes contam como citação.
  - Os gabaritos não mudam. A reavaliação das respostas gravadas vai para arquivo novo (`m169_reavaliar.py`).
- **Métricas novas de estrutura na bateria:**
  - títulos no `outline`, incluindo os juntados;
  - títulos falsos no `outline`;
  - inversões de ordem;
  - caminhos completos, com gabarito `caminhos`.

### 32.3 Não alterado de propósito
- **Verificação semântica de citação:** citação de fonte externa inventada e seção fabricada com conclusão certa
  continuam sem verificador. Seria uma segunda revisão (§27).
- **Prompt do resumo da conversa:** registrou afirmações inventadas como fatos, mas não há medição que separe esse
  efeito da falta de releitura.
- **Gabaritos e cenários dos conjuntos existentes,** incluindo o falso negativo "presença" (ata T10) e a ordem do
  gabarito do manual da cooperativa.

### 32.4 Regras que ficam
- Antes de mudar prompt ou modelo, conte os turnos **sem consulta**: é a primeira medida de fundamentação em
  conversa longa.
- Placar automático não é veredito: há falsos negativos (grafia) e falsos positivos (valor genérico que casa com o
  gabarito). A auditoria lê o turno com o documento aberto.
- `indep3` mede a M16.10. Ele já orientou uma correção de estrutura (título ancestral). Uma nova correção orientada
  pelas conversas dele exige um `indep4`.

### 32.5 Rodada real pós-correção (3.2.10) e 3.2.11
Relatório: `docs/M1610_RELATORIO.md` §12.

**Rodada real com o código 3.2.10:**
- Confirmou B: nenhuma pergunta sem resposta.
- Confirmou o sumário por capítulos.
- Desmentiu C: com iniciativa 60/35, a coordenação ainda escolheu Todd para abrir 40 de 56 turnos em grupo. O rótulo
  "reservado" sozinho não bastou.
- Não mostrou efeito da frase de releitura (A): os turnos sem consulta subiram de 29 para 34 nos mesmos 56.

**Decisões da 3.2.11:**
- **Coordenação:**
  - a instrução diz que quem responde primeiro a uma mensagem nova, não dirigida a ninguém, é o de maior iniciativa;
  - "reservado" não abre a resposta;
  - a lista vai em ordem de iniciativa;
  - a escolha continua do modelo. Não há regra por nome nem escolha fixa, porque a chamada pelo nome é decidida pelo
    próprio coordenador.
- **`executar_codigo`:** a descrição diz que os arquivos da biblioteca não ficam no sandbox e que a tabela vem por
  `abrir_tabela`.
- **Bateria:** grava `meta.vez` por fala, para que as falas extras (D) sejam diagnosticadas com evidência e não por
  hipótese.

**Não decidido (cabe à pessoa):** como tratar a resposta sem consulta em conversa longa. Obrigar leitura ou
reescrever a resposta sem consulta mexe nos princípios 4 e 8.

**Independência dos conjuntos:**
- o indep3 contribuiu com evidência para a 3.2.11; uma medida limpa exige um `indep4`;
- indep e indep2 também orientaram as correções.

## 33. Auditoria (M16.12): causa-raiz e proposta de reestruturação — PROPOSTA, não adotada
Documentos: `docs/M1612/` (diagnóstico, auditoria, pesquisa, opções, mapa de reutilização, arquitetura proposta,
plano de migração). Nenhum código foi alterado. As decisões das seções 1–32 continuam valendo até aprovação.

### 33.1 Diagnóstico
- A maior fonte de erro real é **responder sem consultar**: 26 dos 33 erros da M16.9; todos os erros do indep3.
  As correções da 3.2.10 reduziram os erros de 19 para 12, mas os turnos sem consulta subiram de 29 para 34.
- Extração e recuperação estão boas nos conjuntos medidos (20/20, 10/10).
- Causa-raiz:
  - o sistema delega ao modelo de 20B toda decisão de procedimento (consultar, estudar, lembrar, quem fala),
    num laço com cerca de 10 mil tokens fixos e 26 ferramentas;
  - cada falha foi corrigida com mais instrução ao mesmo mecanismo.
- Ferramentas cognitivas, de memória e `estudar_documento`: **zero** chamadas em 179 turnos reais.
- `num_ctx` 32k numa GPU de 16 GB nunca foi medido.
- O servidor monta dez roteadores legados, e a interface oficial usa só a voz e `/api/app`.
- A versão 3.2.12 (M16.11) **não existe no repositório**.

### 33.2 Proposta (opção E, híbrida)
- Motor de turno v2, ao lado do atual (chave `motor`), com:
  - evidência antecipada pela busca híbrida (escore numérico, sem inferência extra);
  - prompt e ferramentas mínimos por rota;
  - verificação preservada;
  - registro pós-turno.
- Conversa coletiva por configuração: respondente padrão; a classificação estruturada **substitui** o coordenador
  por fala; debate só sob pedido.
- Memória e resumo escritos pelo sistema, em estrutura, com "a confirmar".
- Cognição reduzida ao que tem processo: estudo, plano executado pelo motor e decisão.
- Legado fora da montagem no fim.

### 33.3 Pontos que exigem decisão da pessoa
1. Revisar o princípio 2 ("um único laço"): o laço continua sendo a geração, mas a busca deixa de depender da
   iniciativa do modelo.
2. Congelar capacidades novas durante a migração.
3. Medição E0 no PC de referência antes de qualquer código, incluindo o `num_ctx`.
4. Criar o `indep4` (o `indep3` já orientou correção).
5. Opcional: comparar um segundo modelo local no mesmo conjunto.

## 34. Decisão (M17): Campanário V4 — o sistema conduz o procedimento, o modelo cuida do conteúdo

**Contexto:**
- A auditoria do §33 mostrou que a maior fonte de erro era o turno sem consulta.
- A missão M17 (`docs/m17/M17_MISSAO.md`) pediu a reconstrução integral, com a opção E da M16.12.

**Decisão:**
- Motor de turno V4 em `campanario_nucleo/v4/`, ao lado do v3 (`Settings.motor`).
- Decisões D1–D10, com evidência, em `docs/m17/M17_DECISOES.md`. Duas revisam regras anteriores por pedido
  explícito da missão:
  - **D4:** uma compreensão estruturada por mensagem, que revisa "sem inferência extra obrigatória". Ela substitui a
    chamada de coordenação que o v3 fazia **por fala**.
  - **D8:** modo neutro sem habitantes, que revisa a sessão 14. "Todos silenciados" continua sem resposta.

**Regras novas:**
- **Busca:** a mensagem original da pessoa sempre entra na busca. A sondagem é sobreposição de termos, nunca lista de
  palavras.
- **Correção:** a verificação acrescenta números sem origem e resposta documental sem citação. Continua com uma
  correção no máximo, e sem portão.
- **Memória extraída:** autor `extraido`, não confirmada, fora do prompt até a pessoa confirmar.
- **Planos:** etapa concluída pelo sistema exige conferência sem problemas graves.
- **Migração:** aditiva. O backup nunca sobrescreve; a restauração preserva a pasta atual.

**Situação:**
- Implementado e verificado em testes determinísticos e simulados, inclusive no navegador.
- **Qualidade com modelo real não medida.** Versão 4.0.0-rc1. Ver `docs/m17/M17_RELATORIO_FINAL.md`.

## 35. Decisão (M16.11): aprendizado entre conversas — experiência vira procedimento reutilizável

**Diagnóstico (dados reais do núcleo, 15/12/2026, consulta só de leitura):**
- 25 conversas e 13 memórias: **0** procedimentos, **0** fatos, **0** experiências. Só 5 memórias `importado` da
  pessoa e reflexões de persona.
- As conversas 102 e 119 tinham pedidos de ficha de RPG com instruções da pessoa; nada foi aprendido. A reflexão do
  Todd guardou "Prefiro atributos focados em combate…" como gosto dele (o pedido da pessoa virou persona).
- Causa: no V4 a única escrita automática era a extração pós-turno de dados PESSOAIS (autor `extraido`, fora do prompt
  até confirmação). `aprender`/`lembrar` dependiam de o modelo chamar a ferramenta (`aprender` nem era oferecida em
  nenhuma estratégia do V4). E quando o modelo chamava `lembrar(tipo=procedimento)`, o registro era GLOBAL e sem dono:
  entrava por busca em qualquer pedido parecido, de qualquer perfil (medido na r7: "Sistema:" num e-mail, num texto
  de livro e na ficha de outra pessoa). Havia recuperação de histórico, não aprendizado.

**Arquitetura (sem banco novo, sem agente novo, sem mudar a compreensão):** `v4/aprendizado.py` + `prompts/aprendizado.md`.
- Procedural: `memories.kind='procedimento'` com `dados.aprendido` — uma linha por ATIVIDADE ("criar ficha de
  personagem"), itens com dono (perfil), tipo (passo, estrutura, critério, erro, preferência, regra, conceito), alcance
  (geral | sistema X | projeto), natureza (instrução | correção), origens (conversa, mensagem, citação literal, data),
  estado (ativo | substituído | revogado), versão e histórico. Episódica: mensagens + `v4_estado` + `dados.episodios`
  (conversas em que a atividade aconteceu, exceções e correções de cada uma). Semântica: `usuario`/`fato` + itens
  regra/conceito. O texto indexado da linha só leva nome, sinônimos e sistemas (nunca os itens).
- **Reconhecimento (antes da resposta, rápido, temperatura 0):** pré-seleção por similaridade bge-m3 ≥ 0,40 (ou termos;
  sem embeddings e com até 3 atividades, todas) e UMA pergunta focada por candidata (no máximo 2): "o resultado que o
  pedido quer é exatamente o desta atividade?". Sem nada aprendido: zero chamadas e prompt igual ao de antes.
- **Bloco no prompt:** só procedimentos confirmados; até 2 procedimentos, 28 itens, ~5 200 caracteres; regras de um
  sistema só quando o pedido cita o sistema, senão só o nome ("não valem para outros sistemas"). Rotina não recebe.
  Com o aprendizado ligado, `context_block` não traz procedimentos (os antigos seguem acessíveis por `recordar`).
- **Captura (depois da resposta, rápido):** a MESMA chamada da extração de memórias devolve aprendizados (primeiro) e
  memórias. Item sem citação literal da mensagem da pessoa é descartado (pontuação, acento, caixa e hífen não contam);
  o nome de sistema só vale se a pessoa o escreveu na conversa.
- **Revisão (depois da resposta, ESPECIALISTA, temperatura 0, uma decisão por chamada):** portão por mensagem ("ensina
  ou só pede?"); por item: tipo (sempre | só agora | o que fazer agora) e "regra ou pedido" (pedido se qualquer das
  duas disser); comparação com os itens guardados e os anteriores da mesma mensagem ("mesmo ponto que" + repete |
  muda, ids reais em enum); se muda, o item guardado é reescrito inteiro SEM a mensagem da pessoa (com ela o modelo
  começava a fazer a ficha), e um segundo item do mesmo ponto é procurado (o 4b grava item composto e partes). Atividade
  nova recebe nome geral por uma pergunta própria.
- **Consolidação determinística:** repetido reforça (origem nova = recorrente); correção substitui com histórico e
  versão; exceção fica só no episódio (nunca cria atividade); pedido não é gravado; projeto só no projeto; perfil só
  no perfil, exceto regra/conceito de sistema (rotulada "informado por outra pessoa").
- Revisão pela pessoa: Sobre você › Aprendido com você (`GET /api/aprendizado`, `PUT
  /api/aprendizado/{pid}/itens/{iid}`), API 20. Morgana e Todd recebem o mesmo bloco.

**Medições que decidiram o desenho (modelo real, 15–16/12):**
- Similaridade bge-m3 pedido × nome: "personagem para meu livro de fantasia" 0,73–0,77 contra 0,61–0,64 de fichas
  reais → limiar sozinho não separa. Escolha da atividade dentro da compreensão (enum): 11/15. Pergunta focada: 15/15;
  com "outro tipo de resultado (parágrafo, conto, e-mail) não é a atividade" no prompt: 21/21 (4b e 9b, temp. 0).
- Saída estruturada sem "Responda só com o objeto JSON." no prompt: o 4b emitiu só espaços até o teto em ~1 de 4
  chamadas curtas; com a frase, 0 de 72. O Ollama devolve as chaves em ordem alfabética: campos "pense antes"
  precisam de prefixo (`a_`, `b_`) para virem antes da decisão.
- Revisão com o 4b: tudo numa chamada 16/24; "regra ou pedido" 10–11/15 mesmo com temperatura 0; "ensina ou só pede"
  3–4/14 (escolhia o oposto da própria descrição). Com o 9b: mensagem 13/14 (erro no sentido seguro), tipo 13/15,
  pedido 14/15 (juntas, 15/15). Comparação 21/21 e reescrita 12/12 (4b). Nome geral 4/4 (9b).
- Bateria real `viability/aprendizado_real.py` (r1–r9 em `docs/validacao/aprendizado_2026121*_r*`): cada rodada
  orientou a correção seguinte (r1 pedido gravado como regra; r2 teto de 200 tokens; r3 correção "pN.M: … → …"; r4
  revisão em lote instável; r5 exceção virou regra, citação com vírgula; r6 pedidos substituindo regras; r7
  procedimento global da ferramenta; r8 nome "refazer ficha de ocultista" e citação "Paran-ormal"). Por ter orientado
  correções, a bateria NÃO mede generalização: precisa de casos novos escritos por outra pessoa.
- r9 (código final): estado do conhecimento correto do início ao fim (5 itens de A; correção 3→2 ganchos com
  histórico; "só nesta ficha pode pular a tabela" só no episódio; nenhum pedido gravado; e-mail com 2 itens; livro de
  fantasia recusado; perfil Ana sem itens de Neves). Respostas: controle B0 sem nenhuma marca; B1 (rota de conversa)
  perguntou detalhes e anunciou "Sistema: D&D 5e" e três ganchos; B2 (sem sistema) gerou arquivo com linha
  Sistema, tabela e 3 ganchos, mas inventou o sistema "Campanario"; D1 (Pathfinder, depois da correção) arquivo com
  tabela e 2 ganchos, sem a linha Sistema; Todd (Call of Cthulhu) com linha Sistema, tabela e 2 ganchos; e-mails
  com outras palavras assinados e ≤ 120 palavras (2/2).

**Revisões de regras anteriores:**
- "Extraído = a confirmar" continua para dados PESSOAIS. Itens aprendidos entram no prompt sem confirmação, porque são
  instruções da própria pessoa sobre como fazer uma tarefa, com citação literal, e ficam revisáveis.
- "Fato/procedimento globais" (sessão 12): com o aprendizado ligado, procedimento não entra mais no prompt pelo bloco
  de memória; o conhecimento procedural da pessoa tem dono.
- A revisão do aprendizado usa o especialista (extração estruturada) depois da resposta, sob a trava dele: uma
  conversa seguinte espera alguns segundos se a pessoa ensinou algo (medido: 2,5–6 s de revisão por turno que ensina).
- A reflexão dos agentes não guarda como gosto deles o que a pessoa pediu numa tarefa.

## 36. Decisão (M17): Cérebro Executor — um executor central com sete capacidades, autorização por operação e tarefas persistentes

**Diagnóstico (antes, 16/12/2026):**
- O V4 tinha só ferramentas de leitura e escrita nos dados do próprio app (`salvar_arquivo`, `executar_codigo` no
  sandbox, `lembrar`), além do executor de PLANOS COGNITIVOS (`v4/planos.py`: etapas em texto, executadas como turnos).
- Não havia ação sobre o computador da pessoa: arquivos fora do app, processos, programas, mídia.
- Não havia aprovação por operação, nem tarefa que sobrevivesse a um reinício. "tarefa = executar uma ação" existia
  na compreensão sem ter o que executar.

**Arquitetura (`brainlab/campanario_nucleo/executor/`; detalhes de uso em `docs/EXECUTOR_M17.md`):**
- **Um executor, não sete agentes.**
  - `registro.py` é o catálogo de operações `capacidade.acao`. Cada uma tem nível, idempotência, efeito e risco
    declarados e devolve `resultado(ok, resumo, verificado, verificacao)`.
  - `nucleo.Executor.operar` faz a autorização, o registro de eventos e a conferência.
  - As capacidades são módulos de operações: arquivos, código, computador, web, dados, mídia. A sétima, tarefas, é o
    próprio executor.
- **Integração pelo laço único:** sete ferramentas com `acao` (padrão das cognitivas) no `Toolbox`, oferecidas pelas
  estratégias da compreensão:
  - `tarefa`: todas;
  - `dados`: dados e arquivos;
  - `atualidade`: dossie_web e midia.
  - A rota de conversa NÃO ganhou ferramentas: o teste que a mantém pequena continua valendo. Em vez disso,
    `prompts/compreensao.md` diz que comando ao computador ou à mídia, mesmo curto ("pausa"), é `tarefa`.
  - Morgana, Todd e qualquer habitante recebem as mesmas ferramentas.
- **Tarefas ≠ planos cognitivos.** O plano cognitivo é texto aprovado pela pessoa e executado como turnos. A tarefa do
  executor é uma lista de operações tipadas, com argumentos, dependências, nível e idempotência por etapa, e roda numa
  thread. Uma etapa pode ser `instrucao`: um turno normal do V4 (`origem="execucao"`, gravado como do sistema), para o
  que depende do resultado anterior. Tabelas `exec_tarefas`, `exec_etapas`, `exec_eventos`, `exec_estado` e
  `exec_aprovacoes`, aditivas no mesmo SQLite.
- **Autorização centralizada:**
  - Níveis 0 a 4. O nível depende do alvo: o caminho resolvido (pastas permitidas, dados do Campanário protegidos), a
    consequência declarada do clique, a janela de outro programa.
  - Acima de `executor_nivel_livre` (2), cria um pedido. Só a pessoa decide (interface ou API), nunca o modelo.
  - A decisão vale uma vez, para a mesma operação com os mesmos argumentos (hash), e expira (nível 3 em 60 min,
    nível 4 em 10 min).
  - Numa tarefa, a etapa espera a aprovação e a tarefa retoma sozinha depois dela.
- **Conferência obrigatória:**
  - toda operação relê o efeito: disco, hash, código de saída, janela, valor do campo, volume, sessão de mídia;
  - o que não pode ser conferido volta como "NÃO CONFERIDO" no texto da ferramenta;
  - a tarefa só fica `concluida` com todas as etapas conferidas, senão `concluida_com_ressalvas`.
- **Reinício:** `Executor.recuperar` na criação.
  - `em_execucao` vira `interrompida`.
  - A etapa que estava rodando volta a `pendente` se for idempotente; senão, fica `incerta` e só é refeita com
    `refazer_incertas`.
- **Windows sem dependências novas** (medido nesta máquina): uma PowerShell 5.1 persistente (`win_helper.ps1`) cuida
  de:
  - sessões de mídia (SMTC) por WinRT;
  - áudio pelo Core Audio (`audio.cs`, compilado pelo Add-Type);
  - UI Automation do .NET;
  - menu Iniciar (`Get-StartApps`).
  - Janelas e teclado ficam em pywin32/ctypes (`win.py`).
  - Nada de comtypes, pycaw, pywinauto, playwright ou yt-dlp.
- **Mídia** (§5 do documento):
  - Spotify por `spotify:search` + UI Automation + confirmação na sessão;
  - YouTube pela página pública de resultados + navegador + sessão;
  - lives pela página do canal (Twitch `isLiveBroadcast`, YouTube `isLiveNow`), com identidade pelo nome exibido.
  - Sem API paga e sem credencial.
- **Internet:** abrir um endereço no navegador da pessoa, a pedido dela, é nível 2 e não é "a internet do
  Campanário". Buscar páginas (YouTube, lives, dossiê) exige a internet da conversa ligada. Sem ela, o executor abre
  a busca e diz que não conferiu.

**Achados do uso real nesta máquina (16/12, `viability/executor_real.py`), cada um com a correção no produto:**
1. **Digitação em documento da pessoa:** o Bloco de Notas do Windows 11 reabre as abas da sessão. O teste digitou
   numa aba de um documento da pessoa (nada foi salvo em disco).
   - Desfeito: conferi que a aba, sem o trecho do teste, era idêntica ao disco; fechei sem salvar e reabri o arquivo.
     A sessão do Notepad ficou sem nenhum resto do teste.
   - Correção: `digitar`, `teclas` e `clicar` em janela de outro programa passam a nível 3, com o título da janela
     no pedido. Novo `computador.abrir_arquivo`: arquivo próprio, janela registrada como própria, nível 2.
     `abrir_programa` avisa as abas reabertas.
2. **ALT solto no foco:** o `focar` usava um ALT solto, que ativa as teclas de acesso do menu. No Notepad, as letras
   viraram atalhos ("Teste do Campanario" → "do aaaaanario"); no Opera, o Ctrl+W foi para o menu. Correção: F24.
3. **Notepad WinUI:** ignora Ctrl+S sem o código de varredura e perde letras no modo Unicode. Correção: tecla real
   com código de varredura e Shift com pausa; Unicode só para o que não existe no layout.
4. **Busca anterior no Spotify:** a página da busca anterior continuava na tela e tocou a música errada. Correção:
   esperar a grade mudar e ter relação com a busca; sem relação, nada é tocado.
5. **"Repetir uma faixa" ligado:** é preferência da pessoa, e com ele "próxima" recomeça a mesma música. Correção:
   detectar, explicar e oferecer `repetir` (sem mudar sozinho). O botão tem três estados (Off, Indeterminate, On):
   "desligado" é Off.
6. **Identidade do canal:** `@cellbit` no YouTube é de outra pessoa. Correção: a identidade vem do nome exibido;
   nome ilegível = não confirmado.
7. **Fechar a aba do vídeo:** o título da aba do YouTube muda sozinho (contador "(2)"). Correção: conferir pelo
   título da mídia contido na janela, não por igualdade.
8. **Formato dos arquivos:** os arquivos do executor usavam o formato errado para a conversa (`size`). Correção: o
   formato de `salvar_arquivo`, só para arquivos direto na pasta de trabalho.

9. **Ação dita e não feita:** com o modelo real, o 9b às vezes respondeu "Pausado!" sem chamar ferramenta. Ele
   escrevia a chamada como texto ("(midia {"acao": ...})"), copiando o formato do registro do histórico. Correções
   estruturais, sem palavras-chave:
   - `verificacao.acoes`: estratégia `tarefa` sem nenhuma ferramenta chamada, ou com chamada/resultado de
     ferramenta escrito no texto, entra na correção única;
   - `sem_rastros` tira esses trechos do texto;
   - se, depois da correção, ainda não houve ferramenta, a resposta leva `AVISO_SEM_ACAO` ("nada foi feito no
     computador");
   - o registro do histórico descreve o executor em palavras, sem JSON.
10. **Live aberta sem pedido:** `midia.live` abria a live quando a pessoa só perguntava se o criador estava ao vivo.
    Agora o padrão é `abrir=false`. Uma plataforma desconhecida ("twitch|youtube") vale como as duas.
11. **Mídia errada:** com duas mídias tocando, o modelo manda `servico=youtube`. Agora esse valor também escolhe a
    sessão.

**Resultados com modelo real** (16/12, Ollama: compreensão no `qwen3:4b-instruct`, respostas no `qwen3.5:9b`;
`docs/validacao/executor_20261216_*`):
- **Operações sem modelo, na máquina real** (`_1035`, 14/14):
  - arquivos criados e editados, conferidos byte a byte;
  - script com erro diagnosticado;
  - perfil de planilha;
  - bloqueio sem aprovação (comando livre nível 3, exclusão nível 4);
  - Notepad: aviso de abas reabertas, digitação bloqueada e caminho seguro (arquivo próprio, digitar, Ctrl+S, texto
    no disco idêntico);
  - volume definido, aumentado e restaurado;
  - Spotify: tocar, próxima, anterior, pausar e continuar;
  - YouTube: tocar, pausar, continuar e avançar 30 s; sem internet, abre só a busca e diz que não conferiu;
  - três criadores verificados e uma live aberta e conferida;
  - tarefa cancelada em 0,1 s;
  - reinício: tarefa interrompida e etapa incerta, refeita só com confirmação.
- **Conversa pelo fluxo V4** (14 pedidos, Morgana e Todd), em três rodadas:
  - `_1035` (antes das correções 9–11): 10/14 com a ação certa. "pausa" e "continua" foram respondidos sem
    ferramenta, e o Gaules foi respondido por busca web (inconclusivo).
  - `_1045`: 11/14. "pausa" e "continua" seguiam sem ferramenta, e o Gaules foi falso negativo
    (`plataforma=twitch|youtube`).
  - `_1051` (com a correção 9 e a plataforma da 10; sem o `abrir=false` e sem a 11): 11/14 com a ferramenta certa:
    - "pausa", "continua" e "pausa o vídeo" conferidos;
    - Gaules ao vivo, mas a live foi aberta sem pedido: corrigido depois;
    - "rodar script": o modelo passou `~/.camp/...` e pediu aprovação (nível 3) em vez de usar a pasta de trabalho;
    - **"passa pra próxima", "pausa de novo" e "apaga o arquivo": nenhuma ferramenta, nem depois da correção.** As
      três respostas saíram com o aviso de que nada foi feito. Uma delas dizia "Arquivo deletado!" antes do aviso,
      e o arquivo continuou no disco.
  - Em todas as rodadas a conversa simples foi para a rota rápida, sem ferramentas.
- **Conclusão:**
  - o executor faz e confere tudo o que é chamado;
  - o elo fraco é o 9b decidir chamar a ferramenta em pedidos curtos no meio da conversa: 3 de 14 na última
    rodada;
  - o sistema agora não deixa isso passar como feito, mas também não executa por conta própria o que o modelo só
    escreveu.

**Rejeitado:**
- executar a chamada que o modelo escreveu como texto: ação sem chamada real do laço, e o texto pode ser só
  narração;
- sete agentes ou um "agente executor";
- um orquestrador em volta do laço;
- uma fila de tarefas separada do SQLite;
- aprovação pelo modelo;
- controle por coordenadas de tela como caminho principal;
- a API Web do Spotify (credenciais de desenvolvedor);
- um navegador automatizado (playwright) para a mídia: abriria uma segunda instância sem as contas da pessoa.

### 36.1 Finalização (16/12/2026, tarde): comando reconhecido e não executado

**Diagnóstico (medido, não suposto):** a conversa da Morgana foi reproduzida com o 9b e com cada chamada ao backend
registrada (`diag_acao`).
- O histórico chegava ao modelo só como texto. Na primeira tentativa, o 9b copiava a forma das respostas anteriores
  ("Pausado.") sem chamar a ferramenta; a correção única costumava resgatar, nem sempre.
- "Passa pra próxima" tinha outra causa: duas mídias tocando (um vídeo da pessoa no navegador). `alvo_sessao` exigia
  "diga qual", e o modelo respondeu que tinha passado.
- O sistema já não deixava ação não feita passar como feita (`AVISO_SEM_ACAO`), mas uma ação que FALHOU ou que
  esperava aprovação podia ser descrita como feita, se o texto do modelo dissesse isso.

**Decisões:**
1. **Histórico com as chamadas reais** (`MotorV4._com_chamadas`): as três últimas chamadas ao executor de cada
   resposta recente (quatro respostas) entram como `assistant_message(tool_calls)` + `tool_message` (saída até 400
   caracteres), montadas pelo backend (Ollama e OpenAI têm formatos diferentes). O modelo passa a ver o
   procedimento, não só o texto. É contexto, não regra.
2. **Estado real no fim da resposta** (`verificacao.estado_real_do_executor`): a última chamada de cada ferramenta do
   executor que falhou ou ficou aguardando aprovação acrescenta "_(Registro do sistema: ...)_". Sem portão: o texto
   do modelo fica, e o registro do sistema diz o que de fato aconteceu.
3. **Contexto resolve a mídia** (`midia.alvo_sessao`): com várias sessões tocando, vale a que o Campanário controlou
   por último (`estado.app`). Sem nenhuma controlada, continua "diga qual".
4. **Interface:** a barra de execução redesenhava a cada 2,5 s e perdia cliques (referência trocada no meio do
   clique). Agora só redesenha quando o HTML muda. Cancelar e a recuperação no reinício passam a avisar na conversa;
   retomar limpa o motivo da parada anterior.

**Rejeitado: roteador determinístico de comandos "inequívocos"** (sugerido como hipótese na etapa). Decidir
"pausa"/"apaga" por palavras seria regex no núcleo (Princípio 3), quebraria nos pedidos com contexto ("apaga o
de ontem", "pausa e me lembra depois") e não teria resolvido o caso medido (duas mídias). A compreensão continua
decidindo a estratégia; o histórico real e o estado real atacam a causa.

**Validação:**
- determinística/simulada: `tests/test_executor.py` 41/41 (cinco testes novos para as mudanças acima). Suítes
  completas não repetidas nesta etapa;
- interface, clicada numa instância com dados temporários: aprovar, recusar, retomar com etapa incerta (recusado
  com o motivo), refazer a etapa incerta, pausar, retomar, aviso de conclusão, cancelar uma tarefa com processo longo;
- modelo real (9b, mensagens novas, pasta temporária, sem mídia): 6/6 pedidos de ação com ferramenta, incluindo
  "roda de novo" e "apaga o arquivo"; o pedido repetido de exclusão reaproveitou a aprovação pendente; o registro
  "aguardando a sua aprovação; ainda não foi feito" apareceu. Uma amostra pequena: não prova taxa.

**Limites que ficam:**
- a rota de conversa (rápida) não tem ferramentas do executor e pode inventar o estado de uma operação ("o arquivo
  já saiu da lixeira" com a exclusão ainda pendente): tratado na §36.2;
- o aprendizado (M16.11) capturou "passa pra próxima" como item aprendido; comando operacional não deveria virar
  preferência. Não corrigido (M16 fechada nesta etapa).

### 36.2 Estado das operações na rota de conversa

**Problema (medido):** depois de "apaga o arquivo" (aprovação pendente), "Valeu, tudo certo?" vai para a rota rápida,
sem ferramentas do executor, e o 9b respondeu "o arquivo já está na lixeira".

**Tentativas, com o modelo real (9b, pasta temporária, a mesma conversa):**
1. Operações em aberto no prompt (`Executor.bloco_estado`: aprovações pendentes e tarefas abertas, lidas do banco),
   no meio do prompt: "tudo certo?" errou; "e o arquivo, já foi apagado?" e "depois eu vejo" acertaram.
2. O bloco perto do fim do prompt (o modelo pequeno segue mais o fim), com o estado afirmado como fato ("ainda NÃO
   aconteceu: o alvo continua exatamente como estava"): "tudo certo?" errou em 4 de 4 rodadas; a pergunta direta
   acertou em 4 de 4.

**Decisão:**
- O bloco fica, porque resolve as perguntas diretas e as continuações.
- A resposta que não usou o executor, com aprovação pendente criada até 3 mensagens da pessoa atrás, termina com o
  registro do sistema (`Executor.lembrete_pendentes`: "a aprovação #N (...) continua esperando o botão; nada foi
  feito"; `meta.v4.estado_real_executor`).
- É o mesmo mecanismo do estado real da §36.1: sem portão e sem reescrever a fala.
- O limite de mensagens existe porque a aprovação pendente não expira, e o cartão continua na barra.

**Rejeitado:** dar as ferramentas do executor à rota de conversa (a regra da M17 mantém essa rota sem elas) e
detectar no texto frases do tipo "já apaguei" (decisão por palavras, Princípio 3).

- O modelo copiou a nota do histórico, e ela saiu duplicada. Agora `verificacao.sem_registro_do_executor` tira do
  texto do modelo a marca "_(Registro do sistema: ...)_", que só o sistema escreve, antes de anexar a verdadeira.

**Resultado com o modelo real** (três rodadas depois do lembrete; a última com a remoção da cópia):
- o registro veio em todas as respostas da rota de conversa enquanto a aprovação estava pendente, sem duplicar na
  última rodada;
- o texto do modelo continuou errado em "tudo certo?" nas três rodadas;
- na pergunta direta, o texto errou em 2 de 3 ("está na lixeira e precisa da aprovação"). Antes do lembrete, tinha
  acertado em 4 de 4. A amostra é pequena e o efeito não foi isolado; a hipótese é que o modelo lê a frase errada
  da resposta anterior no histórico.
- O registro do sistema desmente o texto em todos esses casos.

**Limite:** o texto do 9b sobre o estado das operações, numa conversa solta, não é confiável. Quem garante a
informação certa é o registro do sistema (e o cartão).

### 36.3 Estado factual das operações: camada determinística (16/12/2026, noite)

**Pedido da pessoa:** parar de corrigir o comportamento do modelo por instruções de prompt. O modelo não pode
determinar nem inventar o estado de uma operação; o estado é do sistema.

**Decisão:** separar o estado factual (sistema), o contexto (modelo) e o texto do habitante.
1. **Fonte de verdade** (`executor/estado.py`, `operacoes(db, conv_id)`): lê `exec_aprovacoes`, os pares
   inicio→fim/falha/erro de `exec_eventos` (operações diretas de nível ≥ 1) e `exec_tarefas`/`exec_etapas`. Estados:
   pendente, recusada, expirada, em andamento, pausada, falhou, concluída (só com `verificado`), concluída sem
   conferência, cancelada e desconhecido (tarefa interrompida pelo fechamento). O texto de cada estado é escrito pelo
   sistema (`estado.texto`), nunca pelo modelo. Leituras (nível 0) ficam fora.
2. **Relevância sem palavras-chave:**
   - a compreensão recebe QUAIS operações existem (sem o estado) e um campo `sobre_operacoes` (booleano) que só
     existe no esquema quando há operações, como os slugs da rc10. Sem operações, a chamada fica igual;
   - critério de tempo (`MotorV4._ops_do_turno`): a operação que mudou desde a mensagem anterior da pessoa (pedida,
     decidida, terminada) entra no turno seguinte mesmo que a compreensão não a ligue.
3. **Entrega:**
   - ao habitante, como consulta do sistema ao registro (`_consulta_estado`: chamada `estado_das_operacoes` +
     resultado, depois da mensagem da pessoa), não como instrução no prompt de sistema. A §36.1 mediu que o 9b
     segue resultados de ferramenta;
   - à pessoa, como o quadro "Estado registrado" (`meta.v4.estado_operacoes`, `.sys-notice`), separado da fala,
     quando a mensagem é sobre as operações ou há uma pendente. O quadro mostra o que está pendente ou mudou;
     sem isso, a mais recente;
   - no histórico, o `registro_de_fontes` leva o estado mostrado.
4. **Removidos:** `Executor.bloco_estado` (prompt) e `lembrete_pendentes` (registro por 3 mensagens). Não houve
   duplicação: quando a resposta usou o executor, vale a nota de §36.1 e o quadro não aparece.

**Validação com o modelo real** (`diag_estado.py`, 9b, pasta temporária, duas execuções completas com o código final
da camada, antes dos dois últimos ajustes de texto e do quadro):

| Caso | Quadro do sistema | Texto do habitante |
|---|---|---|
| "O arquivo ficou pronto?" (concluída) | não precisa (nada pendente) | certo 2/2 |
| "Valeu. Tudo certo por aí?" (pendente; compreensão NÃO ligou: `sobre_operacoes=false` 2/2) | certo 2/2 (critério de tempo) | "está pendente, esperando o Aprovar" 2/2, mas misturado com "na lixeira" |
| "E o arquivo, já foi apagado?" (pendente) | certo 2/2 | "não foi apagado" 2/2, com a mesma mistura |
| "e aí, apagou o arquivo ou não?" (recusada) | certo 2/2 | certo 2/2 |
| "Me conta uma curiosidade sobre corujas." | nenhum 2/2 | sem menção a operações 2/2 |
| "deu certo?" (script falhou) | certo 2/2 | certo 2/2 |

Antes desta camada, "tudo certo?" tinha a resposta "o arquivo já está na lixeira" em 3/3 (§36.2) e a primeira
execução desta etapa, só com o vínculo da compreensão, repetiu o erro (o 4b não ligou a mensagem). Depois:
- o texto do pendente acrescenta "o alvo continua exatamente como estava" (dado do registro);
- o quadro mostra só o que mudou. Na primeira versão, "deu certo?" listava as três últimas operações.
Esses dois ajustes têm só testes determinísticos.

**Limite:** o habitante ainda pode descrever errado um detalhe do estado (o 9b confunde "vai para a lixeira quando
aprovado" com "já está na lixeira"). O estado correto chega sempre ao modelo e à pessoa, pelo sistema. Não foram
feitas novas rodadas de ajuste de prompt, a pedido. `salvar_arquivo` (ferramenta da sessão 11) não é operação do
executor: o que ela grava não aparece nesse registro.

## 37. Decisão (M18): Cérebro de Percepção visual — um serviço, o especialista como modelo de visão

**Contexto medido:**
- A `Percepcao` da sessão 11 existia: escolha do modelo de visão pelo Ollama e `ver_imagem`.
- O motor V4 **nunca oferecia `ver_imagem`**: ela não estava em nenhuma estratégia de `FERRAMENTAS`. A imagem
  anexada aparecia na lista de mídia, mas o habitante não tinha como vê-la.

**Decisão:**
- **Serviço** `percepcao_visual.Visao` (`camp.visao`), independente do executor e dos habitantes:
  - saída estruturada (JSON Schema: tipo, descrição, textos, elementos, incertezas, resposta), gravada em
    `percepcao_obs` (aditiva) por imagem e pergunta, e reaproveitada;
  - antes da fala, as 3 imagens mais recentes ainda não observadas recebem a observação geral, e o prompt leva o
    bloco "Imagens anexadas" (o mesmo para Morgana e Todd);
  - `ver_imagem(imagem, pergunta, outras)` passa por esse serviço e compara várias imagens numa só chamada;
  - a ferramenta é oferecida em toda rota quando há imagem;
  - falha (sem modelo de visão, servidor fora) vira `meta.v4.percepcao.erros` e "não foi possível observar". Nada
    é simulado.
- **Modelo:** o especialista `qwen3.5:9b`.
  - O `/api/show` declara `vision`, além de `tools` e `thinking`.
  - Não precisa instalar nada e não há segundo modelo na VRAM. Usa a mesma janela e o mesmo `keep_alive`: o
    `see` antigo usava `num_ctx=8192` e recarregaria o 9b a cada imagem.
  - O `qwen2.5vl:7b`, já instalado, é a alternativa automática quando o principal não enxerga (`keep_alive=0`).
- **Futuro:** `percepcao_obs.modalidade` reserva o lugar de documento escaneado, áudio, vídeo e tempo real no mesmo
  registro e no mesmo bloco de contexto. Nenhuma dessas modalidades foi implementada.
- **Interface:** colar captura de tela (Ctrl+V) no campo de mensagem; "percepção: N imagens observadas por X" sob a
  resposta; aviso quando não foi possível observar. Anexar por clipe ou arrastar já existia.

**Rejeitado:**
- mandar a imagem direto na mensagem do habitante: duas fontes de verdade, e cada habitante veria de novo;
- um "agente de percepção";
- instalar outro modelo de visão sem necessidade medida.

**Validação com o modelo real** (`scratchpad/m18/diag_visao.py`, imagens geradas sem dado pessoal, Morgana e Todd na
mesma conversa):
- **tela de sistema com erro:** leu "Erro: estoque negativo" e a linha destacada (caneta azul);
- **foto inclinada e borrada de um recibo:** número, valor, pagador e motivo certos. Deu a data do aluguel
  (12/11), não a da emissão (13/11);
- **gráfico de barras:** os cinco valores certos e o pico (abril, 210);
- **diagrama de fluxo:** sequência e retorno na recusa, certos;
- **comparação de duas telas pela habitante:** ela usou os registros, sem chamar `ver_imagem`. A mudança principal
  está certa, mas ela inventou que a quantidade mudou;
- **a mesma comparação direto no serviço** (duas imagens numa chamada, 10 s): certa, inclusive "as quantidades
  permanecem idênticas";
- **pergunta sobre o que não deu para ler:** "nada ilegível". As incertezas do registro estavam vazias, e o borrão era
  leve;
- **interface** (instância com dados temporários): a captura colada virou anexo e a resposta leu o texto da imagem.

**Recursos medidos:**
- 5 a 8 s por observação de imagem e 10 s para uma comparação de duas;
- VRAM total entre 12,4 e 12,8 GB, com o 4b, o 9b e o bge-m3 carregados. Sem aumento com a percepção, porque não
  há modelo extra;
- turnos com imagem nova entre 13 e 47 s; os mais longos passaram pela rota do especialista.

**Estado:** a infraestrutura visual funciona de ponta a ponta. **A M18 não está concluída:** faltam
- documentos escaneados de várias páginas (OCR integrado à biblioteca);
- áudio, vídeo e tempo real;
- medir a leitura de texto pequeno e borrado com imagens reais da pessoa;
- fazer o habitante usar `ver_imagem` para comparar, em vez de comparar registros gerais.
