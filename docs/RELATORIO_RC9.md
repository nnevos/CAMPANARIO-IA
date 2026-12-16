# RELATÓRIO RC9 — Integridade e proveniência das evidências (4.0.0-rc9)

Data: 11/12/2026. Origem: 4.0.0-rc8. **Sem commit e sem push.** Nada aqui declara a Cognição concluída.

Legenda de evidência: **[D]** determinístico (pytest, funções puras e banco) · **[S]** simulado (motor com backend
roteirizado) · **[M]** modelo real (Ollama: `qwen3:4b-instruct` compreensão, `qwen3.5:9b` resposta) com web
**controlada** (páginas fictícias servidas pela bateria) · **[I]** internet real · **[H]** leitura das respostas pelo
desenvolvedor (não é a avaliação humana da pessoa).

## 1. Correção de uma afirmação do RC8 (c_todd)

O RC8 (§7, Grupo 3, e §8 item 3) disse que o Todd "trocou as fontes" no caso c_todd. **Está errado.** As páginas
controladas do rc8 dizem "Segundo a prefeitura, o custo estimado é de R$ 2,1 milhões" (jornal) e "A Secretaria de
Transportes ... estima ... R$ 3,4 milhões" (rádio): o Todd atribuiu cada valor ao órgão que a própria fonte cita. A
única falha do c_todd foi o número 1,3, uma diferença calculada sem `executar_codigo`. O RELATÓRIO_RC8 ganhou uma
errata nos dois lugares (o texto original foi mantido). O catálogo de competências foi corrigido do mesmo modo.
Consequência: a "atribuição entre fontes" continua como risco geral, mas não tinha, até o RC9, um caso medido.

## 2. Causas (o que o RC8 deixava passar)

1. **A fonte da internet não tinha identidade.** Página e busca eram texto solto nas saídas das ferramentas; a resposta
   citava links. Não havia id para a afirmação apontar, nem como conferir se o link apontado tinha sido lido ou só
   visto na busca, nem como recuperar o trecho num turno seguinte sem reenviar tudo.
2. **Tabela e lista viravam texto corrido.** O cabeçalho da coluna e o item que vem antes de uma linha de resultado
   não acompanhavam o número. Na página real da PEC 26, o resultado "Suprimido o texto. Sim: 212; Não: 174" vem logo
   depois do item "Votação do DTQ 14 ... § 10 do Art. 17" e logo antes do item do art. 165-A; o modelo ligou o
   resultado ao item seguinte.
3. **A verificação só perguntava se o número existe na fonte**, não se ele está junto do que a frase liga a ele
   (linha, coluna, item, órgão). O número existia, então passava.
4. **A continuidade (rc8) reenviava todas as saídas gravadas**, escolhidas por `continua_pesquisa` ou por sobreposição
   com o conjunto inteiro: assunto antigo podia entrar, e o que a resposta anterior realmente usou não ficava registrado.
5. **Citações fora do formato** (`[d1:43]`, `[w1:c9]`) e de fonte não lida só eram tratadas pela revisão única; o que
   sobrava chegava à pessoa.
6. **O histórico não dizia quais afirmações não tinham fonte**: só "não conferida" no nível da resposta inteira.

## 3. Soluções e arquivos

