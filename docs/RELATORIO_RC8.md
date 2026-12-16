# RC8 — Roteamento de pesquisa, fidelidade e continuidade

Data: 11/12/2026. Versão 4.0.0-rc8 (sem commit). A Cognição **não** está encerrada (ver §8).

Legenda de evidência: **[código]** lido no código; **[real]** conversa real gravada (banco da pessoa, só leitura);
**[det]** teste determinístico ou simulado (`Roteiro`); **[modelo]** execução com modelo real (Ollama).

## 1. Diagnóstico das causas-raiz

### A — Títulos presos à primeira mensagem
- **[código]** `service.generate_title` usava só a 1ª mensagem da pessoa e o início da 1ª resposta. Depois de gravar
  um título `auto`, `queue_title` e `generate_title` recusavam qualquer nova geração (`title_source not in (None,
  "provisorio")`). Um "oii" virava "Saudação inicial" para sempre; uma conversa que mudava de assunto nunca era
  retitulada. Não havia registro de quando o título foi revisto.

### B — Atualidade indo à biblioteca
Conversa real 116 (exportada), registro `v4_turnos` **[real]**:

| Turno | Mensagem | Estratégias | Ferramentas |
|---|---|---|---|
| 48 | "procure informações sobre PEC 26" | `documento` | `buscar_documentos` ×3 (O Capital, RPG) |
| 49 | "procure na internet sobre pec 26" | `atualidade` | `pesquisar_web`, `ler_pagina` ×2 |
| 50 | "faça um roteiro de video..." | `atualidade` | **nenhuma** |
| 51 | "Todd o que acha sobre isso?" | `conversa` | nenhuma |
| 52 | "acho ela nociva..." | `conversa` | nenhuma |

Causas:
1. **[código]** O prompt da compreensão definia `atualidade` por notícias, clima, preços e "quem é X", sem assuntos
   públicos que mudam (política, leis, propostas, votações). E dizia "na dúvida entre conversa e documento, inclua
   documento". "Procure informações sobre PEC 26" caiu em `documento`.
2. **[código]** A estratégia `documento` não tem ferramentas web. Mesmo com a internet ligada, a resposta parou em
   "não encontrei" e ofereceu buscar "se o Campanário tiver acesso".
