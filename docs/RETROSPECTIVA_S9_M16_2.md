# Retrospectiva do Campanário — sessões 9 a 16.2 (versão 3.2.1)

Escrita no encerramento da M16.2 (03/12/2026), **sem novos experimentos**: só código, documentação, registros e
evidências já existentes. Fontes principais: `DEVELOPMENT_PROGRESS.md`, `ARCHITECTURE_REVIEW.md` §8–23,
`docs/validacao/*.jsonl`, `docs/COMPETENCIAS_COGNITIVAS.json` e o histórico do git.

Convenção de evidência: **[R-GPU]** modelo real no hardware de referência (Windows, RTX 5060 Ti 16 GB, Ollama);
**[R-CPU]** modelo real em CPU neste ambiente (gpt-oss-20b MXFP4 via llama.cpp); **[S]** simulado (FakeOllama,
ScriptedModel, Chromium com modelo falso); **[D]** determinístico; **[L]** só leitura de código ou documentação.

---

## 1. Resumo em cinco linhas
1. O que comprovadamente funciona é a **fundação**: laço único com ferramentas, base de conhecimento, interface,
   separação sistema × agentes, perfis e escopos. Isso tem evidência [R-GPU]/[R-CPU] ou é verificável [D].
2. A competência central do projeto — **responder com fundamento em documentos e aplicar regras** — **nunca passou
   num uso real exigente**. A regressão da ficha (M16.2) continua sem uma resposta correta com modelo real.