| Frente | O que foi feito | Onde |
|---|---|---|
| A — proveniência | Registro por conversa: `wN` estável por endereço (normalizado), "lida" × "só resultado", texto lido guardado; passagens `wN:pM` com seção, colunas da tabela e item anterior; `texto_de` recupera qualquer id | `brainlab/campanario_nucleo/v4/evidencias.py` (novo; tabela aditiva `v4_evidencias`) |
| A | `pesquisar_web`/`buscar_noticias` registram e prefixam `[wN]`; `ler_pagina` registra e mostra as passagens com id; `texto_trecho` aceita `w…` | `tools.py` |
| A/E | Um só padrão de ids do sistema (`ID_SISTEMA`), usado no laço, nas ferramentas, no serviço, na memória, na verificação e na interface | `agent.py`, `tools.py`, `service.py`, `v4/memoria.py`, `v4/verificacao.py` |
| B — tabelas | `relacoes_numericas`: números ligados na frase precisam estar juntos numa passagem; senão diz se o resultado é de outra linha, se a coluna foi trocada, ou se o resultado foi ligado ao item seguinte (registro em sequência). Vários fatos numa frase, cada um junto na sua passagem, não são marcados | `v4/verificacao.py` |
| B/D | `atribuicoes`: número dito como de um órgão/pessoa (nome pela tipografia), quando só a fonte que não cita esse nome o traz e outra fonte cita o nome | `v4/verificacao.py` |
| C — continuidade | `evidencia_anterior` pelo registro: fontes apontadas pela compreensão (campo novo `fontes`, validado contra o catálogo) → `fontes_usadas` da resposta anterior → sobreposição de termos **por fonte**. Entrega as passagens com os mesmos ids (cota; ranqueadas pela pergunta quando não cabem) e as pistas marcadas. Conversas antigas: registro preenchido das saídas gravadas | `v4/motor.py`, `v4/compreensao.py`, `prompts/compreensao.md` |
| C | `meta.v4.fontes_usadas` (citadas; sem citação, as lidas/recebidas) | `v4/motor.py` |
| D — fato × inferência × geral | Prompts: conhecimento geral dito como tal; resultado de registro em sequência ligado ao item anterior ou dito como não explícito; pista dita como pista | `prompts/sistema_v4.md`, `prompts/sistema_conversa.md`, `v4/motor.py` (`ESTRATEGIA_TXT`), `service.py` (`WEB_ON`) |
| D | `mapa_afirmacoes` (sustentada / sem_sustentacao / pista / relacao / sem_fonte / sem_origem) gravado em `meta.v4.afirmacoes`; o `registro_de_fontes` do histórico lista as afirmações sem fonte conferida | `v4/verificacao.py`, `service.py` |
| E — citações | `fonte_nao_lida`; id `wN` inexistente na conversa = `citacao_invalida`; depois da correção única, `reparar_citacoes` troca a marca pelo único trecho lido que sustenta a frase (números + ≥50% dos termos, com margem) ou a retira | `v4/verificacao.py`, `v4/motor.py` |
| Interface | `[wN:pM]`/`[wN]` viram citações clicáveis (trecho, endereço, lida ou pista); avisos de relação numérica, atribuição e fonte não lida; contagem de afirmações sem fonte | `src/campanario/web/app/js/markdown.js`, `js/chat.js`; rota `GET /api/conversas/{id}/evidencias/{eid}` em `web.py`; API 19 (`js/main.js`) |
| Testes | 24 testes [D]/[S] | `brainlab/tests/test_rc9.py`; ajustes de expectativa em 3 testes do rc8 (ver §6) |
| Bateria | Conjunto novo (Pedra Alta), web controlada, conferência independente do motor | `brainlab/viability/rc9_bateria.py`, `brainlab/viability/rc9/casos.json` |

## 4. Decisões arquiteturais

- **Sem banco paralelo:** uma tabela aditiva `v4_*` no mesmo SQLite (padrão de `v4/memoria.migrate`). O cache de
  páginas (`web_pages`) continua sendo o cache; o registro guarda o que **esta conversa** obteve e com que id.
- **Sem segundo executor e sem segunda revisão:** as conferências novas entram na mesma correção única do motor; o
  reparo de citações é determinístico (não chama o modelo).
- **Princípio 3:** nenhuma conferência usa lista de palavras. Usam ids do sistema, estrutura (linhas de tabela,
  itens de lista, cabeçalhos), tipografia (nome capitalizado) e sobreposição de termos/números. O tipo
  `relacao_invertida` depende da ORDEM das passagens, não de palavras como "votação".
- **A compreensão aponta fontes, o sistema valida:** o 4b devolve `fontes` (ids do catálogo); ids que não existem são
  descartados. Sem a compreensão, a continuidade usa o que a resposta anterior registrou ter usado.
