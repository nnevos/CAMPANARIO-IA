# M17 E5 — Validação final

## Critérios de aceite (§44)
Classes de evidência:
- **[D]** determinístico;
- **[S]** simulado;
- **[R]** modelo real.

| Critério | Meta | Situação | Evidência |
|---|---|---|---|
| Acerto documental | ≥90% | **Não comprovado** | Exige [R], experimento C |
| Respostas sustentadas | ≥95% | **Não comprovado** | Exige [R] |
| Recuperação | 100% | **Atendido na m168 dev+val (16/16) [D].** **Não atendido** nos fatos da m169, só lexical (113/147). | Embeddings não medidos |
| Detecção de informação ausente | ≥90% | **Não comprovado** | O procedimento avisa "evidência vazia" [S]; a resposta exige [R] |
| Cálculos exatos | 100% | **Não comprovado** | `executar_codigo` mantido; números sem origem conferidos [D]; exige [R] |
| Números inventados | 0 | **Conferência implementada [D/S].** O resultado exige [R]. | `numeros_sem_origem` |
| Falas extras | 0 | **Atendido por desenho [S]:** uma resposta por padrão, debate só pedido | testes de habitantes |
| Modo neutro | 100% | **Atendido [S]** (núcleo e navegador) | testes e Playwright |
| Violações de escopo | 0 | **Não medido** em uso real. Permissões herdadas da V3 sem mudança [D]. | — |
| Dependências externas obrigatórias | 0 | **Atendido [D]** | nenhuma dependência nova |
| Perda de dados | 0 | **Atendido em dados de teste [D].** Dados reais: ensaio pendente. | `test_backup_ensaio_e_restauracao_sem_perda` |
| Regressões críticas | 0 | **Atendido [D]:** núcleo 388/388 (1 ignorado); produto com as mesmas 25 falhas antigas | suítes completas |

## Conclusão honesta
- **Implementado e verificado de forma determinística e simulada:** o procedimento V4 completo, a integração, a
  migração e a reversão.
- **Não comprovado:** a melhora da qualidade cognitiva com o modelo real.
  - A versão fica como **4.0.0-rc1**.
  - A promoção a 4.0.0 depende dos experimentos do `M17_LABORATORIO.bat`:
    1. dev e val;
    2. depois o final, uma única vez.
