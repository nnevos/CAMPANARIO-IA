# ARCHITECTURE — Campanário

> Status: **arquitetura proposta, ainda não validada com modelos reais.** O que já existe em código está marcado
> como ✅ implementado (com o tipo de teste que o cobre); o resto é ⏳ desenho. Revisar depois da primeira rodada
> de avaliação com Ollama (ver VALIDATION_PROTOCOL.md).

## 1. Princípio central

**Existe um único mecanismo de inteligência: o laço cognitivo.** Ele compreende o pedido, escolhe ferramentas,
executa, interpreta os resultados, corrige a abordagem e conclui. Os "cérebros" **não são agentes**: são **famílias
de capacidades** (ferramentas determinísticas, serviços e modelos especializados) que o laço usa. As personas são
uma **camada de expressão e de memória própria** sobre um resultado já verificado.

Os quatro cérebros duplicariam raciocínio, memória e contexto se cada um tivesse seu próprio agente. Isso repetiria
o problema do legado: muitos subsistemas, nenhum entendendo o todo.

```mermaid
flowchart TB
  subgraph Interfaces["Interfaces (substituíveis)"]
    UI[Brain Lab Web ✅] --- CLI[CLI ✅] --- APP[App/PWA ⏳] --- VOICE[Terminal de voz / RPi ⏳]
  end
  subgraph Persona["Camada de Persona (opcional) ⏳"]
    P1[Expressão: voz, estilo] --- P2[Memória e interesses da persona]
  end
  subgraph Core["Núcleo Campanário"]
    RE[Laço cognitivo<br/>ReasoningEngine ✅]
    CM[Gerenciador de contexto ⏳]
    EV[Evidências + Verificação ✅]
    MEM[Memória ⏳]
    POL[Políticas e permissões ◐]
    LOG[Registro de eventos ✅]
  end
  subgraph Caps["Famílias de capacidades (ToolSpec)"]
    COG[Cognição: documentos, tabelas, busca, pesquisa ✅/⏳]
    EXE[Execução: sandbox, arquivos, automação ◐]
    PER[Percepção: OCR, visão, áudio, sensores ⏳]
    COM[Comunicação: STT, TTS, diálogo ⏳]
    DEV[Dispositivos: MQTT/ESP32/Arduino ⏳]
  end
  subgraph Models["Modelos locais (Ollama) ✅"]
    M1[Raciocínio] --- M2[Crítico] --- M3[Embeddings] --- M4[Visão/STT/TTS ⏳]
  end
  Interfaces --> Persona --> Core
  Interfaces --> Core
  RE --> Caps
  RE --> Models
  RE <--> CM <--> MEM
  RE --> EV
  POL -.controla.-> Caps
  LOG -.observa.-> RE & Caps
  FORGE[Auto Forge ⏳<br/>= laço cognitivo + ferramentas de engenharia<br/>em sandbox + aprovação] -.usa.-> Core
```

Legenda: ✅ implementado e testado (determinístico) · ◐ parcial · ⏳ desenho.

## 2. Revisão dos quatro cérebros → decisão

| Antes (conceito V3.1) | Agora | Por quê |
|---|---|---|
| Cognition Brain (raciocínio + conhecimento) | **Núcleo** (laço cognitivo, verificação, contexto, memória) **+ família Cognição** (documentos, busca, análise, pesquisa) | O raciocínio é usado por todas as competências e não pode pertencer a uma família só |
| Execution Brain | **Família Execução** (sandbox, código, arquivos, automação). Não tem raciocínio próprio | Executar é capacidade; decidir *o que* executar é papel do núcleo |
| Perception Brain | **Família Percepção** (OCR, visão, áudio ambiente, GPS, sensores) | Produz observações com origem e limitações, que entram no ledger como evidência |
| Communication Brain | **Família Comunicação** (STT, TTS, turnos, interrupção) | É canal de entrada e saída; não altera fatos |
| — | **Camada de Persona** (separada) | Expressão e memória próprias, sem tocar no núcleo |