3. Desde a sessão 11 o produto cresceu em **largura** (quatro cérebros, agentes, voz, rotinas, cognição), mas
   quase toda essa largura só foi validada com modelo simulado. O princípio 1 do CLAUDE.md ("não avance sem o
   critério de saída medido com modelo real") **não foi cumprido na prática**.
4. O ciclo recorrente é: falha no uso real → hipótese → ajuste de prompt/ferramenta → testes simulados verdes →
   validação real escassa (CPU: 10–18 min por chamada) → nova falha no uso real.
5. Recomendação: **congelar a largura**, montar um **conjunto fixo de casos reais executado no PC de referência**
   (não aqui) e só aceitar mudanças que melhorem esse conjunto. Detalhes na §11.

---

## 2. O que efetivamente funciona (com evidência)
| Capacidade | Evidência |
|---|---|
| Laço único com tool-calling nativo (pivô da sessão 8/9) | [R-GPU] piloto 8b: núcleo 18/21 respostas válidas, 5 s médios; Brain Lab 6/12 com 16 falhas de formato |
| Documentos curtos no contexto | [R-GPU] braço "contexto" 13/14 (fixtures pequenas; não vale para livros) |
| Conhecimento geral sem documentos | [R-GPU] braço "bare" 13/14 |
| Separação sistema × agentes; contagem de integrantes vinda do sistema | [R-CPU] S13/S14: "quantos agentes há?" 3/3 após a correção (0/3 antes) |
| Reconhecimento e `registrar_tratamento` | [R-CPU] S14: 2/2 |
| Perguntas simples sem ferramenta desnecessária | [R-CPU] S14, M16.1: 15% de 240 / 25% de 80 diretas |
| Coordenador encerra após fato respondido | [R-CPU] S15: 2/2 (formato de saída inconsistente) |
| Importação de PDF sem travar o servidor, eventos ao vivo | [R-GPU] relato da sessão 4 → corrigido e [D] |
| Base SQLite, FTS5, RRF, memória tipada, escopos por perfil/agente | [D] (comportamento de armazenamento, não de inteligência) |
| Interface Dark Matter, navegação, contrato versionado | [S] Chromium + uso real relatado pela pessoa (abre e conversa) |
| Sem invenção por falha técnica (resposta vazia / chamada mal formada) | [R-CPU] M16.2 rodada 1 inventou; rodadas 2–4 não inventaram |
| Sem estouro de janela por esquemas | [R-CPU] M16.2 rodada 2 estourou; rodada 3 fez 11 consultas sem estourar |

## 3. Implementado, mas não funciona adequadamente
| Item | Situação | Evidência |
|---|---|---|
| Aplicar regras de um livro longo (ficha) | nunca correto no uso real | conversa exportada; [R-CPU] 4 rodadas M16.2 sem resposta correta |
| Convergência de buscas | 11 consultas sem concluir; nota de convergência **não observada** em uso | [R-CPU] rodadas 3 e 4 |
| Autocorreção ao ser contestado | não reconsultou; devolveu perguntas | [R-CPU] rodada 1, turno 2 |
| Adoção espontânea das ferramentas cognitivas | 1 adoção em 5 casos (raciocínio baixo) | [R-CPU] M16.1 `m16_modelo_real.jsonl` |
| Chamadas no formato harmony | canais mal formados recorrentes | [R-GPU] 8b (colisão `python`), [R-CPU] M16.2 |
| Recusas indevidas | origem nos pesos; contexto interpretativo piorou | [R-CPU] S13, branch experimental descartada |
| Notícias e clima | nunca rodaram com internet real | proxy 403 neste ambiente |

## 4. Validado só com testes simulados
Voz (STT/TTS, fila, eco — só microfone falso e transcrição simulada), percepção (visão e áudio), documentos de saída
(docx/pdf/gráficos — execução do sandbox [D], escolha pelo modelo nunca medida), reflexão e evolução dos agentes,
conversa coletiva além do primeiro passo, rotinas executando de ponta a ponta, tarefas/revisão, planos, projetos,
decisão, investigação, consolidação da memória, `aprofundar`, Central do Sistema na GPU real.
**Dimensão:** ~280 testes no núcleo e ~1.400 no produto; a maioria verifica encanamento. Os registros com modelo real
somam algumas dezenas de chamadas, quase todas só da **primeira etapa** do laço.

## 5. Problemas recorrentes
1. **Preencher com o plausível o que não leu** (sessões 5–7 "fonte falsa", 8b braço bare 1/14 com documentos,
   conversa da ficha, M16.2 rodada 1). Mitigado por proveniência; não resolvido.
2. **Formato de chamada do gpt-oss** (8b, M16.2). Mitigado por avisos e tolerância; recorrente.
3. **Pouca iniciativa para usar ferramentas especializadas** (M16.1) e, no extremo oposto, **busca sem fim**
   (M16.2). O modelo não calibra o esforço sozinho.
4. **Extração incompleta de livros** (quadros laterais, tabelas → a ficha do Ocultista não está no TXT extraído).
5. **Ajustes de prompt sem medição comparativa**: v1/v2 na M16.1, contexto interpretativo na S13, blocos novos a
   cada sessão. O prompt de sistema chegou a ~6,3 mil tokens, mais ~3,8 mil de esquemas.
6. **Correções "verdes" no simulado que não se confirmam no uso real** (a regressão da ficha foi relatada depois de
   várias sessões de testes verdes).

## 6. Alterações arquiteturais com melhoria comprovada
| Alteração | Medida |
|---|---|
| Substituir o Brain Lab pelo laço mínimo (S8/S9) | [R-GPU] 18/21 vs 6/12, latência 5 s vs 25 s |
| Composição e contagem vindas do sistema (S13/S14) | [R-CPU] 0/3 → 3/3 |
| Revogar a conversa neutra (S14) | [R-CPU] autoria correta em todas as execuções |
| Aviso de resposta vazia sem "escreva a resposta final" (M16.2) | [R-CPU] invenção por falha técnica 1 → 0 |
| `_fit` reservando esquemas (M16.2) | [R-CPU] estouro 1 → 0 |
| Importação fora do laço de eventos (S4) | [R-GPU] travamento relatado → resolvido |

## 7. Complexidade sem benefício demonstrado
Não é juízo de valor sobre o que a pessoa pediu: é a falta de evidência de ganho no uso real.
- **8 ferramentas cognitivas** (`cognicao.py` 699 linhas, `metacognicao.py` 332): ~1,9 mil tokens por chamada,
  adoção 1/5. Custo certo, benefício não medido.
- **Motor de rotinas** (520 linhas) e **atualidades** (273): nunca executados com internet real.
- **Coordenador coletivo + reflexão**: chamadas extras ao mesmo modelo na mesma GPU; qualidade real não medida.
- **Camadas de aviso no laço** (proveniência, recuperação, convergência, formato, vazio): cada uma é pequena e
  justificada por um caso real, mas somadas tornam o comportamento difícil de prever sem medição.
- **Prompt de sistema** acumulado por sessão (regras de agentes, Reconhecimento, tempo, cognição, documentos,
  contestação): crescimento contínuo sem A/B.
- `tools.py` (1.257 linhas) e `service.py` (1.062) concentram responsabilidades; o núcleo "mínimo" tem ~10,5 mil linhas.

## 8. Onde está cada limitação
**Modelo (gpt-oss:20b):** formato harmony frágil; recusas vindas dos pesos; pouca iniciativa de ferramentas no
raciocínio baixo; preferência pelo plausível; leitura literal de pedidos ambíguos ("20% de morte" = "chance de
morte"); dificuldade de parar de buscar.

**Arquitetura:** ~10 mil tokens fixos (prompt + esquemas) antes de qualquer conteúdo; 25 ferramentas oferecidas em
toda chamada aumentam o custo de seleção; o limite de etapas é a única proteção contra laços; citação conferida só
para `[dN:cM]`; uma GPU disputada por chat, coordenador, títulos, reflexão, embeddings, visão e voz; o bloco de tempo
no prompt de sistema muda a cada minuto e provavelmente reduz o reaproveitamento do prefixo entre turnos ([L],
não medido).

**Ingestão e recuperação:** TXT sem paginação; quadros e barras laterais perdidos; tabelas cortadas por trechos de
1.200 caracteres; título de tabela sem conteúdo; blocos numéricos (estatísticas de classe) mal servidos por
BM25/embeddings; não existe medição da qualidade de extração do livro real.

## 9. Causas ainda indeterminadas
- Se o PDF original, via Docling no Windows, extrai o quadro do Ocultista (PV/PE/SAN).
- Como o gpt-oss se comporta na GPU com raciocínio médio e janela de 32k neste fluxo (as rodadas M16.2 foram em CPU
  com 16k).
- Se as notas de convergência e o registro de proveniência mudam o comportamento real (não observado).
- Se a conversa exportada da ficha rodou numa versão anterior à sessão 14 (provável, não confirmado).
- A qualidade real do coordenador, da reflexão e da voz.
- Uso de VRAM real com 32k de contexto mais os modelos auxiliares (§10).

## 10. Uso do hardware de referência
Não há medição suficiente para afirmar que o hardware é bem usado. Fatos: gpt-oss:20b MXFP4 ocupa ~13 GB dos 16 GB;
o produto pede `num_ctx` 32.768; whisper, TTS, embeddings e o modelo de visão disputam a mesma GPU (visão com
`keep_alive: 0`); toda chamada carrega ~10 mil tokens fixos; títulos, coordenador e reflexão são chamadas extras.
As únicas latências medidas na GPU são do piloto 8b (5–25 s por caso). **Indeterminado**: se parte do modelo ou do
KV cache transborda para a CPU com 32k e modelos auxiliares carregados, e quanto do prefixo é reaproveitado entre
turnos. Esta é a primeira medição a fazer, porque o custo de cada experimento depende dela.

## 11. A arquitetura é adequada?
**O núcleo, sim**: um laço único com ferramentas e proveniência é o desenho certo e foi o único com ganho real
comprovado. **O que está inadequado é a proporção**: muita superfície (ferramentas, blocos de prompt, subsistemas)
para um modelo de 20B numa GPU de 16 GB, sem a competência documental de base comprovada.

Candidatos a **simplificar** (decisão da pessoa, nada foi alterado): oferecer as ferramentas cognitivas só quando
habilitadas em Configurações (ou num conjunto reduzido) até haver adoção medida; reduzir o prompt de sistema a
regras com evidência de efeito; mover o tempo para o fim do contexto (mensagem final) para preservar o prefixo.
**Substituir/fortalecer**: extração de livros (tabelas e quadros) antes de qualquer melhoria de raciocínio.
**Remover**: nada sem medição; o `/classico` e o Brain Lab já estão isolados.

## 12. Metodologia
- **Custo da validação em CPU:** 10–18 min por chamada, 1–2 h por caso, limite de 2 h por execução. Em toda a M16.2
  foram ~25 chamadas reais e **nenhuma resposta final correta**. A CPU deste ambiente serve para reproduzir falhas de
  formato e de contexto, **não** para validar competência.
- **Testes simulados:** úteis para contratos, privacidade, escopos e regressões de encanamento; inúteis como prova
  de inteligência. A proporção (~1.700 simulados/determinísticos para dezenas de chamadas reais) gerou falsa
  sensação de progresso nos relatórios de "tudo verde".
- **Prompts:** alterados em quase todas as sessões, sem conjunto fixo de comparação; efeito real raramente medido.
- **Complexidade:** cada sessão entregou várias frentes ("agrupar implementações"); o roteiro avançou por
  número de sessão mais do que por critério de saída medido.
- **Laço de retorno:** depende de conversas exportadas pela pessoa, que chegam depois de várias entregas, e de
  versões possivelmente desatualizadas no Windows.

## 13. Matriz consolidada dos quatro cérebros
| Cérebro | Implementação | Integração | Funcionamento comprovado (modelo real) | Limitações |
|---|---|---|---|---|
| **Cognitivo** | amplo: busca por modo, memória tipada, projetos, relações, planos, decisão, investigação, aprendizado, metacognição, proveniência | ferramentas do laço único; Configurações › Cognição; Tarefas | parcial: perguntas simples e escolha da 1ª ferramenta [R-CPU]; documentos curtos [R-GPU]; **aplicação de regras de livro: não**; adoção cognitiva 1/5 | modelo pouco proativo; busca sem convergência; extração; nada medido na GPU com raciocínio médio. **Não concluído.** |
| **Execução** | sandbox de processo-filho, `executar_codigo`, gráficos, xlsx/docx/pdf, arquivos, tarefas, rotinas | ferramentas do laço; Atividades | sandbox [D]; 8b: **zero** chamadas `python` bem-sucedidas (nome colidia) → renomeado, nova medição na GPU inexistente | escolha pelo modelo não medida; rotinas e internet nunca em uso real |
| **Percepção** | visão (modelo auxiliar), áudio (whisper), voz contínua com VAD | anexos e voz na interface | **nenhuma** evidência com modelo real | disputa de VRAM; tarefa S12-B (STT/VAD) pendente |
| **Comunicação** | agentes com memória própria, conversa coletiva, coordenador, voz por agente, Reconhecimento | núcleo da interface (Conversas, Integrantes) | autoria, contagem, tratamento, encerramento do coordenador [R-CPU] | qualidade de conversa longa, reflexão e voz real não medidas; formato do coordenador inconsistente |

## 14. Por que os problemas fundamentais continuam
1. **A competência de base não tem critério de saída executado no hardware real.** Sem ele, cada sessão "fecha" com
   testes simulados verdes, e a fase seguinte começa sobre uma base não comprovada.
2. **O ambiente de desenvolvimento não roda o produto como a pessoa roda** (sem GPU, sem Windows, sem o PDF, sem
   internet). A validação real chega tarde, pela pessoa, sobre versões já superadas.
3. **Correções no prompt são baratas de fazer e caras de medir**; por isso foram feitas muitas e medidas poucas.
4. **Largura antes de profundidade**: as demandas de produto (agentes, voz, rotinas, cognição) entraram antes que
   "ler e aplicar um documento" funcionasse.
5. **O gargalo pode estar antes do modelo** (extração do livro), e isso nunca foi medido com o arquivo real.

## 15. Recomendação para continuar com eficiência
1. **Congelar novas capacidades** até um critério de saída simples ser atingido no PC de referência.
2. **Conjunto fixo de 10–15 casos reais** (ficha explícita, consulta de tabela, cálculo com regras, insuficiência,
   contestação, página impressa, pergunta simples, agente/integrantes), com gabarito escrito pela pessoa a partir do
   livro, executado por **um script no Windows/GPU** (`.bat`), que grava `jsonl` como o desta sessão. É o único
   número que conta; nunca altere o gabarito.
3. **Medir a extração primeiro**: para cada caso, o trecho que contém a resposta existe na base? Se não existe,
   corrija a ingestão; não mexa no prompt.
4. **Cada mudança = um A/B nesse conjunto.** Sem melhora, reverter. Isso vale para prompt, esquemas seletivos e
   ferramentas cognitivas.
5. **Medir o hardware uma vez** (VRAM, tokens/s, reaproveitamento do prefixo, efeito de 16k vs 32k) e escolher a
   configuração pelos números.
6. **Usar a CPU deste ambiente só para reproduzir falhas de formato e contexto**, nunca como validação de
   competência.
7. Manter as sessões curtas e de **uma frente**, com a próxima decisão dependente do número do conjunto real.

A Cognição **não está concluída**. A M16.3 não foi iniciada.
