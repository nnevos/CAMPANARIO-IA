# AUDIT_PROGRESS — Campanário (base recebida: R3.21; entregas: R3.22, R3.23)

> Atualizado ao fim da sessão. Próxima sessão: começar pela seção "PRÓXIMAS ETAPAS".

## Estado do código
Árvore consistente, testes: ver `docs/operations/RESULTADOS_TESTES_R322.md`. Nenhum dado pessoal tocado
(o ZIP recebido continha `.env` e uma pasta com bancos SQLite do Windows: NÃO foram lidos nem reempacotados).

## Achados CONFIRMADOS e corrigidos (com teste)
| # | Falha | Evidência | Correção | Teste |
|---|-------|-----------|----------|-------|
| 1 | Dica de documento só casava com nome do arquivo → 0 documentos lidos | repro: `not_found`, `searched_documents=0` | seleção por nome → conteúdo → toda a biblioteca (com aviso) | `test_causa_raiz_dica...` |
| 2 | Superlativo devolvia 1º trecho (VD 80 em vez de 350) | repro com fixture | enumera categoria, lê rótulo numérico, ordena, declara critério; ambíguo → pergunta | `test_superlativo...` |
| 3 | Flexão/comandos zeravam cobertura | "criaturas de morte" falhava | stemming leve + BM25 + FTS5 prefixo | `test_criterio_citado...` |
| 4 | Falhas indistinguíveis (`None`) | — | `DocumentLookupFailure` com motivo; resposta fixa sem modelo | `test_ausencia_de_informacao...` |
| 5 | PDF 2 colunas e tabela de PDF misturavam classes | repro reportlab | leitura por colunas; `focus_table_row` exige dono da tabela | `test_linha_da_tabela...` |
| 6 | "no sistema de X…" sem "arquivo" ia ao modelo (invenção) | `model_calls=1`, resposta "Anjos…" | `implicit_document_request` (só se a biblioteca tem doc de X) | `test_morgana_e_todd...` |
| 7 | Entidade ausente recebia tabela de outra classe | "Investigador" → linha do Combatente | termo ausente → abstenção + gate `assess_explicit_answer` | `test_classe_inexistente...` |
| 8 | Análise caía em "describe" genérico | pedido ≠ resposta | `plan_operation` + 7 operações novas, esclarecimento | `test_r316_analise_dados.py` |
| 9 | Ação descrita ≠ executada sem checagem | grep: só no casework | `action_claims.py` + campo no trace | `test_detector_de_acao...` |
| 10 | Sem rastreio ponta a ponta | — | `chat/trace.py` (off por padrão, redação, 0600) | `test_rastreamento...` |

## Efeito colateral encontrado (não corrigido)
Rodar testes com o `.env` do usuário no diretório atual faz o app usar `DATA_DIR=C:\Users\...` e criar uma pasta
com nome literal no Linux (isolamento de testes fraco). Recomenda-se testes com `.env` ignorado.

## NÃO auditado nesta sessão (declarado, não escondido)
- Memória: contaminação por memória antiga, hierarquia documento > memória > modelo.
- Cérebros: quais têm ferramenta concreta × só prompt; chamadas LLM redundantes; simplificação.
- Comparação com projetos externos (AnythingLLM etc.): não estavam no ZIP.
- Ollama real: modelos, janela de contexto, saída estruturada, métricas lexical×semântica×híbrida.
- Livro real de Ordem Paranormal (só fixtures sintéticas rotuladas).
- OCR/PDF digitalizado com Tesseract real; tabelas de PDF com bordas complexas / células mescladas.
- Bloqueio visível de "ação descrita sem execução" no chat (hoje só registra no trace).
- Interpretação multi-página (relacionar tabela + descrição em páginas distintas).

## PRÓXIMAS ETAPAS (ordem sugerida)
1. Homologar R3.22 no Windows com o livro real; rodar `CAMPANARIO_TRACE_LEVEL=full` numa pergunta e enviar o trace.
2. Auditoria de memória/hierarquia de fontes (grep em `chat/service.py` por contexto injetado antes do documento).
3. Mapear cada cérebro: ferramenta real ou prompt; remover/ fundir os que só simulam.
4. Bloquear/anotar na tela a ação não executada (`action_claims`) antes da persistência.
5. Planejador LLM opcional que gera plano JSON validado contra o schema (executa `data.analyze`), mantendo cálculo determinístico.
6. Ollama real: medir métricas por classe de pergunta; só então avaliar embeddings.


## Sessão 3 — R3.23: "o sistema virou recusador" (feedback do usuário confirmado)
Pergunta do usuário: "Qual a arma mais forte em Ordem Paranormal?" → "Não encontrei evidências suficientes…".

**Rastreio (reproduzido com fixture sintética de tabela de armas, sem código específico de jogo):**
- Documentos consultados: sim (selecionados corretamente). Busca: retrieval encontrou a seção.
- Tabela de armas: encontrada como texto, **mas nenhum componente sabia ler tabela**: `compare_items` (R3.16)
  exigia "RÓTULO número" por seção → "0 itens comparáveis" → `DocumentLookupFailure`.
- Decomposição / cálculo / ferramenta de análise: nenhum foi tentado (não existiam para tabelas).
- Quem interrompeu: `search_document` ao receber `comparison.status != ranked`; a mensagem final era genérica.
- Causa: **ausência de capacidade analítica sobre tabelas**, agravada por política de recusa precoce (eu a criei).

**Correções (com testes `test_r323_analise_tabelas.py`, 10 casos):** ver CHANGELOG_R323.md. Resumo: extração e tipagem de tabelas,
critérios por coluna/adjetivo, cálculo determinístico, conclusão com premissas/limites, investigação com até 6 tentativas,
explicação específica quando falha, consulta de célula, PDF de colunas sem perder tabelas, "conceito ausente" dito explicitamente.

**Limites honestos:** ainda não há planejador de perguntas multi-etapa nem cruzamento entre documentos/páginas;
critérios por adjetivo cobrem só 7 ideias genéricas; hipóteses/inferências são apresentadas como "premissas", não exploradas em ramos.

## PRÓXIMAS ETAPAS (atualizado)
1. Homologar R3.23 no Windows com o livro real (tabela de armas real: conferir se vem como texto/tabela ou imagem). Enviar trace `full`.
2. Planejador de perguntas: decompor "qual a melhor build/arma contra X" em sub-consultas (tabela A + tabela B) e cruzar.
3. Cruzamento de tabelas por chave entre documentos/páginas (reutilizar `data.analyze` operação `cross`).
4. Auditoria de memória/hierarquia de fontes e dos cérebros (pendente desde a sessão 2).
5. Ollama real: usar o modelo SÓ para expressão e para propor plano estruturado validado; medir.
6. Bloqueio visível de "ação descrita sem execução".