Mantém-se a divisão em quatro famílias **como organização de capacidades e de modelos especializados**. Fica
**adiado**, até haver evidência, decidir se Percepção e Comunicação devem ser unidas (dependerá de compartilharem
o mesmo pipeline de áudio em tempo real).

## 3. Contratos fundamentais (✅ implementados em `brainlab/campanario_lab/core/`)

| Contrato | Arquivo | Papel |
|---|---|---|
| `ToolSpec` (nome, descrição, parâmetros, saída, `fn`, `risk`, `capability`) | `core/contracts.py` | Toda capacidade de qualquer família é publicada assim. Não depende da biblioteca de agentes |
| `Risk` = READ / COMPUTE / WRITE / EXTERNAL | `core/contracts.py` | Base das permissões. WRITE e EXTERNAL vão exigir aprovação (⏳ fila de aprovação) |
| `ReasoningEngine.run(task, instructions, tools, check, on_event, max_steps, cancel=None, monitor=None)` | `core/contracts.py` | O laço. Implementação atual: `engines/smolagents_engine.py`. Trocável. `cancel` (sessão 4): pedido cooperativo de interrupção (qualquer objeto com `is_set()`). `monitor` (sessão 5): `RunMonitor` |
| `RunMonitor.after_step(info) -> Advice(note, finalize, reason)` e `working_memory()` | `core/contracts.py`, `cognition/monitor.py` | Acompanha o PROCESSO (evidência nova, saída nova, erros, repetição, orçamento, contexto). A nota entra na observação do próximo passo; `finalize` pede ao motor uma síntese estruturada. Não decide conteúdo |
| `EngineOutput(raw, steps, observations, reached_limit, token_usage, finalization, context)` | `core/contracts.py` | `finalization`: None (o modelo concluiu) ou `max_steps`/`stagnation`/`context`; `context`: janela, pico de prompt, chamadas, compactações, truncamentos |
| `RunEvent` (step/tool/check/error/final) | `core/contracts.py` | Alimenta a interface, o diagnóstico, as avaliações e (no futuro) o Auto Forge |
| `EvidenceLedger` | `core/evidence.py` | Registra o que foi lido ou executado de fato. A verificação só aceita o que está aqui |
| `Answer` / `Claim` (tipos epistêmicos) | `cognition/answer.py` | Contrato de saída: documented, computed, inferred, estimate, hypothesis, unknown |

**Regra de dependência:** `core/` e `cognition/` não importam smolagents (há um teste que garante isso). Só
`engines/` conhece o motor, e o `critic.py` usa apenas o tipo `Model`.

## 4. O laço cognitivo (como funciona uma solicitação real)

```mermaid
sequenceDiagram
  participant U as Usuário/Interface
  participant B as CognitionBrain (núcleo)
  participant E as ReasoningEngine (smolagents CodeAgent)
  participant S as Sandbox (processo-filho)
  participant T as Ferramentas (processo pai)
  participant V as Verificação
  U->>B: pergunta + fontes selecionadas
  B->>E: tarefa + instruções de método + ToolSpecs (escopo)
  loop até concluir ou atingir o limite de passos
    E->>E: Pensamento: o que preciso descobrir?
    E->>S: código Python (ex.: search_documents, load_table, pandas)
    S->>T: RPC da ferramenta (JSON)
    T-->>S: resultado (+ registro no ledger)
    S-->>E: observação (saída real do código)
  end
  E->>V: final_answer({answer, claims[]})
  alt bloqueio objetivo (fonte não lida, citação inexistente, número nunca calculado, desistência sem investigar)
    V-->>E: erro descrevendo o problema → o agente corrige
  else aprovado
    V-->>B: resposta + alertas
  end
  B->>B: crítico semântico opcional (a evidência sustenta a conclusão?)
  B-->>U: resposta com afirmações tipadas, fontes, método, lacunas + registro JSON
```

**Exemplo de situação real** ("qual a arma mais forte do sistema?"):
1. O modelo percebe que não haverá uma frase pronta e que precisa de dados → `list_tables()`.
2. Encontra a tabela de armas → `load_table("t7")` → interpreta "2d6+1" em código → calcula o dano médio, o crítico
   etc. e imprime os resultados.
