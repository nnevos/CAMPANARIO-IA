# M17 — Relatório final: Campanário V4 (Opção E)

**Branch:** `rearchitecture/campanario-v4`, só com commits locais, **sem push**.
**Versão:** 4.0.0-rc1. **API:** 18.

**Classes de evidência:**
- **[D]** determinístico;
- **[S]** simulado (modelo roteirizado: prova o procedimento, não a inteligência);
- **[R]** modelo real: **nenhum resultado nesta entrega**.

## 1. Implementado
- **Motor de turno V4** (`brainlab/campanario_nucleo/v4/`):
  - compreensão estruturada;
  - busca conduzida pelo sistema;
  - contexto compacto com evidência;
  - ferramentas por estratégia;
  - verificação com uma correção;
  - seleção de habitantes;
  - modo neutro;
  - estado estruturado;
  - extração de memória "a confirmar";
  - execução de planos;
  - backup, ensaio e restauração;
  - rastro por turno.
- **Conhecimento:** estado documental, metadados de autoridade, fórmulas em planilhas.
- **API 18:** cinco rotas novas.
- **Interface:** modo neutro, procedimento visível, opções do motor, voz compatível.
- **Laboratório** `M17_LABORATORIO.bat`: componentes, experimentos A a D, conversas, hardware.

## 2. Reconstruído
O fluxo de turno, antes `service.send` no v3, agora é `MotorV4`. Foram substituídos:
- a decisão de consultar (do modelo para o sistema);
- a coordenação por fala (por uma compreensão única);
- a escolha do falante (seleção determinística);
- o resumo livre (estado com regra de fonte).

Detalhes em `M17_MAPA_DE_REUTILIZACAO_FINAL.md`.

## 3. Reutilizado
- Laço `run_turn`, ferramentas, verificações de citação, busca híbrida, ingestão e estudo.
- Memória, perfis e personas.
- Cognição (planos), sandbox, interface e voz.
- O motor v3 inteiro, como reversão.

## 4. Removido
Nada.

## 5. Causas-raiz tratadas
1. **A consulta dependia da iniciativa do modelo:** causa de 26 dos 33 erros [R, registro da M16.9].
   - Agora o sistema busca sempre que há sinal documental.
   - A mensagem original da pessoa sempre entra na busca.
2. **Contexto fixo excessivo:** ~12,5 mil → ~1,5 mil tokens [D].
3. **Coordenação instável no grupo** (Todd abria as respostas): agora o padrão é configurável e determinístico.
4. **Planos aprovados nunca executados:** agora há um executor.
5. **Ausência de backup e migração verificável.**

## 6. Hipóteses confirmadas
- **H1, em parte [D]:** a busca do sistema localiza a evidência (16/16 na m168).
- **H2 [D]:** o contexto do v3 era excessivo.

## 7. Hipóteses refutadas
- **H3 [S]:** a reescrita do modelo não basta como consulta.
- **H4 [D]:** sondagem a 0,6 detectou só 5/25.
- **H5, não confirmada [D]:** a busca lexical sozinha não basta para conversas longas (77%).

## 8. Comparação V3 × V4
Tabela em `M17_COMPARATIVO_V3_V4.md`. A qualidade com o modelo real **não foi comparada**.

## 9. Testes com modelo real
**Nenhum.** O ambiente não tem GPU nem Ollama; a instalação de um runtime foi negada, e esse limite foi respeitado.
Está tudo pronto em `brainlab\M17_LABORATORIO.bat`.

## 10. Métricas de desempenho
- **Medido [D]:**
  - tokens fixos por estratégia;
  - evidência média de 1.158 tokens (máximo 1.413).
- **Não medido:** latência, tokens/s e o custo da chamada de compreensão [R].

## 11. RAM/VRAM
Não medidas. O `--hardware` do laboratório coleta `/api/ps` e nvidia-smi de 4k a 32k de contexto.

