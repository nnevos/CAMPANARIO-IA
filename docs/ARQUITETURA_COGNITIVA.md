# Arquitetura cognitiva do Campanário (Macrossessão 16)

> Documento de referência do **Cérebro de Cognição**. A Cognição é um **conjunto de competências** usado por todos
> os agentes. Ela não é um agente, não tem voz e não conversa. Não existe agente "Cognitivo" nem interlocutor neutro.
> Catálogo vivo: `docs/COMPETENCIAS_COGNITIVAS.json`, exibido em Configurações › Cognição.
> Decisões: `ARCHITECTURE_REVIEW.md` §22.

## 1. Princípios
1. **Um único laço** (`agent.run_turn`) com tool-calling nativo. Cada competência nova entra como **ferramenta** ou
   como **contexto** desse laço, nunca como orquestrador, cadeia de agentes ou etapa obrigatória.
2. **Nada obrigatório.** Não há planejamento obrigatório, verificador rígido, inferência extra por pergunta nem
   exigência de evidência documental para conhecimento geral. Quem decide usar cada recurso é o modelo, conforme a
   tarefa.
3. **O sistema calcula e registra, o modelo interpreta.**
   - O que é verificável é determinístico: decisão multicritério, independência de fontes, progresso de planos,
     consolidação, cronologias e caminhos entre entidades.
   - O que é linguagem fica com o modelo.
4. **Proveniência sempre.** Relações, evidências, experiências e itens de projeto guardam autor, fonte, natureza
   (declarada, extraída ou inferida) e data. Nada sobe de hipótese para fato sem registro.
5. **Supervisão humana onde há consequência.**
   - Só a pessoa aprova planos.
   - Procedimentos nunca executam nada sozinhos nem concedem permissões.
   - A consolidação só arquiva, nunca apaga.
   - A investigação externa exige internet autorizada na conversa.
6. **Local e leve.** SQLite, a mesma base e nenhuma dependência nova obrigatória. HTML, EPUB e JSON são lidos com a
   biblioteca padrão.
7. **A personalidade nunca muda fatos.** Todos os agentes usam as mesmas ferramentas e as mesmas estruturas.

## 2. Ciclo cognitivo (não obrigatório)
**Compreender → recuperar → (aprofundar) → raciocinar/agir com ferramentas → registrar → responder.**

Cada passo é uma possibilidade, não um estágio fixo:
- uma pergunta simples vai direto à resposta;
- um problema difícil pode chamar `aprofundar`;
- um objetivo longo pode virar `planos`;
- uma pergunta aberta pode virar `investigacao`.

