# M16.12 — Opções de reestruturação

Critérios, em ordem de prioridade:
1. confiabilidade;
2. compreensão de documentos;
3. fidelidade;
4. raciocínio;
5. offline;
6. eficiência de contexto;
7. recursos;
8. simplicidade;
9. manutenção;
10. modularidade.

Para cada opção: o que muda, o que fica, causas atacadas, riscos, custo, dados, reversão e evidência esperada.

## A. Evoluir o atual (continuar com correções incrementais)
- **Muda:** mais instruções, avisos e ajustes de coordenação, como da M16.3 até a M16.11.
- **Fica:** tudo.
- **Causas atacadas:** nenhuma causa-raiz (CR1–CR7). Ataca sintomas.
- **Evidência histórica:** nove subetapas; o número de turnos sem consulta **subiu** (29 → 34); zero adoção
  cognitiva.
- **Risco:** alto, de estagnação. **Custo** baixo por etapa e alto acumulado. **Dados:** nenhuma migração.
- **Veredito: rejeitar** como estratégia principal.

## B. Reestruturação profunda do núcleo e do produto
- **Muda:**
  - o motor de turno vira um fluxo explícito (rota → evidência → resposta → verificação → registro);
  - a coordenação vira configuração mais uma classificação estruturada;
  - a memória passa a ser escrita pelo sistema;
  - o legado sai do servidor;
  - a Cognição é refeita.
- **Fica:** DB, ingestão, busca, sandbox, verificação, interface, perfis e agentes.
- **Causas:** CR1–CR7.
- **Risco:** médio. Toca em muitas frentes ao mesmo tempo, e a regressão é difícil de atribuir.
- **Custo:** alto (várias etapas grandes). **Dados:** migração aditiva.
- **Veredito:** certo no destino, arriscado se feito de uma vez.

## C. Só reconstruir a Cognição
- **Muda:** as oito ferramentas cognitivas viram processos (planejar, decidir, estudar).
- **Fica:** o laço atual.
- **Causas:** CR6 em parte. **Não** ataca a CR1 (falta de consulta), que é a maior fonte de erro.
- **Veredito: insuficiente.** A Cognição atual falha porque *nada* é processo no laço, não por causa da
  Cognição em si.

## D. Recomeçar do zero
- **Muda:** tudo.
- **Riscos:**
  - joga fora o que está medido e funciona: estrutura 20/20, recuperação 10/10, verificação de citação,
    privacidade, interface;
  - meses sem produto;
  - a mesma armadilha pode voltar se o método não mudar.
- **Veredito: rejeitar.** O problema não está nos tijolos; está em quem decide o procedimento e em como se mede.

## E. Híbrida (recomendada): novo motor de turno sobre a infraestrutura preservada, em etapas com A/B
- **Muda:**
  1. **Motor de turno v2**, ao lado do atual (`motor = "v1" | "v2"` em Configurações; v1 continua padrão até o
     v2 vencer no conjunto fixo). Cerca de 300–500 linhas.
  2. Contexto enxuto por rota: o prompt base cai de cerca de 4,9 mil para menos de 1,5 mil tokens; só as
     ferramentas da rota (3–6).
  3. Coordenação por configuração: Morgana responde por padrão, os outros quando chamados (decidido pela
     classificação estruturada, não por regex), debate quando pedido. Sem a chamada do coordenador por
     mensagem.
  4. Memória pós-turno pelo sistema (extração estruturada → "a confirmar"); resumo de conversa estruturado.
  5. A Cognição reduzida ao que tem processo: **leitura de documento longo** (estudo conduzido pelo sistema),
     **tarefa em etapas** (plano estruturado executado pelo motor, aprovado pela pessoa) e **decisão**
     (comparação com intervalo). Projetos, relações e investigações ficam como dados da interface, não como
     ferramentas do modelo.
  6. O legado sai do servidor depois que a voz e o celular migrarem.
- **Fica:** DB (aditivo), ingestão, store, estudo (motor), sandbox, verificação de citação, registro de
  fontes, perfis, agentes, memória (armazenamento), interface, baterias.
- **Causas:** CR1 (garantia de evidência), CR2 (contexto por rota), CR3 (medição E0), CR4 (critério A/B por
  etapa), CR5, CR6 e CR7.
- **Riscos:**
  - evidência pré-carregada irrelevante custando contexto ou distraindo o modelo. Mitigação: limiar medido,
    teto de tokens, evidência no fim do contexto; o modelo continua podendo buscar mais;
  - virar mais uma camada. Mitigação: o v2 **substitui** o v1 quando vencer, e o v1 é removido depois.
- **Custo:** 4–5 etapas grandes, cada uma com uma rodada real no PC de referência.
- **Dados:** sem reindexação obrigatória; tabelas novas aditivas.
- **Reversão:** chave `motor` em Configurações; branch dedicada; o v1 intacto até a substituição.
- **Evidência esperada** (a medir, não prometida):
  - turnos sem consulta em perguntas sobre documentos perto de zero, por construção;
  - erros caem na proporção em que vinham da falta de consulta (26 de 33 na M16.9).

## Como eu construiria hoje
Um motor de turno pequeno e explícito, com **o sistema conduzindo o procedimento e o modelo conduzindo o
conteúdo**:

1. **Evidência antecipada, sem inferência extra:** toda mensagem cuja conversa tem acesso à biblioteca passa pela
   busca híbrida, que já existe e custa milissegundos, sem chamada ao modelo. Os trechos acima de um limiar de
   relevância entram como "evidência pré-carregada", com o caminho de títulos. É um escore numérico de
   recuperação, não regex nem palavra-chave. Os trechos da mesma seção são juntados, para que a seção inteira
   seja lida. O modelo continua livre para buscar mais.
   - **Conflito com uma regra registrada:** o CLAUDE.md proíbe "inferência extra obrigatória por mensagem". Por
     isso a rota **não** é uma chamada nova.
   - Em conversa com vários agentes, a chamada do coordenador que já existe é **substituída** por uma
     classificação estruturada (JSON Schema do Ollama, raciocínio baixo): destinatário, debate pedido ou não, e
     se a pessoa espera dados da biblioteca. Saldo de chamadas: zero ou negativo.
2. O limiar e o tamanho da evidência saem da medição: recuperação no top-k do conjunto fixo e, se houver ganho
   medido, um reranker local.
3. A resposta é gerada sobre um contexto curto, com a evidência no fim, perto da pergunta.
4. O verificador existente confere as citações. Uma única reescrita se faltar sustentação.
5. Depois da resposta, a extração de memória e o resumo estruturado entram numa fila em segundo plano.
6. Ações (código, arquivos, web) usam o laço de ferramentas atual, restrito às ferramentas da rota.
7. Tudo medido num conjunto fixo no PC real antes de virar padrão.

É o padrão PaperQA2 / Adaptive-RAG / "workflows primeiro", com a infraestrutura que o Campanário já tem.
