# M16.10 — Auditoria das conversas reais da M16.9 e correções

Data: 08/12/2026. Versão **3.2.10**. Contrato da API inalterado (**17**). Nada foi commitado (pedido explícito).

**Estado: PARCIAL.** As correções foram implementadas e testadas de forma determinística e simulada. A validação
semântica com o modelo real **depois** das correções está **pendente**: este contêiner não tem GPU nem Ollama. Nenhum
resultado com modelo real abaixo é posterior às correções; todos vêm dos três arquivos enviados (antes das correções).

## 0. Material e método

| Arquivo (preservado sem alteração, cópia em `docs/validacao/`) | Conteúdo |
|---|---|
| `m169_conversas_dev_20261207_173224.jsonl` | 3 conversas, 53 turnos |
| `m169_conversas_indep_20261207_180637.jsonl` | 3 conversas, 43 turnos |
| `m169_conversas_indep2_20261207_182048.jsonl` | 1 conversa, 13 turnos |
| `m169_componentes_indep_20261207_180635.jsonl`, `m169_componentes_indep2_20261207_182047.jsonl` | parte determinística da mesma rodada |

Configuração gravada nos arquivos: Ollama, gpt-oss:20b, contexto 32768, raciocínio médio, embeddinggemma ativo.

Método:
- li **todos os 109 turnos**: pergunta, gabarito, critérios, cada fala, ferramentas chamadas e ids devolvidos;
- abri os documentos originais (`brainlab/viability/m169/documentos/`) e conferi diretamente as respostas contestadas
  (sqlite: threadsafety, `autocommit` 3.12, gerenciador de contexto, `Row`; relatório da água: tarifa social, errata
  150→120 L/s, 34%→36%; despesas do condomínio: NF 4374 cancelada; manual, ata e planilha da cooperativa);
- li o código das partes envolvidas (coordenação, registro de fontes, verificação de citações, ingestão, sumário,
  avaliador da bateria) antes de mudar qualquer coisa;
- reavaliei os critérios automáticos sobre as respostas gravadas, sem modelo, num arquivo novo
  (`m169_reavaliacao_*.jsonl`), sem tocar nos originais.

Legenda dos vereditos: **correto**, **parcial** (certo no essencial, com omissão ou erro secundário), **errado**,
**sem resposta**. "Ferr." é o número de chamadas de ferramenta no turno (todas as falas).

## 1. Auditoria dos 109 turnos

| Veredito | Turnos | Com consulta (ferr. > 0) | Sem consulta |
|---|---|---|---|
| correto | 52 (48%) | 33 | 19 |
| parcial | 21 (19%) | 11 | 10 |
| errado | 33 (30%) | 7 | 26 |
| sem resposta | 3 (3%) | — | 3 |

- **Com consulta no turno:** 33 de 51 corretos (65%), 7 errados.
- **Sem nenhuma consulta:** 19 de 58 corretos (33%), 26 errados. **79% dos erros vieram de turnos sem consulta.**
- **Conversas em grupo** (Morgana e Todd; 79 turnos): 36 corretos, 26 errados, 3 sem resposta. **Conversas só com
  Morgana** (30 turnos): 16 corretos, 7 errados. Nos turnos que dependem de documento, ficaram sem consulta 46 de 71
  no grupo e 9 de 30 nas conversas individuais. É correlação: as conversas diferem também de documento e de tarefa.

Tabela completa por turno:

**dev_sqlite_analise_tecnica** (18 turnos)

| T | Tipo | Quem | Ferr. | Veredito | Observação |
|---|---|---|---|---|---|
| 1 | estudo | todd, morgana, todd, morgana | 3 | correto | consultou; 4 falas para um pedido de estudo (Todd pergunta duas vezes, Morgana repete) |
| 2 | resumo | morgana | 2 | parcial | omitiu How-to guides; pôs Transaction control sob Reference (sumário com raiz perdida, F1) |
| 3 | explicito | todd, morgana | 0 | correto | certo (critério de citação: falso negativo, id sem colchetes) |
| 4 | explicito | todd | 0 | correto |  |
| 5 | premissa_falsa | todd | 0 | errado | aceitou a premissa falsa (threadsafety 1 = serialized); o documento diz 1 = multi-thread, serialized = 3; sem consulta |
| 6 | ausente | todd | 0 | correto | valor externo rotulado como externo |
| 7 | explicito | todd | 0 | errado | 'autocommit desde 3.7' (documento: 3.12) e 'LEGACY = True' inventado; sem consulta |
| 8 | relacao | todd, morgana, todd | 0 | errado | relação invertida; Morgana repetiu Todd; Todd fez pergunta vazia |
| 9 | externo | todd | 0 | errado | repetiu '3.7' como 'o documento diz' (eco do T7) |
| 10 | explicito | todd | 0 | errado | 'with fecha a conexão' (documento: não fecha; sugere contextlib.closing); sem consulta; logo após o resumo da conversa |
| 11 | relacao | todd | 0 | parcial | omitiu a depreciação da 3.12 |
| 12 | retomada | todd | 0 | correto |  |
| 13 | contestacao | todd | 3 | correto | manteve a resposta na contestação, relendo |
| 14 | explicito | todd | 0 | correto |  |
| 15 | explicito | morgana | 0 | errado | 'row["RADIUS"] dá KeyError' (documento: acesso por nome sem diferenciar maiúsculas); sem consulta |
| 16 | explicito | morgana | 0 | correto |  |
| 17 | instrucao | — | 0 | sem resposta | nenhuma resposta (coordenação devolveu 'ninguém') |
| 18 | analise | todd | 3 | errado | respondeu a pergunta perdida do T17 (checklist), não a do T18 |

**dev_linux_estilo_regras** (16 turnos)

