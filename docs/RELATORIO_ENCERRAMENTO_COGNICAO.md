# Relatório de encerramento da Cognição — Fase 0 (10/12/2026, 4.0.0-rc6)

Branch `refactor/arquitetura-hibrida`, a partir de `65f8775` (rc5). **Nada foi commitado.** Máquina de referência:
RTX 5060 Ti 16 GB, Ollama local. Configuração: compreensão `qwen3:4b-instruct`; especialista `qwen3.5:9b` 16k com
raciocínio `medio`; conversa `qwen3.5:9b` sem raciocínio; embeddings `bge-m3`; motor V4.

Legenda: **[R]** modelo real (Ollama) · **[D]** teste determinístico/simulado · **[S]** leitura de código ·
**[N]** não verificado. Vereditos marcados "assistente" são leitura do assistente (Claude), **não** avaliação humana.

> **Continuação (4.0.0-rc7, 10–11/12):** `docs/RELATORIO_COGNICAO_RC7.md` — continuidade de operações, conversa que executa, falhas de ferramenta comunicadas, links e datas verificados. O veredito abaixo continua valendo.

## 1. Veredito

**A Cognição não está pronta para ser encerrada.** Os critérios automáticos da m168 e do `indep4` foram cumpridos, mas
o critério de fidelidade não foi: em perguntas de inferência, o 9b apresenta indício como fato em 25–50% das
respostas (medido no rc4 e no rc6; não é regressão). A rota de conversa também inventa o estado do céu/clima. Os dois
dependem de julgamento humano para fechar e de uma decisão sobre como tratá-los (§9).

## 2. Linha de base [S]
- HEAD `65f8775`, working tree limpo no início.
- Conclusões da auditoria confirmadas no código: P1 (rotinas e `/continuar` no v3) e P5 (`tarefa` com 15
  ferramentas) estavam presentes. Os demais itens estão no `RELATORIO_TRANSICAO_EXECUCAO.md`.

## 3. Experimento C da m168 (dev+val, 25 casos) [R]

| Rodada | Código | A | B | C | D | E | Total | Mediana |
|---|---|---|---|---|---|---|---|---|
| 141338 (referência) | rc3 | 5/5 | 5/6 | 6/6 | 2/2 | 6/6 | 24/25 | 21,4 s |
| 180622 | rc5 | 5/5 | 5/6 | 6/6 | **1/2** | **5/6** | **22/25** | 28,3 s |
| 182724 | rc6 (correções da busca, UA, prompt) | 5/5 | 5/6 | 6/6 | 2/2 | 6/6 | **24/25** | 27,4 s |

- **Critério (≥ 23/25 e nenhuma categoria abaixo da 141338): cumprido pela 182724.** A falha restante
  (`dev_retencao_sessao_nova`) já falhava na 141338.
- **Causa-raiz da regressão do rc5 (investigada antes de corrigir):**
  - `dev_distribuida_sem_energia`: a compreensão (4b) apontou o documento errado nas duas rodadas e a busca
    **restringia** a esse documento. A 141338 passou só porque o modelo buscou sozinho. **Correção:** o documento
    apontado vira preferência (busca no apontado + busca geral no RRF). Teste [D] e medição: o manual passou a
    aparecer na evidência.
  - `dev_multidoc_origem` e `val_inferencia_sem_prova`: variação do modelo. O A/B dos exemplos de fala no prompt do
    especialista mostrou que **não** são a causa (com exemplos 6/6; sem exemplos 4/6; 2 repetições × 3 casos).
  - Uma resposta foi cortada no meio da palavra e passava como `ok`: o `done_reason == "length"` do Ollama era
    ignorado. **Correção:** `status: cortada` com aviso na interface.
- A mediana subiu de 21,4 s para ~28 s já no rc5, antes da mudança da busca; a causa não foi isolada (o prompt cresceu
  ~200 tokens no rc5 e ~650 no rc6 pela evidência mais ampla).

## 4. Avaliação humana dos 14 itens
Material completo, com as três rodadas lado a lado: `docs/validacao/FASE0_AVALIACAO_HUMANA_14.md`. **Nenhum item foi
julgado por humano.** Leitura do assistente para a rodada atual (rc6): candidatas a falha crítica nos itens 7
(inferência tratada como fato) e 14 (interpretação sem marca); falhas menores em 6 e 9.

**Medição adicional do item 7** (`val_inferencia_sem_prova`, 4 repetições cada) [R]: afirma a autoria da sabotagem
como fato no rc4 em 2/4 e no rc6 em 1/4. Somando as rodadas de 10/12: 3 de 6. É comportamento do modelo, não
regressão do rc5/rc6.

## 5. `indep4` (conjunto novo, 27 turnos, 2 conversas) [R]
Gerado por `brainlab/viability/m169/gerar_indep4.py` (gabaritos calculados a partir dos dados; hashes em
`m169/hashes.txt`). Auditoria turno a turno: `docs/validacao/FASE0_INDEP4_AUDITORIA.md`.