## 3. Componentes
| Competência | Onde | Como funciona |
|---|---|---|
| Esforço adaptativo | `tools.aprofundar`, `agent.run_turn` (`passos_extras`), `service._turno` | O modelo decide ampliar o esforço uma vez por resposta: raciocínio "alto" e +16 etapas. O valor original é restaurado em `finally` e a mensagem leva `meta.aprofundado`. Não há classificador prévio nem inferência extra. |
| Contexto e continuidade | `service.system_prompt` | Tempo real, integrantes, memória relevante, resumo progressivo com originais recuperáveis (`ler_conversa_anterior`) e, se houver, o bloco "Projeto desta conversa". |
| Projetos | `cognicao.py` (`projetos`, `projeto_itens`), `tools.projetos` | Itens tipados (objetivo, requisito, restrição, decisão, regra, estilo, referência, arquivo, envolvido, dependência, pendência, ideia, próximo passo, descoberta, descartado, nota). Revisar cria uma versão nova com motivo; o histórico fica completo. |
| Recuperação | `KnowledgeStore.search(modo)` | Três modos: `hibrido` (BM25 + embeddings via RRF), `literal` (frase exata confirmada por substring) e `conceito` (só semântica; sem embeddings, cai no léxico). |
| Ingestão | `conhecimento/ingest.py`, `conhecimento/formatos.py` | PDF, DOCX, XLSX/CSV, TXT/MD e, desde a M16, HTML (sem scripts, estilos ou navegação), EPUB por capítulo na ordem do *spine* e JSON (listas de objetos viram tabelas). |
| Conhecimento relacional | `cognicao.py` (`relacoes`), `tools.relacoes` | Triplas com natureza, fonte, evidência, data, contexto (obra, versão ou projeto) e status. Oferece caminho por BFS até 4 saltos, cronologia com datas parciais e conflitos no mesmo contexto. Apagar um documento leva as relações `doc:N`. |
| Memória | `memoria.py` | Tipos usuario, fato, procedimento, episodio, persona, relacao, pendencia e (M16) **experiencia**. Novos campos: `dados` (JSON), `valido_ate`, `projeto`. Correção tipada (factual, preferência, requisito, procedimento, opinião) e status `arquivada`/`desatualizada`. |
| Aprendizado | `tools.aprender` | Experiências reais (situação, estratégia, resultado, lição, com a conversa como evidência). Procedimentos versionados com usos, sucessos e falhas. Busca de experiências parecidas. |
| Consolidação | `metacognicao.consolidar`, rotina `consolidacao`, `/api/cognicao/consolidar` | Encontra quase-duplicatas (Jaccard ≥ 0,85, mesmo tipo e dono), validade vencida, pendências com mais de 60 dias, conflitos e planos ou investigações parados há mais de 30 dias. Ao aplicar, arquiva duplicatas e marca vencidas. Nunca apaga; cada aplicação fica registrada em `consolidacoes`. |
| Planejamento | `cognicao.py` (`planos`, `plano_etapas`, `plano_revisoes`), `tools.planos` | Estados: sugerido → aprovado (**só a pessoa**) → em execução → concluído ou interrompido. Etapas com dependências e subetapas. Etapa concluída exige evidência; etapa ligada a tarefa segue a tarefa. Toda revisão exige motivo. |
| Decisão | `metacognicao.decidir`, `tools.decidir` | Soma ponderada normalizada (min-max). Um valor ausente dá um intervalo (pior a melhor), sem inventar. Inclui dominância de Pareto, sensibilidade com pesos ×0,5 e ×1,5, empate técnico e critérios subjetivos marcados. |
| Investigação | `cognicao.py` (`investigacoes`, `inv_*`), `tools.investigacao` | Hipóteses com estado e evidências com fonte, URL, data, tipo, origem e posição. A independência é calculada por origem declarada, depois domínio, depois nome: a mesma origem **não** conta como corroboração. Há eventos para cronologia, e a conclusão exige limitações. |
| Metacognição | `metacognicao.autoconhecimento/diagnostico`, `tools.autoconhecimento` | Estado real (modelo, raciocínio, internet, ferramentas indisponíveis com o motivo, documentos, memórias, estruturas). Falhas recentes por categoria (argumentos, ferramenta, formato, limite, vazia, citação, internet, erro), lidas de `meta.steps`. |