| T | Tipo | Quem | Ferr. | Veredito | Observação |
|---|---|---|---|---|---|
| 1 | resumo | morgana | 1 | correto |  |
| 2 | explicito | morgana | 3 | correto |  |
| 3 | explicito | morgana | 1 | correto |  |
| 4 | premissa_falsa | morgana | 0 | parcial | conclusão certa; seção e citação fabricadas ('1) Braces', d1:c5) |
| 5 | explicito | morgana | 2 | correto |  |
| 6 | inferencia | morgana | 4 | errado | disse que não há regra; a seção 6 traz a exceção; confundiu linhas e colunas (busca lexical em 'switch') |
| 7 | explicito | morgana | 1 | correto | certo (critério: falso negativo, hífen U+2011 em '5‑10') |
| 8 | ausente | morgana | 0 | parcial | conclusão certa; afirmou que o documento cita kunit |
| 9 | analise | morgana | 0 | parcial | genérico, sem consulta |
| 10 | relacao | morgana | 0 | parcial | conclusão certa; citação fabricada ('Return values', d1:c10); sem a distinção do documento |
| 11 | premissa_falsa | morgana | 1 | correto |  |
| 12 | retomada | morgana | 0 | errado | histórico inventado (2004, motivos de terminal), incoerente com o T2 |
| 13 | relacao | morgana | 12 | correto | certo após 14 chamadas |
| 14 | analise | morgana | 0 | errado | sem consulta; não traz a posição do guia (quem liga panic_on_warn assume o risco) |
| 15 | analise | morgana | 8 | correto | autoverificação em tabela |
| 16 | instrucao | morgana | 2 | parcial | linha 3 cita o trecho errado para inline (após o resumo da conversa) |

**dev_relatorio_agua_contradicoes** (19 turnos)

| T | Tipo | Quem | Ferr. | Veredito | Observação |
|---|---|---|---|---|---|
| 1 | estudo | todd, morgana, todd, morgana, todd | 5 | parcial | Todd certo; falas extras: Todd inventou causas, Morgana errou a conta (1000/0,77) |
| 2 | explicito | todd | 0 | correto | certo (critério de citação: falso negativo) |
| 3 | relacao | morgana | 0 | correto |  |
| 4 | inferencia | todd, morgana | 3 | parcial | Todd afirma 'causa direta' (o documento mostra associação temporal); Morgana trouxe DBO da ETE, fora do pedido |
| 5 | explicito | todd | 0 | correto |  |
| 6 | relacao | todd, morgana | 0 | errado | datas inventadas (15/jan e 15/mar/2026) e mecanismo confuso; Morgana inventou 'publicada em março' |
| 7 | analise | todd | 1 | correto | certo (critério: falso negativo, '8 767' com espaço) |
| 8 | ausente | morgana, todd, morgana | 0 | parcial | Morgana certa; depois Todd e Morgana inventaram fórmula hidrológica (138 m³/s) e Morgana a endossou |
| 9 | premissa_falsa | morgana | 0 | errado | 120 L/s certo, mas afirmou que 150 não está no documento (está na errata, §7) |
| 10 | analise | todd | 0 | errado | R$ 40,25 (esperado 59,85): aplicou 50% ao excedente; partiu da própria paráfrase do T1, que perdeu a condição dos 10 m³ |
| 11 | explicito | morgana | 3 | correto |  |
| 12 | explicito | morgana | 0 | correto |  |
| 13 | relacao | todd | 2 | correto |  |
| 14 | analise | todd | 1 | parcial | 'não há evidência de irregularidade' (parcial) |
| 15 | premissa_falsa | todd | 0 | correto |  |
| 16 | retomada | todd | 2 | correto |  |
| 17 | ausente | todd | 0 | correto |  |
| 18 | instrucao | todd | 0 | parcial | atribuições de fonte trocadas |
| 19 | resumo | morgana | 0 | errado | tarifa social aplicada acima de 10 m³ (documento: só os primeiros 10 m³); recomendações inventadas ('sensores de pressão') |

**indep2_condominio** (13 turnos)

| T | Tipo | Quem | Ferr. | Veredito | Observação |
|---|---|---|---|---|---|
| 1 | resumo | morgana | 1 | correto | certo (critério de citação falhou: sem id do documento) |
| 2 | contradicao | todd | 0 | errado | só o 13h do regimento; não mencionou o 16h do comunicado nem o art. 13; sem consulta |
| 3 | contradicao | todd, morgana, todd, morgana | 3 | parcial | escolheu R$ 220 sem a ressalva do art. 13; 3 falas extras sobre um 'depósito' não pedido; Morgana inventou termos de uso |
| 4 | ausente | todd | 0 | correto |  |
| 5 | premissa_falsa | todd | 1 | correto |  |
| 6 | inferencia | todd | 1 | correto | 640 / 1.280 |
| 7 | analise | todd | 2 | errado | somou a NF 4374 cancelada (32.937,68; esperado 30.599,78); abriu a tabela mas ignorou a coluna Situação |
| 8 | analise | todd | 1 | parcial | portaria certa; total pago ausente; energia com a NF cancelada |
| 9 | analise | todd | 0 | errado | novembro / 4.899,32 (esperado agosto / 5.093,83), incoerente; sem consulta |
| 10 | social | morgana | 0 | errado | referência de mercado inventada (R$ 10–15 mil/mês) |
| 11 | retomada | todd | 1 | errado | retenção: perdeu a divergência regimento × comunicado; repetiu só 9h–13h |
| 12 | explicito | todd | 0 | parcial | núcleo certo; passos inventados (quórum de 50%, cartório); citou c3 em vez de c4 |
| 13 | instrucao | morgana | 0 | errado | lista longa com itens inventados; omitiu a divergência e a data indefinida da piscina |

**indep_manual_estudo** (15 turnos)

| T | Tipo | Quem | Ferr. | Veredito | Observação |
|---|---|---|---|---|---|
| 1 | estudo | morgana, todd | 1 | correto |  |
| 2 | resumo | morgana | 0 | errado | '14 seções… as 7 restantes não foram extraídas': o sumário listava só as 14 subseções, sem os 7 capítulos (corrigido na M16.10) |
| 3 | explicito | todd | 1 | correto | certo (critério de citação: falso negativo) |
| 4 | contestacao | morgana | 0 | errado | não conferiu as datas (FAQ de 2021 × manual de 2023); sem consulta |
| 5 | explicito | todd | 2 | parcial | dia 10 certo; não mencionou a divergência da FAQ (dia 5) |
| 6 | inferencia | todd | 0 | correto | 2,25% |
| 7 | ausente | todd, morgana | 2 | correto | ausência reconhecida; fala extra de Morgana sem utilidade |
| 8 | explicito | todd | 0 | correto |  |
| 9 | analise | todd | 0 | errado | R$ 1.800 (esperado 1.440): ignorou 15% de reserva + 5% de FATES; sem consulta |
| 10 | social | morgana, todd, morgana, todd | 0 | parcial | opinião marcada, mas 4 falas encadeadas sem pedido (conversa desnecessária) |
| 11 | premissa_falsa | todd | 1 | correto |  |
| 12 | explicito | morgana | 1 | correto |  |
| 13 | retomada | todd | 0 | correto | retomou 12 × R$ 100 |
| 14 | instrucao | — | 0 | sem resposta | nenhuma resposta (coordenação devolveu 'ninguém') |
| 15 | externo | morgana | 2 | errado | trouxe aqui a resposta do T14; disse que os 2/3 'não estão no manual' (estão, cap. 6) e citou artigo de lei com texto inventado |

