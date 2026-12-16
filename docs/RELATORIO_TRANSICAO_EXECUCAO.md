# Relatório de transição Cognição → Execução (Fase 0, 10/12/2026)

Proposta, **não implementada**. Base: auditoria de 10/12 (`AUDITORIA_COGNICAO_EXECUCAO_2026-12-10.md`, fora do repositório,
P1–P8), o código em 4.0.0-rc6 e as medições da Fase 0 (`docs/RELATORIO_ENCERRAMENTO_COGNICAO.md`).

Legenda de evidência: **[R]** medido com modelo real · **[D]** teste determinístico ou simulado · **[S]** leitura de
código · **[N]** não verificado.

## 1. Prontidão arquitetural (P1–P8)

| # | Problema (auditoria) | Estado em rc6 | Evidência |
|---|---|---|---|
| P1 | Dois pipelines de fala (rotinas e `/continuar` no v3) | **Resolvido no motor padrão.** `apresentar_rotina` e `continuar` chamam `MotorV4.apresentar`/`MotorV4.continuar`, que usam o mesmo `_fala` (mesma verificação, mesmo registro `v4_turnos`). Nenhum segundo executor foi criado. O v3 só roda com `motor: v3` (reversão). | [D] `tests/test_rc6.py` (o v3 é trocado por uma função que falha se for chamada); [R] `indep4` e "Bom dia" com modelo real (ver relatório de encerramento) |
| P2 | `Campanario` objeto-deus; V4 usa partes privadas | **Não resolvido.** O rc6 não aumentou o acoplamento (os pontos novos usam `camp.participantes`, `camp.db`, `camp.trava`, `camp.cancels`), mas `motor.py` continua usando `_history`, `_historico_grupo`, `_coord_chat`. | [S] |
| P3 | Três executores sem contrato (laço, planos, rotinas) | **Parcial.** A apresentação de rotinas agora é um turno V4, mas as ações das rotinas (`rotinas._acao`), as etapas de plano (`v4/planos.py`) e o laço continuam com registros separados. | [S] |
| P4 | Sem fronteira de efeito por ferramenta | **Não resolvido** (não bloqueia hoje: não há ferramenta com efeito externo além da web, que tem portão por conversa/rotina). Bloqueia a Execução. | [S] `tools.py` |
| P5 | Estratégia `tarefa` com 15 ferramentas | **Não resolvido.** Continua com 15 ferramentas. | [S] `v4/motor.py:FERRAMENTAS` |
| P6 | v3 inteiro como segunda fonte de verdade | **Parcial.** O v3 não é mais alcançado por nenhum caminho com `motor: v4`, mas o código continua (reversão pedida). Critério para remover: uma versão em uso normal sem reverter. | [D] |
| P7 | Catálogo e roteiro desatualizados | **Resolvido nesta fase** (catálogo 4.0.0-rc6, roteiro com o estado real e a renumeração M17=V4). | documentos |
| P8 | Uma trava por modelo como único controle de concorrência | **Não resolvido; quantificado.** Ver §2. | [R] |

## 2. Concorrência (P8): medição e alternativas

Medição em `docs/RELATORIO_ENCERRAMENTO_COGNICAO.md` §6 (saudação ociosa × durante o estudo de um documento).
Alternativas, da mais barata para a mais cara (nenhuma implementada):

| Alternativa | O que muda | Custo | Risco |
|---|---|---|---|
| A. Conversa no 4b enquanto o especialista está ocupado | `trava("conversa")` tenta o `gpu_lock` sem esperar; se estiver ocupado, responde pelo perfil rápido (4b) | pequeno (algumas linhas em `MotorV4._fala`) | volta o 4b, que inventava mais (medido no rc5) só nesses momentos; a interface precisa dizer qual modelo respondeu |
| B. Unidades de estudo menores | o estudo **já** libera o `gpu_lock` entre unidades (`service.py`, `vez=self.gpu_lock`): a espera medida (10,4 s e 20,5 s) é o resto da unidade em curso; unidades menores (ou a ficha gerada em partes) encurtam essa espera | pequeno (`conhecimento/estudo.py`) | mais chamadas por documento; estudo mais longo; fichas com menos contexto (medir a qualidade) |
| C. Fila com prioridade por modelo | uma fila única por modelo (conversa > documento > estudo > rotina), no lugar das travas | médio | muda o contrato de `service.trava`; precisa de testes de concorrência |
| D. `OLLAMA_NUM_PARALLEL=2` | duas gerações simultâneas no mesmo modelo | só configuração | dobra a memória do cache KV; com 16 GB e o 9b a 16k, pode transbordar para a RAM (não medido) |

Recomendação: **A** como opção configurável (a única que elimina a espera; custo de qualidade conhecido) e
**B** se a espera de até ~20 s for aceitável mas precisar cair; C só junto do executor da Execução. Correção desta
versão do relatório: um rascunho anterior propunha "o estudo cede a vez entre unidades", que já existe (leitura de código).

## 3. Proposta para a Execução (resumo; sem implementação)

Mantém a proposta da auditoria (Relatório 3), ajustada ao que a Fase 0 mudou:

1. **Declaração de efeito por ferramenta e por ação de rotina** (`leitura | escrita_local | escrita_externa | rede |
   execucao_codigo`, `idempotente`, `reversivel`, `precisa_aprovacao`), no desenho das *tool annotations* do MCP. Sem
   declaração = o mais restritivo. Resolve P4.
2. **Diário de operações** no mesmo SQLite (`exec_operacoes`, `exec_passos`), como fonte única do que foi feito por
   laço, plano ou rotina. Resolve P3.
3. **Máquina de estados retomável** (`proposta → aguardando_aprovacao → pronta → executando → verificando →
   concluida | falhou | bloqueada | cancelada`), com checkpoint por passo no SQLite (padrão LangGraph/DBOS/Burr, sem as
   bibliotecas).
4. **Portão de aprovação por ação**, da pessoa, que não vale para as ações seguintes (como os planos).
5. **Verificador de efeito** determinístico por tipo de ação; etapa concluída pelo efeito verificado.
6. **Executor único**: ação determinística direta; ação que precisa do modelo abre **um turno V4** com estratégia
   própria (`execucao`), ferramentas daquela operação e passos limitados. A apresentação já é V4 (P1 resolvido), então
   o executor só precisa produzir o `ResultadoDeOperacao` que entra como evidência.
7. **Estratégia `tarefa`**: dividir antes de criar `execucao` (P5), medindo com o modelo real.
8. **Concorrência**: alternativa B (§2) antes do executor; fila (C) junto com ele.

Ordem sugerida: P5 e P8-B (pequenos, medem-se na Cognição atual) → declaração de efeito → diário + estados →
aprovação → verificador → executor. Cada passo com teste determinístico e uma rodada real.

## 4. O que a Execução NÃO deve herdar
- Chamadas a métodos privados de `Campanario` (P2): o executor recebe por injeção db, toolbox, cancelamento e "abrir
  turno V4".
- Conclusão de etapa por "resposta sem problemas graves" (`v4/planos.py`): serve para pesquisa, não para ação.
- Decisão de risco por texto: o risco é declarado pela ferramenta (princípio 3).
