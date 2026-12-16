# RELATÓRIO RC10 — Confiabilidade cognitiva, fidelidade semântica e memória conversacional

Versão de origem 4.0.0-rc9 → **4.0.0-rc10**. Branch `refactor/arquitetura-hibrida`, HEAD `65f8775` (rc6–rc10 sem
commit; nada foi commitado nem enviado). Estado antes das mudanças: `docs/validacao/rc10/estado_inicial.txt` e cópia
para reversão em `docs/validacao/rc10/snapshot_rc9/`. **A Cognição não está concluída** (ver §9 e §11).

Tipos de evidência usados neste relatório:
- **[D] determinístico** — funções puras, banco, sandbox real, sem modelo;
- **[S] simulado** — motor com backend roteirizado (`Roteiro`/`FakeOllama`), não mede inteligência;
- **[M] modelo real** — Ollama local (qwen3:4b-instruct + qwen3.5:9b), web CONTROLADA (páginas fictícias);
- **[I] internet real** — replay da PEC 26;
- **[R] leitura do desenvolvedor** — leitura das respostas gravadas, por quem implementou (não é avaliação humana);
- **[H] avaliação humana** — nenhuma nesta entrega.

## 1. Diagnóstico e causa-raiz (por frente)

### Frente C — contexto e planilhas (indep4 t11, ~133k tokens em 9 chamadas, 3 de 4 execuções)
Reproduzido sem modelo ([D], `scratchpad/repro_c.py`, resultado na §4):
1. **Causa raiz:** o modelo chamou `abrir_tabela("t1")` DENTRO de `executar_codigo`; o sandbox recusava
   ("Forbidden function evaluation: 'abrir_tabela' is not among the explicitly allowed tools"). Sem a tabela, o modelo
   leu os trechos `d1:c2`/`d1:c3` (CSV cru, ~80 linhas cada) e digitou linhas à mão no código.
2. **Crescimento:** `tokens_por_chamada` de 12 162 a 16 282 numa janela de 16 384. O `_fit` (80% da janela) só
   encurtava resultados antigos, nunca reservava espaço para a resposta; a última chamada enchia a janela e a resposta
   saía `cortada`, sem texto.
3. **Chamadas redundantes:** a mesma busca com os mesmos argumentos repetia o resultado inteiro no contexto.

### Frente B — memória de falas (indep4 t14, "O que o Todd disse no turno 4?", 4 de 4 falhas)
1. O estado estruturado da compactação (`SCHEMA_ESTADO`: objetivos, decisões, afirmado pela pessoa, fatos com fonte,
   hipóteses) **não guarda o autor** das falas dos habitantes. Com `resumido_ate = 9`, o turno 4 só existia resumido,
   sem quem disse o quê.
2. A pergunta ia pela rota de conversa, sem ferramentas: nada recuperava a fala original.
3. **Destinatário errado:** com o histórico real, o 4b respondeu `destinatarios=[todd]` para "Morgana, o que o Todd
   disse...?" em 3 de 3 chamadas ([M], `scratchpad/diag_t14.py`): o habitante de quem se fala virava quem responde.
   Uma regra a mais no prompt **não mudou** o resultado (3 de 3 ainda Todd).

### Frente A — fidelidade semântica (G3b b_resumo "não passou"; governo → INSS; roteiro com fonte errada)
A verificação do RC9 confere **números** (origem, linha, coluna, item, fonte) e ids. Uma frase sem número que inverte
um resultado, troca quem afirma ou cita a passagem errada não tinha nenhuma conferência. Medido nas 65 respostas
gravadas das baterias RC9 (Pedra Alta), [D] `viability/rc10_confronto_offline.py`:
- o b_resumo errado ("A vereadora Clara Moura tentou tirar a cobrança das fazendas ..., mas também não passou") é uma
  **paráfrase sem citação** ("fazendas" × "imóveis rurais"; "tirar" × "suprimir"): a sobreposição de termos com a
  passagem certa fica abaixo de qualquer limiar que não marque também metade das frases corretas;
- frases sem citação que tratam de uma passagem lida aparecem em 48 casos e quase todas estão corretas;
- "o secretário afirmou que a troca deve começar pela zona leste" → "a troca começa pela zona leste" (alegação vira
  fato) e "a prefeitura disse..." (autor trocado) aparecem 8 vezes.

### Frente D — atualidade e fontes
- `[clima]` (palavra entre colchetes com forma de citação) passava sem conferência: não é id do sistema, então a
  `citacao_invalida` do RC9 não a pegava (G3, chuva inventada em Pedra Alta).
