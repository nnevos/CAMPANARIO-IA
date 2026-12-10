# M17 — Comparativo V3 × V4

| Aspecto | V3 (3.2.11) | V4 (4.0.0-rc1) | Evidência |
|---|---|---|---|
| Quem decide consultar a biblioteca | O modelo, por iniciativa | O sistema; o modelo só complementa | [D/S] |
| Consultas | As que o modelo escrever | Mensagem original + pergunta autônoma + até 4 do modelo, fundidas (RRF) | [D] |
| Contexto fixo por chamada | ~12,5 mil tokens (sistema 4.962 + 30 esquemas, 7.588) | ~1,5 mil nas estratégias documentais; ~4,7 mil em tarefa | [D] |
| Onde fica a evidência | Nos resultados de ferramenta, se houver | Bloco "evidência recuperada pelo sistema" no fim, perto da pergunta | [S] |
| Coordenação do grupo | 1 chamada de coordenador por fala (até 3, ou 8 em discussão) | 1 compreensão estruturada por mensagem; seleção determinística | [D] código |
| Quem responde | O coordenador escolhe; Todd abria a maioria (M16.10) | Morgana por padrão; Todd quando chamado; uma vez | [S] |
| Debate | Gatilho do coordenador | Só pedido, com limite configurável | [S] |
| Sem agentes | HTTP 409, sem resposta (sessão 14) | Modo neutro: o sistema responde (D8) | [S] |
| Verificação | Citação sem leitura, sustentação e aspas (uma revisão) | O mesmo + números sem origem + documental sem citação, ainda uma correção no máximo | [S] |
| Memória da conversa longa | Resumo em texto | Estado estruturado com regra de fonte; o resumo continua gravado | [D] |
| Memória da pessoa | `lembrar` pelo modelo | O mesmo + extração literal "a confirmar" | [S] |
| Planos | Aprovados, mas ninguém os executava | Executados pelo sistema, com evidência por etapa | [S] |
| Documentos | Proveniência básica | + estado documental, metadados de autoridade, aviso de fórmulas | [D/S] |
| Backup e migração | Nenhum | Backup verificado, ensaio em cópia, restauração | [D] |
| Rastro | `meta` da mensagem | + `meta.v4` e tabela `v4_turnos` | [S] |
| Qualidade com o modelo real | M16.10: erros dominados por turnos sem consulta | **Não medida** | pendente [R] |