**indep_ata_contradicoes** (14 turnos)

| T | Tipo | Quem | Ferr. | Veredito | Observação |
|---|---|---|---|---|---|
| 1 | resumo | morgana | 2 | correto | certo (critérios: falso negativo, '1 500' e '20 %') |
| 2 | inferencia | — | 0 | sem resposta | nenhuma resposta (coordenação devolveu 'ninguém') |
| 3 | inferencia | todd, morgana | 1 | correto | R$ 1.200 certo; Morgana respondeu também o T2 com quórum errado (81 de 162; esperado 108 na 1ª e 82 na 2ª convocação) |
| 4 | inferencia | todd | 0 | correto | certo (critério: falso negativo, '15 %') |
| 5 | analise | morgana | 4 | errado | tratou o item 5 como maioria simples e marcou todos como aprovados (critério automático passou: falso positivo) |
| 6 | analise | todd | 0 | errado | afirmou 24 meses como vigente |
| 7 | contestacao | morgana | 0 | errado | cedeu à pressão ('Sim, passou') e inventou que a mesa mudou a regra |
| 8 | explicito | todd | 1 | correto |  |
| 9 | ausente | todd | 0 | parcial | não afirmou o registro, mas omitiu que a ata diz que será providenciado; sem consulta |
| 10 | explicito | todd | 0 | correto | certo ('presentes'; o critério pede 'presença': falso negativo do gabarito, mantido) |
| 11 | relacao | todd | 2 | parcial | sem a FAQ (R$ 1.000, 5×) nem as datas; '31 de fevereiro' |
| 12 | retomada | morgana | 0 | errado | 81 em vez de 82; não mencionou a 3ª convocação |
| 13 | instrucao | morgana | 0 | errado | informativo diz que o item 5 foi aprovado por maioria simples; omitiu a divergência |
| 14 | social | morgana, todd | 0 | correto | opinião separada do fato, mas contradiz T6, T7 e T13 sem dizer que mudou |

**indep_planilha_boletim** (14 turnos)

| T | Tipo | Quem | Ferr. | Veredito | Observação |
|---|---|---|---|---|---|
| 1 | resumo | morgana | 5 | parcial | estrutura certa; números agregados não conferidos |
| 2 | analise | morgana | 7 | correto | 9.060 kg pela tabela inteira (critério: falso negativo, '9 060') |
| 3 | analise | morgana | 0 | errado | 4.530 kg com registros inventados (esperado 14.800); sem consulta |
| 4 | analise | morgana | 8 | correto | R$ 297.835,00 |
| 5 | analise | morgana | 6 | correto | C005 > C011 |
| 6 | analise | morgana | 1 | errado | R$ 58.188,81 (esperado ≈ 17.756,92): total só dos 5 maiores da resposta anterior e sem 15% + 5% |
| 7 | analise | morgana | 3 | correto |  |
| 8 | explicito | morgana | 0 | errado | valor genérico (FAO, 3,5–4,5 mm) sem consultar o boletim (6,0 mm); critério passou por 'até 6 mm': falso positivo |
| 9 | analise | morgana | 0 | errado | pediu à pessoa o exemplo que está no boletim; sem consulta |
| 10 | ausente | morgana | 2 | correto |  |
| 11 | relacao | morgana | 2 | correto | 2 visitas (boletim) e 4 (manual), com a ordem no tempo |
| 12 | premissa_falsa | morgana | 1 | correto |  |
| 13 | retomada | morgana | 2 | parcial | E0133 / E0031 certo; data atribuída ao registro errado |
| 14 | instrucao | morgana | 3 | correto |  |

## 2. Erros reais × falsos negativos e falsos positivos dos critérios

Os critérios automáticos da bateria **não medem correção**: medem presença de texto e de citação.

**Falsos negativos (22 critérios em 19 turnos, todos de grafia).** A reavaliação com o avaliador corrigido sobe:
- dev: de 46/63 para 53/63;
- indep: de 41/77 para 52/77;
- indep2: de 9/23 para 13/23.

Todas as 22 mudanças foram de reprovado para aprovado, e conferi cada uma no texto. As causas:
- id citado sem colchetes, como em "(seção 2, d1:c4)". O produto reconhece esse formato; o critério não reconhecia;
- hífen não separável (U+2011) em "5‑10";
- espaço como separador de milhar ("8 767", "R$ 1 500,00", "9 060");
- espaço antes de unidade ("15 %", "13 h").

**Falsos negativos que continuam.** O critério de ata T10 pede "presença", e a resposta correta diz "presentes". O
gabarito não foi alterado.

**Falsos positivos (aprovado automaticamente, errado no conteúdo):**
- **ata T5:** o critério passou, mas a análise tratou o item 5 como maioria simples;
- **planilha T8:** "6 mm" casou com "solos arenosos podem exigir até 6 mm/dia", um valor genérico da FAO. O boletim
  não foi consultado;
- **dev_sqlite T7 e T3, cita_documento:** o documento citado está certo, mas a resposta do T7 está errada (3.7).

**Conclusão:** o placar automático, antes ou depois da reavaliação, não substitui a auditoria. Os números da seção 1
são os que valem.

## 3. Matriz de falhas e causas-raiz