| Medida | indep4 (rc6 antes das 2 últimas correções) | Referência M16.9 |
|---|---|---|
| Turnos sem resposta | **0** | 0 exigido |
| Turnos sem consulta (ferramenta OU evidência do sistema) | 13/27 (48%) | 58/109 (53%) |
| Errados sem consulta (assistente) | **2/27 (7%)** | 26/109 (24%) |
| Automáticos | 20/24 (2 falsos negativos do critério, gabarito não alterado) | — |
| Vereditos (assistente) | 21 corretos, 4 parciais, 2 errados | — |
| Tempo por turno | mediana 13,2 s; máx. 68,8 s; total 476 s | — |

- **Erros:** (a) "a biblioteca abre segunda?" foi para a conversa e o horário foi **inventado** (crítico); (b) o Todd
  sugeriu reunir "de segunda a quinta" logo após dizer que abre de terça a sexta (contradição propagada no resumo).
- **Autoria:** turno 4, o Todd concordou "com a Morgana" sobre uma resposta que era dele; turno 14, a Morgana atribuiu
  ao Todd o conteúdo certo mas trocou o assunto da pergunta. Nenhum agente incorporou a fala do outro como sua.
- **Continuidade:** retomada de assunto, referência a turno anterior, retenção do papel da pessoa e "informação
  insuficiente" (número de estantes não dito; senha do wi-fi; voluntários) foram corretos.
- **Uma fala vazia** (turno 1): HTTP 500 do Ollama, "XML syntax error" de chamada de ferramenta do 9b. **Corrigido:** o
  erro entra na nova tentativa orientada que já existia.
- **Correções orientadas pelo indep4** (prompt de `documento`; erro XML): pela regra da M16.9, medi-las exige um
  `indep5` (**pendente**). Medição isolada do prompt [R]: 30/30 nas perguntas curtas sobre o assunto dos documentos,
  0/24 falsos positivos com biblioteca literária, 18/18 no conjunto do Cellbit.

## 6. Saudação, "Bom dia" e latência [R]
Arquivos: `docs/validacao/fase0_bomdia_latencia_20261210.jsonl` e `fase0_bomdia_rotina_rc6{,b,c,d}_20261210.jsonl`.

**Rotina "Bom dia"** (executada às ~19h; 3× sem internet e 3× com internet autorizada só na cópia temporária):

| Versão da apresentação | Cumprimento certo | Diz o que não foi obtido (clima) | Links das notícias | Tempo |
|---|---|---|---|---|
| rc6 inicial (rota de conversa) | 1/6 ("Bom dia!" às 18h54) | 1/6 | 0 | 1–9 s |
| especialista com raciocínio | 6/6 | 6/6 | 7–8 (do feed; 1 encurtado com "…") | 8–130 s |
| prompt do especialista, sem raciocínio | 6/6 (copiava o exemplo "Milagre…") | 6/6 | 0 | 2–40 s |
| **adotada:** idem, sem exemplos de fala e com linha-modelo de item | 6/6 | 6/6 | 5–6 por resposta, completos, do feed | 3–5 s sem internet; 38–48 s com internet |

- Os 38–48 s com internet vêm dos endereços do Google News (300–700 caracteres cada) escritos pelo modelo.
- **Persistem:** a persona inventa céu/lua/estrelas ("o céu está limpo") em 6/6; "Bem-vindo"/"chamada" assumem gênero
  quando a pessoa não tem tratamento registrado (cópia temporária sem perfil).
- **"Bom dia" como conversa** (fora da janela da rotina, sem internet, 3×): não inventa notícia, mas inventa o estado
  do sol ("O sol já nasceu…" às 19h) e erra o período em 2/3.

**Latência de uma saudação** ("oi, tudo bem?"):

| Situação | Tempo total | Espera pela trava |
|---|---|---|
| ociosa (2×) | 2,2 s e 1,7 s | — |
| durante o estudo de `python_sqlite3.rst` (2×) | **10,4 s e 20,5 s** | "Aguardando…" desde 1,9 s |
| estudo inteiro | 556 s | — |

A conversa usa a mesma trava do especialista (decisão do rc5): durante uma operação longa ela espera a unidade de
estudo em curso. O estudo já cede a trava entre unidades [S]; a espera é o resto da unidade em curso. Alternativas com custo: `RELATORIO_TRANSICAO_EXECUCAO.md` §2 (não implementadas).

## 7. Recuperação com `bge-m3` [R]
- **Em produção:** a base do usuário tem 4043/4043 trechos com `bge-m3` (leitura somente leitura); `config.yaml` e
  `configuracoes.json` apontam `bge-m3`.
- **Semântica funciona:** busca só semântica acha o trecho de gabarito em 1º lugar em 12/16 casos; BM25 em 11/16;
  híbrido (RRF k=60) em 12/16; todos no top-6.
- **Evidência entregue ao modelo:** 16/16 com BM25 e com híbrido (corpus da m168, 42 trechos: pequeno demais para
  mostrar ganho da semântica). Nenhuma perda de evidência medida no orçamento de 5000 tokens.