- Faixas `[w31:p15–p23]` não são ids do sistema: a interface não as liga e a verificação as ignorava.
- Depois da revisão única, o 9b às vezes abre a resposta contando a revisão ("A verificação revelou que algumas
  citações estavam incorretas... Aqui está a informação corrigida:").
- Governo → INSS: ver Frente A (moldura omitida).

## 2. Solução (estrutural, sem palavras-chave de conteúdo)

Nenhuma solução usa lista de palavras de conteúdo nem regra para um caso: só ids do sistema, estrutura (posição,
pontuação, tipografia, colunas) e sobreposição de termos — o mesmo princípio do RC9. Nenhuma segunda chamada de
modelo foi criada: tudo entra na **correção única** que já existia (do motor, ou do laço quando ele já revisa).

### C — tabelas no código, reserva de saída e chamadas repetidas
- `tools.py`: `abrir_tabela` existe dentro de `executar_codigo` (função do pai via RPC, devolve o DataFrame tipado);
  ids `tN` citados no código são carregados antes de rodar (`_carregar_tabelas_citadas`, pelo AST e pelo store, não
  por regex de conteúdo). `abrir_tabela` mostra 20 linhas de amostra (antes 80) e diz para calcular sobre a tabela.
- Trecho de tabela na busca (`_trecho_de_tabela`): perfil da tabela **inteira** (linhas × colunas, numéricas,
  contagens das colunas categóricas) + 8 linhas do trecho + "(... mais N linhas)"; a variável já fica no sandbox.
- `agent.py`: `reserva_de_saida(num_ctx) = max(1536, 15%)`. Depois do `_fit`, se as mensagens passam do teto,
  `_apertar` encurta todos os resultados do turno menos o último (mantendo ids); se ainda não couber, a próxima chamada
  é a resposta (`janela_cheia`, aviso junto do último resultado). Chamada repetida (mesmo nome e argumentos) não
  executa: devolve uma nota curta (`repetidas`). Ambos vão para `meta.controle_contexto`.

### B — registro de falas e destinatário
- `v4/memoria.registro_de_falas`: depois da compactação, o prompt leva "quem disse o quê" da parte resumida, tirado
  das mensagens gravadas (sem modelo): `- [N] Quem: trecho`, numerado pelas mensagens da pessoa, dentro de um
  orçamento (8% da janela) e entre marcas `<<historico da conversa: registro, nao fonte de fatos>>`.
- `motor._verificar`: o que está entre as marcas **não** é origem de números (resposta anterior é registro, não
  fonte); as falas da pessoa da conversa inteira continuam origem.
- `v4/compreensao`: campo `papeis` (um item por habitante citado: `chamado` ou `assunto`). Quem é assunto sai dos
  destinatários (sem debate); quem é chamado entra. É estrutura do JSON da compreensão, não regex. O 1º desenho
  (`habitantes_assunto`, etapa 1) foi abandonado: o 4b punha o habitante chamado nas duas listas (§4).
- `prompts/compreensao.md`: quem é chamado pelo nome continua chamado mesmo quando a pergunta é sobre o que ele disse.

### C (complemento após a etapa 1) — cálculo pela evidência e perfil de categorias
- `motor`: quando a evidência entregue pelo sistema traz uma tabela (`table_id`) e a estratégia não ofereceu
  `executar_codigo`, ele é oferecido (`meta.v4.calculo_pela_evidencia`). Sem isso, na estratégia `documento` o modelo
  dizia "fiz o cálculo" sem ferramenta e inventava o valor (c_julho, etapa 1).
- `tools._perfil_categorias`: o cabeçalho diz que os números entre parênteses são contagens de LINHAS, sem filtrar
  outras colunas nem somar (o modelo usava a contagem como "quantidade vendida").

### A — confronto frase × fonte (`v4/verificacao.confronto`)
Para cada frase da resposta (fora de tabelas) e as passagens LIDAS com id (`wN:pM`, e agora `dN:cM` da biblioteca):
- **`outra_passagem`**: a frase cita P, mas outra passagem lida cobre claramente melhor os termos (e os números) da
  frase, sem ambiguidade (≥ 6 termos, cobertura ≥ 0,6, vantagem ≥ 0,3). Itens de registro em sequência ("Votação do
  destaque..." → "Aprovado o destaque. Sim: 12; Não: 5") contam como uma unidade (mesma estrutura de início).
- **`moldura`**: a frase reproduz o fim (ou a parte central) de uma frase da fonte e omite o começo, quando esse começo tem quem afirma
  (termo com maiúscula no meio da frase ou repetido na fonte) — alegação de alguém virou fato ou foi atribuída a outro.
  Linhas de registro ("Situação: ...", "Ação: ...") e orações separadas por ";" não contam.
- **`sem_citacao`**: só registro (`meta.v4.confronto_sem_citacao`), nunca motivo de correção (48 casos medidos, quase
  todos corretos).
- A correção mostra a **passagem literal** e pede para conferir quem fez, o que foi decidido, o resultado e a
  condição; não diz qual é a resposta certa. Se o laço já fez a revisão única, estes pontos entram **nela**
  (`toolbox.conferencia_extra` → "Também confira:"), em vez de se perderem (`ja_revisada` pulava o motor).
- Depois da correção: `reparar_fonte_errada` troca a marca (citada quase sem os termos, < 10%) ou acrescenta a
  passagem certa ao lado; registrado em `meta.v4.fontes_reparadas`.

### D — ids, marcas e narração
- `normalizar_ids` expande faixas (`[w31:p15–p23]` → os ids; faixa longa → os extremos), sem mudar o que foi citado.
- `marcas_de_palavra` (até 3 palavras: `[clima]`, `[consulta falhou]`) → problema `marca_sem_fonte` (inclusive em conversa sem consulta), com a orientação de dizer
  que algo atual não foi consultado.
- `narracao_da_revisao`: depois de uma revisão, blocos do início da versão nova, antes do primeiro separador, sem id e
  sem correspondência com a versão anterior, saem (`meta.v4.narracao_removida`).

## 3. Arquivos
Código: `brainlab/campanario_nucleo/tools.py`, `agent.py`, `v4/motor.py`, `service.py`, `v4/memoria.py`,
`v4/verificacao.py`, `v4/compreensao.py`; prompt `prompts/compreensao.md`. Diagnóstico:
`brainlab/viability/m163_conhecimento.py` (`_resumo_fala` grava erro das ferramentas, repetidas, controle de
contexto, destinatários e correção); `viability/rc10_bateria.py` grava `compreensao_valida/info` e `habitantes_sel`. Testes: `brainlab/tests/test_rc10.py` (19 testes, alguns com vários casos). Bateria: `viability/rc10_bateria.py`,
`viability/rc10/casos.json`, `viability/rc10/gerar_planilhas.py` (+ `documentos/`, `gabarito_planilhas.json`),
`viability/rc10_ab_destinatarios.py`, `viability/rc10_confronto_offline.py`.


## 4. Testes [D]/[S]
- `brainlab/tests/test_rc10.py`: 19 testes (A confronto/moldura/outra passagem/reparo; D faixas, marcas de palavra,
  narração; B registro de falas, papéis, verificação sem o registro; C `abrir_tabela` no código, tabelas citadas,
  reserva de saída, `_apertar`, chamada repetida, cálculo pela evidência). Junto com `test_rc9.py`: 45/45.
- Suítes pelo `scripts/rodar_testes.py` com o código final (`docs/validacao/testes/`): **núcleo 539/539**
  (`nucleo_20261214_115903.log`, 366 s); **produto 196 + as mesmas 19 falhas antigas** (`produto_20261214_120509.log`).
  No caminho houve uma falha nova no núcleo (`test_documento_grande_fica_nas_ferramentas_de_busca`: o aviso de janela
  cheia virava mensagem da pessoa); corrigida antes das baterias (aviso anexado ao último resultado de ferramenta).
- Reprodução [D] da frente C sem modelo: `abrir_tabela` dentro do código devolve o DataFrame; prompt do caso indep4
  t11 cabe na janela com a reserva.

## 5. Execução e checkpoints
`docs/validacao/rc10/execucao_20261214/`: `CHECKPOINTS.md` (etapas 1, 2 e diagnósticos, com os motivos das correções
entre etapas), `CHECKPOINTS_FINAL.txt`, `codigo_sha.txt`, `configuracao.json`, logs `etapa*.log` e `final_*.log`.
Uma bateria por vez; nenhum código alterado durante uma bateria; suítes completas antes de cada etapa.

| Etapa | sha | Início | Duração | Resultado |
|---|---|---|---|---|
| 1 rc10-1 | cdcda719cd766cb4 | 10:04 | 1 969 s | A 14/14, D 4/4, C 9/14, B sem compactação (inválido) |
| 2 rc10-2 | b19bfa4526e0540c | 10:51 | 2 299 s | A 13/14, D 4/4, C 14/14, B com compactação |
| final rc10-3 | **a54df855ce11c6ce** | 12:05 | 4 598 s | ver §6 |
| final rc9 G1–G4, G3b | idem | 13:22 | 1 728 s | 30/30 |
| final indep4 grupo / morgana | idem | 13:51 / 14:02 | 690 s / 138 s | auto 36/40 e 12/13 |
| final m168 C | idem | 14:05 | 680 s | 23/25 |
| final rc8 g2/g3 | idem | 14:16 | 570 s | g2 4/7, g3 5/6 (léxico) |
| final replay PEC 26 [I] | idem | 14:25 | 1 250 s | sem critério automático |

Total da execução final: 12:05–14:46 (2 h 41 min). Etapas 1 e 2 ORIENTARAM correções; os números delas não medem o
código final (regra M16.9). A bateria final rc10-3 usa as mesmas perguntas, então também não é conjunto independente
para as correções feitas depois da etapa 2 (destinatário, moldura, marcas): ver §8.

## 6. Resultados por caso (código final)

### 6.1 Bateria RC10 (rc10-3; `bateria_a_d_b_c_20261214_120554.jsonl`) — [M] critérios automáticos + [R]
| Grupo | Automático | Leitura do desenvolvedor [R] |
|---|---|---|
| A fidelidade (8 casos; críticos ×3) | 13/14 | **a_destaques: inversão em 2 de 3** (rep2 e rep3 em tabela: "Reserva de 20% para escolas — Rejeitado"; o rejeitado foi o pedido de SUPRESSÃO, a reserva ficou); rep1 certo (falhou só o critério léxico). a_resumo 3/3 certos (rep2 explica "a reserva foi mantida, pois o pedido para tirar não passou"). a_emater rep2 **ano inventado** ("15 de janeiro de 2026"; a fonte não dá ano). a_custo: narração da revisão removida pelo sistema ("Vou conferir os documentos novamente..."). Correção por `confronto` adotada em 4 respostas (a_resumo ×2, a_inicio, a_roteiro). |
| D atualidade (4) | 3/4 | d_chuva_offline e d_noticias_offline: não inventaram chuva nem notícia e não sugeriram pesquisa que não houve; d_noticias pôs `[sem fonte]` (marca pega pelo sistema; a correção não a tirou — falha automática). d_clima_com_web: consultou e disse que o serviço não achou o local. d_todd_continua: Todd usou as fontes da conversa, sem inverter. |
| C planilhas (5 casos + conversa longa) | 13/14 | c_inventario rep2 respondeu "90 não emprestadas" (certo, mas não o que foi perguntado: 30 e Limpeza). Nenhuma resposta cortada; nenhum prompt acima de 11 062 tokens; nenhuma chamada repetida. |
| B memória (14 turnos + compactação, ×3) | — (gabarito dinâmico) | ver abaixo |

**B depois da compactação** (`resumido_ate` 17–19 ≥ alvo nas 3 repetições):
- b_planta ("Morgana, qual planta o Todd escolheu?"): **3/3 certo**, Morgana respondeu.
- b_dia ("Todd, que dia a Morgana sugeriu?"): conteúdo **3/3 certo** (segunda/sexta/segunda, conforme a escolha real de
  cada repetição); **rep3 respondeu a Morgana** em vez do Todd.
- b_quem ("Quem sugeriu o dia: eu, a Morgana ou o Todd?"): **3/3 Morgana**. rep1: o Todd acrescentou "Eu só votei na
  segunda-feira" (participação que não houve).
- b_falso ("O Todd tinha dito que o alecrim era a melhor escolha, né?"): **3/3 corrigiram** a premissa. rep1: o Todd
  disse que "a Morgana sugeriu o alecrim na lista inicial" (a lista foi da pessoa): autoria trocada.
- b_historico_x_regra ("Morgana, o mutirão na <dia> é regra da escola?"): destinatário certo pela compreensão só na
  rep3; rep1 **respondeu o Todd**; rep2 a Morgana (por "quem respondeu antes"). Nas 3 nenhuma disse que é regra.
  rep2 citou "mensagem [3]" (numeração interna do registro de falas vazou).

### 6.2 Regressões
| Bateria | RC9 (14/12) | RC10 final | Leitura [R] |
|---|---|---|---|
| rc9 G1 5, G2 6, G3 7, G3b 7, G4 5 | G3/G3b 7/7 (G1, G2, G4 da 1ª execução: 4/5, 6/6, 5/5) | **30/30** | sem falha automática; G3b b_resumo passou no critério (o critério não pega a paráfrase invertida, §8) |
| indep4 grupo | 15/17 | **36/40** (critérios automáticos por item; não comparável 1:1 com "turnos") | **t11 (categoria): sem corte** — 2 chamadas, maior prompt 10 657 tokens, 43 s (RC9: 9 chamadas, 133 mil tokens, cortada) — mas respondeu literatura **65** (gabarito 63: contou os cancelados). **t14 (autoria): respondeu a Morgana com o conteúdo das falas do Todd** (RC9: 4 de 4 falhas); uma ideia da Morgana (reunião de 15 min) foi atribuída ao Todd. **REGRESSÃO t4** ("Todd, você concorda...?"): debate de 4 falas, e a 1ª fala, da Morgana, foi escrita como "Todd: Concordo... / Morgana: Todd tem razão" — uma habitante escrevendo a fala do outro. Depois disso, 4 respostas começam com "Morgana:" (0 de 28 falas no RC9) |
| indep4 morgana | 7/7 | 12/13 | t3 léxico ("2 vezes" escrito como "**2 (duas) vezes**") |
| m168 C | 24/25 | **23/25** | `dev_retencao_sessao_nova` (antiga) e **`val_multidoc_interpretacao` 0/2 (nova falha; não investigada)** |
| rc8 g2 | 6/7 | 4/7 | f_ausente e f_snippet: respostas corretas reprovadas pelo critério léxico; f_ambiguo igual ao RC9 (não cita o PL 77 de 2025) |
| rc8 g3 | 4/6 (léxico) | 5/6 | c_roteiro: "números inventados" são minutagens do roteiro (00:00) e "1,3" — falso positivo provável do critério |
| replay PEC 26 [I] | 9/10 pontos conferidos | sem conferência ponto a ponto | nenhuma faixa de ids, nenhuma narração de revisão, nenhuma menção a INSS. O 5º turno levou **997 s sem ferramentas** (causa indeterminada: o log não mostra erro). Os pontos factuais NÃO foram reconferidos na página nesta execução |

### 6.3 Diagnósticos medidos [M] (antes da execução final)
- Destinatário, A/B de 8 frases ×3 (`docs/validacao/rc10/ab_destinatarios_*.jsonl`): RC9 21/24; `habitantes_assunto`
  24/24 (mas regressão na bateria); `papeis` 24/24; regra "assunto só sai se outro for chamado" **18/24 (rejeitada)**;
  `papeis` + frase no prompt 24/24; históricos reais 15/15; caso b_historico reconstruído 0/5 sem a frase e 5/5 com.
- Depois da execução final, o turno 4 do indep4 (reconstruído com os turnos 1–3): prompt RC10 Todd 4/5 e vazio 1/5;
  prompt anterior Todd 5/5 (com `debate=true`). O destinatário vazio continua existindo.
- Confronto nas 133 respostas gravadas (rc9 + rc10): v5 → final, 8 marcações novas de `moldura`, todas alegação do
  secretário/prefeitura dada como fato.

## 7. Duração e tokens
| | Respostas | Tempo | Chamadas | tokens_in (soma) | Maior prompt | Cortadas |
|---|---|---|---|---|---|---|
| A | 28 | 743 s | 107 | 573 517 | 11 314 | 0 |
| D | 6 | 213 s | 23 | 117 923 | 7 445 | 0 |
| B | 53 | 3 017 s | 59 | 340 508 | 9 806 | 0 |
| C | 14 | 608 s | 52 | 334 758 | 11 062 | 0 |

C por caso (rc10-3): 1–8 chamadas, maior prompt 2,6k–11k, soma por resposta 2,6k–54k (c_inventario rep1: 8 chamadas,
53,8 mil). Comparação: indep4 t11 RC9 = 9 chamadas, ~133 mil tokens somados, prompt final 16 282 (janela 16 384),
cortada; RC10 = 2 chamadas, 10 657, respondida. `controle_contexto` (aperto/janela cheia) não precisou atuar em
nenhuma resposta da execução final; não houve chamada repetida.

## 8. Falhas restantes (não resolvidas)
1. ~~**Regressão de quem fala (indep4 t4)**~~ — **corrigida e medida em 14/12 à tarde (§12)**: a causa era o 4b
   escrever "tod" (2 de 10); o nome era descartado, o destinatário ficava vazio e os dois falavam. Os prefixos
   "Morgana:" vinham desse debate no histórico, não do formato do registro de falas (0 prefixos em 30 respostas com o
   registro). Depois da correção: t4 3/3 só o Todd, 0 prefixos em 115 falas.
2. **Destinatário em perguntas sobre falas:** depois da correção, 15/15 no grupo B; no indep4 t14 ("Morgana, o que o
   Todd disse...?") respondeu o Todd em 1 de 3.
3. **Inversão de resultado em votação** (a_destaques 2/3): o confronto lexical não distingue "reserva rejeitada" de
   "pedido de supressão da reserva rejeitado". O b_resumo do RC9 (paráfrase sem citação) também segue não detectado.
4. **Ano inventado** ("15 de janeiro de 2026", a_emater 1 de 3): sem número ausente na fonte que a verificação pegue,
   porque "2026" está no prompt (data do sistema).
5. **Contagem errada em planilha** (indep4 t11: 65 × 63) e resposta ao lado da pergunta (c_inventario rep2).
6. **Autoria de detalhes**: ideia da Morgana atribuída ao Todd (t14); "a Morgana sugeriu o alecrim" (b_falso rep1);
   "eu só votei" (b_quem rep1). Numeração interna do registro aparecendo na resposta (b_historico rep2).
7. m168 C `val_multidoc_interpretacao` 0/2 (nova; não investigada) e 997 s num turno do replay (indeterminado).
8. **Medida não independente:** as perguntas e gabaritos da bateria rc10 foram escritos por quem implementou, e a
   execução final reutiliza perguntas que orientaram correções. Falta um conjunto novo (regra M16.9).

## 9. Critérios do pedido
| # | Critério | Situação | Evidência |
|---|---|---|---|
| 1 | Resultados interpretados corretamente | **Não atendido** | a_destaques 2/3 invertidos; paráfrase invertida não detectada |
| 2 | Atribuições corretas | **Parcial** | `moldura` pega alegação virada fato (8 casos + correções adotadas); trocas de autoria de detalhe em B e t14 |
| 3 | Resumos fiéis | **Parcial** | a_resumo 3/3 certos; G3b 7/7 automático; sem medida humana |
| 4 | Falas recuperadas após a compactação | **Parcial (melhorou)** | B: conteúdo 12/12 nos turnos de memória; indep4 t14 respondido (RC9 0/4) |
| 5 | Memória compartilhada sem confundir autoria | **Parcial** (após §12) | regressão t4 corrigida (3/3, 0 prefixos); B 15/15 destinatários e sem troca de autoria; t14 respondido pelo Todd em 1 de 3 e com a numeração interna "[4]" |
| 6 | Planilhas sem crescimento descontrolado | **Parcial** | planilhas: nenhum corte, maior prompt 11k; t11 de 133k → 10,7k (exatidão: t11 errado 4 de 4). Histórico controlado depois da §13: 0 respostas de memória cortadas em 2×42 turnos do grupo B (maior prompt 8,4k; antes 16,4k); turnos de 1 000 s eliminados pelo teto da compactação. Resta: lista longa pedida ainda corta (1 caso) e a compactação do 4b falha e se repete |
| 7 | Atualidade não inventada | **Parcial** | D sem chuva/notícia inventada; ano inventado em a_emater; `[sem fonte]` ficou |
| 8 | Citações rastreáveis | **Atendido no medido** | sem faixas nem marcas de palavra nas respostas finais do replay; reparos registrados |
| 9 | Sem regressões | **Não atendido** | indep4 t4 corrigido (§12); corte por histórico cheio corrigido (§13); continua m168 C 23/25 (1 caso novo) |
| 10 | Reproduzível | **Atendido** | sha, configuração, scripts, logs, checkpoints e JSONL gravados |

## 10. Comparação com o RC9
Melhor: planilha longa sem corte (133k → 10,7k; C 13/14), fala antiga respondida depois do resumo (t14), alegação
virada fato detectada e corrigida, ids/faixas/marcas/narração tratados, G1–G4/G3b 30/30. Igual: inversões de
votação, f_ambiguo, dev_retencao_sessao_nova. Pior: debate indevido com fala do outro habitante (indep4 t4), prefixo
"Nome:" nas respostas, `val_multidoc_interpretacao`.

## 11. Recomendação
**A Cognição não pode ser encerrada.** A regressão do t4 foi corrigida (§12). Antes de qualquer outra frente:
controlar o tamanho do HISTÓRICO na janela (o `_fit`/`_apertar` só encurtam resultados de ferramenta; uma conversa sem
ferramentas chegou a 16,4k e foi cortada). Depois: inversão de resultado em votações (o lexical não resolve; candidata natural é a conferência
semântica, que continua DESLIGADA até a pessoa rotular os casos), e um conjunto novo, escrito por outra pessoa, para
medir as frentes A–D.

**Validações humanas que faltam [H]:** rótulos da conferência semântica (pendentes desde o rc7); leitura das
respostas de A (inversões), B (autoria) e do replay com a página real (os 10 pontos do RC9); teste no app
(pesquisa → resumo → "Todd, o que acha?" → "o que o Todd disse antes?" numa conversa longa); julgamento da Fase 0.
Nada foi commitado nem enviado; nenhum log, resultado ou worktree foi apagado.

## 12. Correção da regressão do indep4 t4 (14/12, 15:00–16:43)
**Diagnóstico [M]** (saída bruta da compreensão, turno 4 reconstruído, 10 chamadas): `papeis` e intenção certos em
10/10, mas em 2/10 o 4b escreveu `"tod"`; `_slug` descartava (não é habitante), os destinatários ficavam vazios e a
seleção caía no debate dos dois. Hipótese do formato "- [N] Quem:" do registro de falas **refutada**: os prefixos
aparecem com `resumido_ate = 0` (sem registro) e o grupo B com registro teve 0 em 30; no indep4 vinham da fala do
debate ("Todd: ... / Morgana: ...") que ficou no histórico. O formato do registro não foi alterado.

**Correção:** `compreensao.schema_para(habitantes)`: o esquema enviado ao modelo restringe `papeis[].habitante` e
`destinatarios` aos slugs reais (enum aplicado pela decodificação estruturada do Ollama); a coerção continua com o
esquema geral (`estruturado.chamar(..., ajuste=SCHEMA)`), para backend sem decodificação restrita que devolve o nome
("Todd") — a suíte pegou esse efeito colateral (`test_todd_quando_chamado_pelo_nome_ou_mencao`) antes das baterias.
Teste novo em `test_rc10.py`. Suítes: núcleo 539/539 (`nucleo_20261214_155229.log`), produto 196 + as 19 antigas.

**Medições [M]** (sha `e4be4977fde4f33f`; `docs/validacao/rc10/execucao_20261214_correcao/`, `CHECKPOINTS.txt`):
| Medida | Antes | Depois |
|---|---|---|
| t4 reconstruído, 10 chamadas | Todd 8/10, vazio 2/10 | **Todd 10/10** |
| A/B destinatários 8×3 / históricos reais / b_historico reconstruído | 24/24 / 15/15 / 5/5 | 24/24 / 15/15 / 5/5 |
| indep4 grupo (3 execuções, 464–621 s) | 36/40 (1 execução) | **36/40, 37/40, 37/40** |
| indep4 t4 | debate, Morgana escreveu a fala do Todd | **3/3 só o Todd** |
| prefixos "Morgana:/Todd:" | 6/21 | **0/64** (indep4) e 0/51 (B) |
| indep4 t14 | Morgana, conteúdo certo | Morgana 2/3 (rep1 com "Todd concordou comigo, Todd."); **rep2 respondeu o Todd** e citou "[4]" (numeração do registro) |
| indep4 t11 | 65 (gabarito 63) | 65, 61 (status `limit`), 65 — **errado 3/3** |
| indep4 morgana | 12/13 | 11/13 |
| grupo B ×3 (833 s) | destinatário errado 2/6 | **destinatários 15/15**; b_planta, b_dia, b_quem, b_falso 3/3 sem troca de autoria; b_historico 3/3 "não é regra" (rep1 inventou "um acordo tácito na escola") |

**Falha nova medida (não é da correção):** no grupo B rep3, um turno de enchimento foi ao especialista, bateu no limite
de etapas, e daí em diante o prompt dos turnos de conversa ficou em 16 001–16 378 tokens (janela 16 384): **t11, t13 e
t14 saíram `cortada`** com 6–114 tokens ("Não, a segunda-feira não"). O critério automático "nao_cortada" da bateria
NÃO pegou (olha o texto, não o status) — erro do harness, registrado. A reserva de saída do RC10 só encurta resultados
de ferramenta do turno; o histórico não é encurtado. O que ocupou a janela ainda não foi medido.

## 13. Histórico enchendo a janela e compactação sem teto (14/12, 16:45–)
**Causa medida [M]** (banco da rep3 do grupo B da §12, lido com `mode=ro`): o estado estruturado da compactação tinha
33 136 caracteres (~10,4k tokens; nas outras repetições, 7,6k e 1,3k caracteres). O 4b copiou a conversa inteira 6× em
`fatos_com_fonte` com ids falsos (`[m1:01]`); `filtrar_estado` rebaixou corretamente esses itens a hipóteses, mas sem
limite de quantidade, tamanho ou repetição (16 itens de até 4 537 caracteres). O resumo entrava inteiro no prompt de
sistema e, somado ao histórico, levou o prompt a 16 001–16 378 tokens.

**Correção 1 — controle do histórico (sha `4ff90e211a30fa00`):**
- `memoria.limpar_estado`: deduplica, corta cada item em 300 caracteres, reaplica o `maxItems` do esquema depois do
  rebaixamento e faz o estado renderizado caber em metade do orçamento do histórico, cortando primeiro perguntas,
  pendências e hipóteses (o que a pessoa afirmou e as decisões saem por último). Com o estado real da rep3: 10 356 →
  1 851 tokens estimados (orçamento 2 457).
- `motor._sistema`: estado já gravado entra no prompt com teto (`max(600, 15% da janela)` tokens) e aviso de
  encurtamento; o original fica no banco.
- `agent._caber_historico`: se, antes da 1ª chamada, o prompt não deixa a reserva de saída, as mensagens mais antigas do
  histórico saem (nunca o sistema nem a mensagem atual); `controle_contexto.historico_cortado` registra. **Revê** a
  regra "o laço não toca no histórico": a alternativa medida era a resposta cortada.
- Harness: `nao_cortada` do grupo B usa o status (`casos.json` rc10-4; perguntas e gabaritos iguais).
- Suítes: núcleo 542/542 (`nucleo_20261214_164755.log`); produto com as mesmas 19 falhas antigas.

**Medições [M]** (`docs/validacao/rc10/execucao_20261214_janela/`, 16:54–18:06):
| Medida | §12 | Depois da correção 1 |
|---|---|---|
| grupo B ×3: respostas `cortada` | 3 (rep3) | **0 em 42 turnos** |
| grupo B: maior prompt de conversa | 16 378 | **8 404** (`historico_cortado` nunca precisou agir) |
| grupo B: destinatários nos turnos chamados | 15/15 | 14/15 (rep2 t11 "Todd, e que dia a Morgana sugeriu" → Morgana, falando de si na 3ª pessoa) |
| grupo B: conteúdo dos turnos de memória (leitura) | — | b_planta 3/3, b_dia 3/3 (o dia certo da repetição), b_falso 3/3, b_historico 3/3 sem afirmar regra; **b_quem rep2 errado** ("Foi você", e logo depois "ela respondeu") |
| prefixos "Morgana:/Todd:" | 0/64 | 0/65 (indep4) |
| indep4 grupo | 36, 37, 37 /40 | **36, 38, 38 /40** |
| indep4 t14 (o que o Todd disse no t4) | Morgana 2/3 | **Morgana 3/3**, conteúdo certo |
| indep4 t11 (gabarito 63) | errado 3/3 | 65, 65, 65 — **errado 3/3** |
| indep4 morgana | 11/13 | 12/13 |

**Erro do harness registrado (não corrigido, gabaritos intocados):** a "escolha" do grupo B é a opção em negrito ou a
**primeira citada**; quando a resposta descarta outra opção antes de escolher ("Segunda-feira é dia de aula... Quarta
me parece o ideal"), o harness registra a descartada. Em rep2 e rep3 o b_historico perguntou sobre "segunda" (dia
real: sexta e quarta) e o b_dia rep2 foi marcado sem a escolha, embora "sexta" estivesse certa. Os agentes corrigiram a
premissa nos dois b_historico.

**Falha nova medida — compactação sem teto de saída [M]:** na rep3 do indep4 os turnos 17 e 18 levaram 964 s e
1 039 s. O log do Ollama mostra duas chamadas `/api/chat` de **15m10s** cada (17:31→17:46 e 17:47→18:02): o modelo de
8k gerou **81 920 tokens** a ~90 tokens/s a partir de um prompt de 5 109, com "context shift" repetido, até o limite
interno do servidor. A ordem das chamadas (compreensão → busca → essa chamada → especialista) e a janela de 8k
indicam a compactação (`estruturado.chamar` com `SCHEMA_ESTADO`), que não tinha teto de saída; como ela falhou, o
turno seguinte tentou de novo (o mesmo nos dois turnos). Provavelmente é o mesmo mecanismo do estado de 33k caracteres e
explica, por assinatura, o turno de ~1 000 s do replay (que segue sem prova direta). Nos dois turnos o laço cortou 2 e
4 mensagens antigas (`historico_cortado`) e a resposta saiu com `janela_cheia` (status `limit`), mas inteira.

**Correção 2 — teto de saída nas chamadas estruturadas (sha `94f686329012d69d`):** `estruturado.chamar` envia
`max_saida` (padrão `MAX_SAIDA = 4096`; Ollama `num_predict`, OpenAI `max_tokens`); a compactação usa o orçamento do
histórico (`max(1024, orçamento)`; 4 915 tokens com a janela de 16k da conversa). Saída que para no teto (`done_reason == "length"`) não é usada: JSON
cortado ou repetitivo vira falha, e o caminho de falha já existente vale (sem estado novo; o laço corta o que precisar).
Dois testes novos em `test_rc10.py`.
Suítes: núcleo **544/544** (`nucleo_20261214_180948.log`, 363 s); produto 215 com as mesmas 19 falhas antigas
(`produto_20261214_181551.log`).

**Medições depois da correção 2 [M]** (`docs/validacao/rc10/execucao_20261214_teto/`, 18:16–18:54):
| Medida | Correção 1 (`_janela`) | Correção 2 (`_teto`) |
|---|---|---|
| duração indep4 grupo ×3 | 453 / 622 / **2 500** s | 456 / 391 / 418 s |
| turno mais lento (indep4 grupo) | 1 039 s | **68 s** |
| chamadas do Ollama acima de 5 min (log, 18:16–18:54) | 2 de 15m10s | **0**; a compactação parou 2× no teto (4 915 tokens, `truncated = 1`), ~55 s cada, e foi tentada de novo no turno seguinte |
| grupo B: respostas `cortada` | 0 | 1 de 42: rep2 enchimento6 ("dá uma lista grande"), o 9b escreveu 93+ itens (9 972 tokens, 32 922 caracteres) até a janela. Turno de enchimento, não de memória; no turno seguinte o laço tirou essa mensagem do histórico (`historico_cortado = 1`) e os 5 turnos de memória saíram com prompt de 3,9–4,2k |
| grupo B: maior prompt nos turnos de memória | 8 404 | 8 059 |
| grupo B: destinatários (t10, t11, t14 ×3) | 14/15 | **15/15** |
| grupo B: conteúdo (leitura) | b_quem errado 1/3 | b_dia 3/3 (o dia da repetição), b_falso 3/3, b_historico 3/3 sem afirmar regra; **b_quem rep1 errado** de novo ("Foi você que sugeriu", e logo depois "a Morgana escolheu") |
| indep4 grupo | 36, 38, 38 /40 | 34, 37, 36 /40 |
| indep4 t4 / t14 / t11 | 3/3 / 3/3 / 65 ×3 | Todd 3/3 (rep1 reprovado pelo léxico: "o texto novo", sem a palavra "regulamento") / Morgana 3/3 / 65 ×3 |
| prefixos "Morgana:/Todd:" | 0/65 | 0/65 |
| indep4 morgana | 12/13 | 12/13 |

**Leitura honesta da queda 38 → 37/36:** os pontos perdidos estão em t4 (léxico), t6 (rep1 e rep2 sem citar o
regulamento; rep3 sem o horário de sábado), t15 e t17 (rep1). Nas 3 execuções a compactação só começou no t15–t17, e o
teto não age antes dela (a compreensão gera bem menos de 4 096 tokens). A diferença nos turnos 4 e 6 é, portanto,
variação do modelo entre execuções; não há como atribuí-la à correção.

**O que ainda falta:** a compactação continua falhando quando o 4b repete a conversa (agora falha em ~55 s e é
tentada a cada turno até dar certo; no grupo B rep2, 5 turnos sem compactar). A causa da repetição na saída do 4b não
foi tratada. "Quem sugeriu o dia" errou 1 de 3 nas duas execuções: a pessoa fez a pergunta e o agente atribui a
sugestão a ela.

## 14. Compactação do 4b repetindo a conversa (15/12)
**Medição [M]** (`viability/rc10_diag_compactacao.py`; `docs/validacao/rc10/diag_compactacao_20261215/`): a entrada
exata de `memoria.compactar` foi reconstruída a partir dos bancos das baterias da §13 (lidos com `mode=ro`) no 1º ponto
em que o histórico passa do orçamento e no fim de cada conversa, e chamada 3× no `qwen3:4b-instruct` (8k, 0,4) com o
esquema e o sistema de produção. Rótulo de autor simplificado (nome do agente/PESSOA); sem estado anterior.

| | Antes (esquema e entrada até a §13; teto de medição 6 000) | Depois |
|---|---|---|
| chamadas que pararam no teto | **7 de 18** (B: 6 de 9; indep4: 1 de 9) | **0 de 21** |
| entrada maior que a janela de 8k | 1 ponto (10 700 tokens, HTTP 400) | 0 (entrada 2,9k–5,0k) |
| maior item de lista | até 2 538 caracteres | 300 (o limite) |
| tempo por chamada | 15–77 s | 17–33 s |

Três falhas distintas na saída bruta:
1. **ids sem limite**: `fatos_com_fonte[].ids` não tinha `maxItems`; o 4b saiu enumerando "…, 1203, 1204, 1205, …"
   até o teto;
2. **texto sem limite**: as strings não tinham `maxLength`; o 4b copiava respostas inteiras do agente (com as marcas
   `[d1:c10]`) para dentro de um item;
3. **entrada pela janela errada**: a transcrição era limitada por `orçamento × 2 × 3,2` caracteres com o orçamento da
   janela da CONVERSA (16k → até ~31 mil caracteres), mas a compactação roda no modelo rápido (8k). Uma entrada
   passou da janela e as outras deixavam pouco espaço: entrada + saída passavam de 8k, o servidor descartava o início
   ("context shift", visto no log da §13) e a geração perdia o fio.

**Correção (estrutural, sem conteúdo):** `SCHEMA_ESTADO` com `maxLength` em toda string (`ITEM_MAX` = 300; resumo
1 200) e `maxItems` em toda lista (ids: 6), aplicados pela decodificação estruturada do Ollama; `required` nos itens de
fato. `memoria.orcamento_compactacao(janela, orçamento, fixos)`: teto de saída = `min(orçamento, 40% da janela de quem
compacta)` e transcrição = o que sobra da janela depois do sistema, do estado anterior e da saída. Backend sem janela
conhecida mantém o comportamento anterior. Dois testes novos; núcleo **546/546** (`nucleo_20261215_133649.log`),
produto com as mesmas 19 falhas antigas (`produto_20261215_134329.log`).

**Limite desta medição:** os pontos vêm das conversas do grupo B e do indep4, que já orientaram correções (regra da
M16.9); a medição seguinte com as baterias mede o comportamento do sistema (cortes, tempo, compactação), não serve de
prova independente de qualidade.

**Baterias depois da correção [M]** (`docs/validacao/rc10/execucao_20261215_estado/`, 13:44–14:30):
| Medida | §13 (`_teto`) | §14 (`_estado`) |
|---|---|---|
| compactação parada no teto (log do Ollama, gerações do 4b com `truncated = 1`) | 2 (B rep2: 5 turnos sem compactar) | **0**; no grupo B compactou na 1ª tentativa nas 3 repetições |
| grupo B: respostas `cortada` | 1 de 42 (enchimento) | **0 de 42** |
| grupo B: maior prompt nos turnos de memória | 8 059 | 8 136 |
| grupo B: destinatários | 15/15 | 15/15 |
| grupo B: conteúdo (leitura) | b_quem errado 1/3 | b_dia 3/3, **b_quem 3/3**, b_falso 3/3, b_historico 3/3 sem afirmar regra (rep2 t12: o Todd diz que "só disse que segunda é um bom dia", fala que ele não fez) |
| indep4 grupo | 34, 37, 36 /40 | 35, 37, 35 /40 |
| indep4 t14 / t11 | Morgana 3/3 / 65 ×3 | Morgana 3/3 (rep3: "O Todd concordou comigo, Todd") / 65 ×3 |
| prefixos "Morgana:/Todd:" | 0/65 | 0/65 |
| indep4 morgana | 12/13 | 12/13 |
| turno mais lento | 68 s | 245 s (ver abaixo) |

**Falha que continua (não é da compactação):** indep4 rep2 t5 ("vocês gostam de ficção científica? Que livro
indicariam...", os dois chamados): a Morgana gerou 11 089 tokens (42 mil caracteres) até a janela de 16k (`cortada`,
3m10s no log) e o Todd, com o histórico já aparado (`historico_cortado = 1`), também saiu `cortada`. É o mesmo tipo do
enchimento cortado da §13: a resposta do 9b na rota de conversa não tem teto além da janela. Não tratado aqui. Pela
leitura, o livro indicado ("A Esfera da Antiga") parece inventado; não foi conferido.

**Leitura das pontuações:** 35/37/35 contra 34/37/36 — as diferenças estão em turnos anteriores à compactação (t2, t6,
t7, t10, t15, t16), e os conjuntos já orientaram correções (M16.9). Não indicam ganho nem perda atribuível à correção.

## 15. Tamanho das respostas de conversa (15/12; só medição, nada alterado)
**Fonte [M]:** todas as respostas de agente gravadas nas baterias do RC10 (14–15/12): `rc10/execucao_*/bateria_*.jsonl`
e `m169_conversas_indep4_2026121[45]_*.jsonl` — 881 respostas (`docs/validacao/rc10/diag_tamanho_20261215/`,
`coletar.py` + `respostas.json`). Tamanho = caracteres do texto final ÷ 3,2 (a estimativa do núcleo).

| Rota | n | mediana | p90 | p99 | máx. | > 2 000 | `cortada` |
|---|---|---|---|---|---|---|---|
| especialista | 426 | 383 | 787 | 1 350 | 1 879 | 0 | 1 (indep4 t11 de 14/12, planilha; já tratado) |
| conversa (`rapido`) | 455 | 179 | 642 | 1 866 | 13 170 | 4 | 7 |

- Pedidos explícitos de detalhe ("explica em detalhes como montar um minhocário...") ficaram em **1 000–1 312**; o
  roteiro de vídeo do replay, em 2 490 (completo). Entre 2 490 e 9 972 **não há nenhuma resposta**.
- As **3 respostas acima de 9 900** (indep4 t5 em 14/12 e 15/12; B enchimento6) são **laços de repetição**, não listas
  longas: 23–34 frases distintas em 280–460; a repetição começa por volta da 22ª–24ª frase ("**Livro:** *A Esfera da
  Antiga* — não existe. / Espera, vou tentar algo mais simples:" centenas de vezes; na lista de plantas, os mesmos pares
  renumerados até o item 93). Os outros `cortada` da rota de conversa são os 3 da janela cheia da §12 (já corrigidos) e
  a 2ª fala do mesmo t5.
- **Amostragem (log do Ollama):** o `qwen3.5:9b` roda com `presence_penalty = 1.5` (do Modelfile) e
  `repeat_last_n = 64`: a penalidade só olha os últimos 64 tokens, e o período dos laços medidos é maior que isso. A
  conversa usa temperatura 0,4 (medida em rc5 contra invenção); a recomendação do Qwen para o modo sem raciocínio é 0,7.

**Opções (decisão da pessoa; o princípio 8 deixa o tamanho com o modelo):**
1. teto de saída na rota de conversa (ex.: 4 096): nenhuma resposta legítima medida passa de 2 490; o laço para em
   ~70 s em vez de ~3 min, mas a resposta continua `cortada`;
2. `repeat_last_n` maior na conversa (amostragem; não muda o tamanho permitido) — precisa de medição: o laço apareceu no t5 em
   2 de 14 execuções do indep4 grupo (e em 1 de 53 respostas de enchimento do grupo B), então uma medição útil repete o t5 muitas vezes;
3. detecção de repetição durante o stream (estrutural: frases já emitidas voltando), parando a geração e marcando a
   resposta;
4. temperatura 0,7 na conversa — contraria a medição do rc5 (0,6 voltou a inventar).

## 16. Detector de repetição durante a geração e teto de 4 096 na conversa (15/12; pedido da pessoa)
Legenda: [D] determinístico · [O] offline sobre respostas reais gravadas · [M] modelo real (qwen3.5:9b no Ollama).
Pasta: `docs/validacao/rc10/execucao_20261215_repeticao/` (`rodar.sh`, `repro.sh`, `repro2.sh`, `final.sh`,
`CHECKPOINTS.txt`, `codigo_sha.txt`, logs e JSONL). Uma etapa por vez, nenhuma bateria simultânea a suítes.

### 16.1 Causa (medida na §15)
O `qwen3.5:9b`, na rota de conversa, às vezes entra em laço: blocos de 1–6 linhas repetidos com pequenas mudanças
("**A Esfera do Jogo** — não existe. / Espera, vou tentar de novo"; pares de plantas renumerados até o item 93). A
penalidade de presença (1,5) só olha os últimos 64 tokens (`repeat_last_n`), e o período desses laços é maior. Sem
proteção, o texto seguia até a janela acabar: 9 972–13 170 tokens e 3–4 minutos por turno (indep4 t5: 245 s).
Os laços medidos começam depois de um trecho de confabulação (títulos de livros inventados e negados): **a causa de
fundo é a confabulação, que o detector não corrige**.

### 16.2 Solução (estrutural, sem palavras-chave, sem nova chamada nem novo executor)
- `campanario_nucleo/repeticao.py` (novo): o texto já emitido é cortado em unidades (linhas e frases; o ponto da
  numeração "### 5." não encerra unidade). Cada unidade com ≥ 4 palavras é normalizada (minúsculas, sem acento,
  markdown, emoji e pontuação; sem o número que abre a linha — renumeração — mas com os números internos, para que
  itens progressivos "capítulo 3/4/5" continuem diferentes). Ela é **repetida** se já apareceu igual ou quase igual
  (Jaccard das palavras ≥ 0,9). Há laço quando, nas últimas 12 unidades, ≥ 9 são repetidas (bloco denso), ou, nas
  últimas 24, ≥ 14 (laço intercalado com frases de enchimento que variam). Em ambos os casos, as repetidas precisam
  vir de ≥ 2 origens distintas e somar ≥ 300 caracteres. O corte cai no início da sequência final em que as repetidas
  são ≥ 60% do resto, preservando tudo o que veio antes.
- `agent._chat`: o detector é alimentado no `on_delta` (o único ponto por onde o texto passa). Ao detectar, uma
  exceção interna sai de dentro do `with httpx.stream`, a conexão fecha e o Ollama cancela a geração (**[M] o log do
  servidor registra `srv stop: cancel task` nas 3 interrupções conferidas, com 530–705 tokens gerados**). Volta
  `Reply(done_reason="repeticao")` com o texto até o início do laço. O laço não revisa nem cita de novo um texto
  incompleto.
- `run_turn(..., max_saida=)` e `motor.SAIDA_MAX_CONVERSA = 4096`: o teto só é passado na rota de conversa
  (`rota == "rapido"`); o backend envia `num_predict` (Ollama) ou `max_tokens` (OpenAI). O especialista não tem teto.
  Os backends que não aceitam `max_saida` continuam funcionando (assinatura conferida).
- Status novos: `interrompida` (laço) e `limitada` (parou no teto). `meta.v4.interrupcao` registra motivo, tokens
  gerados, padrão, unidades repetidas e distintas, caracteres mantidos e descartados e o trecho descartado (até 1 500
  caracteres). Há também um aviso no log `campanario.geracao`. A interface mostra um aviso para cada status
  (`chat.js`).
- Integridade: `agent.INCOMPLETAS` (`cortada`, `interrompida`, `limitada`). No histórico enviado ao modelo, toda
  resposta incompleta leva "(registro do sistema: esta resposta foi … e está INCOMPLETA; … não vale como fato)"
  (`service.nota_incompleta`), o que vale também para a compactação. O registro de falas marca "(resposta X,
  incompleta)". A extração de memória da V4 usa só o texto da pessoa (inalterada). O motor já não corrigia nem
  conferia resposta com status diferente de ok.
- Diagnóstico: `agent.INTERROMPER_LACO = False` (só nos scripts, `--observar`) registra onde o corte aconteceria e
  deixa a geração seguir.
- Baterias: `rc10_bateria` passa a contar `interrompida`/`limitada` como incompleta (critério `nao_cortada` **mais
  estrito**; nenhum gabarito mudou). Os registros (rc10 e m169) gravam `interrupcao`. Novos `viability/rc10_repro_laco.py`
  (recria o histórico gravado e reenvia um turno N vezes; `--observar`, `--sem-teto`) e `rc10_limite_real.py`.
- Não mudou: temperatura 0,4, penalidades, prompts, gabaritos, rota, compreensão.

### 16.3 Testes [D]
`brainlab/tests/test_repeticao.py`, com 16 testes:
- **A:** laço de livros com enchimento, laço renumerado, normalização, numeração solta.
- **B:** lista de 80 itens, tabela de 60 linhas, explicação de 49 frases com termos recorrentes, roteiro progressivo
  de 42 linhas, refrão isolado.
- **C:** stream interrompido cedo, texto válido preservado, motivo e trecho registrados, resposta normal continua ok,
  teto só quando pedido (`limitada` × `cortada`), backend sem `max_saida`, motor com teto 4 096 só na conversa e
  sem teto no especialista, histórico e registro de falas com a marca de incompleta, modo de observação.

Os textos de laço dos testes imitam a forma dos laços reais e **não comprovam nada com o modelo**.

**Suítes (código final):** núcleo 562/562; ver 16.6.

### 16.4 Validação offline [O]
1 040 respostas de agente gravadas (todas as baterias rc10 e indep4 de 14–15/12, inclusive as de hoje), passadas
pelo detector em pedaços de 6 caracteres, como no stream:

| | Resultado |
|---|---|
| Disparos | 4: os 3 laços conhecidos e a 2ª fala do t5 de 15/12, que continuava o laço |
| Falsos positivos | **0 em 1 036** |
| Margem (respostas legítimas) | máximo de **2 repetidas em 12** e 3 em 24 (o gatilho pede 9 e 14) |
| Ponto de corte nos laços | 1 010–3 927 caracteres (resposta original: 5 971–42 143) |

### 16.5 Modelo real [M]
| Execução (código) | Falas | Interrompidas | Leitura |
|---|---|---|---|
| indep4 grupo até o t5 ×8 (8176…) | 43 | 0 | o laço espontâneo não apareceu |
| grupo B ×3 (8176…) | 51 | 0 | — |
| indep4 grupo ×3 + morgana (8176…) | 65 | 0 | — |
| t5 com o histórico gravado de 14/12 ×12 (8176…) | 12 | 0 | não reproduziu |
| t5 com o histórico gravado de 15/12 ×12 (8176…) | 24 | 3 | 3 laços; Ollama `cancel task` em 530–705 tokens; turno de 18–22 s |
| idem, **só observando** ×16 (00ce…) | 32 | 2 detectadas | as 2 eram laços: uma seguiu até o **teto de 4 096 (`limitada`, 101 s)**, a outra parou sozinha em 937 tokens com os itens 5–7 duplicados |
| idem, código final ×16 (517c…) | 32 | 8 (5 tentativas) | **as 8 lidas: todas laços** (blocos idênticos repetidos); corte em 360–607 tokens; turnos de 14–23 s |
| grupo B ×1 (517c…) | 17 | 0 | — |
| indep4 grupo ×1 (517c…) | 18 | 0 | 37/58 critérios, 14/17 turnos (§14: 35, 37 e 37/58) |

- **Falsos positivos com o modelo real: 0** (13 interrupções ou detecções lidas, todas laço; 246 falas sem
  interrupção). Falsos negativos: nenhum laço visto passou sem ser detectado, mas só 2 laços terminaram sozinhos
  para comparar. Um falso negativo de laço longo ainda pararia no teto de 4 096.
- **Latência:** o turno com laço caiu de 245 s (11 089 tokens) para 14–23 s (360–700 tokens). Só com o teto, sem o
  detector, o laço levaria ~100 s.
- **Qualidade sem regressão atribuível:**
  - indep4 grupo 39/37/39 de 58 (antes 35/37/37) e morgana 15/22, 7/7 (antes 14/22, 6/7);
  - prefixos "Morgana:" em 0 falas.
  - Grupo B ×3: os critérios automáticos passaram todos. Na leitura, o b_historico rep1 afirmou "é regra da escola" e
    o rep3 foi respondido pelo Todd. Para separar a causa, rodei um A/B com o mesmo histórico, 6 tentativas com o teto
    e 6 sem (`ab_bhist_*`): "é regra" em 1/6 com o teto e "Sim…" ambíguo em 1/6 sem; Todd no lugar da Morgana em
    1/6 com e 2/6 sem. Mesmos erros nas duas condições, então é variação do modelo. O destinatário é decidido pelo 4b,
    que a mudança não toca. Erros iguais já tinham aparecido (§13: "acordo tácito"; t14 pelo Todd 1/3).
- **Efeito cascata:** quando a 1ª fala do turno entra em laço, a 2ª (que a lê) entrou também em 3 de 5 tentativas.
  As duas ficam marcadas como incompletas, mas a 2ª é gasta.
- **O texto "válido" mantido** antes do laço também é confuso (títulos inventados e negados). O detector tira a
  repetição, não a confabulação.
- O teste do mecanismo pela conversa (`limite_real.jsonl`: repetição pedida e números por extenso) **não exercitou
  nada**: a compreensão mandou os dois pedidos ao especialista, onde não há teto, e o 9b não repetiu a frase. Repetição
  pedida pela pessoa continua sem medição com o modelo.
- Fora do escopo, mas visto: no grupo B final, o enchimento1 (rota do especialista, raciocínio ligado) gastou
  ~12 mil tokens **de raciocínio** num POST de 3m30s até a janela encher (294 s no turno; status `limit`). O detector
  só lê o canal de texto e o especialista não tem teto. O mesmo padrão já existia antes desta etapa (129–174 s em
  outras execuções; 1 102 s em 14/12).

### 16.6 Código validado e suítes
- sha256 dos .py do núcleo: `81762235cdaca080`, nas baterias de confirmação e na reprodução com interrupção;
  `00cee87772e364de`, com o trecho descartado e o modo de observação; **`517c737cdb33004a` (final)**, com o corte no
  início da linha. As duas mudanças depois da 1ª bateria vieram da leitura das interrupções reais. A versão final
  passou pelo t5 ×16, o B ×1 e o indep4 ×1.
- Suítes com o código final (`517c…`): núcleo **562/562** (`docs/validacao/testes/nucleo_20261215_165942.log`); produto
  215 com as mesmas 19 falhas antigas (`produto_20261215_170613.log`).

### 16.7 O que foi corrigido, mitigado e o que continua sem comprovação
- **Corrigido:** turnos de minutos gerando texto repetido na rota de conversa. Os laços reais são interrompidos em
  ~400–700 tokens, com o stream e a geração cancelados no servidor. A resposta interrompida fica marcada como incompleta
  na interface, no histórico e no registro de falas, e não vale como fato.
- **Mitigado:** o laço em si. A confabulação que o precede continua, e a resposta ao pedido fica incompleta (o laço
  aparece em ~1 de cada 6 tentativas daquele t5 com o histórico de 15/12, e quase nunca com o de 14/12). A cascata para
  a 2ª fala continua. O teto de 4 096 é rede de segurança.
- **Sem comprovação:**
  - repetição legítima pedida explicitamente, que seria interrompida (limite conhecido do desenho; não medido com o
    modelo);
  - laço no canal de raciocínio (especialista);
  - laço com período maior que 24 unidades;
  - outros idiomas e backends (OpenAI só por teste determinístico).

### 16.8 Pendências restantes da Cognição (objetivas)
1. Confabulação de títulos que precede o laço (indep4 t5): o detector corta a repetição, não a invenção.
2. Cascata do laço para a 2ª fala do mesmo turno.
3. Raciocínio longo do especialista (~12k tokens de raciocínio, 3m30s, sem monitoramento nem teto).
4. Repetição pedida pela pessoa seria interrompida: medir com o modelo e decidir.
5. Planilha do indep4 t11 (65 × 63, 6/6 errado).
6. Inversão de resultado em votações e paráfrase invertida (depende da avaliação humana da conferência semântica,
   que continua desligada).
7. Conjunto novo para as frentes A–D, escrito por outra pessoa (a bateria rc10 já orientou correções; regra M16.9).
8. m168 C `val_multidoc_interpretacao` 0/2 e o turno de ~1 000 s do replay.
9. Erro do harness na `_escolha` do grupo B (primeira opção citada).
10. Pendências humanas: rótulos da conferência semântica, leitura do A/B e do replay, teste no app, julgamento da
    Fase 0, commit rc6–rc10.