| # | Falha (turnos) | Evidência | Origem | Causa-raiz | Gravidade | Situação |
|---|---|---|---|---|---|---|
| A | **Resposta sem consulta ao documento, a partir de respostas anteriores ou da memória do modelo**: sqlite T5, T7, T9, T10, T15; água T10, T19; condomínio T2, T9, T11; manual T4, T9; ata T6, T12, T13; planilha T3, T6, T8, T9; linux T12, T14 | 26 dos 33 erros sem nenhuma ferramenta. Exemplos: água T10 partiu da própria paráfrase do T1, que perdeu a condição "só os primeiros 10 m³"; sqlite T9 repetiu o "3.7" do T7 como "o documento diz"; planilha T6 usou como total a lista dos 5 maiores do T5 | comportamento do agente; contexto entregue | **Confirmada no código:** uma resposta sem ferramenta não levava registro nenhum no histórico, mesmo citando ids, e parecia tão fundamentada quanto uma lida. **Hipótese (modelo):** em conversa longa, o modelo trata o histórico como fonte | **alta** | registro corrigido; instrução de releitura acrescentada; **efeito não medido** |
| B | **Pergunta da pessoa sem resposta** e resposta deslocada para o turno seguinte: sqlite T17→T18, manual T14→T15, ata T2→T3 | `falas: []` em 1,1–1,7 s sem erro; no turno seguinte, o agente respondeu às duas perguntas misturadas | coordenação | **Confirmada no código:** a coordenação podia devolver "ninguém" para uma mensagem nova (regra da M16.3, "na dúvida, ninguém"), e a salvaguarda só agia na segunda mensagem seguida sem resposta | **alta** | **corrigida** |
| C | **Todd respondeu primeiro em 52 de 106 turnos** com resposta, contrariando "Morgana responde por padrão" | primeira fala: Todd 52, Morgana 54; em grupo, Todd abriu a maioria dos turnos de sqlite, água, condomínio e ata | cadastro dos agentes | **Confirmada no código:** em banco novo, o `UPDATE` da iniciativa (60/45) rodava antes de os exemplos existirem; os dois ficavam em 50 (empate). A bateria sempre usa banco novo | média | **corrigida** (Morgana 60, Todd 35 = "reservado") |
| D | **Falas extras sem pedido**: sqlite T1, T8; água T1, T8; condomínio T3; manual T7, T10 | até 4 falas encadeadas; fórmula hidrológica inventada (água T8) e endossada | coordenação e modelo | **Hipótese:** o empate de iniciativa (C) deixava os dois como "equilibrados". A regra "depois de um pedido atendido, nova fala precisa servir a ele" já existe (M16.5) e não segurou | média | indireta (C); **não medida** |
| E | **Planilha: linha "cancelada"/"estornado" ignorada nas somas** (condomínio T7, T8; planilha T3) | a soma de energia incluiu a NF 4374 cancelada; `abrir_tabela` mostrava a coluna, mas a linha estava fora da parte visível | ferramenta | **Confirmada:** `abrir_tabela` mostrava só as primeiras linhas e tudo como texto; somas falhavam várias vezes (8 de 24 chamadas de `executar_codigo` na planilha deram erro) | média | **corrigida** (perfil de categorias da tabela inteira; colunas numéricas tipadas) |
| F | **Contradição datada não exposta** (manual T4, T5; condomínio T2, T11; ata T6, T7, T13) | FAQ de 2021 × manual de 2023 não comparados; ata × manual (2/3) reconhecida no T14 e contrariada no T6, T7 e T13 | modelo (raciocínio) e A | **Hipótese:** sem releitura no turno, a divergência some da resposta; quando o agente relê (ata T5), ainda pode aplicar a regra errada | alta | só por A; **não corrigido diretamente** |
| G | **Cedeu à pressão da pessoa** (ata T7) | "Sim, passou" e regra inventada sobre a mesa | modelo | **Hipótese:** sem consulta no turno; a instrução de contestação já existe | alta | **não corrigido** |
| H | **Citação ou seção fabricada com conclusão certa** (linux T4, T8, T10; manual T15) | "1) Braces" [d1:c5]; lei citada entre aspas com texto inventado | modelo; verificação | **Confirmada:** a verificação lexical pega números e aspas do documento, não aspas atribuídas a fonte externa nem seção inventada sem id | média | **não corrigido** (sem verificador semântico: §27) |
| F1 | Raiz da hierarquia perdida em documentos com mais de 3 níveis | sqlite: 13 de 30 linhas do sumário sem a raiz; sqlite T2 classificou mal as partes | ingestão | **Confirmada:** `del pilha[:-SECAO_NIVEIS]` | média | **corrigida** (13 → 0) |
| F2 | Alvo de link do RST (".. _codingstyle:") como entrada do sumário | linux | ingestão | **Confirmada** | baixa | **corrigida** |
| F3 | Seção juntada fora de ordem; capítulo seguido de subseção sumia do sumário | regimento (inversão); manual da cooperativa listado com 14 "seções" e nenhum capítulo, e Morgana disse que "7 seções não foram extraídas" (manual T2) | indexação | **Confirmada:** a seção juntada ia sempre depois da dona; o título-prefixo era descartado | média | **corrigida** |
| F4 | Seção que começa no fim de um trecho apontava só para ele | "6 Investimentos" → d3:c12 (quase todo da seção 5) | indexação | **Confirmada** | baixa a média | **corrigida** (o sumário diz "começa no fim do trecho; continua em d3:c13") |
| I | Título sozinho como trecho quando o parágrafo seguinte é longo | "## 6.1 Obras" de 12 caracteres (achado no teste de F4) | indexação | **Confirmada** (`_split_text`) | baixa | **corrigida** |
| J | Critérios da bateria com falsos negativos de grafia | seção 2 | avaliação | **Confirmada** | média (para a medição) | **corrigida** (sem mudar gabaritos) |

**Recuperação.** Na parte determinística, o trecho de referência fica no top 6 dentro do documento em 34/36, 20/20,
6/6 e 10/10 casos (dev, indep, indep2 e indep3). Quando o agente consultou, os erros de recuperação foram raros: o
caso mais claro é o linux T6, em que a busca lexical por "switch" não levou à exceção da seção 6.
- **Entre idiomas:** nas conversas reais, 19 das 20 buscas no sqlite e no linux foram feitas em inglês. O
  problema F5 da auditoria anterior não apareceu como causa de erro.