3. Lê o texto vizinho para entender colunas e regras (`read_context`).
4. Responde com fatos `documented` (valores da tabela, com citação literal), `computed` (médias impressas),
   `inferred` (escolha do critério, com `reasoning`) e lacunas ("alcance não foi ponderado").
Nada disso é específico de RPG: o mesmo laço resolve "qual região mais cresceu" numa planilha.

## 5. Factualidade sem limitação cognitiva (✅ revisado na sessão 2)

| Tipo | Exigência mecânica (bloqueante) | Não exige |
|---|---|---|
| documented | fonte lida + citação literal presente na fonte | — |
| computed | fonte dos dados + **os números afirmados apareceram nas saídas reais do código** | citação literal |
| inferred | base: fontes lidas e/ou `basis` (outras afirmações) | citação literal |
| estimate | `reasoning` com premissas e método | fonte literal |
| hypothesis | só o rótulo | — |
| unknown | ≥2 ações de investigação antes de desistir | — |

Viram **alertas, não bloqueios**: inferência sem raciocínio explícito, inferência apoiada em hipótese, número de
um fato documentado ausente do trecho citado.

A verificação mecânica **não** decide se a conclusão segue das evidências. Para isso existe o **crítico semântico**
(`cognition/critic.py`), um modelo revisor opcional e possivelmente diferente do principal: ele anota "supported /
partial / unsupported" e não apaga nada; desde a sessão 5 recebe também o **código executado**, para conferir
fórmulas e premissas de afirmações `computed`.

**Dados tabulares (sessão 5):** uma afirmação `documented` sobre tabela pode citar células de UMA linha
(`"Bazuca III | 10d8 | x2"`): é aceita se todas as células estão na mesma linha da tabela lida; células de linhas
diferentes continuam rejeitadas.

**Finalização (sessão 5):** quando o orçamento acaba, a investigação estagna ou o contexto enche, o motor não aceita
mais texto livre: monta a memória de trabalho (ids lidos com início do texto, buscas, últimas saídas), pede um
`final_answer` estruturado, executa no sandbox e verifica (1 nova tentativa com o erro). Resposta parcial é
permitida (lacunas, `unknown`); se ainda assim não vier verificável, é entregue marcada como NÃO VERIFICADA, nunca
descartada nem inventada.

## 6. Gerenciamento de contexto (◐ — risco principal para modelos locais)

Medido: o prompt do agente começa com cerca de 3,2 mil tokens e cresce de 300 a 500 tokens por passo, mais as
observações. No registro real da sessão 5 (livro de 330 páginas) chegou a **16.296 de 16.384** tokens no passo 11 e
a geração foi cortada. Estratégias, em ordem de adoção:
1. ✅ Ferramentas retornam resultados compactos (top-k, prévia de tabelas, tabelas completas só como DataFrame);
   desde a sessão 5: trechos já vistos abreviados, tabelas resumidas, `outline()`, saída do executor limitada.
2. ✅ `num_ctx` sempre explícito (o Ollama trunca sem avisar).
2b. ✅ (sessão 5) **Ajuste por chamada**: antes de cada chamada o motor estima os tokens (calibrado pelo
   `prompt_eval_count` real) e compacta observações antigas → recentes → pensamentos antigos até caber em
   `(janela − reserva de saída) × 0,92`, preservando ids citáveis. Cada chamada registra tokens de entrada/saída e
   `truncated` (entrada + saída ≥ janela). Tokens **acumulados** (soma de todas as chamadas, custo) e **pico por
   chamada** (o que precisa caber na janela) são registrados separadamente.
3. ⏳ **Subtarefas com contexto próprio**: o núcleo chama o mesmo `ReasoningEngine` com um conjunto menor de
   ferramentas ("investigue a tabela X e devolva os números") e recebe só o resumo. É o mesmo motor, sem
   inteligência paralela.
4. ◐ Resumo de passos antigos: implementado como compactação mecânica (sessão 5); resumo semântico ainda ⏳.
5. ⏳ Memória como ferramenta (`recall`), em vez de ser anexada ao prompt.

