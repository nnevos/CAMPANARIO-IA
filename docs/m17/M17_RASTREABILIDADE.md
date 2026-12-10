# M17 — Rastreabilidade (requisito → implementação → evidência)

Classes de evidência:
- **[D]** determinístico;
- **[S]** simulado (modelo roteirizado);
- **[R]** modelo real (pendente em todos os itens).

Os testes citados estão em `brainlab/tests/test_m17_v4.py`.

| Requisito da missão | Onde | Evidência |
|---|---|---|
| O sistema controla o procedimento; o modelo, o conteúdo | `v4/motor.py` (`MotorV4.send`) | [S] `test_evidencia_entra_mesmo_quando_a_compreensao_diz_conversa` |
| Compreensão e roteamento com saída estruturada (§16–17) | `v4/compreensao.py`, `v4/estruturado.py`, `llm.py` (`formato`) | [S] testes de compreensão; [D] `test_estruturado_recupera_json_e_coage_tipos` |
| Falha da compreensão tem caminho determinístico | `compreensao.compreender` → padrão; `SONDAGEM_FALHA` | [S] `test_compreensao_invalida_tem_caminho_deterministico`; [D] limiares medidos |
| Busca conduzida pelo sistema, várias consultas e fusão | `v4/recuperacao.py` | [D] gabarito m168 16/16; [S] `test_recuperador_funde_consultas_e_respeita_orcamento` |
| Ferramentas expostas por tarefa | `motor.FERRAMENTAS`, `ferramentas_para` | [S] `test_conversa_sem_biblioteca_nao_busca_e_oferece_poucas_ferramentas`; [D] orçamento de contexto |
| Contexto configurável e enxuto | `Settings.num_ctx`; orçamento `min(7000, 22% ctx)` | [D] orçamento de contexto por estratégia |
| Verificação com uma correção no máximo | `v4/verificacao.py`, `motor._verificar` | [S] testes de correção, correção pior e revisão do laço |
| Números inventados = 0 (conferência) | `verificacao.numeros_sem_origem` | [D] `test_numeros_sem_origem_unitario`; [R] pendente |
| Morgana por padrão, Todd quando chamado, uma resposta | `v4/habitantes.py` | [S] `test_morgana_responde_por_padrao_e_uma_vez`, `test_todd_quando_chamado_pelo_nome_ou_mencao` |
| Debate só quando pedido, com limite | `habitantes.selecionar`, `Settings.debate_falas` | [S] `test_debate_so_quando_pedido_e_com_limite` |
| O modelo não é o único seletor | interface > @menção > compreensão validada > padrão | [D] `test_selecao_unitaria` |
| Funcionamento neutro | `motor` (autor `sistema`), `service.interlocutor`, `chat.js` | [S] `test_modo_neutro_sem_habitantes`, `test_turn_start_abre_cada_fala_inclusive_no_modo_neutro`; [S] navegador |
| Proveniência na memória; resposta não vira fato | `v4/memoria.py`, autor `extraido` em `NAO_CONFIRMADAS` | [S] `test_extracao_so_grava_com_citacao_literal_e_fica_a_confirmar` |
| Compactação estruturada; histórico recuperável | `v4_estado`, `conversations.summary`; mensagens não apagadas | [D] `test_estado_estruturado_rebaixa_fato_sem_leitura` |
| Estado e metadados de documentos | `service.estado_documental`, `store.set_metadados`, `tools._origin` | [S] `test_estado_documental_e_metadados_no_cabecalho` |
| Planilhas: fórmulas | `ingest._formulas_xlsx` | [D] `test_planilha_avisa_formula_sem_valor_calculado` |
| Planos persistentes, cancelar e retomar, permissões | `v4/planos.py`, `/api/planos/{id}/executar` | [S] dois testes de plano; estado no banco = retomável |
| Backup, hashes, contagens, cópia primeiro, rollback testado | `v4/migracao.py`, `/api/v4/backup` | [D] `test_backup_ensaio_e_restauracao_sem_perda` |
| Sem dependências externas obrigatórias | nenhuma dependência nova | [D] inspeção (openpyxl já existia, opcional) |
| Contrato versionado | `API_VERSION` 18 e `main.js` | [D] `test_rotas_v4`, `test_integrantes`, `test_iniciar_versao` |
| Rastro por turno | tabela `v4_turnos`, `/api/v4/turnos/{id}` | [S] `test_turno_registrado_em_v4_turnos`, `test_rotas_v4` |
| Reversão de motor | `Settings.motor` v3 ↔ v4 | [D] `test_motor_padrao_e_v4_e_v3_continua_disponivel`; suítes v3 intactas |
| Critérios §44 de qualidade | `viability/m17_laboratorio.py` | **[R] pendente** |

## Commits
- c5beb2c: M16.12
- b53a777: E0 + E1
- 572b627: E2 a E4
- commit da E5: o próximo, com esta documentação