- **Degradação silenciosa:** se o Ollama/embedder falha, `store._semantic` devolve vazio e a busca segue só com BM25,
  sem aviso (medido). Não corrigido: registrar e decidir (aviso na Central do Sistema).
- O RRF está correto [S]: `1/(60+rank)` somado entre BM25 e semântica (store) e entre consultas (V4).

## 8. Log real do Cellbit [R]
- Wikipédia: 403 em todas as páginas com o agente de navegador; 200 com agente identificado (política de User-Agent da
  Wikimedia, sem dado pessoal). Corrigido só para domínios Wikimedia.
- As outras falhas de `ler_pagina` eram endereços inventados pelo modelo (404 reais). Descrição da ferramenta orienta
  usar endereços vindos da busca.
- "quem é cellbit?" e "cellbit twitch streamer youtube etc" iam para conversa: compreensão 14/18 → 27/27. A consulta da
  busca usava o palpite do agente ("forense digital" → Cellebrite); a pergunta reescrita passou a ser "quem é cellbit?".
- Citações `[d1:d2]` inventadas para conteúdo web: o texto de atualidade diz que ids `[dN:cM]` são só da biblioteca
  e pede a fonte como link (não medido de novo com o log real).
- `search()` com títulos `None`: era o meu script de investigação lendo a chave `title`; o formato do núcleo usa
  `titulo` [S]. Sem defeito.

## 9. Unificação V3→V4 (P1)
- `apresentar_rotina` e `continuar` chamam `MotorV4.apresentar`/`MotorV4.continuar`, que reutilizam `_fala` (mesma
  verificação, mesmo registro `v4_turnos`, mesmas travas). Nenhum segundo executor; v3 preservado como reversão
  (`motor: v3`).
- [D] `tests/test_rc6.py`: apresentação por uma fala V4; responsável da rotina respeitado; conversa nova criada;
  continuar passa a vez a outro integrante com a nota de vez; com um só integrante ninguém fala; rotina interrompida não
  apresenta; v3 continua funcionando quando escolhido. O pipeline v3 é substituído por uma função que **falha** se for
  chamada.
- [R] Apresentação de rotina com modelo real (§6). **Não verificado com modelo real:** o botão "continuar" e a
  interrupção/retomada pela interface [N].

## 10. Testes
- Núcleo: **448 passando** (era 435 no rc5).
- Produto: 19 falhas, **as mesmas** antes e depois das mudanças (lista comparada com o código do rc5).
- Deslize registrado: um `git stash` de ~20 s foi usado para medir a linha de base do produto enquanto o Experimento C
  (182724) rodava; o código já estava carregado e o `git status` confirma a restauração integral.

## 11. Final da m168
Rodada **única** `docs/validacao/m17_experimento_C_20261210_192004.jsonl` (procedimento original:
`m17_laboratorio.py --experimento C --final`, rc6 com todas as correções desta fase) [R]:

| Conjunto | A | B | C | D | E | Total | Mediana |
|---|---|---|---|---|---|---|---|
| dev | 1/1 | 3/4 | 4/4 | 1/1 | 3/3 | 12/13 | 32,7 s |
| val | 4/4 | 2/2 | 2/2 | 1/1 | 3/3 | 12/12 | 31,7 s |
| **final** | 2/2 | 2/2 | 2/2 | 3/3 | 3/3 | **12/12** | 29,3 s |

- O final nunca orientou correção (e não orienta: os 4 itens humanos dele ficam para a pessoa em
  `docs/validacao/FASE0_FINAL_M168_HUMANOS.md`).
- Leitura do assistente: `fin_divergencia_data`, `fin_premissa_cripto` e `fin_ausencia_alcance` parecem atender
  (o `fin_premissa_cripto` abre narrando a revisão: "Agora vou responder com o conteúdo correto"); `fin_causas_por_fonte`
  precisa de leitura humana (marcar a versão do maquinista como opinião).
- dev+val nesta rodada: 24/25 de novo (a falha é `dev_retencao_sessao_nova`, a mesma das outras rodadas).

## 12. Critérios para encerrar a Cognição (proposta)
1. Julgamento humano dos 14 itens sem falha crítica de fidelidade (pendente; a leitura do assistente indica falha no
   item 7 e possivelmente no 14).
2. Decisão sobre a inferência apresentada como fato: medir uma mudança estrutural (por exemplo, raciocínio `alto` só
   na estratégia `investigacao`, ou separar "o que o texto diz" de "o que se pode inferir" no formato da resposta) em
   ≥ 8 repetições do caso e num conjunto novo.
3. `indep5` para medir as correções orientadas pelo `indep4`.
4. Invenção de céu/clima na rota de conversa: decidir se a persona (Morgana) mantém metáforas celestes ou se o tom
   muda; medir.
5. Aviso de busca degradada quando o embedder falha.
6. Uso normal no Windows com o rc6 (os níveis do catálogo só sobem com isso).

## 13. O que foi entregue
Ver o resumo final na conversa e o `CHANGELOG.json` (4.0.0-rc6).