## 12. Migração
- Implementada e testada em dados de teste [D]:
  - backup consistente que nunca sobrescreve;
  - manifesto com sha256, contagens e integridade;
  - ensaio em cópia sem perda.
- O v4 é aditivo (duas tabelas novas).
- **Pendente:** o ensaio sobre os dados reais (`python -m campanario_nucleo.v4.migracao ensaio`).

## 13. Rollback
- Testado [D]:
  - restauração de backup verificado, preservando a pasta atual;
  - backup corrompido é recusado.
- Reversão de motor: `motor = v3`.

## 14. Interfaces
- **Interface oficial:** integrada e verificada no Chromium com modelo roteirizado [S].
- **`/classico` e celular:** inalterados. O celular ainda usa o mecanismo antigo (`chat/`, gateway).

## 15. Voz
- Fluxo revisado: a fala única termina no `done`.
- Modo neutro sem voz.
- **Não exercitada** com microfone e motor de fala reais.

## 16. Limitações restantes
Em `M17_PENDENCIAS.md`. As principais:
- falta a validação com o modelo real;
- embeddings não medidos;
- indep3 contaminado para medida (é preciso um indep4 novo, que depende de pedido);
- a sondagem perde 5/25 quando a compreensão erra a classificação.

## 17. Critérios atendidos
Em `M17_E5_VALIDACAO_FINAL.md`:
- falas extras = 0 [S];
- modo neutro [S];
- dependências obrigatórias = 0 [D];
- perda de dados = 0 em teste [D];
- regressões críticas = 0 [D];
- recuperação 100% na m168 dev+val [D].

## 18. Critérios não atendidos ou não comprovados
- Não comprovados: acerto ≥90%, sustentação ≥95%, ausência ≥90%, cálculos 100%, números inventados = 0 [R].
- Recuperação 100% nas conversas m169: não atingida só com a busca lexical.
- Violações de escopo: não medidas.

## 19. Instalação e início
```
START.bat                                   (abre o Campanário na porta 8770; o motor V4 é o padrão)
brainlab\M17_LABORATORIO.bat                (validação com o modelo real; envie docs\validacao\m17_*.jsonl)
python -m campanario_nucleo.v4.migracao ensaio    (em brainlab, antes de usar com dados reais)
```
- **Na primeira abertura:** o V4 guarda um backup verificado em `<pasta de dados>_backups\`.
- **Para voltar ao motor anterior:** Configurações › Geral › Motor de conversa › V3.

## 20. Documentos e commits
- **Acompanhamento** (`docs/m17/`):
  - `M17_MISSAO`;
  - `M17_ESTADO_ATUAL`;
  - `M17_DECISOES`;
  - `M17_RESULTADOS`;
  - `M17_PENDENCIAS`;
  - `M17_RASTREABILIDADE`.
- **Relatórios:**
  - `M17_E0_DIAGNOSTICO_EXPERIMENTAL`;
  - `M17_E1_NUCLEO_E_COGNICAO`;
  - `M17_E2_CONHECIMENTO`;
  - `M17_E3_MEMORIA_E_EXECUCAO`;
  - `M17_E4_INTEGRACAO_E_MIGRACAO`;
  - `M17_E5_VALIDACAO_FINAL`;
  - `M17_COMPARATIVO_V3_V4`;
  - `M17_MAPA_DE_REUTILIZACAO_FINAL`;
  - este relatório.
- **Dados brutos:** `docs/validacao/m17_componentes_20261208_155716.jsonl`.
- **Atualizados:** ARCHITECTURE_REVIEW §34, DEVELOPMENT_PROGRESS, DEVELOPMENT_ROADMAP, CLAUDE.md, README,
  TECHNOLOGY_MAP, VALIDATION_PROTOCOL, ARCHITECTURE.md, CHANGELOG.json, VERSAO.json.
- **Commits:**
  - `b53a777` (E0+E1);
  - `572b627` (E2–E4);
  - commit da E5 (documentação, versão), o último da branch.