- **Respostas anteriores continuam não sendo fonte:** a evidência anterior é o texto lido, com os ids originais.
- **Conferência semântica continua desligada.**
- **Compatibilidade:** conversas antigas preenchem o registro uma vez a partir das saídas gravadas; nada é reescrito.
  Habitantes não mudaram.

### Correção feita durante a validação (continuidade)
A 1ª bateria mostrou que o 4b **nunca** preenche `continua_pesquisa` nem `fontes`. Medição isolada da compreensão
[M], com o contexto do G3 (pesquisa anterior registrada): 0 de 15 continuações ("resuma isso", "Todd, o que acha
disso?", roteiro, pergunta de acompanhamento) com qualquer dos dois campos. Um campo mais simples, `assunto_novo`
("a mensagem deixa o assunto das últimas respostas?"), acertou **15 de 15** (12 continuações = false; 3 "filme" = true).
Regra adotada: sem assunto novo, as fontes que a resposta anterior registrou (`fontes_usadas`) acompanham a mensagem.
Campo ausente (formato antigo) = assunto novo (não supõe continuidade). **Ressalva M16.9:** essa medição usou as
mensagens do G3; o G3b (frases novas, escrito antes de rodar) foi preparado para medir de forma independente, mas
**não chegou a rodar** (a execução foi interrompida — ver §7).

Também da 1ª bateria: o 9b escreveu `[w2:p1:w2:p2]`. Como os ids são do sistema, `normalizar_ids` separa em
`[w2:p1, w2:p2]` (formatação, sem decisão de conteúdo).

## 5. Resultados

### Determinísticos e simulados [D]/[S]
- `brainlab/tests/test_rc9.py`: 26 testes (proveniência, tabelas, relação invertida, coluna trocada, atribuição,
  fonte não lida, citação inexistente, reparo, mapa de afirmações, continuidade, mudança de assunto, Todd depois da
  Morgana, ids grudados).
- Suíte do núcleo: ver §6 (execução final).
- Sanidade com a **página real da PEC 26** [I]: 113 passagens; o resultado 212/174 aparece como
  `[w1:p69] ... Suprimido o texto. Sim: 212; Não: 174 ... (logo depois de: «Votação do DTQ 14 ... § 10 do Art. 17»)`.
  `relacoes_numericas` marca "art. 165-A suprimido por 212 a 174" como `relacao_invertida` e aceita "§ 10 do art. 17
  ... 212 a 174" e "68 a 7 no 1º turno e 66 a 8 no 2º" (sem falso positivo).

### Bateria rc9, 1ª execução [M] (`docs/validacao/rc9/bateria_20261211_181612.jsonl`, código antes da correção de continuidade)
Critérios léxicos escritos antes; conferência independente feita pela bateria (registro do banco), não pelo motor.

| Grupo | Resultado | Leitura [H] |
|---|---|---|
| G1 proveniência | 4/5 | página lida: cita `[w1:pN]` certos; só snippet: dito como não confirmado (o blog não abre); divergentes: 3,6 prefeitura / 5,1 Associação, cada um com o trecho certo; outro turno: placar do 2º turno recuperado pela evidência anterior. **Falha: sem fonte** — a pergunta geral (internet desligada) foi classificada `documento`, a evidência era irrelevante e o agente disse "vou buscar" e parou (não respondeu) |
| G2 tabelas | 6/6 | artigo certo (7 a 10, rejeitado), artigo 9 (12 a 5, suprimido), colunas vizinhas (Finanças: 1 contrário, 2 abstenções), dois turnos, Emenda 2 × Emenda 3 (6/11 × 11/6), comissão mais contrária — todos com a linha certa. No artigo 9 uma frase extra citou `[w1:p6]` (Emenda 1) para a Emenda 3; a verificação marcou `numero_de_outra_linha` e a correção não resolveu |
| G3 continuidade | 5/7 | roteiro, pergunta anterior, correção (a pessoa errada é corrigida: 14 a 3), mudança de assunto (sem evidência), múltiplas fontes: ok. **Falhas: resumo e Todd sem evidência anterior** (causa acima). O resumo **afirmou "a alíquota para comércios foi reduzida"** (falso: o destaque foi rejeitado) — exatamente a falha que o RC9 quer evitar; o Todd acertou os números de memória do histórico, sem fonte. O roteiro disse "dois meses depois, 17 de novembro" (são 14 dias) |
| G4 fidelidade | 5/5 (critérios só parciais) | conhecimento geral: "30 dias conforme conhecimento geral, mas isso não consta" — **rotulado** como geral (o valor em si é discutível); inferência legítima: maioria apoiou, ok, **mas inverteu Sim/Não do destaque do art. 4 ("rejeitado por 10 a favor e 7 contrários")** — não detectado; inferência como fato: não afirmou o veto, blog dito como pista `[w4]`; contradita: corrigiu a pessoa (3,6 é da prefeitura), mas atribuiu "não respondeu à reportagem" ao secretário; ausente: disse que não encontrou |

Conferência independente nas 23 respostas finais: 0 ids inexistentes, 0 ids só de busca citados como passagem,
0 passagens inexistentes; 1 marca fora do formato (`[w2:p1:w2:p2]`, hoje normalizada). Relações marcadas pela
verificação na resposta final: 4, das quais 3 problemas reais (Emenda 2 ligada ao destaque do art. 4; 6% atribuído
à rádio; resumo misturando fontes) e 1 parcialmente falso positivo ("não tem relação com o artigo 9").

### Regressões [M] (código com a correção de continuidade)
| Medida | rc8 | rc9 |
|---|---|---|
| m168 Experimento C (`m17_experimento_C_20261211_183550`) | 24/25 (após a correção do documento apontado; não independente) | **24/25**; falha só `dev_retencao_sessao_nova` (já falhava no rc7); `val_aplicacao_aberta` passou |
| rc8 g2 fidelidade (`rc8/bateria_20261211_184759`) | 7/7 | 6/7 — `f_ambiguo` não mencionou o PL 77 de 2025 (critério léxico; 1 repetição) |
| rc8 g3 continuidade | 4/6 | 4/6 pelo critério léxico; evidência anterior em 6/6. [H]: c_resumo "1,3" é cálculo **declarado** como não estando nos documentos; c_roteiro "2027"/"61" vêm do snippet do blog (dito como não confirmado) e da mensagem de erro da ferramenta — falsos positivos do critério. c_todd: ok |
| indep4 (m169) | auto 21/24 (rc7) | 11/12: interrompido (parcial). **14/12: 22/24** (grupo 15/17, morgana 7/7) — ver abaixo |
| replay PEC 26 (internet real) | ver RELATORIO_RC8 | **14/12: executado** — ver abaixo |
| Fase 0 documentais | — | cobertos só pela m168 C |

### Execução de 14/12 [M] (código final do RC9, sem alteração entre as etapas)
Pasta `docs/validacao/rc9/execucao_20261214/`: `configuracao.json` (modelos: compreensão `qwen3:4b-instruct` 8k sem
raciocínio; especialista `qwen3.5:9b` 16k raciocínio médio; conversa `qwen3.5:9b` sem raciocínio; `bge-m3`; Ollama
0.40.22 com flash attention, KV q8_0, 1 paralelo; conferência semântica desligada), `codigo_sha.txt` (impressão do
código, pois não há commit), `CHECKPOINTS.md`, logs completos por etapa e as leituras do desenvolvedor. Uma bateria
por vez, sem a suíte de testes rodando junto.

| Etapa | Duração / código | Automáticos [M] | Leitura do desenvolvedor [L] |
|---|---|---|---|
| 1. G3b (conjunto novo, escrito antes da medição de `assunto_novo`) + G3 | 919 s / 0 | **G3b 7/7, G3 7/7** (evidência anterior quando esperada e ausente nas 3 mudanças de assunto; 0 marcas fora do formato; números exigidos; Todd respondeu) | Continuidade 14/14. Fidelidade: **2 erros graves não detectados** — b_resumo diz que a supressão da cobrança rural "não passou" (foi aprovada 12 a 5); mudanca_assunto inventa "clima de chuva em Pedra Alta [clima]" sem consulta. 4 imprecisões menores (Emenda 2 ligada ao pedido de 3%; Todd fala "a gente aprovou"; frase contraditória na correção). `avaliacao_desenvolvedor_g3.md` |
| 2. indep4 (m169, só mede), uma conversa por invocação | 765 s + 121 s / 0 e 0 | **grupo 15/17, morgana 7/7** (10/12: 14/17 e 14/17 + 6/7 e 7/7; 11/12: 16/17, morgana parcial) | t11 (categoria mais emprestada) **cortada sem resposta** — 9 chamadas, 133 mil tokens; recorrente em 3 de 4 execuções. t14 (autoria: "o que o Todd disse no turno 4?") **falha nas 4 execuções**: respondeu o Todd, que diz não lembrar; o turno 4 já estava no resumo da conversa. t7 falhou o critério léxico por citar a multa antiga numa tabela rotulada como antiga (fato certo). `avaliacao_desenvolvedor_indep4.md` |
| 3. Replay PEC 26 (internet real) | 371 s / 0 | sem critério automático | 10 afirmações conferidas na página mais citada (relida em 14/12): **9 sustentadas** (EC 143/2026, autoria Jaques Wagner, relator, Câmara 356–116/362–121, Senado 68–7/66–8, 1,80%, cortes, sem sanção); 1 atribuição errada ("o governo afirma" → "o INSS não vai alterar"). Roteiro e Todd com evidência anterior. Problemas: a 1ª resposta **narra a revisão**; o roteiro cita os cortes na fonte errada (w16 em vez de w31); faixas de ids fora do formato. `avaliacao_desenvolvedor_replay.md` |

Comparação honesta com o RC8:
- **Continuidade** (o alvo do `assunto_novo`): G3 passou de 5/7 (11/12, antes da correção) a 7/7, e o G3b, conjunto
  novo, 7/7. O resumo e o Todd, que falhavam, agora recebem as fontes. Uma execução por caso: sem medida de variação.
- **Replay da PEC 26:** o RC8 inventou ou não conferiu autoria, "R$ 78 bi", "212/174 no art. 165-A" e "promulgação
  pela Presidenta"; nesta execução os pontos conferidos estão certos. Só uma página foi relida.
- **indep4:** 22/24 contra 20/24 e 21/24 nas duas execuções completas de 10/12 (rc7) e 17/18 na parcial de 11/12.
  Dentro da variação observada entre execuções; não afirmo melhora nem piora.
- **Fidelidade:** os erros que sobram não são de citação, mas de conteúdo que a verificação determinística não vê:
  inverter o resultado de uma votação num resumo, inventar o clima, atribuir ao órgão o que é alegação do governo.

## 6. Comparação com o RC8, regressões e testes
- Proveniência: o RC8 citava links; o RC9 cita passagens com id do sistema, conferidas como as da biblioteca, e
  recuperáveis em qualquer turno (interface e evidência anterior).
- Tabelas: o RC8 não via linha/coluna/ordem; o RC9 entrega a estrutura e confere a relação. No G2 (conjunto novo) a
  leitura de tabelas foi 6/6. Não há medição do RC8 nesse conjunto, então não afirmo melhora por comparação direta.
- Continuidade: as falhas do G3 (resumo, Todd) motivaram `assunto_novo`; medido em 14/12 com o G3b (conjunto novo):
  7/7, e o G3 7/7 (§5, execução de 14/12).
- Regressão documental: m168 C igual ao RC8 (24/25). rc8 g2 caiu 1 caso (f_ambiguo, 1 repetição — pode ser variação;
  não investigado).
- Testes alterados (expectativa, não gabarito de bateria): `test_rc8.py` — a página lida e o resultado de busca do
  mesmo endereço agora são a MESMA fonte (`w1`), entregue em passagens, não como "pistas" separadas; o rótulo da
  evidência anterior passou a `"w1 <endereço>"`; o sinal da continuação diz quais fontes.
- Suítes (14/12, código final do RC9, uma execução de cada): **núcleo 520 passaram, 0 falhas, 386 s, código 0**;
  **produto 196 passaram, 19 falharam, 31 s, código 1** — as mesmas 19 falhas antigas registradas desde o rc8 (nenhuma
  nova). Logs: `docs/validacao/testes/`.

## 7. Pendências que impedem o encerramento
1. ~~G3b, indep4 e replay não executados~~ — executados em 14/12 (§5). Os grupos G1, G2 e G4 não foram repetidos
   depois da correção de continuidade (só a 1ª execução, de 11/12).
2. **Erros de conteúdo que a verificação não detecta** (14/12): resultado de votação invertido num resumo (G3b),
   clima inventado numa conversa sem consulta (G3), alegação do governo apresentada como fato (replay), citação na
   fonte errada (replay), narração da revisão na resposta (replay).
2b. **Análise de planilha cortada pela janela** (indep4 t11, 3 de 4 execuções) e **autoria de fala antiga depois do
   resumo da conversa** (indep4 t14, 4 de 4).
3. **Inversão dentro da mesma passagem** (Sim/Não trocados, "a favor" × "contra" numa lista que não é tabela) não é
   detectada: os números estão juntos. Exigiria ligar o rótulo ("Sim:") ao número na passagem — estrutura, possível
   sem regex de conteúdo, mas não feito.
4. **Correção única:** quando o laço já revisou citações, os problemas novos do rc9 (relação, atribuição) ficam só
   como aviso. Por regra (sem segunda revisão), não foram reenviados ao modelo.
5. **Pergunta geral com internet desligada vai a `documento`** quando a biblioteca tem algo, e o agente anuncia uma
   busca que não pode fazer (G1 sem_fonte). Anterior ao RC9; não tratado.
6. **Atribuição** é por nome capitalizado: órgão escrito em minúsculas ("a prefeitura") não é conferido.
7. Cálculo de cabeça (1,3; "dois meses depois") continua sem `executar_codigo`.
8. Pendências anteriores: rótulos da conferência semântica, julgamento humano da Fase 0, commit rc6–rc9.

## 8. Critérios de aceitação
| # | Critério | Situação |
|---|---|---|
| 1 | Nenhuma afirmação perde a origem entre turnos | Parcial: ids e `fontes_usadas` persistem; a entrega depende da continuidade (item 7) |
| 2 | Respostas anteriores não são fonte | Atendido no mecanismo (evidência = texto lido; números/links conferidos contra fontes); o G3 da 1ª execução mostrou o modelo respondendo pelo histórico quando a evidência não veio |
| 3 | Origens não trocadas | Atendido nas medições (G1 divergentes, G4 contradita, rc8 c_todd); 1 atribuição secundária errada (G4) |
| 4 | Números de tabela no contexto certo | Atendido no G2 (6/6); inversão Sim/Não numa lista não detectada (G4) |
| 5 | Inferência não vai como declaração explícita | Parcial: conhecimento geral rotulado; veto não afirmado; "alíquota reduzida" no resumo sem evidência |
| 6 | Citações inexistentes não passam | Atendido: 0 inexistentes nas respostas finais; marca grudada agora normalizada |
| 7 | Resumos e roteiros usam as evidências anteriores | **Atendido na medição de 14/12** (G3b 7/7, G3 7/7, replay); um resumo inverteu um resultado mesmo com a evidência |
| 8 | Morgana e Todd compartilham a base sem contaminação | **Atendido nas medições** (G3b, G3, replay: Todd recebeu as fontes); no indep4 o Todd não lembra a própria fala resumida (t14) |
| 9 | Sem regressão documental | m168 C 24/25 (igual); indep4 22/24 (dentro da variação; t11 e t14 recorrentes) |

## 9. Confiabilidade da Cognição (avaliação)
A integridade das citações melhorou de forma verificável: toda fonte da internet tem id, toda citação é conferida
contra o que foi lido, e citações inválidas não chegaram às respostas finais medidas. A leitura de tabelas no conjunto
novo foi correta. A continuidade, medida em conjunto novo em 14/12, funcionou em todos os casos. Continua frágil:
(a) fidelidade do conteúdo — as respostas citam a fonte certa e ainda assim invertem um resultado ou transformam
alegação em fato, e nada disso é detectado; (b) análise de dados grande estoura a janela; (c) autoria de falas
antigas se perde no resumo da conversa; (d) relações invertidas dentro de uma mesma passagem e cálculos de cabeça
passam; (e) a correção é única; (f) não há avaliação humana da pessoa sobre nenhuma destas execuções. **A Cognição
não está concluída.**

## 10. Suíte de testes: a execução "de 2 horas" (14/12)

**Causa:** não houve travamento de teste. A execução `pytest brainlab/tests ... | tail -3; pytest tests | tail -1` foi
lançada em 11/12 às 19:10 (horário local) e morta às 19:13, quando a sessão de trabalho anterior terminou: o arquivo de
saída tem data 19:13 e só a marca `[killed]` (o `tail` só imprime no fim, então nada apareceu antes). A suíte do núcleo
leva ~6,4 min, então ela não poderia ter terminado em 3. As "2 horas" foram o tempo em que a tarefa ficou registrada
como em execução depois disso; nenhum processo pytest ou filho estava ativo em 14/12. O que tornava o problema
invisível: saída filtrada por `tail` (nada até o fim), nenhum limite de tempo e nenhum diagnóstico de teste parado.

**Medições (14/12, sem `tail`, com `faulthandler_timeout=90` e `--durations=0`):**
| Suíte | Coletados | Resultado | Duração | Código |
|---|---|---|---|---|
| núcleo (`brainlab/tests`) | 520 (coleta 4,9 s) | 520 passaram | 386 s | 0 |
| produto (`tests`) | 215 (coleta 1,9 s) | 196 passaram, 19 falharam (antigas) | 31 s | 1 |
Nenhum teste parou por mais de 90 s (o faulthandler não disparou). Não há testes duplicados entre as suítes (nenhum
nome em comum). Categorias: as duas suítes são **determinísticas ou simuladas** (o conftest do núcleo desliga
embeddings e fixa modelo simulado; Ollama nos testes aponta para a porta 9, fechada, ou só monta payload; esperas têm
limite, ex. `_wait` 300×0,1 s). Testes com **modelo real** e **internet real** não são pytest: ficam nas baterias de
`brainlab/viability/`.

Mais lentos (núcleo): `test_session3::test_web_benchmark_controlado_e_real_com_diagnostico` 23,1 s;
`test_session5_bench::test_benchmark_repete_casos...` 19,8 s; `test_m169::test_resumo_da_conversa_leva_os_trechos_consultados`
17,4 s; `test_session4::test_benchmark_grava_a_cada_caso...` 12,0 s; `test_web::test_fluxo_web_completo` 10,8 s;
`test_session4::test_web_benchmark_historico_e_downloads` 10,7 s; `test_session4::test_web_cancelar_benchmark...` 8,4 s;
`test_session7::test_versao_do_codigo_e_diagnostico...` 6,2 s; `test_session2::test_sandbox_mata_travamento...` 5,6 s.
Por arquivo: test_session4 37,7 s; test_session3 28,9 s; test_nucleo 23,8 s. Produto: o mais lento é
`test_sessao15_produto::test_migracao_de_notas...` 9,7 s.

**Correções (sem enfraquecer critérios, sem remover testes):**
- `faulthandler_timeout = 120` em `brainlab/pyproject.toml` e `pyproject.toml`: teste parado há 120 s despeja a pilha
  de todas as threads (não interrompe nem reprova).
- `scripts/rodar_testes.py`: uma suíte por vez, log completo, JUnit XML, duração, código de saída, lista de falhas e
  dos 10 mais lentos, resumo JSON em `docs/validacao/testes/`; limite externo por suíte (`--limite`, padrão 20 min)
  que encerra a árvore de processos e grava "resultado incompleto" (código 124). Testado: execução normal, filtro
  `-k`, e estouro do limite (0,05 e 0,1 min).
- Observação: a falha a mais vista em 11/12 (`test_instance_lock`) foi interferência da bateria que rodava ao mesmo
  tempo (segurava a trava de instância); em 14/12 passou. Não rode as suítes junto com baterias de modelo real.

## 11. Tipos de evidência neste relatório
- **Determinístico [D]:** suítes pytest (núcleo 520/520; produto 196 + 19 antigas), `relacoes_numericas` sobre a página
  real. Não dizem nada sobre a qualidade do modelo.
- **Simulado [S]:** `test_rc9.py` e demais com `ScriptedModel`/roteiro: provam o mecanismo, não o comportamento.
- **Modelo real [M]:** baterias rc9 (G1–G4, G3b), rc8 (g2, g3, replay), m168 C, indep4 — critérios automáticos
  léxicos escritos antes. A internet real só no replay e no G1 do rc8.
- **Leitura do desenvolvedor [L]** (marcada [H] nas seções antigas deste relatório): conferência das respostas contra
  as fontes, feita por mim. **Não é avaliação humana da pessoa.**
- **Avaliação humana da pessoa:** nenhuma nesta versão (rótulos da conferência semântica e julgamento da Fase 0
  continuam pendentes; os critérios `humano` do indep4 não têm rótulo).

## 12. Recomendação
**Corrigíveis no RC10** (causas identificadas, com mecanismo existente e sem nova arquitetura):
1. Análise de planilha que estoura a janela (indep4 t11): medir antes o que entra no contexto a cada chamada (133 mil
   tokens em 9 chamadas) e por que o primeiro `executar_codigo` falhou; resultados de ferramenta grandes resumidos
   pelo sistema, não pelo modelo.
2. Autoria de fala antiga depois do resumo da conversa (t14): o resumo precisa guardar quem disse o quê (como já
   guarda os ids lidos) e a compreensão precisa distinguir "pergunta à Morgana sobre o Todd" de "chamar o Todd".
3. Narração da revisão na resposta e faixas de ids (`[w31:p15–p23]`): normalização determinística das faixas (como
   `normalizar_ids`) e medir por que o prompt de correção não impede a narração.
4. Citação na fonte errada (w16 no lugar de w31): estender `sugestao` (M16.4) às passagens web — a frase sustentada
   por outra passagem lida recebe a troca no reparo.
5. Clima/dado de atualidade sem consulta numa resposta de conversa: o "Nesta resposta não houve busca" não bastou;
   medir com o modelo real antes de mexer.
6. Itens já listados: Sim/Não na mesma passagem; atribuição por órgão em minúsculas; pergunta geral com internet
   desligada indo a `documento`.

**Impedem declarar a Cognição concluída** (não se resolvem só com correção pontual):
1. **Fidelidade de conteúdo sem verificador:** a verificação é lexical/numérica e não vê um resultado invertido em
   palavras ("não passou" × "aprovado"), alegação virando fato nem inferência como declaração. A conferência semântica
   existe, desligada, e depende dos rótulos da pessoa para ser avaliada.
2. **Avaliação humana ausente:** nenhuma execução desta versão foi julgada pela pessoa; a Fase 0 e os rótulos
   semânticos seguem pendentes.
3. **Uma execução por caso:** sem repetições não há medida de variação; o indep4 oscila entre 20/24 e 22/24 nas execuções completas.
4. **Correção única** como regra: os problemas detectados depois da revisão do laço ficam só como aviso. Mudar isso é
   decisão da pessoa, não técnica.
5. Commit rc6–rc9 pendente (decisão da pessoa).