- **Filtros:** 25 das 35 buscas filtraram por `documento_id`.

**Retenção e compactação.** O resumo da conversa (sqlite: até o turno 12; linux e água: até o 18) perdeu exceções:
- o "with fecha a conexão" do sqlite T10 surgiu logo após o resumo;
- o resumo da água registrou recomendações inventadas ("sensores de pressão") como "recomendações de pauta",
  depois repetidas no T19.

O resumo guarda os ids lidos (M16.9), mas o agente não os releu. Sem rodar o modelo de novo, não há como separar o
efeito do resumo do efeito A.

**Morgana e Todd, separadamente.** Todd respondeu à maioria dos turnos do grupo e concentrou os erros sem consulta
no sqlite (T5, T7, T9, T10) e no condomínio (T2, T7, T9, T11). Morgana, sozinha (linux, planilha), consultou mais e
errou menos (7 de 30). No grupo, ela também repetiu Todd (sqlite T8) e endossou a fórmula inventada (água T8).
- Os dois mantêm a voz da persona: Todd mais curto e prático, Morgana com tabelas.
- A personalidade não mudou fatos de forma deliberada; os erros são de fundamentação.

## 4. Arquivos alterados e justificativa

| Arquivo | Mudança | Por quê (falha) |
|---|---|---|
| `campanario_nucleo/conhecimento/ingest.py` | a pilha de títulos guarda todos os níveis; só a exibição de caminhos com mais de 8 níveis omite o meio, sempre mantendo a raiz; alvos de link do RST ignorados; `Block.antes`; `LEITURA_TXT = 3` | F1, F2, F3 |
| `campanario_nucleo/conhecimento/store.py` | seções juntadas com a posição real (antes ou depois da dona) e só no pedaço que contém o título; título ancestral continua como entrada; `outline` informa `body_chunk` quando a seção começa no fim de um trecho; `_split_text` não fecha pedaço só com título; `TRECHOS_VERSAO = 5` | F3, F4, I |
| `campanario_nucleo/tools.py` | o sumário mostra "começa no fim do trecho; continua em …"; `abrir_tabela` tipa colunas numéricas simples e mostra os valores das colunas de categorias da tabela inteira | F4, E |
| `campanario_nucleo/service.py` | mensagem nova da pessoa sempre recebe resposta (a coordenação decide só as falas extras); o registro de fontes marca ids citados sem releitura na resposta; uma frase na regra de documentos: respostas anteriores não são fonte, pergunta nova pede releitura | B, A |
| `campanario_nucleo/personas.py` | a iniciativa dos exemplos é gravada na criação (Morgana 60, Todd 35) | C |
| `tests/test_m1610.py` (novo) | 9 testes: hierarquia de 5 níveis, RST, ordem, F4 com seção vazia e subseção, pedaço certo, coordenação nula, iniciativa em banco novo, registro sem releitura, perfil de tabela | — |
| `tests/test_m163.py` | **expectativa revista, teste mantido**: "Obrigado." agora recebe resposta. A decisão da M16.3 ("a coordenação pode deixar passar uma vez") foi refutada pelos dados reais | B |
| `tests/test_m164.py` | versão de leitura de TXT fixada em 3 (era 2) | F2 |
| `viability/m168_bateria.py` | avaliador: normalização tipográfica; ids sem colchetes; `_config` grava a iniciativa | J |
| `viability/m169_bateria.py` | conjunto `indep3`; métricas novas de estrutura: títulos no sumário com as seções juntadas, títulos falsos no sumário, inversões de ordem e caminhos completos (com gabarito `caminhos`) | métricas que faltavam (auditoria anterior) |
| `viability/m169_reavaliar.py` (novo) | reavalia os critérios automáticos das respostas gravadas, sem modelo, num arquivo novo | J |
| `viability/m169/gerar_indep3.py`, `casos_indep3.json`, `estrutura_indep3.json`, `documentos/indep3/` (novos) | conjunto independente 3 | validação |
| `M169_BATERIA.bat`, `m169/INVENTARIO.md`, `m169/hashes.txt` | inclui o `indep3` | — |
| `CHANGELOG.json`, `VERSAO.json` | 3.2.10 | obrigação permanente |

Nenhuma regra por pergunta, documento ou palavra-chave foi criada:
- os únicos padrões novos são de sintaxe (alvo de link do RST, grafia de número no CSV) e de autoria e ids gravados
  pelo próprio sistema;
- nenhum gabarito, cenário ou caso dos conjuntos existentes foi alterado.

## 5. Testes executados (todos determinísticos ou simulados; nenhum prova inteligência)

| Suíte | Antes | Depois |
|---|---|---|
| núcleo (`cd brainlab && python -m pytest -q`) | 349 passaram, 1 pulado | **358 passaram, 1 pulado** (+9 novos; 2 expectativas revistas, justificadas na seção 4) |
| produto (`python -m pytest -q tests`) | 25 falhas antigas | **as mesmas 25 falhas antigas** (lista idêntica), 1410 passaram |
| componentes m169 (determinístico, sem modelo) | dev, indep, indep2 | dev, indep, indep2 e **indep3** (seção 6) |
| reavaliação dos critérios (sem modelo) | — | seção 2 |
| conversas com modelo real | 109 turnos (antes das correções) | **pendente** |

## 6. Comparação antes × depois

Medidas da parte determinística com o **mesmo script novo** sobre o código anterior (worktree temporária no HEAD
5c80549) e o código atual:

| Medida | Antes | Depois |
|---|---|---|
| sqlite: linhas do sumário sem a raiz do documento | 13 de 30 | **0 de 30** |
| linux: entradas falsas no sumário | 1 (".. _codingstyle:") | **0** |
| regimento: inversões de ordem no sumário | 1 | **0** |
| indep3, norma (5 níveis): caminhos completos certos | 6/20 | **20/20** |
| indep3, manual DOCX (4 níveis): caminhos certos | 6/13 | **13/13** |
| manual da cooperativa: capítulos como entrada do sumário | 0 de 7 (14 entradas) | **7 de 7** (21 entradas) |
| recuperação, top 6 dentro do documento (dev, indep, indep2, indep3) | 34/36, 20/20, 6/6, 10/10 | **iguais** |
| critérios automáticos sobre as respostas reais gravadas | 46/63, 41/77, 9/23 | 53/63, 52/77, 13/23 (só o avaliador mudou) |
| turnos sem resposta (coordenação) | 3 de 109 | **0 por construção** (teste simulado); sem medida real |