## 7. Memória e aprendizado contínuo (⏳ desenho)

```mermaid
flowchart LR
  T[Turno concluído + registro JSON] --> C[Consolidação assíncrona<br/>= laço cognitivo com ferramentas de memória]
  C -->|ADD/UPDATE/INVALIDATE/NOOP| ST[(SQLite + vetores<br/>memórias com proveniência)]
  ST --> R[recall: busca híbrida + filtros de escopo/tempo]
  R --> RE[Laço cognitivo]
  ST --> Q[Fila de revisão do usuário]
```

| Tipo | Conteúdo | Escopo | Como entra | Como sai |
|---|---|---|---|---|
| Histórico | mensagens brutas | sessão | automático | janela recente |
| Episódica | "em 02/12 analisamos o livro X; a tabela de armas estava na p. 112" | usuário/sistema | consolidação | `recall` por similaridade e tempo |
| Semântica | fatos sobre o mundo/usuário, com `valid_at` / `invalid_at` | usuário | consolidação + confirmação | `recall`; contradições → invalidar, não apagar |
| Documental | documentos indexados ✅ | base | ingestão | ferramentas da Cognição |
| Preferências | "prefere respostas curtas" | usuário | consolidação + confirmação | perfil compacto injetado |
| Persona | gostos e lembranças de cada persona | persona | consolidação da persona | só quando a persona está ativa |
| Estratégias | "para comparar itens de tabela: list_tables → load_table → critério" | sistema | runs aprovados em avaliação ou pelo usuário | exemplos recuperados por similaridade (biblioteca de habilidades) |
| Autoconhecimento | arquitetura, código, testes, limites | sistema | ingestão do próprio repositório | ferramentas da Cognição |

Regras: cada memória tem proveniência (run de origem), data, confiança, escopo e histórico de versões. Hipóteses
nunca viram fatos. Contradição gera invalidação temporal (padrão Graphiti) e não sobrescrita silenciosa. Operações
de memória seguem o padrão de decisão ADD/UPDATE/DELETE/NONE do mem0 (código inspecionado), executado pelo próprio
laço cognitivo. Aprender estratégias não exige treinar pesos: são exemplos de runs bem-sucedidos recuperados como
dicas (padrão de biblioteca de habilidades). Fine-tuning (LoRA) fica adiado e só será considerado se as avaliações
mostrarem uma lacuna que as dicas não resolvem.

## 8. Personas (⏳ desenho; não implementar antes da fase 6)

- Persona = registro versionado: identidade (sabe que é uma IA do Campanário), voz (TTS), estilo, interesses,
  curiosidades e escopo de memória próprio.
- Fluxo: núcleo → `Answer` verificado → **expressão da persona** (reescreve o texto de `answer`; as `claims`
  continuam intactas e a verificação confere que números e fontes foram preservados) → Comunicação.
- A persona pode influenciar **o que propor** (curiosidade → sugestão de investigação), **nunca o que é fato**.
- Criar, trocar ou remover persona = operação de dados (registro + escopo de memória). Nenhum código do núcleo muda.
  Sem persona, a saída é a resposta neutra (estado atual).
- Evolução: traços mudam por consolidação de experiências reais, com diff versionado e reversível.

## 9. Segurança da execução (◐)

**Comprovado na sessão 2:** com o executor local do smolagents, o código gerado conseguia **ler e gravar arquivos
arbitrários** via `pandas.read_csv` / `DataFrame.to_csv` e `numpy.loadtxt` (teste reproduzido). O executor da
sessão 1 era inseguro. Corrigido com `SubprocessExecutor`:

| Camada | Estado |
|---|---|
| Interpretador AST do smolagents (imports na lista branca, sem dunders, sem open/eval/exec) | ✅ |
| Processo-filho descartável; timeout **mata** o processo (o timeout em thread do smolagents não consegue) | ✅ testado |
| Ferramentas no processo pai via RPC; filho→pai só JSON (o pai nunca desserializa pickle vindo do filho) | ✅ |
| E/S de arquivo do pandas e rede (socket) bloqueadas no filho; numpy removido da lista branca | ✅ testado |
| Diretório temporário vazio como cwd | ✅ |
| Linux: limites de memória (RLIMIT_AS), CPU e tamanho de arquivo = 0 | ✅ (Windows: só timeout) |
| Ferramentas atuais só de leitura e restritas às fontes selecionadas | ✅ testado |
| Instruções: conteúdo de documento é dado | ✅ (avaliado por um caso de injeção com modelo real ⏳) |
| **Isolamento de SO forte** (Docker/WSL2: sem rede, montagem só-leitura, cgroups; Windows Job Objects) | ⏳ obrigatório antes do Execution Brain com escrita |
| Fila de aprovação para WRITE/EXTERNAL; um documento nunca dispara ação sem aprovação | ⏳ |
| Redação de dados pessoais nos logs exportados | ⏳ |

Modelo de ameaça: (1) o próprio modelo errar e (2) **instruções maliciosas em documentos ou páginas web** (prompt
injection). A defesa principal contra (2) não é o prompt, e sim o fato de que conteúdo lido só pode disparar
ferramentas READ/COMPUTE: qualquer efeito externo passa por permissão.

## 10. Auto Forge (⏳; pré-requisitos antes de começar)

O Auto Forge = **o mesmo laço cognitivo** com uma família de ferramentas de engenharia (ler o repositório, buscar
no código, editar num worktree isolado, rodar testes e avaliações no sandbox, comparar métricas, abrir proposta).

```mermaid
flowchart LR
  D[Diagnóstico: logs, runs, avaliações] --> P[Pesquisa: código + docs + web]
  P --> PR[Proposta em linguagem natural]
  PR --> W[git worktree/branch em container<br/>sem rede, sem segredos]
  W --> TS[Testes determinísticos + avaliação com modelo real]
  TS -->|regressão| X[descarta]
  TS -->|melhora| A[aprovação humana]
  A --> M[merge + tag] --> RB[rollback = voltar à tag]
```

Pré-requisitos (critério de entrada): Cognição aprovada no protocolo; Execution Brain com sandbox de SO;
suíte de avaliação estável com linha de base; política de permissões ativa. O Auto Forge não pode alterar sua
própria política, os testes de segurança nem os critérios de avaliação. **Candidato de motor de execução:**
OpenHands (MIT, runtime em Docker), usado como *ferramenta* do laço e não como inteligência paralela. Alternativa
leve: Aider (Apache-2.0).

## 11. Acesso remoto e dispositivos (⏳)

- O PC é o servidor (FastAPI + SQLite + Ollama). Acesso remoto via VPN mesh (Tailscale/WireGuard), nunca com
  porta aberta; autenticação por dispositivo; a UI do Lab escuta só em 127.0.0.1.
- Raspberry Pi = terminal de voz (microfone e alto-falante), usando o protocolo Wyoming (open source, Home
  Assistant) com faster-whisper (STT) e Piper (TTS) no PC.
- ESP32/Arduino = sensores e atuadores via MQTT, publicados como ToolSpec `EXTERNAL` (atuar exige permissão;
  ler sensor é Percepção).
- Funcionamento degradado: sem o servidor, os terminais avisam; não há LLM no dispositivo.

## 12. Decisões: agora × adiadas

**Tomadas agora (baratas de reverter graças às interfaces):** laço único compartilhado; ToolSpec + Risk;
ledger + tipos epistêmicos; smolagents CodeAgent atrás de `ReasoningEngine`; Ollama nativo; SQLite como armazenamento
central; execução de código fora do processo principal.

**Adiadas até haver evidência:**
- trocar o CodeAgent por tool-calling JSON (só se as avaliações mostrarem que modelos menores falham no formato
  de código);
- qual modelo será o padrão (depende da avaliação comparativa);
- ligar embeddings por padrão (depende da cobertura medida da busca);
- crítico ligado por padrão (depende do custo × ganho medido);
- unir Percepção e Comunicação; banco vetorial dedicado; grafo de conhecimento; fine-tuning;
- Docker × WSL2 × Job Objects para o sandbox forte.