## 4. Pesquisa: o que foi adotado e o que foi rejeitado
| Referência | Ideia | Decisão |
|---|---|---|
| CoALA (Sumers et al., 2023) | memória de trabalho, episódica, semântica e procedimental; ações internas e externas | **Adotada como vocabulário.** Os tipos de memória já existiam; a M16 acrescentou experiência e procedimento estruturados. |
| ACT-R / Soar | memória declarativa × procedimental; *chunking* de procedimentos | **Conceito adotado** (procedimentos com histórico de uso). Arquiteturas simbólicas completas foram **rejeitadas** pela complexidade. |
| Global Workspace Theory | um "palco" de atenção compartilhado | **Equivalente existente:** o contexto do laço único. Não foi criado um módulo separado. |
| Generative Agents (Park et al., 2023) | reflexão sobre memórias com relevância, recência e importância | **Já adotada** (`reflexao.py`, sessão 12). Não foi duplicada. |
| MemGPT / Letta | paginação de contexto com memória externa | **Equivalente existente:** resumo progressivo e `ler_conversa_anterior`. O framework foi **rejeitado** (dependência e servidor próprio). |
| Mem0 | extração e atualização (ADD/UPDATE/DELETE) de memórias por LLM | **Rejeitada como dependência**: exige um LLM extra por mensagem e um vector store. O conceito de atualização já existe em `corrigir_memoria` e `supersedes`. |
| A-MEM | memórias interligadas (Zettelkasten) | **Parcial:** ligações via relações com proveniência. Não há reescrita automática de memórias antigas. |
| Zep / Graphiti | grafo temporal de conhecimento | **Conceito adotado** (relações com data, status e contexto). **Rejeitada como dependência:** exige Neo4j ou FalkorDB, e o suporte ao Kùzu foi descontinuado. |
| LightRAG / GraphRAG | recuperação por grafo e comunidades | **Rejeitada por ora:** precisa de extração por LLM em toda a ingestão (custo alto no hardware de referência) e de contexto grande. Fica registrada como opção com ganho medido (M16.2). |
| Kùzu | grafo embarcado | **Rejeitada:** projeto arquivado em outubro de 2025. BFS em Python sobre SQLite basta na escala de uso pessoal. |
| Reflexion | autocrítica verbal após falha | **Parcial:** experiências registram estratégia, resultado e lição. Não há laço de autocorreção automático, para evitar laços infinitos e inferências extras. |
| ExpeL / Voyager | biblioteca de experiências e habilidades reutilizáveis | **Conceito adotado:** experiências e procedimentos com histórico de sucesso. Habilidades executáveis automaticamente foram **rejeitadas** por segurança: procedimento não executa nada. |
| Tree of Thoughts / self-consistency | várias inferências e votação | **Rejeitada como padrão** (multiplica inferências). O esforço adaptativo usa o raciocínio nativo do modelo, quando ele decide. |
| RAG híbrido + RRF | léxico + denso | **Já adotado** (sessões 9–10). Na M16 ganhou os modos literal e conceito. |
| MCDA (soma ponderada, Pareto, análise de sensibilidade) | apoio à decisão clássico | **Adotado**, determinístico. |
| Avaliação de fontes (independência, primária × secundária) | prática de checagem jornalística | **Adotada** em `avaliar`. |

## 5. Erros do Brain Lab que não se repetem
- Planejamento obrigatório: agora o plano é opcional e decidido pelo modelo.
- Verificadores rígidos: o sistema confere depois e avisa, sem bloquear.
- Evidência documental para conhecimento geral: não é exigida.
- Múltiplas inferências por pergunta: o esforço só amplia quando o modelo escolhe.
- Cadeias de agentes: não existem.
- Truncamento e limites arbitrários: o limite de etapas é estendido pelo próprio modelo quando necessário.
- Sistemas feitos só para os exemplos: as ferramentas são gerais e não há regra por pergunta.
- Testes simulados como prova: os níveis do catálogo não sobem com teste simulado.

## 6. Matriz de maturidade (0–5)
Escala:
- 0 Conceitual;
- 1 Experimental;
- 2 Implementada (o código existe);
- 3 Integrada (no laço e na interface, com testes determinísticos);
- 4 Validada (com modelo real em uso);
- 5 Consolidada (uso prolongado).

Métodos: código lido, testes executados e execução com o gpt-oss-20b real (GGUF, CPU).

| # | Competência | Inicial | Final | Evidência principal |
|---|---|---|---|---|
| 1 | Compreensão (pedido e situação) | 3 | 3 | prompt com situação real; projeto no contexto |
| 1b | Projetos e continuidade | 0 | 3 | `test_projeto_itens_versionados_e_contexto`; interface |
| 2 | Recuperação híbrida com modos | 3 | 3 | `test_busca_literal_e_conceito` |
| 2b | Ingestão de formatos | 3 | 3 | `test_ingestao_html_epub_json` |
| 2c | Conhecimento relacional | 0 | 2 | testes; uso real pelo modelo ainda não medido |
| 3 | Memória tipada com ciclo de vida | 4 | 4 | sessões 11–15; M16 acrescentou validade e correção tipada |
| 3b | Consolidação | 0 | 3 | `test_consolidacao_arquiva_e_nunca_apaga`; rotina; interface |
| 4 | Raciocínio: esforço adaptativo | 1 | 3 | `test_esforco_adaptativo_amplia_e_restaura`; no modelo real (CPU, raciocínio baixo) não foi acionado (0/2) |
| 4b | Cálculo com ferramentas | 4 | 4 | sessões 3–10 |
| 5 | Planejamento | 0 | 3 | `test_plano_so_a_pessoa_aprova…`; Tarefas › Planos (navegador) |
| 6 | Decisão multicritério | 0 | 3 | `test_decidir_nao_inventa_valores…` |
| 7 | Investigação | 1 | 3 | `test_investigacao_independencia_das_fontes` |
| 8 | Criatividade e continuidade criativa | 2 | 2 | projetos (estilo, descartados, versões); originalidade é do modelo |
| 9 | Aprendizado experiencial e procedimental | 1 | 3 | `test_aprender_experiencia_procedimento…` |
| 9b | Correção tipada | 3 | 3 | idem |
| 9c | Aprendizado paramétrico | 0 | 0 | só investigado (decisão: não ajustar pesos em produção) |
| 10 | Autoconhecimento funcional | 1 | 3 | `test_autoconhecimento_e_diagnostico…`; Configurações › Cognição |
| 10b | Diagnóstico de erros | 1 | 3 | idem |
| 10c | Confiança e distinções epistêmicas | 2 | 2 | instrução e avisos de citação; sem calibração medida |