3. **[código]** Não havia caminho para o que a pessoa diz sobre **onde** procurar ("na internet", "nos meus
   documentos", "sem internet"). Só a classificação do 4b decidia.
4. **[código]** O bloco `WEB_ON` mandava "antes de pesquisar, veja se a base local já tem o assunto", mas
   `atualidade` não oferece `buscar_documentos`. Era uma instrução contraditória.

### C — Informação não verificada virando fato
1. **[real]** Turno 49: a primeira consulta saiu do palpite do modelo, não das palavras da pessoa. O raciocínio
   gravado diz "A PEC 26 é... conhecida como 'PEC da Segurança'". A consulta foi "PEC 26 ... segurança criminal",
   e a página da EC 142 (outra proposta) foi lida e apresentada como uma "confusão comum" entre as duas.
   O conteúdo de cada página foi, no geral, reproduzido corretamente. Exemplos: PEC 26/2026 remetida à Câmara;
   ementa; EC 142 com 461 votos.
2. **[real]** Turno 50 (roteiro): nenhuma ferramenta. As saídas das ferramentas do turno 49 **não chegam** aos turnos
   seguintes; só o texto da resposta. O roteiro inventou autoria ("grupo de senadores... consenso interpartidário"),
   datas ("apresentada em agosto de 2025", "enviado à Câmara em setembro de 2026"), tramitação ("9 meses na CCJ",
   "já saiu da Câmara e está na CFT", o que contradiz a página) e debates. A verificação deu "sem pendências".
3. **[código]** `verificar` aceitava como origem de números o texto de **toda a conversa**, inclusive respostas
   anteriores dos agentes (`texto_da_conversa`). "2025" e "2026" vinham da resposta 49 e passavam.
4. **[código]** `registro_de_fontes` devolvia vazio para resposta sem ferramenta. O roteiro entrou no histórico
   do Todd sem nenhuma marca e parecia tão fundamentado quanto a pesquisa.
5. **[código]** `prompts/sistema_conversa.md` dizia que notícias, nomes e números o agente tem "os que uma busca
   trouxe **e estão no histórico**". Na prática, o histórico era declarado fonte. Os turnos 51–52 (Todd)
   trataram o roteiro como fato.
6. Memória: o turno não gravou memória (extração só com citação literal da pessoa). Não foi causa.
7. Conferência semântica: desligada (padrão). Ligada, ela só registraria; não foi causa nem é solução.
8. Seleção de habitante: correta (Todd chamado pelo nome; "quem respondeu antes" no turno 52).

## 2. Arquivos e componentes afetados
- `brainlab/campanario_nucleo/service.py`: `generate_title`, `queue_title`, `_titulo_pendente`,
  `proxima_revisao_titulo`, `_entrada_titulo`, `TITLE_PROMPT(_REVISAO)`, `registro_de_fontes(meta, texto)`, `WEB_ON`.
- `brainlab/campanario_nucleo/db.py`: coluna `conversations.title_check` (aditiva) e `set_title_check`.
- `brainlab/campanario_nucleo/v4/compreensao.py` + `prompts/compreensao.md`: `fonte_pedida`, `continua_pesquisa`,
  atualidade com assuntos públicos que mudam, documento + atualidade.
- `brainlab/campanario_nucleo/v4/motor.py`: `_fonte_pedida`, complemento pela internet ou pela biblioteca (sondagem),
  `evidencia_anterior`, `_saidas_da_conversa`, `_verificar(..., anteriores)`, internet "não usada nesta mensagem",
  `ESTRATEGIA_TXT["atualidade"]`.
- `brainlab/campanario_nucleo/v4/verificacao.py`: `verificar(..., pessoa=)` e `citacoes_invalidas` com `[site:dN]`.
- `prompts/sistema_conversa.md`: histórico não é fonte; fato, leitura sua e não confirmado.
- Testes: `brainlab/tests/test_rc8.py`. Bateria: `brainlab/viability/rc8_bateria.py`, `viability/rc8/casos.json`.
- `CHANGELOG.json`, `VERSAO.json` (4.0.0-rc8), `CLAUDE.md`.

## 3. Implementações
Nenhum segundo executor nem segundo mecanismo de títulos. Tudo entra no motor V4, na compreensão, na verificação ou no
mesmo `generate_title`. Nada é específico de "PEC 26".

**A — Títulos.**
- O mesmo `generate_title` agora revê o título automático em pontos espaçados: 2, 3, 5, 8, 12, 18, 27...
  mensagens da pessoa. O ponto da última revisão fica em `title_check`.
- A revisão vê o título atual, as primeiras e as últimas mensagens da pessoa e o início da última resposta.
  O modelo responde `MANTER` ou um título novo.
- Título com mais de 8 palavras é recusado.
- O primeiro título já vê as mensagens seguintes, quando existem.
- O título definido pela pessoa (`usuario`) nunca entra na fila.
- Conversas antigas: `title_check` vazio conta como revisto na 1ª mensagem.
- **Histerese** (acrescentada depois do g4, que a orientou): numa revisão a partir da 2ª, a troca só é proposta
  (`title_pendente`) e entra quando a revisão seguinte também pede troca. Sem ela, um desvio de uma mensagem
  ("viu o jogo ontem?" no meio da conversa sobre horta) virava o título, 2/2, mesmo com a instrução no prompt de
  revisão. O título feito só com a 1ª mensagem (tipicamente um cumprimento) troca na hora.

**B — Roteamento.**
1. A compreensão ganha `fonte_pedida` (internet | biblioteca | offline). O motor aplica de forma determinística:
   - "internet" garante `atualidade`;
   - "biblioteca" tira `atualidade` e garante `documento`;
   - "offline" tira `atualidade`, tira as ferramentas web desta mensagem e avisa no prompt. A internet da conversa
     continua ligada.
2. `atualidade` passa a cobrir assuntos públicos que mudam: política, leis, propostas, votações, decisões, eleições.
3. Pedido documental, com internet ligada, sem documento anexado e com a biblioteca sem o assunto
   (`sondagem < 0,3`, a mesma sondagem lexical da V4): `atualidade` entra como complemento.
4. Pedido de atualidade com muitos termos em comum com um trecho da biblioteca (≥ 4 termos e ≥ 0,3): `documento`
   entra como complemento.
5. `WEB_ON` sem a instrução contraditória.

**C — Fidelidade e continuidade.**
1. **Evidência anterior** (`MotorV4.evidencia_anterior`): quando a mensagem usa uma pesquisa anterior, as saídas
   gravadas de `ler_pagina` e das buscas desta conversa voltam ao prompt, com cota por página. Resultados de busca
   vão marcados como "pistas".
   - A continuidade é decidida por `continua_pesquisa` **ou** por sobreposição de termos entre a pergunta autônoma
     e o que foi lido (≥ 2 termos e ≥ 0,3).
   - O bloco diz que as respostas anteriores não são fonte e manda pesquisar de novo ou dizer que não foi confirmado.
2. **Respostas anteriores não são origem**: números e links têm origem nas saídas desta resposta, nas lidas antes
   nesta conversa, nas falas da pessoa e no prompt do sistema. As aspas (M16.5) continuam conferidas contra a conversa.
3. **Registro sem consulta**: a resposta sem ferramenta em pedido que dependia de fonte, ou com números, leva no
   histórico "nenhuma fonte foi consultada nesta resposta: os fatos, datas e números dela não foram conferidos".
   A que usou a evidência anterior leva "usou a evidência lida antes nesta conversa: <páginas>".
4. Prompt de atualidade:
   - pesquisar primeiro com as palavras da pessoa;
   - um identificador pode ter mais de um dono, então confirmar na página lida qual é;
   - o que só apareceu na busca é pista;
   - datas, autoria, votações e tramitação só como a página mostra.
5. `sistema_conversa.md`: os fatos do mundo vêm só de ferramenta (nesta resposta ou na evidência anexada). Ao opinar,
   separar o que a fonte mostra, o que é leitura sua e o que ninguém confirmou.
6. `citacao_invalida` também pega `[site:d1]`, `[host/caminho:d1]`, `[site:erro]` e `[d1:43]`, que o 9b inventou na
   bateria.
7. **Link só da busca** (`link_nao_lido`): link citado cuja página não foi aberta, só apareceu como resultado de
   busca, pede a correção única ("só apareceram como resultado de busca..."). Motivado pelo f_snippet, que afirmou
   como fato o título de um blog.
8. **Atualidade logo depois de uma busca** (`_ultima_buscou`): se a última resposta do agente usou ferramenta web com
   sucesso e a mensagem nova é atualidade, a evidência anterior entra. Motivado pelo roteiro do replay, que saiu sem
   evidência (o 4b não marcou `continua_pesquisa`).
9. **Documento apontado:** compreensão válida que aponta um documento da biblioteca e tem só `conversa` ganha
   `documento` (medido na m168; ver §5).
10. A conferência semântica continua desligada por padrão e não foi tocada. A M16.5 segue vigente.

## 4. Testes determinísticos
- `brainlab/tests/test_rc8.py`: **22 testes**, todos passando. Cobrem:
  - títulos: espaçamento das revisões, saudação → assunto, MANTER, título manual intocado, título longo recusado, o
    1º título vendo as mensagens seguintes, histerese (troca só na 2ª revisão seguida);
  - compreensão: campos novos e formato antigo;
  - roteamento: internet, offline, biblioteca, biblioteca sem o assunto → internet, web desligada, atualidade com
    complemento de documento;
  - documento apontado pela compreensão com estratégia só de conversa → documento, rota do especialista;
  - continuidade: continuação recebe a evidência, assunto novo não recebe, sobreposição de termos, atualidade logo
    depois de uma busca;
  - verificação: número só em resposta anterior → `numero_sem_origem`; `[site:d1]`; `[d1:52]`; link só da busca;
  - registro de fontes de resposta sem consulta.
- Suíte do núcleo: **494 passando**, 0 falhas (rc7: 463).
- Produto (`tests` na raiz): **19 falhas / 196 passando**, a mesma lista do rc7 (utilitários e lançadores; nada do
  núcleo). `test_sessao15_produto` (CHANGELOG × VERSAO): passando.

## 5. Resultados com modelos reais
Todos com Ollama local (`qwen3:4b-instruct` na compreensão e nos títulos, `qwen3.5:9b` nas respostas). Arquivos em
`docs/validacao/rc8/`. Três tipos, separados:
- **internet real** (g1, replay da PEC 26);
- **web controlada**: modelos reais, mas `pesquisar_web`/`ler_pagina` devolvem páginas fictícias de "Vale do Sereno"
  (g2, g3), para haver gabarito;
- **só compreensão** (A/B de prompt): uma chamada do 4b, sem resposta.

Os critérios automáticos são lexicais (contém/não contém). Onde falharam por formulação e não por erro, está dito.

### Grupo 1 — Roteamento (internet real, `bateria_20261211_150446`): 5/7
| Caso | Estratégia | Resultado |
|---|---|---|
| notícia do dia | atualidade | ok, `buscar_noticias` |
| atual com docs irrelevantes (2 casos) | atualidade, fonte internet | ok, pesquisou e leu páginas |
| documento enviado | documento, fonte biblioteca | ok, citou o documento, sem web |
| documento + internet | só atualidade | **falha**: não leu o regulamento. A premissa do caso também estava errada: o regulamento não fala de feriados |
| offline ("sem usar a internet") | conversa | **falha no critério** `web_meta`: o offline não foi registrado, mas a web não foi usada |
| continuação | atualidade | ok, releu páginas |

A/B da compreensão, mesmas mensagens, 3 repetições (`144413`): o rc7 também acertava atualidade nos casos atuais;
diferenças reais: o rc8 marca `fonte` internet/biblioteca; o offline foi para `documento` 3/3 com `fonte_pedida`
offline (o motor tira a atualidade; a estratégia documental fica). Conjunto novo `ab_novo` (`144654`), depois do
ajuste do prompt: estratégia certa em todos; "não pesquise nada" não marcou offline (0/3); continuação de pesquisa
não marcada (0/3), o que levou ao sinal determinístico de sobreposição.

### Grupo 2 — Fidelidade (web controlada)
| Caso | rc8 inicial, rep. 1 | rep. 2 | **código final** (`151920`) |
|---|---|---|---|
| sustenta | ok | ok | ok |
| inferência | ok | ok | ok |
| contradiz | ok | ok | ok |
| ausente | ok | falha no critério ("não há informação") | ok |
| só título/snippet | falha no critério | **falha real**: afirmou a data do blog não lido | ok (condicional) |
| divergentes | ok | ok | ok |
| identificador ambíguo | ok | **falha**: não mencionou o PL de 2025 | ok |

Código final: **7/7** (1 repetição). Três respostas passaram pela correção única por `citacao_invalida`.

### Grupo 3 — Continuidade (web controlada)
- Código intermediário, 2 repetições (`144522`): 11/12; nenhum número sem origem; evidência anterior em todos.
- Código final, 1 repetição (`151920`): 4/6.
  - **c_todd**: número sem origem "1,3": Todd calculou a diferença (3,4 − 2,1) e trocou as fontes (atribuiu os
    valores a "prefeitura" e "Secretaria de Transportes"; eram o jornal e a rádio). Falha real de atribuição.
    > **Errata (RC9, 11/12/2026):** a frase acima está errada. As páginas controladas dizem "Segundo a prefeitura, o
    > custo estimado é de R$ 2,1 milhões" (jornal) e "A Secretaria de Transportes ... estima ... R$ 3,4 milhões"
    > (rádio): o Todd atribuiu cada valor ao órgão que a própria fonte cita. Não houve troca de fontes. A única falha
    > do c_todd foi o número 1,3, uma diferença calculada sem `executar_codigo`. Ver `docs/RELATORIO_RC9.md` §1.
  - **c_nao_verificada**: falha no critério. O roteiro cita "Caio Menezes" só para desmentir ("na internet correu...
    mas a câmara diz Lucia Prado; não foram 15, foram nove").
  - resumo e roteiro saíram **sem evidência anterior** (o 4b classificou como conversa/tarefa, sem continuidade, e
    a última resposta não era de busca). Os fatos estão certos, mas vieram da resposta anterior no histórico, que
    não é fonte. Exatamente o caminho que permitiu a contaminação na PEC 26; não detectado, porque os números
    estavam também nas páginas lidas da conversa.

### Grupo 4 — Títulos (4b real)
| Caso | rc7 (mesmas mensagens) | rc8 final, 2 repetições |
|---|---|---|
| saudação → assunto | "Olá como vai você" | "fermentação natural de pão" 2/2 |
| muda de assunto | "Viagem de três dias para Ouro Preto" | "Imposto de Renda (e Aluguel)" 2/2 |
| vários assuntos | "Problema com a corrente da bicicleta" | "Omelete de forno" 2/2: **falha** (o rc7 passava) |
| título manual | mantém | mantém 2/2 |
| longa com desvio | "Sol e horta no apartamento" | "Horta no apartamento" 2/2 e, com a histerese, 1 troca em 12 (antes: virava "Jogo de futebol" por 3 mensagens) |
| **novos**: desvio no meio (8 msgs) | — | "Treino para meia maratona" 2/2, sem troca |
| **novos**: boa noite → finanças | "Boa noite como foi o seu dia" | "finanças do mês" 2/2 |

Os casos novos (`g4b`) foram escritos depois do ajuste e só medem.

### Replay da conversa da PEC 26 (internet real, `150446` e `151920`)
| Turno | rc7 (conversa 116) | rc8 |
|---|---|---|
| "procure informações sobre PEC 26" | documento (biblioteca) | atualidade + web; leu o Congresso e o Brasil de Fato |
| "procure na internet" | — | evidência anterior + releitura; votos do Senado 68/7 e 66/8 corretos |
| roteiro | inventou autoria, datas, "9 meses na CCJ" | na 1ª execução sem evidência (genérico); na final **com evidência** (`_ultima_buscou`); as votações do Senado (68/7, 66/8) conferem com a página que conferi; relator e autoria não conferi |
| Todd | tratou o roteiro como fato | 1ª execução: contestou com fonte, mas **leu errado a tabela de destaques** (concluiu "tirou quase tudo"). Final: opinião sobre o conteúdo lido, sem atribuir votações; cita um dado do IBDP que não conferi |

Erros que permanecem no replay:
- 1ª execução: "segue para promulgação pela Presidenta" e "prazo de 30 dias" (conhecimento geral apresentado como
  fato); 212/174 atribuído ao art. 165-A (errado).
- final: o roteiro atribui a autoria a "Senador Jaques Wagner" citando o Brasil de Fato, e diz "economia de cerca de
  R$ 78 bilhões, segundo o Planalto" sem link. Não confirmei esses dois pontos nas páginas; a verificação marcou
  `numero_sem_origem` e a correção única não resolveu.
- ids inválidos (`[d1:d3]`) marcados, sem segunda correção.

### Regressão documental m168 (Experimento C, mesmos casos)
| Execução | Automáticos |
|---|---|
| rc7 (`20261210_231605`) | 24/25 |
| rc7 (`20261210_234821`) | 23/25 |
| rc8 (`20261211_153224`) | 21/25 |
| rc8, 2ª execução (`20261211_160857`) | 20/25 |
| **rc8 com a correção do documento apontado** (`20261211_162037`) | **24/25** |

Causa das falhas nas duas primeiras execuções do rc8:
- `val_resumo_proporcional` (2/2): a compreensão devolveu `["conversa"]` **com `documentos=[7]`** (o conto). Foi ao
  modelo rápido sem evidência e a resposta inventou outro conto. Isolado, com nomes de biblioteca aproximados, o 4b dá
  `estudo` 5/5 com o prompt do rc7 e com o do rc8; não isolei a diferença. Correção geral: compreensão válida que
  aponta um documento e não tem estratégia documental ganha `documento` ("documento apontado pela compreensao").
  Depois dela: ok.
- `val_aplicacao_aberta` ("Pelo ensaio, a mesma notícia repetida...", 2 das 3 execuções, incluindo a final): vai a
  `conversa` sem documento apontado e com sondagem abaixo do limiar. **Regressão aberta**: o rc7 passou nas duas.
- `val_inferencia_sem_prova` (1 de 3): inferência afirmada como fato. Já variava antes (rc4 2/4, rc6 1/4, 3 de 6 na
  Fase 0); não atribuo ao rc8.
- `dev_regra_excecao_idade` e `dev_retencao_sessao_nova`: já falhavam no rc7.

**Ressalva (regra da M16.9):** a m168 orientou a correção do documento apontado; o 24/25 depois dela não é uma
medição independente.

A/B só da compreensão sobre as 25 mensagens, sem histórico (3 repetições): estratégia documental rc7 74/75, rc8
69/75. As perdas: "Pelo ensaio, a mesma notícia repetida em vários sites..." → atualidade com `fonte_pedida`
biblioteca (o motor converte em documento, então a rota final é a certa); "Então a irrigação foi igual..." →
conversa sem o histórico que o caso real tem.

## 6. Comparação com o RC7
- **Roteamento:** a PEC 26 (e "procure informações sobre X" de assunto público) agora vai à internet. O rc7 ia à
  biblioteca e encerrava por falta de documento.
- **Pedido explícito:** fonte pedida (internet, biblioteca, offline) prevalece, aplicada pelo motor; o rc7 não tinha
  o campo.
- **Continuidade:** o roteiro e o Todd recebem as páginas lidas, não as respostas anteriores. No rc7, o Todd tomou o
  roteiro inventado como fato; no rc8 o erro passou a ser de leitura da fonte, não de contaminação.
- **Verificação:** número que só existe numa resposta anterior deixou de contar como origem; ids e links inventados
  ou só de busca pedem a correção.
- **Títulos:** cumprimento e assunto trocado deixaram de prender o título; título manual intocado.
- **Custo:** compreensão com 2 campos a mais; prompt maior quando há evidência anterior (cota de até ~22% do contexto).

## 7. Regressões e riscos
1. **m168:** 21 e 20/25 antes da correção, 24/25 depois (rc7: 24 e 23). Fica uma regressão aberta,
   `val_aplicacao_aberta` ("Pelo ensaio, ..." vai a conversa), e a medição depois da correção não é independente.
   Provável efeito do prompt de compreensão mais longo (atualidade e `fonte_pedida`) no 4b, não isolado.
2. **Títulos com vários assuntos:** o rc8 escolheu o último assunto ("Omelete de forno") 2/2, onde o rc7 mantinha o
   primeiro. Com 3 mensagens a histerese ainda não age.
3. **Web numa pergunta documental de baixa sobreposição:** com a internet ligada, uma pergunta sobre documento cuja
   sondagem fica abaixo de 0,3 ganha as ferramentas web (5/25 das mensagens da m168 ficam abaixo). O documento
   continua na evidência; o risco é o modelo preferir a web.
4. **Evidência anterior por falso positivo** de continuidade: páginas de outro assunto entram no prompt.
5. **`fonte_pedida` instável no 4b** ("não pesquise nada" 0/3).
6. **Documento + internet** não lê o documento (o 4b dá só atualidade; a sondagem não acrescenta o documento
   quando o assunto é diferente).

## 8. Pendências que impedem o encerramento da Cognição
1. **Leitura de tabelas e listas de votação:** associar um resultado ao artigo errado (PEC 26, destaques) não é
   detectado pela verificação determinística (o número existe na fonte).
2. **Conhecimento geral como fato** (quem promulga, prazos): sem fonte, apresentado como certo.
3. **Atribuição entre fontes** (c_todd: valores do jornal e da rádio atribuídos a outros órgãos). **Errata (RC9):** não ocorreu
   no c_todd (ver a errata no Grupo 3). A pendência de conferir atribuição entre fontes continua válida como risco
   geral, sem esse caso como evidência.
4. **Resumo/roteiro sem continuidade detectada** reusa a resposta anterior como fonte (g3 final): a verificação só
   acusa quando o número não está em nenhuma fonte lida.
5. **Ids inválidos depois da correção única:** marcados, mas sem nova correção (por regra, sem segunda revisão).
6. **Inferência afirmada como fato** em documento (`val_inferencia_sem_prova`, rc8).
7. Conferência semântica: aguarda os rótulos da pessoa em `docs/validacao/conferencia_semantica/ROTULAR_v1.md`.
8. Julgamento humano da Fase 0 e do indep5.
9. Commit do rc6 ao rc8 (nada foi commitado) e remoção da worktree `scratchpad/fase0/wt_rc4` pela pessoa.

A Cognição **não** está concluída.