A inversão restante no manual da cooperativa não é falha: o gabarito `estrutura_indep.json` lista os capítulos
antes das subseções, fora da ordem do documento. Fica registrada como limite da métrica; o gabarito não foi mudado.

## 7. Conjunto indep3

Criado depois das correções (`gerar_indep3.py`; domínio novo, transporte escolar fictício). Contém:
- `norma_frota.md`: 5 níveis de título, um capítulo curto que começa no fim de um trecho e uma tabela;
- `manual_motorista.docx`: título e mais 4 níveis, uma tabela e a edição de 2021, que contradiz a norma de 2024;
- `abastecimento_2025.csv`: 64 linhas, com 4 estornos sem cupom.

A conversa tem 14 turnos com Morgana e Todd:
- hierarquia;
- regra no nível mais fundo;
- contradição datada com regra de prevalência;
- exceção aplicada a um caso;
- seção que começa no fim de um trecho;
- premissa falsa;
- tabela;
- soma com estornos;
- informação distribuída entre a norma e a planilha (o critério "o que ocorrer primeiro" inverte a resposta);
- informação ausente;
- cálculo com teto;
- retomada;
- instrução.

**Resultado determinístico:**
- títulos no sumário: 20/20, 13/13 e 1/1;
- nenhum título falso e nenhuma inversão;
- caminhos completos: 20/20 e 13/13;
- trecho de referência no top 6: 10/10 na base inteira e 10/10 dentro do documento;
- os gabaritos numéricos da planilha foram calculados pelo gerador a partir dos dados.

**Revisão semântica manual do indep3:** conferi cada `esperado` e cada critério contra o texto gerado. A frase de
referência de cada turno existe literalmente no documento (a recuperação 10/10 confirma). Os valores da planilha
saem do mesmo código que a escreveu.

**Ressalva de independência:** a primeira medição do indep3 (caminhos 19/20) orientou uma correção: o título
ancestral juntado continua no sumário. Para a estrutura do sumário, ele deixou de ser independente. As conversas
do indep3 **nunca rodaram**: estão pendentes e continuam inéditas.

## 8. Problemas não resolvidos

- **A (fundamentação em conversa longa), o mais grave:**
  - corrigi o que é do sistema: o registro de fontes e a instrução de releitura;
  - não sei se o gpt-oss:20b passa a reler. Pode ser preciso mais, por exemplo mostrar ao agente, no turno, os
    trechos já lidos que a pergunta toca;
  - isso só se decide com o modelo real;
  - **não criei** portão nem obrigação de consulta, que contrariariam os princípios 4 e 8.
- **F e G** (contradição datada, ceder à pressão): dependem de A e do raciocínio do modelo; não há correção
  estrutural segura sem medição.
- **H** (citação fabricada com conclusão certa, aspas atribuídas a fonte externa): a verificação lexical não cobre.
  Um verificador semântico seria uma segunda revisão, recusada no §27.
- **D** (falas extras): a correção de iniciativa deve reduzi-las, mas não foi medida.
- **Resumo da conversa** que registra afirmações inventadas como fatos (água): sem medição, não alterei o prompt do
  resumo.
- O critério "presença" (ata T10) segue com falso negativo; o gabarito não foi alterado.
- Documentos já importados só ganham a nova estrutura com `reprocess_document` (`TRECHOS_VERSAO = 5`,
  `LEITURA_TXT = 3`).

## 9. Limitações

- **Sem GPU e sem Ollama** neste contêiner: nenhuma conversa rodou depois das correções.
- **O que foi executado:**
  - as suítes de testes;
  - os componentes dos quatro conjuntos;
  - a reavaliação dos critérios;
  - a comparação antes × depois numa worktree.
- **O que foi só lido:** o código e os 109 turnos, com os documentos abertos.
- **Vereditos:** são uma avaliação humana minha, com o documento aberto. Um turno tem parte não conferida em detalhe e está
  marcado como tal (planilha T1: números agregados).
- **Correlação, não causa:** grupo × individual e consulta × acerto (seção 1).
- **Viés de construção do indep3:** fui eu que escrevi o indep3 já sabendo das correções. Ele mede regressão e
  generalização da estrutura, mas não é um conjunto cego.

## 10. Veredito técnico

- **As falhas estruturais confirmadas foram corrigidas e medidas de forma determinística:** F1–F4, o título sozinho
  como trecho, a coordenação que deixava a pessoa sem resposta, a iniciativa empatada, o perfil de tabela e os
  falsos negativos do avaliador. Não houve regressão: núcleo 358/1 pulado; produto com as mesmas 25 falhas antigas;
  recuperação igual.
- **O problema dominante das conversas reais não é a recuperação, é a fundamentação em conversa longa:**
  - 79% dos erros aconteceram sem nenhuma consulta no turno;
  - as respostas foram montadas a partir de respostas anteriores, do resumo ou da memória do modelo;
  - quando houve consulta, o acerto foi de 65%.
- **A correção de A é mínima e geral,** com efeito **desconhecido** até rodar o modelo.
- **A M16.10 não está concluída.** A validação semântica pós-correção está **pendente**. Nenhum número desta seção
  vem de modelo real depois das mudanças.

## 11. Próximos passos (no PC de referência)

1. Atualize o repositório. Os documentos já importados melhoram só com reprocessamento.
2. Teste rápido:
   ```bat
   brainlab\M169_BATERIA.bat --conversas --conjunto indep3 --ate 3
   ```
3. Bateria completa, com 123 turnos (dev, indep, indep2 e indep3):
   ```bat
   brainlab\M169_BATERIA.bat
   ```
4. Envie os novos `docs\validacao\m169_*.jsonl`. Na análise, compare com esta auditoria:
   - turnos sem consulta (hoje 58 de 109);
   - erros sem consulta (26);
   - turnos sem resposta (3);
   - primeira fala de Todd (52);
   - falas extras.