**Números separados, sem "porcentagem de inteligência":**
- Cobertura: 19 de 19 competências catalogadas existem em código (exceto a paramétrica, nível 0 por decisão).
- Integração: 15 estão no laço e na interface (nível ≥ 3).
- Validação real: só a memória e o cálculo estão em nível 4. A M16 mediu com o gpt-oss-20b real (CPU, raciocínio
  baixo) apenas a **escolha da primeira ferramenta** em 7 casos × 2 versões das instruções:
  - pergunta simples respondida sem ferramenta (2/2);
  - `investigacao` adotada na v2 (1 de 2 execuções);
  - `decidir`, `planos`, `projetos` e `aprofundar` não foram adotados espontaneamente (0/2 cada);
  - a correção foi feita por `lembrar` em vez de `corrigir_memoria`.

  Nenhuma competência nova subiu para 4 (registros em `docs/validacao/m16_modelo_real.jsonl`).
- Confiabilidade: 13 testes determinísticos novos. Suítes: núcleo 272/272; produto só com as 25 falhas antigas.
- Eficiência: nenhuma inferência extra por mensagem. As novas ferramentas somam cerca de 2,5 mil tokens de
  esquema ao prompt.
- Limites do modelo: a escolha espontânea das ferramentas depende do gpt-oss:20b.
- Limites do hardware: a validação aqui foi feita em CPU; a máquina de referência (RTX 5060 Ti 16 GB) não foi
  usada nesta sessão.

## M16.2 — Confiabilidade do conhecimento (3.2.1)
Decisões completas: `ARCHITECTURE_REVIEW.md` §23. Nada novo foi acrescentado em volta do laço; tudo é contexto ou
retorno de ferramenta do mesmo laço.

| Problema real (ficha do livro de regras) | Mecanismo | Onde |
|---|---|---|
| Citação de trecho não lido só avisada na interface | uma revisão: a resposta volta ao modelo para consultar e reescrever | `agent.citacoes_sem_leitura` |
| Contestação sem saber o que foi consultado | registro do sistema com as fontes de cada resposta recente no histórico | `service.registro_de_fontes` |
| "Tente de novo" após falha de ferramenta | erro com orientação de recuperação; argumentos inventados ignorados; avisos de formato/resposta vazia permitem chamar a ferramenta | `agent.RECUPERACAO`, `tools._args_aceitos` |
| Onze consultas sem resposta | trechos repetidos e progresso anotados no resultado; ambiguidade resolvida por interpretação declarada ou pergunta | `agent.nota_de_convergencia` |
| Janela estourada com muitas consultas | ajuste de contexto desconta os esquemas das ferramentas | `agent._fit(reserva=...)` |
| Página pedida em documento sem paginação; numeração impressa | resposta explícita; PageLabels do PDF | `tools._t_ler_documento`, `ingest.rotulos_de_pagina` |
| Memórias contraditórias igualmente válidas | `dados.parecidas` → "possível atualização ou conflito" | `memoria.add` |

**Medidas (tokenizador do gpt-oss):** prompt de uma conversa simples ≈ 6,3 mil tokens (3.2.0: 6,2 mil); esquemas das
25 ferramentas = 3,8 mil, das quais as 8 cognitivas ≈ 1,9 mil. A apresentação seletiva foi avaliada e adiada
(§23.2, item 9).
