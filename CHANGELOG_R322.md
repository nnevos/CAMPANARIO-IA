# CHANGELOG R3.22

## R3.22 — Auditoria do núcleo de informação (portou e ampliou a R3.16 sobre a R3.21)

**Causas-raiz confirmadas (teste reproduz a falha antes da correção):**
1. Dica de documento só casava com o NOME do arquivo → busca lia 0 documentos ("não encontrei").
2. Pergunta superlativa devolvia o primeiro trecho lexical (ex.: criatura de VD 80 em vez de VD 350).
3. Palavras de comando/flexão descartavam o trecho certo (criaturas × criatura).
4. Falha de indexação, biblioteca vazia e ausência de informação eram indistinguíveis (`None`).
5. PDF de 2 colunas intercalava as fichas; tabela de PDF devolvia a página inteira (classe errada possível).
6. Pergunta sobre "o sistema/livro de X" SEM a palavra "arquivo" ia direto ao modelo, que respondia de memória (é o caminho do "Anjos/Arcanix/Moloch"). Agora, se a biblioteca tem documento de X, vira consulta documental.
7. Entidade ausente do livro ("Investigador 20% NEX") recebia a tabela de OUTRA classe. Agora: linha de tabela só responde se o título da tabela casa com a classe pedida; termo-entidade ausente em todo o texto → abstenção explicada.
8. Análise de dados: pedido não reconhecido caía em "describe" (estatísticas genéricas apresentadas como resposta). Agora pede esclarecimento; novas operações determinísticas: contagem, média, mín/máx, top-N, duplicados, participação %, cruzamento de planilhas.
9. Chat livre não distinguia ação executada de ação apenas descrita: detector `action_claims` + rastreamento.

**Contratos:** `library.retrieve` (status, selection, comparison, missing_terms, topic_only), `library.catalog`, `DocumentLookupFailure` (motivo), `trail` em `document_sections` (aditivo), `data.analyze` (+count/mean/min/max/top/duplicates/share/cross), rastreamento opcional `CAMPANARIO_TRACE_DIR`/`CAMPANARIO_TRACE_LEVEL` (minimal|full, redação de segredos, 0600).

**Limitações / pendências reais:** sem sinônimos nem semântica (embeddings não homologados); Ollama real, livro real de Ordem Paranormal e Windows não testados; detector de ação descrita só registra (não bloqueia a tela); memória conversacional, hierarquia de fontes, comparação com AnythingLLM e simplificação de cérebros NÃO foram auditadas nesta sessão (ver AUDIT_PROGRESS.md).

**Rollback:** reverter os arquivos do ZIP incremental; coluna `trail` pode permanecer.