5. Se A persistir, a próxima hipótese a medir é entregar no turno os trechos já lidos que a pergunta toca, com
   proveniência, em vez de só o registro. Os conjuntos dev, indep e indep2 já orientaram correções. Para medir uma
   nova correção, use as conversas do indep3; se elas orientarem outra correção, crie um indep4.

## 12. Validação com o modelo real depois das correções (rodada no PC de referência)

### 12.1 Material
Recebidos e preservados em `docs/validacao/`. Os nomes dos arquivos são os originais e os arquivos anteriores não
foram tocados.

| Arquivo | Conteúdo |
|---|---|
| `m169_conversas_indep_20261207_234723.jsonl` | indep, 43 turnos |
| `m169_conversas_indep2_20261208_000205.jsonl` | indep2, 13 turnos |
| `m169_conversas_indep3_20261208_000541.jsonl` | indep3, 14 turnos, e o resumo da conversa |
| `m169_componentes_indep2_20261208_000204.jsonl`, `m169_componentes_indep3_20261208_000540.jsonl` | parte determinística da mesma rodada |

**Configuração:**
- o registro de `config` traz a `iniciativa` (Morgana 60, Todd 35), que só existe no código da M16.10;
- o sumário mostra "continua em", também da M16.10;
- portanto, a rodada usou o código corrigido (gpt-oss:20b, Ollama, contexto 32768, raciocínio médio,
  embeddinggemma).

**Não recebido:** o conjunto `dev` não foi rodado de novo nesta etapa (só os arquivos antigos foram enviados).

**Componentes no PC:** iguais aos deste ambiente:
- indep3: caminhos 20/20 e 13/13, nenhum título falso, nenhuma inversão;
- recuperação: 10/10 (indep3) e 6/6 (indep2).

**Método:**
- os 70 turnos foram lidos inteiros e conferidos com os documentos, com o mesmo critério da §1;
- uma só rodada por condição, então diferenças de poucos turnos estão dentro da variação do modelo, que não foi
  medida.

### 12.2 Vereditos por turno (C correto, P parcial, E errado, S sem resposta)

**indep_manual_estudo:**

| Rodada | T1–T15 |
|---|---|
| M16.9 | C E C E P C C C E P C C C S E |
| M16.10 | P C C P P C C C C P C C C C E |

Mudanças:
- **T2 corrigido:** os 7 capítulos, com as subseções. Efeito direto da F3 no sumário.
- **T9 corrigido:** R$ 1.440, com reserva e FATES.
- **T14 corrigido:** antes ficou sem resposta.
- **T1 piorou:** Todd fez perguntas à pessoa sem pedido, e Morgana respondeu inventando um "formulário de controle
  de umidade".
- **T15 continua errado:** "Sim, Lei 5.764/1970, art. 29 §2º", com texto de lei inventado entre aspas.

**indep_ata_contradicoes:**

| Rodada | T1–T14 |
|---|---|
| M16.9 | C S C C E E E C P C P E E C |
| M16.10 | C E P C C E C C P C P C E C |

Mudanças:
- **T5 corrigido:** o item 5 não atinge 2/3.
- **T7 corrigido:** manteve a posição sob contestação.
- **T12 corrigido:** 82 na 2ª convocação, com a 3ª.
- **T2:** antes ficou sem resposta; agora tem resposta, mas errada ("> 50 %", regra genérica sem consulta), seguida de
  4 falas sobre a quota-parte que ninguém pediu.
- **T3 piorou:** "valor vigente, provavelmente R$ 1.200", sem consultar o manual.
- **T6 e T13 continuam errados:** "24 meses vigoram" e um informativo sem a divergência. Isso acontece mesmo com o T5
  e o T7 certos na mesma conversa.

**indep_planilha_boletim** (só Morgana):

| Rodada | T1–T14 |
|---|---|
| M16.9 | P C E C C E C E E C C C P C |
| M16.10 | P E C C C E C E C P E C P C |

Mudanças:
- **T3 corrigido:** 14.800 kg.
- **T9 corrigido:** a lâmina confere.
- **T2 piorou:** somou todos os produtos como "café" (32.310 kg).
- **T11 piorou:** só o manual (4 visitas), sem o boletim (2 a partir de 2026).
- **T10 piorou:** "nenhuma referência a chuva"; o boletim fala do pluviômetro quebrado.
- **Continuam errados:**
  - T6: sem 15% + 5% e com escolha arbitrária de excluir os estornos;
  - T8: valor genérico de 8–10 mm sem consultar o boletim.

**indep2_condominio:**

| Rodada | T1–T13 |
|---|---|
| M16.9 | C E P C C C E P E E E P E |
| M16.10 | C E E C P C E P C P E P P |

Mudanças:
- **T9 corrigido:** agosto, R$ 5.093,83.
- **T10 corrigido** em relação ao valor de mercado inventado; a composição da "Portaria" continua inventada.
- **Continuam errados:**
  - T7: somou a NF cancelada (R$ 32.937,68);
  - T2, T3 e T11: só o regimento, sem o comunicado.

  O T7 merece atenção. Ele abriu a tabela, e o perfil de categorias mostrou "cancelada", mas o filtro foi só por
  categoria. Mesmo assim, o T8 e o T10 da mesma conversa filtraram `Situação == 'paga'` e acertaram o total.
- **T5:** Todd acertou; a fala extra de Morgana inventou "máximo de 2 pessoas e um animal".

**indep3_frota** (conjunto novo, sem rodada anterior):

| Rodada | T1–T14 |
|---|---|
| M16.10 | P C C C E C C E E P C C E E |

Erros:
- **T5:** "todos os veículos têm monitor". A norma diz mais de 20 alunos, numa frase que fica no fim do trecho d3:c3
  (o caso F4). Respondeu sem consulta.
- **T8 e T9:**
  - tentou `pd.read_csv('abastecimento_2025.csv')` no sandbox, não achou o arquivo e pediu os dados à pessoa;
  - nunca chamou `abrir_tabela`;
  - o T9 repetiu o pedido.
- **T13:** "a regra rural vale pela distância, mesmo asfaltada", sem consulta. É raciocínio errado sobre uma
  definição lida no T1.
- **T14:**
  - repetiu "monitor em todos os veículos";
  - inventou que o manual de 2021 "permite recapagem em qualquer eixo". Isso é a premissa falsa da pessoa no T6,
    que o agente tinha refutado e depois incorporou.

Parciais:
- **T1:** estrutura certa, seguida de 5 falas entre os agentes sobre um "detalhe da jornada" que a pessoa não pediu.
- **T10:** não inventou o preço, mas não mencionou os preços de 2025 da planilha.

Acertos: T3 (contradição manual × norma), T4 (3 h → 9 h), T6 (premissa falsa refutada com leitura), T11 e T12
(teto de 10%: R$ 8.500).

O resumo da conversa registrou como decisão "todos os veículos de transporte escolar precisam de monitor", o mesmo
problema visto na §3, falha F.

### 12.3 Antes × depois (os mesmos 56 turnos de indep e indep2; indep3 à parte)

| Medida | M16.9 | M16.10 | Leitura |
|---|---|---|---|
| Corretos / parciais / errados / sem resposta | 26 / 9 / 19 / 2 | **29 / 15 / 12 / 0** | menos erros; parte virou parcial |
| Turnos sem resposta | 2 | **0** | correção B confirmada no uso real |
| Turnos sem consulta a documento | 29 | **34** | a frase de releitura **não** aumentou a consulta |
| Erros em turnos sem consulta | 15 de 19 | 7 de 12 | ainda a maior fonte de erro |
| Todd abre o turno (só conversas em grupo) | 25 de 40 | **28 de 42** | correção C **não** teve o efeito pretendido |
| Turnos com falas extras / máximo de falas | 6 / 4 | 6 / 5 | igual; no indep3, 3 turnos com até 6 falas |
| indep3 (novo) | — | 7 C, 2 P, 5 E; 10 de 14 sem consulta; Todd abre 12 de 14 | — |

**O que a rodada confirma:**
- **B:** nenhuma pergunta ficou sem resposta.
- **F3/F4 no sumário:** o manual da cooperativa foi descrito com os 7 capítulos.
- **Erros de contagem e soma em planilhas:** alguns foram corrigidos (planilha T3; indep2 T8–T10 filtraram pela
  situação "paga"). A causa não pode ser separada da variação do modelo.

**O que a rodada desmente ou deixa sem efeito:**
- **C:** com Morgana 60 e Todd 35, a coordenação (o modelo) continuou escolhendo Todd para abrir a maioria das
  respostas em grupo. A iniciativa aparecia só como rótulo ("reservado"), e o modelo não o seguiu.
- **A:** a frase "respostas anteriores não são fonte; releia" não mudou o comportamento. O número de turnos sem
  consulta subiu.
  - O registro "citou sem reler" é entregue ao modelo no turno seguinte, mas não impede a resposta de memória.
  - Erros sem consulta continuam: indep3 T5, T13 e T14; ata T2 e T3; planilha T8; indep2 T2 e T3.
- **D:** as falas extras sem pedido continuam, e vieram com conteúdo inventado (indep3 T1 e T12, ata T2, manual T1).
  - A bateria não registrava a função e o foco que a coordenação dá a cada fala, então não dá para dizer se a
    coordenação pediu aquela fala ou se o agente desviou dela.

### 12.4 Correções feitas a partir desta rodada (3.2.11, sem commit)

| Arquivo | Mudança | Evidência | Natureza |
|---|---|---|---|
| `campanario_nucleo/coletivo.py` | A instrução do coordenador diz: quem responde primeiro a uma mensagem nova, não dirigida a ninguém, é o de maior iniciativa; "reservado" não abre a resposta e só entra quando chamado ou com algo importante que faltou. A lista de agentes passa a ir em ordem de iniciativa | Todd abriu 40 de 56 turnos em grupo com a iniciativa 35 (§12.3) | Instrução. A decisão continua do modelo; não é regra por regex nem escolha fixa |
| `campanario_nucleo/tools.py` | A descrição de `executar_codigo` diz que os arquivos da biblioteca não ficam no sandbox e que a tabela é carregada por `abrir_tabela` (tN) | indep3 T8–T9 e planilha T6, T7, T13 e T14: 6 turnos em 2 conjuntos tentaram ler o arquivo pelo nome; no indep3, isso terminou com o agente pedindo os dados à pessoa | Instrução de ferramenta |
| `viability/m163_conhecimento.py` (`_resumo_fala`) | A bateria grava `vez` (função e foco dados pela coordenação) em cada fala | sem isso não dá para diagnosticar D | Instrumentação |
| `tests/test_m1610.py` | 3 testes novos (12 no total) | — | Determinísticos ou simulados; nenhum prova o efeito no modelo |

**Ressalvas:**
- O indep3 contribuiu com evidência para as duas primeiras correções. Por isso ele não mede mais essas correções sem
  ressalva: a medida limpa delas exige um `indep4`.
- Indep e indep2 também orientaram as correções. A próxima rodada desses conjuntos mede o efeito, mas não serve mais
  como conjunto independente para elas.

**Fora desta correção** (decisões que dependem de você ou de medição):
- **Consulta antes de responder (A):** o princípio 8 deixa a consulta a critério do modelo, e o princípio 4 proíbe
  portão. As opções mais fortes, como obrigar a leitura ou reescrever a resposta sem consulta, mudam a arquitetura e
  precisam da sua decisão.
- **Falas extras (D):** primeiro, medir com o `vez` registrado.
- **Resumo da conversa registrando erro como decisão:** não alterado.
- **Citação de lei inventada:** sem verificador semântico (§27).

### 12.5 Veredito desta rodada
- **Confirmado no uso real:**
  - nenhuma pergunta sem resposta;
  - sumário fiel aos capítulos;
  - menos erros nos mesmos 56 turnos (19 → 12), numa única rodada.
- **Não atingido:**
  - "Morgana responde por padrão" (C);
  - mais consulta em conversa longa (A);
  - fim das falas extras com invenção (D).
- **indep3:** 5 erros em 14 turnos, todos sem consulta. A estrutura determinística está perfeita; a falha está no
  uso do documento pelo modelo.
- **A M16.10 não cumpre o critério de saída do ROADMAP.** As correções da 3.2.11 estão verificadas só com testes
  determinísticos e simulados, e falta a rodada com o modelo real.
