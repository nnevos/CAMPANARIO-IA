# DEVELOPMENT_PROGRESS — Campanário

> Arquivo de continuidade. Nova sessão: leia **Estado atual** e **Próxima tarefa prioritária**.
> Documentos irmãos: ARCHITECTURE.md · TECHNOLOGY_MAP.md · DEVELOPMENT_ROADMAP.md · VALIDATION_PROTOCOL.md.
> Desde a sessão 10b o produto oficial é `src/campanario` + núcleo `brainlab/campanario_nucleo` (interface unificada).

## M18 — Cérebro de Percepção, visual (16/12/2026; 4.0.0-rc13; EM ANDAMENTO; SEM commit)

**Próxima tarefa prioritária:**
1. **Teste da pessoa no app** com imagens reais dela: anexar ou colar (Ctrl+V) capturas de tela, fotos de
   documentos e gráficos; perguntar a Morgana e ao Todd. Conferir os avisos "percepção: ..." e "Estado registrado".
2. **Comparação pelo habitante:** na demonstração, a Morgana comparou duas telas pelos registros gerais, sem chamar
   `ver_imagem(..., outras)`, e inventou uma mudança de quantidade. O serviço, chamado direto com as duas imagens,
   acertou. Decidir o caminho estrutural (ex.: imagem nova + imagem anterior citada → comparação feita pelo sistema)
   sem regra por palavras.
3. **Restante da M18:** documentos escaneados de várias páginas (OCR integrado à biblioteca), áudio, vídeo e tempo
   real. Nada disso começou; o registro (`percepcao_obs.modalidade`) e o bloco de contexto já são genéricos.
4. Medir a leitura de texto pequeno e borrado com imagens reais (sem conferência independente do OCR: não há outro
   leitor local instalado).
5. Pendências do M17 abaixo (itens 1, 3, 4, 5) continuam valendo.

**Feito:**
- `campanario_nucleo/percepcao_visual.py` (`Visao`, `camp.visao`):
  - observação estruturada por JSON Schema, gravada em `percepcao_obs` e reaproveitada;
  - observação geral das 3 imagens mais recentes antes da fala;
  - bloco "Imagens anexadas" no prompt;
  - `ver_imagem(imagem, pergunta, outras)` com comparação.
- V4: `ver_imagem` em toda rota quando há imagem. Antes, nunca era oferecida no V4, e a imagem não chegava ao
  habitante. Também `meta.v4.percepcao`.
- Modelo de visão: o próprio `qwen3.5:9b` (já instalado, declara `vision`), com a janela e o `keep_alive` do
  especialista (sem recarga). `qwen2.5vl:7b` como alternativa automática. Nada instalado.
- Interface: colar captura (Ctrl+V); "percepção: N imagens observadas por X"; aviso de falha.
- Documentos: `docs/PERCEPCAO_M18.md`, `ARCHITECTURE_REVIEW.md` §37.

**Testes:**
- determinísticos: `tests/test_percepcao_visual.py` (4) mais os do executor;
- direcionados: `test_executor` + `test_m17_v4` + `test_hibrido` + `test_percepcao_visual` = 98 passaram; depois dos
  últimos ajustes, `test_executor` + `test_percepcao_visual` = 50 passaram;
- suítes completas: não rodadas.

**Com o modelo real:** demonstração com 6 mensagens e 5 imagens geradas (§37); comparação direta no serviço; um
turno pela interface com a captura colada.

**M17, correção final (§36.3, mesma etapa):**
- estado factual das operações vindo do banco (`executor/estado.py`);
- vínculo pela compreensão (`sobre_operacoes`) ou pelo critério de tempo;
- o estado entra como consulta do sistema e aparece no quadro "Estado registrado";
- removidos o bloco de estado no prompt e o lembrete por 3 mensagens;
- resultado real: quadro certo 12/12 e texto certo nos casos de recusa, falha e conversa comum. No pendente, o
  texto diz "esperando aprovação", mas ainda mistura "na lixeira".

## M17 — Cérebro Executor (16/12/2026; 4.0.0-rc12; SEM commit)

**Próxima tarefa prioritária:**
1. **Teste da pessoa no app** (os cartões já foram clicados numa instância temporária, ver "Finalização" abaixo):
   - pedidos reais de mídia e arquivos no meio de conversas longas;
   - definir pastas extras em `executor_pastas` (hoje: pasta de trabalho da conversa + Documentos, Desktop, Downloads, Música, Imagens e Vídeos
     com nível por caminho).
2. **Rota de conversa e estado do executor:** substituído pela camada factual da §36.3 (ver M18 acima). O bloco
   no prompt e o lembrete da §36.2 foram removidos. Conferir no uso real se o quadro "Estado registrado" aparece
   demais.
3. **Ruído no aprendizado (M16.11):** "passa pra próxima" foi capturado como item aprendido
   ("continuar tarefa / como_fazer_sempre"). Comando operacional não é preferência; avaliar no portão "ensina ou só
   pede" com casos novos (não foi corrigido nesta etapa: a M16 não devia ser reaberta).
4. Caminho inventado pelo modelo (`~/.camp/...`) vira pedido de aprovação. Avaliar se a descrição da ferramenta
   precisa reforçar "caminho relativo = pasta de trabalho".
5. **Perfil de comunicação** (`docs/comunicacao/`): a integração ao sistema é proposta, não implementada. Decidir
   com a pessoa antes de implementar (ver `docs/comunicacao/RELATORIO_ANALISE_HISTORICO.md` §6).
6. Pendências da M16.11 e da RC10 abaixo continuam valendo. (A M18 foi iniciada a pedido, 16/12.)

**Finalização (16/12, tarde; §36.1):**
- **Causa medida** (`diag_acao`, conversa da Morgana reproduzida com o 9b): o histórico chegava ao modelo só como
  texto; a primeira tentativa imitava a forma das respostas anteriores ("Pausado.") sem chamar ferramenta.
  "Passa pra próxima" falhava também porque havia DUAS mídias tocando (um vídeo da pessoa no Opera) e o modelo
  disse que passou.
- **Correções:**
  - `MotorV4._com_chamadas`: as últimas respostas com executor entram no histórico com as chamadas reais
    (`assistant_message` + `tool_message`, saída até 400 caracteres), pelo backend;
  - `verificacao.estado_real_do_executor`: falha ou aprovação pendente acrescenta o estado real ao fim da resposta
    (`meta.v4.estado_real_executor`);
  - `midia.alvo_sessao`: com várias mídias tocando, vale a última controlada pelo Campanário;
  - interface: a barra de execução só redesenha quando o HTML muda (redesenho a cada 2,5 s perdia cliques);
  - executor: cancelar e a recuperação no reinício avisam na conversa; retomar limpa o motivo antigo; a mensagem de
    etapa incerta cita o botão "Refazer a etapa incerta".
- **Sem roteador por palavras-chave** para comandos "inequívocos": seria decisão por regex no núcleo (Princípio 3) e
  não resolveria o caso medido (duas mídias). As medidas são estruturais (histórico real, correção, aviso, estado real).
- **Testes:** `tests/test_executor.py` 41/41 (5 novos). Suítes completas NÃO repetidas (pedido da etapa).
- **Interface clicada** (instância temporária, dados de teste, porta 8791): recusar e aprovar (#2 e #1, a exclusão
  foi para a lixeira do Campanário), retomar com etapa incerta (409 com o motivo), refazer a etapa incerta, pausar,
  retomar, aviso de conclusão, cancelar com processo longo em execução (4,4 s, etapas canceladas).
- **Modelo real** (9b, 7 mensagens novas, pasta temporária, sem mídia): 6/6 pedidos de ação com a ferramenta certa
  ("roda de novo" e "apaga o arquivo" incluídos); exclusão repetida não duplicou a aprovação; estado real anexado
  ("aguardando a sua aprovação"). Falha: a conversa seguinte (rota rápida) inventou o estado do arquivo.

**O que mudou (§36; uso em `docs/EXECUTOR_M17.md`):**
- **Executor central** `campanario_nucleo/executor/` (7 capacidades, níveis 0–4, aprovação única por
  operação+argumentos, conferência obrigatória, tarefas persistentes `exec_*` com pausar, cancelar e retomar,
  recuperação no reinício);
- **Windows sem dependências novas:** PowerShell persistente (SMTC, Core Audio, UI Automation) + pywin32;
- **Integração V4:** 7 ferramentas no `Toolbox`, estratégias `tarefa`/`dados`/`atualidade`, `meta.v4.execucao`;
- **Verificação:** `acao_nao_executada`/`rastro_inventado` na correção única, `sem_rastros`, `AVISO_SEM_ACAO`;
- **Histórico:** registro do executor em palavras;
- **API e interface:** API 21 (`/api/execucao/*`); interface com barra de aprovações e tarefas;
- **Links da rotina:** encurtados (`markdown.rotuloLink`) e reconhecidos como vistos (corrige o "Links não
  verificados" da rotina).

**Suítes (16/12, código final):**
- núcleo 644/644;
- produto 215 com as mesmas 17 falhas antigas (lista idêntica à de antes da M17);
- `tests/test_executor.py`: 36 testes determinísticos/simulados (41 depois da finalização).

**Resultados com modelo real** (`docs/validacao/executor_20261216_*`; detalhes na §36):
- operações reais na máquina: 14/14;
- conversa (Morgana e Todd, fluxo V4, 14 pedidos): 10/14 → 11/14 → 11/14 ao longo de três rodadas de correção.
  As falhas restantes saem com o aviso honesto.
- **Incidente:** o primeiro teste digitou numa aba restaurada do Notepad com um documento da pessoa (só no buffer).
  - Foi desfeito e conferido contra o disco.
  - Digitar, teclar ou clicar em janela de outro programa passou a nível 3.

## M16.11 — aprendizado entre conversas (15–16/12/2026; 4.0.0-rc11; SEM commit)

**Próxima tarefa prioritária:**
1. **Casos novos para o aprendizado**, escritos por outra pessoa (outras atividades e outras palavras): a bateria
   `viability/aprendizado_real.py` orientou 8 correções (r1–r8) e não mede mais generalização.
2. **Aderência da resposta ao bloco:** o estado do conhecimento ficou certo na r9, mas a resposta segue parte dos
   itens (D1 sem a linha "Sistema"; B2 inventou o sistema "Campanario" em vez de perguntar; B1 na rota de conversa
   perguntou antes de fazer). Medir antes de mexer no prompt da resposta.
3. Teste no app pela pessoa (Sobre você › Aprendido com você; API 20) e decisão sobre a revisão no especialista
   (2,5–6 s depois de cada turno que ensina, sob a trava do 9b).
4. Pendências da RC10 abaixo continuam valendo. M17 (Cérebro de Execução) foi interrompida sem nenhuma alteração.

**O que mudou (§35):** `v4/aprendizado.py` (reconhecimento focado antes da resposta; captura na mesma chamada da
extração de memórias; revisão por item no especialista com temperatura 0; consolidação determinística com dono,
alcance, versão, histórico e episódios), `prompts/aprendizado.md`, `v4/motor.py` (pontual), `v4/memoria.py`
(`gravar_memorias`), `memoria.context_block(procedimentos=)`, `reflexao.py` (prompt), `config.py` (`aprendizado`),
`web.py` (`/api/aprendizado`, API 20), `views.js`/`chat.js`/`main.js`, `tests/test_aprendizado.py` (21),
`viability/aprendizado_real.py`, conftest (`CAMPANARIO_APRENDIZADO=false` para os testes antigos).

**Suítes (16/12, depois da r9):** núcleo 608/608; produto 215 com 17 falhas antigas (nenhuma nova; 2 das 19
anteriores passaram).

**Resultados com modelo real (r9, código final; `docs/validacao/aprendizado_20261216_r9/`):** ver §35. Estado do
conhecimento correto em todas as fases (A→B→C→D, Todd, e-mail, livro de fantasia recusado, outro perfil sem
contaminação). Respostas: controle sem nenhuma marca; e-mails 2/2 com assinatura e ≤ 120 palavras; fichas com parte
das instruções (ver item 2 acima).

## RC10 — fidelidade semântica, memória de falas e planilhas (14/12/2026; 4.0.0-rc10; SEM commit)

**Próxima tarefa prioritária:**
1. **Laço do 9b — tratado na §16 (15/12):** o detector estrutural de repetição no stream (`repeticao.py`, alimentado
   em `agent._chat`) interrompe e preserva o texto anterior, e a conversa tem teto de 4 096. Com o modelo real: 0 falsos
   positivos e 13 laços cortados ou detectados, todos confirmados na leitura; o turno caiu de 245 s para 14–23 s.
   **Restam:** a confabulação que precede o laço (títulos inventados e negados; ~1 em 6 tentativas daquele t5); a cascata
   para a 2ª fala; o raciocínio longo do especialista (~12k tokens de raciocínio em 3m30s, não monitorado); repetição
   pedida pela pessoa, que seria interrompida e não foi medida. Resta também o erro do harness na `_escolha`.
2. Regressão do indep4 t4: **corrigida** (enum dos habitantes no esquema da compreensão; t4 3/3, 0 prefixos). O t14 ficou
   com a Morgana 6/6 depois da §13; resta a planilha do t11 (65 × 63, 6/6 errado).
3. Inversão de resultado em votações (a_destaques 2/3) e paráfrase invertida: o confronto lexical não resolve;
   depende da avaliação humana da conferência semântica (continua desligada).
4. Conjunto novo para as frentes A–D, escrito por outra pessoa (a bateria rc10 orientou correções).
5. m168 C `val_multidoc_interpretacao` 0/2 (nova) e 997 s num turno do replay: investigar (o turno de
   ~1 000 s tem a assinatura da compactação sem teto da §13, sem prova direta).
6. Pendências humanas: rótulos da conferência semântica, leitura de A/B e do replay com a página, teste no app,
   julgamento da Fase 0, commit rc6–rc10.

**Resultados (código final sha a54df855ce11c6ce; `docs/RELATORIO_RC10.md`, `docs/validacao/rc10/execucao_20261214/`):**
bateria rc10-3 A 13/14, D 3/4, C 13/14 (nenhuma resposta cortada; maior prompt 11k), B com compactação: conteúdo
certo nos turnos de memória, destinatário errado 2/6; rc9 G1–G4+G3b 30/30; indep4 grupo 36/40 e morgana 12/13 (t11
sem corte: 133k → 10,7k tokens, mas 65 × 63; t14 respondido; t4 regressão); m168 C 23/25; rc8 g2 4/7 e g3 5/6
(falsos negativos léxicos na leitura); replay PEC 26 sem faixas, narração ou INSS (pontos não reconferidos).
Critérios (após a correção do t4, §12): 8 e 10 atendidos no medido; 2, 3, 4, 5, 6, 7 parciais; 1 e 9 não
atendidos. **Cognição não encerrada.**

**Testes:** `test_rc10.py` 26, `test_repeticao.py` 16; núcleo 562/562 (`nucleo_20261215_165942.log`); produto 215 com as mesmas 19 falhas antigas
(`produto_20261215_170613.log`).

**§16 (repetição, 15/12; código final sha 517c737cdb33004a):** detector + teto 4 096 na conversa + status
`interrompida`/`limitada` + nota de incompleta no histórico. Pasta `docs/validacao/rc10/execucao_20261215_repeticao/`.
Offline: 0 falsos positivos em 1 036 respostas. Real: 13 de 13 eram laços; indep4 grupo 39/37/39 e 37/58 (antes
35/37/37); B sem diferença no A/B com e sem teto.

**§13 (histórico e teto, sha 94f686329012d69d):** `memoria.limpar_estado`, teto do estado no prompt,
`agent._caber_historico`, `estruturado.MAX_SAIDA`. indep4 grupo 34/37/36 e morgana 12/13 (`execucao_20261214_teto`);
antes do teto 36/38/38 com turnos de 964 e 1 039 s (`execucao_20261214_janela`).

**§14 (compactação, 15/12):** `SCHEMA_ESTADO` limitado e `memoria.orcamento_compactacao`; diagnóstico
`viability/rc10_diag_compactacao.py` (`docs/validacao/rc10/diag_compactacao_20261215/`); núcleo 546/546; baterias
`execucao_20261215_estado`: B 0 cortadas, b_quem 3/3; indep4 35/37/35, morgana 12/13.

**O que mudou (rc10):** `abrir_tabela` dentro de `executar_codigo` e tabelas citadas carregadas; perfil da tabela
inteira na busca; reserva de saída, `_apertar` e chamadas repetidas no laço (`meta.controle_contexto`); cálculo
oferecido quando a evidência traz tabela; registro de falas depois da compactação (`memoria.registro_de_falas`, fora
da origem de números); `papeis` na compreensão; `verificacao.confronto` (moldura, outra passagem, sem citação só
registro) na correção única ou dentro da revisão do laço; `reparar_fonte_errada`; faixas de ids; marcas de palavra;
remoção da narração da revisão.

## RC9 — integridade e proveniência das evidências (11/12/2026; 4.0.0-rc9; SEM commit)

**Próxima tarefa prioritária:**
1. Decisão da pessoa sobre o RC10 (RELATORIO_RC9 §12): análise de planilha cortada pela janela (indep4 t11); autoria
   de fala antiga depois do resumo (t14); narração da revisão e faixas de ids; citação na fonte errada; dado de
   atualidade sem consulta. Antes de corrigir, medir a causa com o modelo real; depois medir com conjunto novo.
2. Repetir G1, G2 e G4 da bateria rc9 com o código final (só G3/G3b foram repetidos em 14/12).
3. Pendências do `docs/RELATORIO_RC9.md` §7 (inversão Sim/Não na mesma passagem; correção única; pergunta geral com
   internet desligada indo a `documento`).
4. A pessoa testa no app (reiniciar o servidor; API 19): pesquisa → "resuma isso" → "Todd, o que acha?"; clicar
   numa citação `[wN:pM]`.
5. Itens antigos: rótulos da conferência semântica, julgamento da Fase 0, commit rc6–rc9.

**Baterias (14/12, código final do RC9; `docs/validacao/rc9/execucao_20261214/`):** G3b 7/7 e G3 7/7 (continuidade
medida em conjunto novo); indep4 22/24 (t11 cortada e t14 autoria, recorrentes); replay PEC 26 com internet real:
9 de 10 pontos conferidos corretos. Erros de conteúdo não detectados e recomendação RC10: RELATORIO_RC9 §5 e §12.

**Testes (14/12):** use `brainlab\.venv\Scripts\python scripts\rodar_testes.py [nucleo|produto]` (log, duração, código
de saída e limite em `docs/validacao/testes/`). Núcleo 520/520 em 386 s; produto 196 + 19 falhas antigas em 31 s. A
execução "de 2 h" de 11/12 foi morta em 3 min com o fim da sessão, não travou (RELATORIO_RC9 §10).

**O que mudou (rc9):** registro de evidências por conversa (`v4/evidencias.py`, `v4_evidencias`; ids `wN`/`wN:pM`);
páginas lidas em passagens com seção, colunas e item anterior; verificação de relações numéricas, colunas,
atribuição, fonte não lida e citação inexistente; reparo determinístico de citações; mapa de afirmações e
`fontes_usadas` na meta; evidência anterior pelo registro (compreensão `fontes`/`assunto_novo`); interface com
citações da internet clicáveis (rota `/api/conversas/{id}/evidencias/{eid}`, API 19). Errata do RC8 (c_todd).

**Medições:** `docs/RELATORIO_RC9.md` e `docs/validacao/rc9/`. Bateria rc9 (1ª execução, antes da correção de
continuidade): G1 4/5, G2 6/6, G3 5/7, G4 5/5 (critérios parciais). m168 C 24/25; rc8 g2 6/7, g3 4/6 (léxico; [H] 2
falsos positivos). indep4 e replay: executados em 14/12 (acima).

## RC8 — roteamento de pesquisa, fidelidade e continuidade (11/12/2026; 4.0.0-rc8; SEM commit)

**Próxima tarefa prioritária:**
1. A pessoa testa no app (reiniciar o servidor): a conversa da PEC 26 do zero; "oi" seguido de assunto (título);
   "sem internet" numa conversa com a internet ligada.
2. Pendências do `docs/RELATORIO_RC8.md` §8 (encerramento da Cognição continua bloqueado).
3. Itens 1, 3 e 4 da seção rc7 abaixo (rótulos da conferência semântica, julgamento da Fase 0, commit rc6–rc8).

**O que mudou (rc8):** título automático revisto em pontos espaçados (`title_check`); `fonte_pedida` e
`continua_pesquisa` na compreensão; atualidade cobre assuntos públicos que mudam; complementos internet↔biblioteca pela
sondagem; evidência anterior (saídas gravadas) nos pedidos que usam uma pesquisa; respostas anteriores não são origem de
números/links; registro "não conferida" para resposta factual sem consulta; `[site:dN]`, `[d1:43]` são
`citacao_invalida`; link só da busca pede correção (`link_nao_lido`); atualidade logo depois de uma busca recebe a
evidência anterior; histerese na troca de título (`title_pendente`); documento apontado pela compreensão vai ao
documento.

**Medições:** `docs/RELATORIO_RC8.md` e `docs/validacao/rc8/`. g2 7/7 (final); g3 4/6 (final); g4 títulos melhores
que o rc7 exceto "vários assuntos"; m168 C 21/25 e 20/25 antes da correção do documento apontado, 24/25 depois (rc7: 24 e 23; não
independente; `val_aplicacao_aberta` continua falhando) — ver o relatório §5 e §7. Testes: núcleo 494; produto 19
falhas (as mesmas).

## Evolução da Cognição pós-Fase 0 (10/12/2026; 4.0.0-rc7; SEM commit)

**Próxima tarefa prioritária:**
1. Conferência semântica experimental (autorizada 11/12; desligada, M16.5 vale na produção): a pessoa
   rotula `docs/validacao/conferencia_semantica/ROTULAR_v1.md`; depois rodar `brainlab/viability/conferencia_avaliacao.py`
   e apresentar as métricas (RELATORIO_COGNICAO_RC7 §9). Sem adoção definitiva sem nova autorização.
2. A pessoa testa no app (reiniciar o servidor: o prompt é lido na importação): notícias → "resuma cada uma";
   "qual o tempo hoje à noite?" → cidade; internet desligada → pedir notícias.
3. Julgamento humano pendente da Fase 0 e `indep5`.
4. Revisar e commitar rc6+rc7.

**O que mudou (rc7):** compreensão com o registro do que a resposta anterior fez; conversa com ferramentas web
(internet ligada); página só com título = falha; `guardar_conhecimento` só em tarefa; verificação com os passos reais,
número por item da fonte e conserto de links; datas da previsão pelo sistema; limites no prompt de compreensão.

**Medições:** `docs/RELATORIO_COGNICAO_RC7.md` (bateria A–E com 2 rodadas, m168 24/25, indep4, compreensão).
Testes: núcleo 463; produto 19 falhas (as mesmas).

## Fase 0 de encerramento da Cognição (10/12/2026; 4.0.0-rc6; SEM commit)

**Próxima tarefa prioritária:**
1. A pessoa julga os 14 itens (`docs/validacao/FASE0_AVALIACAO_HUMANA_14.md`, rodada atual = 182724) e a auditoria do
   `indep4` (`docs/validacao/FASE0_INDEP4_AUDITORIA.md`).
2. Decidir como tratar a inferência apresentada como fato (relatório de encerramento §12) e a invenção de céu/clima.
3. `indep5` para medir as correções orientadas pelo `indep4` (prompt de `documento`; erro XML do Qwen).
4. Revisar e commitar o rc6 (nada foi commitado nesta fase).

**O que mudou (rc6):** rotinas e "continuar" no V4 (`MotorV4.apresentar/continuar`); documento apontado pela
compreensão é preferência, não filtro; User-Agent identificado só para a Wikimedia; compreensão: "quem é X" e
correções de busca = atualidade, sem palpite do agente na pergunta reescrita, e perguntas curtas sobre o assunto dos
documentos = documento; `status: cortada` quando a janela acaba; erro XML de chamada do Qwen entra na nova tentativa;
estratégia de sistema `rotina` (prompt do especialista, perfil conversa sem raciocínio, sem exemplos de fala, linha-
modelo de item com link); `indep4` e registro de `evidencia_v4`/`rota`/`estrategias` na m169.

**Medições:** `docs/RELATORIO_ENCERRAMENTO_COGNICAO.md`. Testes: núcleo 448; produto 19 falhas, as mesmas do rc5.

## Conversa no 9b, voz das personas e notícias que continuam (10/12/2026; 4.0.0-rc5; SEM push)

**Próxima tarefa prioritária:**
1. A pessoa testa no app: saudações, notícias seguidas de "e sobre política brasileira?" e "e na minha cidade?",
   "consegue achar o site de X?", "todd, o que acha?" seguido de "e você, morgana?". Os "Exemplos de fala" da
   Morgana e do Todd aparecem em Agentes (editáveis).
2. Pendências medidas e não resolvidas (abaixo): a Morgana ainda reaproveita trechos e a pergunta final do Todd ao
   dar a "vez dela" e às vezes fala com o Todd em vez da pessoa; notícias às vezes abrem com `---` ou título; algumas
   saudações caem em "Como posso ajudar hoje?". Medir antes de mexer: nada de regra negativa.
3. Memória 22 do Todd (RPG) continua no banco real; a pessoa decide.
4. APK novo do zero (frente própria).

**O que mudou:**
- Perfil `conversa` (`Settings.perfil("conversa")`, `modelos.conversa` no config.yaml: `qwen3.5:9b`, 0,4): a
  compreensão segue no 4b; a resposta da rota de conversa é do 9b sem raciocínio, com a janela/keep_alive do
  especialista (sem recarregar) e a mesma trava (`gpu_lock`). Com `OLLAMA_NUM_PARALLEL=1` a conversa espera a geração
  em curso do especialista; a interface mostra "Aguardando o modelo terminar outra resposta...".
- `personas.exemplos` (campo novo, editável em Agentes › detalhado): trocas curtas no tom do agente, nas duas rotas.
  A migração preenche só Morgana e Todd, só ao criar a coluna. Sem cumprimentos nos exemplos.
- Compreensão: atualidade inclui continuação de assunto atual e "consegue achar o mapa/site/link"; "e você, Morgana?"
  não é debate. `habitantes.selecionar`: debate com um único chamado vira "a vez dele" (coerência de campos).
- `ESTRATEGIA_TXT["atualidade"]`: notícias como mensagem do agente, itens com fonte e data.
- Rota de conversa com internet: "Nesta resposta nao houve busca: os fatos de fora ... sao os do historico".
- `MotorV4._nota_outros`: com um só falante, falas recentes de outro agente ganham nota de autoria.
- `sistema_conversa.md`: "texto corrido no ritmo dos seus exemplos" e de onde vêm os fatos de fora.

**Diagnóstico das personas (dados reais, cópia somente leitura):** os campos da Morgana e do Todd são longos e
descritivos ("calorosa", "acolhedora", "afeto") e a rota de conversa só levava resumo + jeito de falar + temperamento.
O Qwen segue forma e exemplos mais do que adjetivos; o 4b ainda inventava céu e "novidades". No log, os turnos
"e sobre politica brasileira?", "politica em maringá" e "sim" foram classificados como conversa (rota sem ferramentas,
contexto 8192) e o modelo montou boletins inventados; "todd consegue achar o mapa" também foi conversa.

**Medições com modelo real (cópia dos dados em pasta temporária; roteiros `scratchpad/real_rc5*.py`):**
- Turnos do log: "quais são as noticias de hoje?", "e sobre politica brasileira?" e "politica em maringá" → `atualidade`
  + `buscar_noticias`, todos com fonte; "sim" ficou na conversa e só retomou o que estava no histórico (sem inventar);
  "todd consegue achar o mapa da prefeitura de maringá?" → Todd, `pesquisar_web` + `ler_pagina`, achou
  `webpmm.maringa.pr.gov.br/mapas-e-leis/` no mesmo turno.
- "meu querido": não apareceu em nenhuma rodada. Todd soa seco/cético; Morgana, irônica.
- Saudações (12 por rodada): 9b a 0,6 limpo numa rodada e com céu/"neve"/novidade inventada em outra; a 0,4: 12/12
  sem céu, clima ou novidade inventada, ~2 s cada; restam "Como posso ajudar hoje?" (2/12).
- Exemplos com "oii" foram copiados palavra por palavra ("Chegou com cara de quem quer conversar" 2/2): trocados.
- "e você, morgana?" antes da nota: a Morgana devolveu a fala do Todd palavra por palavra (1 caso). Depois: opinião
  própria nos 2 casos, mas reaproveitando um parágrafo e a pergunta final do Todd em 1 e falando com ele ("Todd,
  você acertou") em 2.
- Debate falso ("todd, o que acha disso?", "e você, morgana?" com debate=true no 4b): corrigido, 0 nos 4 casos.
- Notícias no especialista: 35–98 s; formato melhorou (lista com fonte e data) mas ainda abre com `---` ou título às
  vezes.

## Legado removido e correções de uso real (10/12/2026; 4.0.0-rc4; branch `refactor/arquitetura-hibrida`, SEM push)

**Próxima tarefa prioritária:**
1. A pessoa reabre o Campanário e testa: notícias com a internet desligada (resposta diz que está desligada e como
   ligar) e ligada (usa `buscar_noticias`), "que dia é hoje?" sem nota de correção, "quem é o Todd?" seguido de outra
   pergunta (continua quem respondeu), "faça um resumo sobre mim" sem atributos de RPG.
2. **Memória 22 do Todd** ("Prefiro atributos focados em combate, com alta Agilidade e Vigor...", reflexão de uma
   ficha de RPG) continua no banco real: o rótulo novo evita a confusão, mas a pessoa pode reescrevê-la ou esquecê-la
   em Agentes › Todd › memória. Não alterei dados reais.
3. **Decisão pendente da pessoa — modelo da conversa** (A/B medido abaixo): o 4b não segura a voz sem regras
   negativas (inventa céu/clima em ~10/12 saudações); o 9b sem raciocínio é natural e honesto (12/12), mas, como
   compreensão, chama os dois agentes num "oii" e, com `OLLAMA_NUM_PARALLEL=1`, uma saudação esperaria na fila do 9b
   durante um estudo de documento. Proposta: compreensão no 4b e a RESPOSTA de conversa no 9b (`think=false`), com um
   perfil próprio (precisa de código; não feito sem OK).
4. APK novo do zero: frente própria (decisão de 10/12). Base: `/api/app/pairing|devices` (`app/pareamento.py`).

**Remoção do legado (aprovada pela pessoa em 10/12):**
- `/api/app/status` lê o núcleo (`core.get().settings`) e confere os modelos no `/api/tags` do Ollama; sem runtime.
- `main.py`: sem `api.py`/`v1_router`, `brains`, `casework`, gateway (realtime, devices, call), runtime no lifespan,
  `/classico` e o listener do celular. Ficam: núcleo, `produto_api`, `voice25` (`/api/v1/voice/*`), `/api/app/*`
  (status, pairing, devices, revoke, updates, mapas, navegação, GPS), `utilities` (`/ferramentas`) e o mapa estático.
- Apagados: `chat`, `brains`, `agents`, `response`, `runtime`, `gateway`, `companion` (o `store.py` virou
  `app/pareamento.py`), `e2e`, `mobile`, `api.py`, `bootstrap.py`, `composition.py`, `identity.py`, `release.py`,
  `models/`, `modules/`, `voice/`, `storage/`, `migrations/` (as duas) + `alembic.ini`, `app/schema.py`,
  `app/remote.py`, `utilities/web_chat.py`, `utilities/web_intent.py`, a interface antiga (`web/index.html` e 12
  arquivos de `static/`), as telas Central de Cérebros e Forja de Agentes de `/ferramentas`, 15 scripts de
  avaliação de `tools/`/`scripts/` e 27 lançadores `.bat` que chamavam esses módulos. `src/campanario`: 31.258 →
  6.663 linhas de Python.
- Desacoplados: `utilities/api.py` (sem a política PF6 do runtime; o modo pessoal segue igual e o modo V9 fica fechado
  com 503), `utilities/integration.py`, `utilities/document_v8.py` (`_fold`/`_tokens` locais) e `model/protocol.py`
  (`MessageRole` local).
- **Testes:** 58 arquivos só do legado apagados. Nos 53 mistos, uma análise por AST manteve os testes sem nenhum nome
  vindo dos módulos removidos (21 arquivos podados) e apagou o resto (32 arquivos). Depois, as falhas novas foram lidas
  uma a uma: todas liam arquivos removidos (`web/index.html`, `composition.py`, `companion/api.py`, avaliadores),
  então saíram também. `test_reintegracao` passou a exigir 404 em `/classico`.
- **Comparação (worktree sem `.env`, 3 rodadas):** produto com 17 falhas, todas já presentes na `pre-refactor`
  (lista de 45); nenhuma nova; 198 passando. Os 3 instáveis conhecidos saíram com o legado (`test_r2_collaboration` e
  `test_v9_brains` eram exclusivos dele). Núcleo: 423 passando antes das correções de uso real.

**Diagnóstico do export "Oii Neves tudo bem" (lido no código):**
- **Notícias:** na V4, as ferramentas web só eram oferecidas quando a compreensão escolhia `tarefa`. Para "notícias de
  hoje", ela escolhia `documento`/`conversa`, e a regra "na dúvida, inclua documento" mais a sondagem ("Atualidades"
  de Ordem Paranormal) levavam ao RAG de romances. Com a internet desligada, o motor V4 nunca punha `WEB_OFF`, então o
  agente não sabia dizer que ela estava desligada.
- **Verificador:** a data e a hora vêm do prompt de sistema, que não contava como origem. A mensagem de correção não
  avisava que a pessoa não vê a conferência, e o modelo narrava "(Correção: ...)".
- **Troca de agente:** a compreensão tratava "quem é todd?" como chamado. Sem chamado, a seleção caía sempre no padrão
  (Morgana), sem olhar quem estava conversando.
- **Perfil com RPG:** a memória individual do Todd (reflexão, primeira pessoa, sem contexto) foi lida pelo Todd como
  traço da pessoa ao resumir o perfil.

**Medições com modelo real (10/12, cópia dos dados do usuário em pasta temporária, roteiro
`scratchpad/real_rc4.py`; a cópia tinha `internet_default: true`, então no export original a internet ESTAVA ligada e
a busca falhava só porque as ferramentas web exigiam `tarefa`):**
- Notícias com internet ligada: estratégia `atualidade`, `buscar_noticias`, 11-25 itens com fonte e data (antes: RAG).
  Internet desligada: os dois modelos dizem que está desligada e como ligar (antes: RAG com romances).
- "Por que não acessa a internet?" com ela ligada, logo depois das notícias: 4b responde que está desligada (erro);
  9b acerta. Desligada: ambos acertam.
- "Que dia é hoje?": sem `numero_sem_origem` e sem nota de correção nas duas rodadas.
- Continuidade: com o prompt novo da compreensão, o 4b mantém a Morgana em "quem é todd?" e na pergunta seguinte; o
  9b-compreensão chama o Todd (coerente nas seguintes) e marca os dois agentes em 6/12 saudações.
- Perfil: nenhum resumo trouxe Agilidade/Vigor/Luta (4 rodadas).
- Naturalidade (3 × "oii", "boa noite", "e aí", "novidade?"): 4b com o prompt afirmativo inventa céu/clima em quase
  todas e fantasia "novidades do sistema" (o fato "sem corpo nem sentidos" não basta); 9b curto e honesto em todas,
  3-5 s. Sondagem ainda mandava 3/12 saudações aos documentos pela REESCRITA da compreensão: corrigido (conta as
  palavras da pessoa), medido só em teste simulado.
- O V4 não tinha o bloco "Integrantes desta conversa" (a Morgana dizia "não tenho registro de Todd"): acrescentado.

**Correções (rc4):** estratégia `atualidade` (notícias, clima, pesquisa; ferramentas web, sem biblioteca nem
sondagem; `WEB_OFF` quando desligada; estado da internet sempre no prompt); o prompt de sistema conta como origem de
números; `numero_sem_origem` só pede correção quando a resposta dependia de consulta; a correção pede uma resposta sem
notas; continuidade de quem responde (`MotorV4._quem_respondeu`); "falar sobre ≠ chamar" na compreensão; rótulo
"Memoria sua (... nao sao fatos sobre a pessoa)"; a reflexão guarda o contexto; `GUIDE_VOZ` curto e afirmativo, mais
`sistema_conversa.md` v4 sem lista de proibições. Testes: `brainlab/tests/test_rc4.py` (simulados/determinísticos).

## Correções de uso real (10/12/2026; 4.0.0-rc3; branch `refactor/arquitetura-hibrida`, commits locais, SEM push)

**Próxima tarefa prioritária:**
1. A pessoa reabre o Campanário e testa: saudação durante um estudo de documento, pergunta sobre um livro (resposta
   aparece uma vez só) e conversa curta ("oii", "kkk", "do nada?") sem gancho inventado.
2. **Celular:** decisão da pessoa (10/12): o APK atual é descartado; um APK novo, do zero (conexão estável, chat direto
   com o núcleo, sem o legado), é uma frente própria, depois. Não evolua `apps/mobile` nem o companion legado.
3. **Remoção do pipeline legado (precisa de OK da pessoa: apaga ~20 mil linhas e os testes delas).** Mapa de 10/12:
   a interface oficial só usa `voice25.py` (`/api/v1/voice/*`, depende só do núcleo) e `/api/app/*` (pareamento do APK
   antigo; `/api/app/status` usa `get_runtime_host`). As outras 66 rotas (`api.py` 33, `brains/api` 9,
   `casework_api` 13, `utilities/api` 10, gateway 3) servem só `/classico` e o APK antigo. Passos: (a) `/api/app/status`
   sem o runtime legado; (b) desmontar as rotas legadas do `main.py` (e `/classico`); (c) apagar
   `src/campanario/{chat,brains,agents,response,runtime,gateway,companion,e2e,mobile}` e os testes só deles.
4. Itens 3-4 da seção "Arquitetura híbrida" abaixo (referências a `CAMPANARIO-PYTHON`, reorganização de pastas).

**Conversa no modelo pequeno (pedido de 10/12, export "Jogos de lógica e dedução"):** o 4b puxava gancho aleatório
("tava pensando em jogos de lógica") em "oii", "qq tu ta falando?", "do nada?". Origem: o perfil da Morgana ("pode
iniciar conversas", lista de interesses, iniciativa "puxa assunto") lido ao pé da letra sem assunto na mensagem.
Correção: persona só com a voz na rota rápida, regras da conversa por último, temperatura 0.4 no perfil rápido.
Medição real (4b, 3 amostras por mensagem, prompt gerado pelo código): "oii" sem gancho 0/3 → 2/3; "oi morgana" e
"e aí" 3/3; "qq tu ta falando?" depois de um gancho: admite 0/3 → 2/3; "alguma novidade?" sem inventar 0/3 → 2/3;
"boa noite" ainda 1/3 (inventa clima). Latência mediana 0,67 s. Limite do 4b: ~1 em 4 cumprimentos ainda escorrega;
o 9b sem raciocínio segue as regras melhor (1-2 s) e é a próxima alavanca (`modelos.rapido.nome`), não mais prompt.

**Limpeza segura do legado (10/12):** grafo estático de imports a partir de `campanario.main` (+ `app.iniciar`,
`app.remote`, `app.desktop`, imports dinâmicos) e busca de referências em testes, `.bat` e pyproject. Removidos só os
sem nenhuma referência: `renpy_factory/` (2.663 linhas; um teste exigia a ausência), `runtime/host_voice.py` +
`voice/host_client.py` (idem), `brains/casework_cli.py` (lançador já não existia), `modules/contracts.py`,
`runtime/contracts.py`. Mantidos: `migrations` (Alembic), `e2e` (`.bat`), `packaging/desktop_entry` (PyInstaller),
`runtime.process` e `mobile.proof_client` (pyproject).

**Diagnóstico (banco real, só leitura):**
- "Aguardando outra resposta terminar..." e o "oii" de ~230 s: o estudo do livro (d8, ~260 trechos) rodava no
  especialista segurando a trava única da GPU; o raciocínio "baixo" virava `think=true` no Qwen (2-4 min por unidade).
- "Envia, apaga e reenvia": revisão única de proveniência (`agent.run_turn`, evento `retry`) com o rascunho
  transmitido; o Qwen narrava a revisão ("Resumo Revisado", "Voltando para aquela pergunta").
- "oiee" respondido com citações de livros: a compreensão disse `conversa` (certo), mas a sondagem lexical (0,50 com
  1 termo, "Olá! Como vai?") forçou `documento`. Com romances na biblioteca nenhum limiar lexical separa saudação de
  pergunta (fração: "tudo bem com você?" = 1,00; raridade: "olá" aparece em 1 trecho, "yuki" em 166). No histórico
  V4 real a compreensão acertou os 3 pedidos documentais sozinha; a sondagem acertou 1 vez (compreensão falhou) e
  errou 1 (a saudação).

**Feito:**
- Trava por modelo (`service.trava`); `baixo` → `think=false` em modelos sem nível de esforço.
- Rascunho retido na rota do especialista (`v4.motor.sem_rascunho`, `interface.transmitir_rascunho`); a revisão cita
  o pedido original, proíbe narrar e, se o pedido não precisa de documentos, responde sem citar.
- Rota de conversa com `prompts/sistema_conversa.md` (persona primeiro); `personas.prompt_block` compacta e deduplica.
  Teste real com o prompt da Morgana: o 4b segue a persona mas inventa contexto e fala mais; o 9b sem raciocínio fica
  mais perto do gpt-oss:20b (referência).
- Sondagem: para mudar uma compreensão VÁLIDA de conversa pura exige também 4 termos em comum
  (`SONDAGEM_TERMOS_CONVERSA`). Na biblioteca real isso desliga a sondagem para conversa validada (perguntas
  documentais também têm 2-3 termos em comum); continua quando a compreensão falha e nas outras estratégias.
- Celular: sessões novas do companion = conversas do núcleo (`n<id>`); antigas no legado;
  `CAMPANARIO_CELULAR_NUCLEO=0` reverte. Validação só SIMULADA (`tests/test_celular_nucleo.py`); falta o aparelho.
- M17 experimento C, raciocínio do especialista (modelo real, 25 casos, mesmo código): `medio` 24/25, mediana 21,4 s
  (`docs/validacao/m17_experimento_C_20261210_141338.jsonl`) x `desligado` 19/25, mediana 21,3 s (`..._140334.jsonl`).
  Fica `medio`. A pessoa usava o app durante parte da rodada: tempos com alguma disputa de GPU.
- Testes: núcleo 408 passando (+ os da conversa rápida: `test_hibrido` 21). Produto, suíte COMPLETA: na tag
  `pre-refactor`, numa pasta sem `.env`, já eram **45 falhas / 1.390 passando** (as "3 falhas antigas" citadas antes
  eram de um subconjunto). Comparação no código atual: nenhuma falha nova atribuível às mudanças. Na pasta principal
  aparecem ~11 a mais por causa do `.env` local (os testes legados leem `CAMPANARIO_SEMANTIC_MEMORY_BACKEND=sqlite`,
  `embeddinggemma` etc.); numa pasta sem `.env` elas passam. `test_r2_collaboration` (2) e
  `test_v9_brains::test_missing_source_and_permission_denied_fail_closed` são instáveis já na `pre-refactor` (falham
  1-3 de 3 rodadas). Corrigida pela limpeza: `test_legacy_implementation_not_on_active_import_path`.

## Arquitetura híbrida (10/12/2026; 4.0.0-rc2; branch `refactor/arquitetura-hibrida`, commits locais, SEM push)

**Próxima tarefa prioritária:**
1. Reiniciar o Ollama (bandeja › Quit e abrir de novo) para valer `OLLAMA_FLASH_ATTENTION`, `OLLAMA_KV_CACHE_TYPE`,
   `OLLAMA_NUM_PARALLEL` e `OLLAMA_MAX_LOADED_MODELS`, já gravadas no usuário do Windows. Depois, reabrir o Campanário.
2. Decisão pendente da pessoa: raciocínio do especialista (`config.yaml › especialista.raciocinio`). Com o Qwen,
   `medio` vira `think=true` sem nível de esforço. Isso trouxe precisão, mas fez um caso levar 203 s de fala.
3. Limpeza de código ainda não feita (exige rastreamento de execução antes):
   - pipeline de IA legado em `src/campanario/{chat,brains,agents,response,runtime}` (o celular ainda usa `chat/`
     e o gateway);
   - `src/campanario/brains/environment.py` e `tools/verificar_python_unificado.py` ainda citam a pasta removida
     `CAMPANARIO-PYTHON`;
   - 3 testes de produto já falhavam antes, na tag `pre-refactor`.
4. Reorganização de pastas (ex-`brainlab/campanario_nucleo` → `src/campanario/core`) só depois do item 3.

**Feito:**
- Perfis `rapido` (`qwen3:4b-instruct`, 8k, `think=false`) e `especialista` (`qwen3.5:9b`, 16k) em `Settings.perfil`.
  A compreensão da V4 decide a rota (`MotorV4.rota`); as auxiliares usam o perfil rápido.
- `config.yaml` central, `prompts/` com os prompts da V4, `keep_alive` por chamada, `bge-m3` com reindexação
  automática, `START.bat` conferindo os modelos configurados.
- Limpeza de disco (~4,2 GB): pasta `CAMPANARIO-PYTHON`, `brainlab/brainlab` aninhado, lixeira e cache WebView2
  do DATABASE, zip do Kiwix, `.onnx` duplicado no git, caches.
- Medição real ("oii" com prompt de ~4,7 mil tokens): rápido 0,3 s a quente e 4,3 s a frio. No mesmo hardware, o
  qwen3.5:27b com 32k derrubou o servidor do Ollama (erro de CUDA). Os três modelos (rápido, 9b, bge-m3) ficam
  100% na GPU, com 12,4 GB de VRAM usados incluindo o Windows.
- Experimento C da m17 com o 9b: critérios automáticos 24/25. Nos 14 casos em comum com a rodada do gpt-oss:20b,
  13/14 contra 12/14. Arquivo `docs/validacao/m17_experimento_C_20261210_123440.jsonl`. A/B com o qwen3:14b, mesmos
  25 casos (`..._125810.jsonl`): 14b 20/25, mediana 36,6 s, contra 9b 24/25, mediana 24,1 s. O 9b fica como especialista.

## M17 — Campanário V4, Opção E (10/12/2026; 4.0.0-rc1; branch `rearchitecture/campanario-v4`, commits locais, SEM push)

**Próxima tarefa prioritária:**
1. No PC de referência, rode `brainlab\M17_LABORATORIO.bat`:
   - componentes, hardware;
   - experimentos A (v3), B (evidência de gabarito) e C (v4) na m168 dev+val;
   - conversas v4.
   Envie os `docs\validacao\m17_*.jsonl`.
2. Antes de usar com os dados reais, rode `python -m campanario_nucleo.v4.migracao ensaio`, em `brainlab`.
3. Com os resultados:
   - corrija orientado só pelo **dev**;
   - rode o `final` da m168 **uma vez**;
   - promova a 4.0.0 se os critérios do §44 forem atingidos.
4. Push da branch só com autorização da pessoa.

**Estado:**
- **Motor V4** em `brainlab/campanario_nucleo/v4/` (padrão; o v3 continua em Configurações › Motor):
  - compreensão estruturada;
  - busca conduzida pelo sistema;
  - contexto compacto;
  - ferramentas por estratégia;
  - verificação com uma correção;
  - Morgana por padrão e Todd quando chamado;
  - debate só pedido;
  - modo neutro;
  - estado estruturado;
  - memória "a confirmar";
  - execução de planos;
  - backup, ensaio e restauração;
  - API 18.
- **Testes:** núcleo 388 passaram (1 pulado); produto com as mesmas 25 falhas antigas.
- **Nenhum resultado com modelo real:** sem GPU nem Ollama aqui.

Documentos em `docs/m17/` (relatório: `M17_RELATORIO_FINAL.md`; pendências: `M17_PENDENCIAS.md`).
Decisões: `ARCHITECTURE_REVIEW.md` §34.

## M16.10 — rodada real pós-correção e 3.2.11 (08/12/2026, PARCIAL; sem commit)

A rodada no PC de referência rodou indep, indep2 e indep3 com o código 3.2.10. Auditoria no
`docs/M1610_RELATORIO.md` §12.
- **Mesmos 56 turnos (indep e indep2):** erros 19 → 12; sem resposta 2 → 0; turnos sem consulta 29 → **34**.
- **Todd abre:** 28 de 42 turnos em grupo, mais 12 de 14 no indep3.
- **indep3:** 7 C, 2 P, 5 E. Todos os erros aconteceram sem consulta.

**Confirmado:**
- nenhuma pergunta sem resposta;
- sumário com os capítulos.

**Não atingido:**
- "Morgana responde por padrão";
- mais consulta em conversa longa;
- fim das falas extras com invenção.

**3.2.11** (só determinístico e simulado):
- coordenação com os agentes em ordem de iniciativa e "reservado não abre a resposta";
- `executar_codigo` orienta a usar `abrir_tabela` (6 turnos em 2 conjuntos tentaram ler o arquivo pelo nome);
- a bateria grava `vez` por fala.

**Testes:**
- núcleo: 361 passaram e 1 foi pulado;
- produto: as mesmas 25 falhas antigas; 1410 passaram.

### Próxima tarefa (retomada): PC de referência, modelo real, versão 3.2.11
1. Atualize o repositório (depois do commit) e rode a bateria completa, incluindo o `dev`, que não rodou depois da
   M16.10:

   ```bat
   brainlab\M169_BATERIA.bat
   ```

2. Meça contra a §12.3 do relatório:
   - quem abre os turnos em grupo;
   - turnos sem consulta e erros sem consulta;
   - falas extras, agora com `vez` registrado;
   - turnos de planilha que tentam ler o arquivo pelo nome.
3. Antes de nova correção orientada pelo indep3, crie um `indep4`.
4. **Decisão pendente sua:** como tratar a resposta sem consulta em conversa longa (§12.4). As opções mais fortes
   mudam os princípios 4 e 8.

## M16.10 (08/12/2026): auditoria das conversas reais da M16.9 e correções (PARCIAL; sem commit)

- **Documentos:** relatório `docs/M1610_RELATORIO.md` (auditoria dos 109 turnos, matriz de falhas, antes/depois);
  decisões em `ARCHITECTURE_REVIEW.md` §32.
- **Versão:** **3.2.10**; contrato da API inalterado (**17**).
- **Parcial:** as correções foram verificadas só de forma determinística e simulada. Nenhuma conversa rodou com o
  modelo real depois delas (sem Ollama no contêiner).
- **Commit:** o usuário pediu para não fazer commit automático; as alterações estão na árvore de trabalho da branch.

**O que mudou:**
- **Grupo:** uma mensagem nova da pessoa sempre recebe uma resposta. "Ninguém" da coordenação vale só para falas
  extras.
- **Iniciativa:** Morgana 60 e Todd 35 gravados na criação do banco.
- **Registro de fontes:** marca ids "citou sem reler nesta resposta". Uma frase no `SYSTEM` diz que respostas
  anteriores não são fonte.
- **Estrutura:**
  - F1: hierarquia inteira;
  - F2: alvos RST;
  - F3: posição real das seções juntadas;
  - F4: "continua em dN:cM";
  - um pedaço não fecha só com o título;
  - `TRECHOS_VERSAO = 5`, `LEITURA_TXT = 3`.
- **`abrir_tabela`:** tipa números e mostra as categorias.
- **Avaliador:** normalização tipográfica e ids sem colchetes. Os gabaritos não mudaram.
- **Ferramentas novas:** `m169_reavaliar.py`; conjunto `indep3` (`m169/gerar_indep3.py`, 14 turnos, Morgana e
  Todd).

**Verificado aqui:**
- Núcleo: 358 passaram e 1 foi pulado.
- Produto: as mesmas 25 falhas antigas; 1410 passaram.
- Componentes de dev, indep, indep2 e indep3: saídas em `docs/validacao/`. Os JSONL originais da M16.9 foram
  preservados.

### Tarefa anterior (já executada em parte: indep, indep2 e indep3 rodaram; ver acima)
1. Atualize o repositório (depois do commit das alterações da M16.10) e abra o Ollama com `gpt-oss:20b`.
2. Teste rápido do conjunto novo:

   ```bat
   brainlab\M169_BATERIA.bat --conversas --conjunto indep3 --ate 3
   ```

3. Bateria completa (dev, indep, indep2 e indep3; 123 turnos):

   ```bat
   brainlab\M169_BATERIA.bat
   ```

4. Compare com a M16.9 (`docs/M1610_RELATORIO.md` §7): turnos sem consulta, erros sem consulta, turnos sem
   resposta e quem abre cada turno.
5. Nos bancos reais, reprocesse os documentos antigos (`reprocess_document`) para ganhar a estrutura nova.

## M16.9 (07/12/2026): compreensão de documentos em conversas longas (PARCIAL)

Relatório em `docs/M169_RELATORIO.md`; decisões em `ARCHITECTURE_REVIEW.md` §31. Versão **3.2.9**; contrato da API
inalterado (**17**). **Parcial:** nenhuma conversa rodou com o modelo real.
- O contêiner não tem GPU nem Ollama.
- O build do llama.cpp foi recusado pelo controle de permissões, e não tentei contornar.
- Nenhuma pasta do PC estava disponível para conexão.

### Próxima tarefa (retomada): PC de referência, modelo real (inclui as pendências da M16.8)
1. Atualize o repositório. Abra o Ollama com `gpt-oss:20b` e, se houver, um modelo de embedding. A bateria usa uma
   pasta temporária nova e não toca nos seus dados.
2. Teste rápido (3 turnos por conversa):

   ```bat
   brainlab\M169_BATERIA.bat --conversas --conjunto dev --ate 3
   ```

3. Bateria completa (componentes e conversas de `dev`, `indep` e `indep2`; 109 turnos):

   ```bat
   brainlab\M169_BATERIA.bat
   ```

4. Depois, a bateria da M16.8 (instruções na seção M16.8 abaixo).
5. Envie `docs\validacao\m169_*.jsonl` e `m168_*.jsonl`. Na análise:
   - julgue os itens `humano` com o documento aberto;
   - classifique cada falha por dimensão, severidade e etapa;
   - rode `--componentes` antes de culpar o modelo.
6. Reprocesse os documentos já importados (`TRECHOS_VERSAO = 4`, `LEITURA_PDF = 4`, `LEITURA_TXT = 2`).

### O que foi feito
- Auditoria do ambiente e do orçamento de contexto, com o tokenizador o200k real.
- Bateria m169 com três conjuntos (dev antes; indep e indep2 depois) e linha de base congelada (commit d27527b).
- Correções estruturais: RST e Setext, código não vira título, PDF (tabelas na ordem, moldura, negrito), seções
  curtas no sumário (`chunk_secoes`), proveniência no resumo e no `_fit`, aviso de tabela longa.
- Resultados (determinísticos):
  - títulos no dev: 0/30 → 30/30, 0/32 → 30/32 (sumário 32/32), 11/12 → 12/12;
  - falsos títulos: 10 → 0;
  - sumários do indep: 1/9 → 9/9 e 3/7 → 7/7;
  - indep2: 8/8 e 4/4;
  - recuperação lexical: dev 32/36 (inalterada; falhas de idioma), indep 19/20, indep2 6/6.

### Testes
- `brainlab/tests/test_m169.py`: 11 testes determinísticos.
- Núcleo: 349 passaram, 1 pulado.
- Produto: as mesmas 25 falhas antigas, nenhuma nova.

## M16.8 (04/12/2026): sistema geral de conhecimento (PARCIAL)

Relatório em `docs/M168_RELATORIO.md`; decisões em `ARCHITECTURE_REVIEW.md` §30. Versão **3.2.8**; contrato da API
inalterado (**17**). **Parcial:** nenhum cenário rodou com o modelo real nesta sessão.
- O contêiner não tem GPU nem Ollama.
- Montar o llama.cpp foi recusado pelo controle de permissões, e não tentei contornar.
- Nenhuma pasta do PC estava disponível para conexão.

### Tarefa da M16.8 (agora parte da próxima tarefa da M16.9, acima)
1. Atualize o repositório. Abra o Ollama com `gpt-oss:20b` e, se houver, um modelo de embedding (a busca semântica
   liga sozinha). O Campanário pode ficar fechado: a bateria usa uma pasta temporária nova e não toca nos seus dados.
2. Rode a bateria na ordem abaixo, um passo de cada vez. O conjunto `final` só no fim.

   - Coordenação e rotinas (12 sementes; perto de 260 chamadas curtas):

     ```bat
     brainlab\M168_BATERIA.bat --coordenacao --rotinas
     ```

   - Conhecimento, conjunto de desenvolvimento:

     ```bat
     brainlab\M168_BATERIA.bat --conhecimento --conjunto dev
     ```

   - Conhecimento, conjunto de validação:

     ```bat
     brainlab\M168_BATERIA.bat --conhecimento --conjunto val
     ```

   - Conhecimento, conjunto final (validação independente), só depois de analisar os dois anteriores:

     ```bat
     brainlab\M168_BATERIA.bat --conhecimento --conjunto final
     ```

   - Opcional, com estudo prévio dos documentos:

     ```bat
     brainlab\M168_BATERIA.bat --conhecimento --conjunto val --estudar
     ```

   Envie todos os arquivos `docs\validacao\m168_*.jsonl`.
3. Na análise:
   - coordenação: `proximo_cru` fora dos agentes deve cair em relação à S15 (`"null"`, `"Pessoa"`);
   - conhecimento: critérios automáticos por conjunto e categoria;
   - julgue os itens `humano` com o documento aberto;
   - classifique cada falha: extração, recuperação, uso das ferramentas, raciocínio, citação ou coordenação.
     Rode `--componentes` antes de culpar o modelo.
   - Se o ruído do coordenador persistir, a alternativa é a saída estruturada do Ollama (§30.3).
4. Pendências que continuam valendo: o estudo de O Capital e os cenários da M16.6 e da M16.7 (seção M16.7 abaixo).

### O que foi feito
- **Auditoria** (§1 do relatório) e **bateria congelada** antes das correções (commit 1185efa):
  - 8 documentos inéditos;
  - 37 cenários de conhecimento (A–E);
  - 10 cenários de coordenação (F) e 12 de rotinas (G);
  - conjuntos dev, val e final; 12 sementes.
- **Executor:** `brainlab/viability/m168_bateria.py` e `brainlab/M168_BATERIA.bat`. As partes com modelo foram
  verificadas aqui só com um backend falso (fiação; os resultados falsos foram apagados).
- **Ingestão:** o caminho de títulos agora vale em Markdown, HTML, TXT, EPUB, JSON e DOCX; `TRECHOS_VERSAO = 3`.
  Recuperação determinística (top-6) de 24/25 para 25/25: `docs/validacao/m168_componentes_*.jsonl`.
- **Coordenador:** "proximo" é o id de um agente ou `null` sem aspas; a pessoa nunca é opção.
- **llm:** semente opcional (só a validação a usa).

### Testes
- Novos: `brainlab/tests/test_m168.py`, 5 testes determinísticos. Três falham sem a correção (verificado).
- Núcleo: 338 passaram, 1 pulado.
- Produto: as mesmas 25 falhas antigas (lista idêntica à linha de base).

## M16.7 (04/12/2026) — Pesquisa comparativa e mecanismos de referência para leitura e retenção

Pesquisa por código em 18 projetos (`docs/PESQUISA_M167_REFERENCIAS.md`); decisões em `ARCHITECTURE_REVIEW.md` §29.
Versão **3.2.7**; contrato da API inalterado (**17**).

### Próxima tarefa (retomada) — PC de referência, modelo real (substitui a da M16.6)
1. Atualize, **feche o Campanário** e rode `brainlab\M166_ESTUDO.bat --estudar capital` (retomável). Envie
   `docs\validacao\m166_estudo_*.jsonl`. Se O Capital já tinha sido estudado na 3.2.6, só as partes cujo limite mudou
   são refeitas; as fichas antigas continuam valendo (sem evidência literal).
2. `brainlab\M166_ESTUDO.bat --modelo --atualizacao capital` (agora com `1b_estrutura`, `11_fonte_e_externo`,
   `12_precisao_citacoes`) e, num segundo documento de outra natureza:
   `brainlab\M166_ESTUDO.bat --estudar <nome>` e depois
   `brainlab\M166_ESTUDO.bat --modelo --casos m167_casos_genericos.json --documento <nome>`. Envie os `m166_*.jsonl`.
3. Na análise:
   - fração de itens com evidência localizada;
   - se o agente usa as linhas "Do estudo do documento";
   - `embeddings` em cada turno (se a busca semântica estava ligada);
   - tokens por resposta.
   - Se o resumo integral (cenário 1) continuar raso mesmo com o mapa completo, a próxima frente é síntese por
     capítulo a partir de itens com evidência (modelo do RAGFlow), não antes.

### O que foi feito
- Mapa sem amostragem (`tools._mapa`, `_assuntos_entre`, `Estudo.faixas`): no livro de regras real (439 seções
  planas), seções visíveis no sumário sem filtro passaram de 94 para 439; no romance real, assuntos visíveis de 37/62
  para 62/62.
- Unidades de estudo em documentos planos (`SECAO_PROPRIA`): 582 → 436 chamadas no TXT real.
- Evidência literal nas fichas (`evidencia`, `_literal_confere`; id corrigido dentro da unidade; senão "a conferir").
- Fichas na busca (`estudo_busca` FTS5; `Toolbox._fichas_da_busca`); conceito sem nome exato mostra registros próximos.
- Roteiro: cenários novos + `m167_casos_genericos.json`, `--casos`, `--documento`, `embedding_coverage` por turno.

### Testes
- Novos: `brainlab/tests/test_m167.py`, 8 determinísticos/simulados.
- `test_m166`: ajustada só a frase do cabeçalho do sumário.
- Núcleo: 333 passaram e 1 pulado.
- Produto: as mesmas 25 falhas antigas (lista idêntica à linha de base).
- Medição antes/depois com o código de 3.2.5, 3.2.6 e 3.2.7 sobre os mesmos documentos reais (estudo simulado só para
  contar cobertura). Sem modelo real neste ambiente.

## M16.6 (04/12/2026) — Estudo de documento: leitura integral, fichas conferidas e retenção

Evidência: exportação "Resumo de O Capital" (3.2.5). Um turno lê ~2% de um livro (13 chamadas, ~50–60 de ≥ 2.758
trechos), o sumário mostrava só as 60 primeiras seções e, na resposta seguinte, só os ids lidos sobreviviam.
Diagnóstico, arquitetura, custos e rejeitados: `ARCHITECTURE_REVIEW.md` §28. Versão **3.2.6**; contrato da API **17**
(`/api/documentos/{id}/estudo`, `documents[].estudo`).

### Próxima tarefa (retomada) — PC de referência, modelo real
1. Atualize, **feche o Campanário** e rode `brainlab\M166_ESTUDO.bat --estudar capital` (Ollama aberto). Demora
   (estimativa 1,5–4 h; retomável: pode interromper e rodar de novo). Envie `docs\validacao\m166_estudo_*.jsonl`
   (tempo por parte, itens, conferidos, descartados, falhas).
2. Depois: `brainlab\M166_ESTUDO.bat --modelo --atualizacao capital` e envie os `m166_*.jsonl`. Avaliação humana com
   o livro aberto, pelo campo `observar` de cada cenário. Comparar com a exportação da 3.2.5 (cenário 1).
3. Se muitas fichas vierem "a conferir" ou com conhecimento prévio, a próxima frente é o PROMPT do fichamento ou o
   raciocínio do estudo (medio), não a arquitetura. Se o agente não usar as fichas, é a descrição das ferramentas.

### O que foi feito
- `conhecimento/estudo.py`: unidades (≤ 6 mil caracteres, por parte), ficha por unidade (uma chamada), conferência
  item a item, agregação determinística (sumário com assuntos, fichas, índice de conceitos), invalidação.
- Ferramentas: `listar_documentos` (documento inteiro; `secao` = fichas; `conceito` = índice), `estudar_documento`.
- Serviço: estudo em segundo plano revezando a GPU (`gpu_lock`), retomável e cancelável; reprocessar/apagar
  desatualiza. Rotas e Biblioteca › Estudar documento. Prompt do agente: +1 frase.
- Conferência: `citacoes_sem_sustentacao(..., mesma_lingua_garantida)` para as fichas (escritas na língua do texto).
- Roteiro `brainlab/viability/m166_estudo.py` + `m166_casos.json` + `brainlab/M166_ESTUDO.bat` (exercitado com modelo
  roteirizado neste ambiente; os registros desse ensaio foram apagados).

### Testes
- `brainlab/tests/test_m166.py` (9, determinísticos/simulados); `test_m164` (esquema aceita o novo parâmetro).
- Núcleo: 325 passed, 1 skipped. Produto: 1410 passed, 25 failed (as mesmas 25 falhas antigas).
- **Não executado:** modelo real, GPU, PDF de O Capital. Nenhum nível do catálogo subiu (nova competência
  `conhecimento.estudo` entra no nível 3 = integrada com testes determinísticos).

## M16.5 (04/12/2026) — Fidelidade do raciocínio sobre documentos e coordenação do grupo

Evidência: exportação "Resumo do livro" (O Capital, `d9`, 3.2.4): um pedido gerou seis falas encadeadas, com
definição apoiada no sumário, citações literais inventadas sem aviso e erro repetido de um agente para o outro.
Diagnóstico, mudanças, medição e rejeitados: `ARCHITECTURE_REVIEW.md` §27. Versão **3.2.5**; contrato da API
inalterado (`meta.vez` é campo novo e opcional).

### Próxima tarefa (retomada) — uso normal no PC de referência
1. Atualize e repita, em conversa nova com Morgana e Todd, um pedido sobre um documento longo (ex.: "faça um resumo
   desse livro" e, depois, "explique a diferença entre fundo de consumo e fundo de acumulação"). Observe: quantas falas
   por pedido, se o que vem de fora do texto aparece dito como tal, se os elos de uma explicação causal dizem de onde
   vêm e se os avisos "citação literal não encontrada" aparecem quando há aspas inventadas.
2. Se as falas extras continuarem abrindo temas, exporte a conversa: `meta.vez` agora mostra o foco que a coordenação
   deu a cada fala (decide se o problema é o coordenador ou o agente).
3. Pendências da M16.4 continuam valendo (reprocessar documentos; quadros do Combatente/Ocultista no PDF).

### Matriz de validação (o que foi verificado e como)
| Cenário | Verificado nesta sessão | Como | Falta |
|---|---|---|---|
| 1 Localização | sim (M16.4) | determinístico (busca, top-6) | modelo real |
| 2 Interpretação | não | — | modelo real (não há verificação semântica no sistema) |
| 3 Diferenciação | instrução entregue | simulado (texto do prompt) | modelo real |
| 4 Relacionamento | instrução entregue | simulado | modelo real |
| 5 Causalidade | instrução entregue; elo sem trecho não é detectado | simulado | modelo real |
| 6 Ausência | sim (M16.4) | instrução + registro | modelo real |
| 7 Contradição | parcial | citação literal e frase × trecho (determinístico) | modelo real |
| 8 Conhecimento externo | instrução entregue; aspas de documento conferidas | determinístico + simulado | modelo real |
| 9 Consistência | instrução entregue | simulado | modelo real em várias falas |
| 10 Coordenação | última fala avisada e `meta.vez` gravado | simulado (rodada com FakeOllama) | modelo real (regra do coordenador) |

### Testes
- `brainlab/tests/test_m165.py` (7, determinísticos/simulados). Núcleo: 316 passed, 1 skipped. Produto: 1410 passed, 25 failed (as mesmas 25 falhas antigas).
- **Não executado:** modelo real, GPU, PDF de O Capital (os ids do caso foram interpretados pela exportação).

## M16.4 (04/12/2026) — Compreensão documental: estrutura, fragmentação, posição e citações

Evidência: "Ficha Paranormal 30% NEX" e "Feedback sobre Elemento do Frio" (já na 3.2.3), o TXT do livro, a ficha
C.R.I.S. de referência e o DOCX do romance (usados só localmente). Decisões, diagnóstico e medição:
`ARCHITECTURE_REVIEW.md` §26. Versão **3.2.4**; contrato da API inalterado (`listar_documentos` ganhou parâmetros
opcionais; `meta.sem_sustentacao[].sugestao` é opcional).

### Próxima tarefa (retomada) — confirmar no PC de referência, sem novas competências
1. Atualize, feche o Campanário e rode `brainlab\M163_CONHECIMENTO.bat --reprocessar todos --modelo` (Ollama aberto).
   **O reprocessamento é obrigatório**: a regressão da 3.2.3 (trechos de uma palavra no topo da busca) só sai dos
   documentos reprocessados.
2. No diagnóstico (`docs\validacao\m163_*.jsonl`), confira se o PDF original tem os quadros de PV/PE/SAN do
   **Combatente** e do **Ocultista** (no TXT fornecido eles não existem). Se não tiver, a próxima frente é extração
   (Docling/OCR dos quadros), não prompt.
3. Uso normal: ficha de Especialista NEX 10% comparada com a C.R.I.S. (PV 21, PE 8, SAN 20, Defesa 13, PE/turno 2).

### O que foi feito
- **Diagnóstico** (9 problemas, classificados em estrutura/modelo/configuração; §26.1). Regressão da 3.2.3 encontrada
  e reproduzida (7/11 consultas com o trecho certo no top-6, contra 10/11 sem seções).
- **Store:** título sozinho abre o trecho do corpo; seção minúscula junta-se ao bloco anterior; sobreposição em palavra
  inteira; seção anterior no índice; índice `chunks(doc_id, seq)`.
- **Ingestão TXT:** títulos por tipografia (`leitura_txt = 1`).
- **Ferramentas:** cabeçalho "(antes: …)"; `listar_documentos(documento_id, secao)`; `trecho_id` "c127".
- **Citações:** sugestão do trecho lido certo; ids sem prefixo ignorados; vocabulário inclui trechos lidos; revisão sem
  relatório à pessoa; registro "confira antes de concluir que é falso"; registro imitado sai sem apagar a resposta.
- **Instruções gerais:** parte do documento, estados epistêmicos, delegação e correções da pessoa.

### Testes
- `brainlab/tests/test_m164.py` (11, determinísticos/simulados). Ajustes: `test_m163` (blocos de tamanho normal
  continuam separados; os minúsculos se juntam) e `test_m1631` (texto do registro).
- Suítes: núcleo 309 passed, 1 skipped; produto 1410 passed, 25 failed (as mesmas 25 falhas antigas).
- Comparação com os arquivos reais (sem modelo): §26.3. **Não executado:** modelo real, GPU, PDF original.

### Limites
- Valores ausentes do texto (Combatente/Ocultista) não podem ser recuperados; o modelo pode continuar transferindo o
  valor de outra parte, agora com a parte visível no cabeçalho e a instrução de não transferir.
- Conferência de citações lexical/numérica; coordenação do grupo (falas extras perguntando de novo) não alterada.

## M16.3.1 (04/12/2026) — Confiabilidade do conhecimento central

Evidência: conversa exportada "Ficha Ocultista 20% NEX". Decisões e causas: `ARCHITECTURE_REVIEW.md` §25. Versão
**3.2.3**; contrato da API inalterado (só campos novos opcionais no `meta`: `sem_sustentacao`, `tokens_por_chamada`,
`contexto_max`).

### Próxima tarefa (retomada) — confirmar no PC de referência, sem novas competências
1. Atualize e feche o Campanário. Rode `brainlab\M163_CONHECIMENTO.bat --reprocessar todos --modelo` (Ollama
   aberto; ~10–20 min na GPU; casos numa **cópia** dos dados). O reprocessamento é necessário: os trechos antigos não
   têm caminho de seção (`leitura_pdf` < 3) e o diagnóstico aponta quais.
2. Confira nos `docs\validacao\m163_*.jsonl`: `secao` das sondas (capítulo da classe certa), `sem_sustentacao` e
   `revisao_citacoes` dos casos `ficha_nex`/`tabela_classes`, e `tokens_por_chamada` (maior chamada vs `contexto_max`).
3. Se o uso normal ainda mostrar regra de outra classe com aviso de sustentação ausente, o próximo passo é na
   extração (títulos que o critério de fonte não pegou), não no prompt.

### O que foi feito
- **Diagnóstico** (comprovado no código e na exportação): PDF sem Docling não tinha seção; a verificação de
  proveniência só conferia se o id fora lido; "131 mil tokens lidos" = soma das 8 chamadas (~16,4 mil cada, abaixo de
  32.768); `/app` sem `Cache-Control` (versão da interface na conversa: indeterminada).
- **Extração por seção** (`ingest`): pilha de títulos por tamanho de fonte (pdfplumber) e por nível (Docling);
  `leitura_pdf = 3`.
- **Sustentação das citações** (`agent.citacoes_sem_sustentacao`, `Toolbox.texto_trecho`) dentro da revisão única
  existente (`mensagem_de_revisao`); resto em `meta.sem_sustentacao` → aviso na interface, registro na exportação e
  `registro_de_fontes` (contestação).
- **Tokens por chamada** no `meta` e no rodapé; `/app` com `no-cache`.
- Roteiro `m163_conhecimento.py`: recomenda reprocessar PDFs com `leitura_pdf` < 3 e grava os campos novos.

### Testes
- Determinísticos/simulados: `brainlab/tests/test_m1631.py` (7) e `tests/test_m1631_produto.py` (1).
  `test_m163` ajustado só no número da versão da leitura (`>= 2`).
- Suítes: núcleo 298 passed, 1 skipped; produto 1410 passed, 25 failed (as mesmas 25 falhas antigas, idênticas à base).
- **Não executado:** modelo real, PDF do livro, GPU (indisponíveis nesta sessão).

### Limites
- Conferência lexical/numérica, não semântica: um valor presente no trecho, mas de outra linha, não é detectado;
  paráfrase com poucas palavras em comum pode gerar um aviso indevido (uma revisão, nunca bloqueio).
- Títulos sem diferença de tamanho de fonte (só negrito) não viram seção no pdfplumber.
- P1 (agente pedindo dados já dados): sem evidência de versão; nada alterado além do que já existia na 3.2.2.

## M16.3 (04/12/2026) — Consolidação do funcionamento fundamental: conhecimento local e conversa básica

Método novo (pedido da pessoa): sem novas competências; investigar causas antes de implementar; escopo reduzido.
Decisões e causas: `ARCHITECTURE_REVIEW.md` §24. Versão **3.2.2**; contrato da API inalterado (nenhuma rota nova).

**Base do repositório:** a branch da sessão estava na `main` ("bigulin", estado da sessão 11 + vozes Piper); a M16.2
estava só em `claude/focused-ride-cac98g`. A M16.3 parte da M16.2, com as vozes da `main` incorporadas (merge
`-s ours`: a árvore da M16.2 prevalece; nada da `main` além das vozes se perdeu, pois ela era um estado anterior).

### Próxima tarefa (retomada) — confirmar no PC de referência, sem novas competências
1. Atualize e feche o Campanário. Rode `brainlab\M163_CONHECIMENTO.bat` (só leitura): ele diz se o Docling está
   instalado, o extrator e o tamanho dos trechos de cada documento, se a ordem do texto guardado difere da leitura
   por colunas e o que a busca devolve para as sondas do livro.
2. Se recomendar, rode `brainlab\M163_CONHECIMENTO.bat --reprocessar todos --modelo` (Ollama aberto; ~10–20 min na
   GPU). Os casos rodam numa **cópia** dos dados.
3. Envie os `docs\validacao\m163_*.jsonl` e, se algo falhar no uso normal, a conversa exportada (agora com autor e
   registro das ferramentas). A próxima decisão depende desses números: escreva os valores `esperado` das sondas a
   partir do livro, se quiser que a recuperação passe a ser pontuada.
4. Só depois: fontes fora de `[dN:cM]`, frase citada que não está no trecho lido, quadros laterais (se o diagnóstico
   mostrar que faltam), atrasos de resposta (fila de segundo plano).

### O que foi feito
- **Investigação** das cinco conversas exportadas e do fluxo documento → extração → trechos → índice → busca →
  contexto → resposta, comparado com o da internet. Causas comprovadas, hipóteses e rejeições em §24.1–24.2.
- **Conhecimento local:**
  - PDF sem Docling (caminho padrão do produto) lia duas colunas misturadas na mesma linha → leitura por colunas
    (`ingest._texto_por_colunas`, geometria), `stats.leitura_pdf = 2`;
  - trechos de um parágrafo (Docling) → parágrafos da mesma página/seção juntos até 1.200 caracteres
    (`store._juntar_blocos`);
  - cache recarregado de passos cortados em 4.000 caracteres devolvia meia leitura → resultado gravado inteiro,
    cache só com resultados completos;
  - reimportar não refazia a extração (hash igual) → `reprocess_document` a partir do original guardado.
- **Conversa básica:** vez anotada na última mensagem quando ela é de outro agente (`nota_de_vez`); fala vazia fora
  do histórico do grupo; pessoa nunca ignorada duas vezes seguidas (`pessoa_sem_resposta`).
- **Evidência de uso real:** exportação com autor, estado das falas sem texto e registro de ferramentas/ids/arquivos.
  A hipótese da M16.2 sobre "versão anterior à sessão 14" vinha do defeito da exportação e foi invalidada.
- **Roteiro curto** para o PC de referência: `brainlab\M163_CONHECIMENTO.bat` + `viability/m163_conhecimento.py` +
  `viability/m163_casos.json` (8 casos fixos, sondas de recuperação, VRAM via `/api/ps`).
- **Prompt:** nenhuma instrução nova.

### Validação (separada por tipo)
- Determinística: `brainlab/tests/test_m163.py`, 7 testes. Núcleo **291 passaram**, 1 pulado (eram 284). Produto:
  **25 falhas, idênticas às da linha de base** (mesmos testes no commit 81f8052, conferido num worktree), 1.409
  passaram. Ambiente: Linux, Python 3.13.
- Simulada: o roteiro rodou de ponta a ponta com o Ollama falso (diagnóstico detectou a leitura antiga com
  semelhança 0,586; reprocessamento corrigiu; casos gravaram o registro). Não prova competência.
- **Modelo real: não executado** (sem GPU, sem o PDF do livro e sem internet neste ambiente). Nenhuma melhora de
  resposta final foi medida.

## Macrossessão 16.2 (03/12/2026) — Consolidação cognitiva e confiabilidade do conhecimento

Decisões e causas: `ARCHITECTURE_REVIEW.md` §23. Diretriz: `CLAUDE.md` › "Confiabilidade do conhecimento".
Registro das execuções com modelo real: `docs/validacao/m162_modelo_real.jsonl`. Versão: **3.2.1**; contrato da
API **16** (inalterado: nenhuma rota ou campo da interface mudou).

**Encerrada a pedido da pessoa** (sem novas rodadas). Retrospectiva das sessões 9–16.2 e recomendação de método:
`docs/RETROSPECTIVA_S9_M16_2.md`. A Cognição **não** está concluída; a M16.3 **não** foi iniciada.

### Próxima tarefa da M16.2 (substituída pela M16.3 acima)
Antes de qualquer desenvolvimento, a pessoa decide sobre a recomendação da retrospectiva (§15: congelar
capacidades, conjunto fixo de casos reais executado no PC de referência, medir extração e hardware primeiro).
**Confirmar no Windows com o PDF original e o gpt-oss:20b na GPU** (a validação desta sessão foi em CPU, com o
livro em TXT e janela de 16k):
1. Pedido explícito: "criar ficha de ocultista 20% de NEX no sistema ordem paranormal". Confira PV/PE/SAN e
   poderes com o livro. Observe quantas consultas faz e se aparecem as notas "nenhum trecho novo" / "progresso".
2. Pedido original ("20% de morte"): o modelo deve dizer a interpretação ou perguntar, não buscar sinônimos.
3. Contestação: "você inventou isso" → deve reconsultar, diagnosticar e corrigir (o registro do sistema mostra o
   que foi lido).
4. "Leia a página 319" → com o PDF a numeração impressa (PageLabels) aparece na leitura.
Depois: pendências M16.3 no ROADMAP (vocabulário de compreensão, extração de quadros laterais, fontes fora de
`[dN:cM]`, A/B de esquemas seletivos).

### O que foi feito
- **Investigação** da conversa exportada "Ficha Ocultista 20% Morte": causas comprovadas, prováveis, do modelo e
  hipóteses em §23.1. Provável: a pessoa usava uma versão anterior à sessão 14 (mensagens com autor "Campanário").
- **Núcleo:**
  - proveniência no histórico (`service.registro_de_fontes`): o modelo vê o que foi lido e o que foi citado sem
    leitura; `toolbox.seen` sobrevive ao reinício;
  - citação sem leitura volta uma vez ao modelo (`agent.citacoes_sem_leitura`, `revisao_citacoes`);
  - recuperação de falha de ferramenta (`agent.RECUPERACAO`), só para o modelo; aviso de formato e de resposta
    vazia sem convite a desistir ou inventar; resposta degenerada ("{}") tratada como vazia;
  - argumentos inventados são ignorados com aviso; resultados reaproveitados do cache contam como lidos;
  - `_fit` reserva os tokens dos esquemas de ferramentas (evita estouro da janela);
  - **convergência** (`agent.nota_de_convergencia`): resultado sem trecho novo é sinalizado e, a cada 6 consultas,
    o modelo vê o progresso e é orientado a reformular, concluir com o que tem ou marcar pendência. Sem limite novo:
    o limite de etapas segue sendo a única proteção;
  - documentos: títulos de tabela não dizem o conteúdo; documento sem paginação responde isso; página inexistente
    informa o total; numeração impressa do PDF (PageLabels) é informada;
  - memória: lembranças parecidas registradas depois apontam para a anterior (atualização ou conflito);
  - prompt: autoridade do documento, contestação em etapas, Reconhecimento atende tarefas primeiro, bloco de
    Cognição compactado.
- **Esquemas seletivos de ferramentas:** avaliados e adiados (§23.2 item 9). Medido: 25 esquemas = ~3,8 mil
  tokens (~1,9 mil das cognitivas); carregar sob demanda custa uma etapa e quebra o reaproveitamento do prefixo.
- **Testes:** `brainlab/tests/test_m162.py` (14 determinísticos/simulados); núcleo 280 passaram; produto 25 falhas
  = as mesmas da linha de base, nenhuma nova.

### Execuções com modelo real (CPU, 4 núcleos, gpt-oss-20b MXFP4 via llama.cpp, janela 16k, livro em TXT)
| Rodada | Código | Resultado |
|---|---|---|
| 1 | inicial | 1 busca; chamada mal formada chegou vazia e o aviso antigo levou a uma ficha inventada → corrigido |
| 2 | + resposta vazia | 6 consultas reais (inclui página 319 e busca literal), estouro da janela → corrigido (`_fit`) |
| 3 | + contexto | 11 consultas em ~1,5 h sem convergir (sinônimos de "morte"); cortado pelo limite de 2 h → convergência |
| 4 | 3.2.1 final, pedido explícito (NEX) | 1 chamada própria (~18 min): busca pertinente "ocultista pontos de vida"; interrompida no encerramento da M16.2, sem resposta. Convergência **não observada** |

**A regressão não está resolvida:** nenhuma execução produziu uma ficha correta com modelo real. As correções
eliminam a invenção por falha técnica e o estouro de contexto; a compreensão ("20% de morte") e a convergência
dependem do modelo e precisam ser confirmadas na GPU.

## Macrossessão 16.1 (03/12/2026) — Cérebro de Cognição

Decisões: `ARCHITECTURE_REVIEW.md` §22. Arquitetura, pesquisa e matriz: `docs/ARQUITETURA_COGNITIVA.md`.
Catálogo vivo: `docs/COMPETENCIAS_COGNITIVAS.json`. Diretrizes: `CLAUDE.md` › "Roteiro em macrossessões e
Cognição" e "Eficiência de trabalho". Versão: **3.2.0**; contrato da API **16**.

### Próxima tarefa da M16.1 (substituída pela M16.2 acima)
**Validar a Cognição no uso normal (Windows, gpt-oss:20b na GPU).** Abra pelo START.bat (contrato 16) e use em
conversas reais, sem bateria de benchmark:
1. **Esforço:** uma pergunta simples ("quanto é 15% de 240?") deve continuar rápida, sem "aprofundar". Um problema
   difícil com "pense com cuidado" pode aprofundar (o balão mostra a atividade).
2. **Projeto:** "quero que vocês acompanhem meu projeto X" → em Tarefas › Projetos ele aparece com os itens. Numa
   conversa vinculada, o agente sabe em que pé está.
3. **Plano:** "organize em etapas…" → fica *Sugerido*. Aprove em Tarefas › Planos e use "Criar tarefas"; ao concluir
   as tarefas, o progresso do plano acompanha.
4. **Decisão:** compare 3 opções com números → a ferramenta mostra ranking, dominadas e sensibilidade, sem inventar
   valores.
5. **Investigação:** com 🌐 ligado, "investigue a fundo…" → hipóteses e evidências com fonte e data, e a avaliação
   aponta quando duas fontes repetem a mesma origem.
6. **Revisão da memória:** Configurações › Cognição → confira duplicatas e falhas recentes.

Registre o que falhar com as mensagens reais (balão "atividade"). Corrija só descrições de ferramentas e
instruções, nunca com regra por frase. Depois: pendências M16.2 no ROADMAP.

### O que foi feito
- **Checkpoint inicial** c52ed19 (tags são recusadas pelo proxy).
- **Núcleo** (7e08364):
  - `cognicao.py`: projetos com itens versionados, relações com proveniência (caminho, cronologia, conflitos),
    planos hierárquicos (só a pessoa aprova; estado vindo das tarefas) e investigações (independência das fontes);
  - `metacognicao.py`: decisão multicritério com intervalo para valor ausente, consolidação que só arquiva,
    diagnóstico por categoria e autoconhecimento lido do sistema;
  - memória com tipo `experiencia`, `dados`, `valido_ate`, `projeto` e correção tipada;
  - busca por modo (híbrido, literal, conceito);
  - ingestão de HTML, EPUB e JSON;
  - `aprofundar` estende o laço (`passos_extras`) e restaura o raciocínio em `finally`;
  - rotinas ganharam as ações `consolidacao` e `planos`;
  - apagar um documento apaga as relações `doc:N`.
- **API 16:** `/api/cognicao`, `/api/cognicao/consolidar`, `/api/planos`, `/api/projetos`, `/api/investigacoes`.
- **Interface:**
  - Configurações › Cognição;
  - Tarefas › Planos, Projetos e Investigações;
  - capturas em `docs/capturas/m16_*.png`.

### Validação (separada por tipo)
- **Determinística:** `brainlab/tests/test_cognicao.py`, 13 testes. Núcleo **272 passed**. Produto: só as **25
  falhas antigas** (nenhuma nova).
- **Simulada** (Ollama falso, só o fluxo): `aprofundar` dentro de um turno real do serviço restaura o raciocínio e
  marca `meta.aprofundado`. Isso não prova escolha do modelo.
- **Navegador** (Playwright, Ollama falso):
  - aprovar → "Aprovado";
  - "Criar tarefas" → 4 tarefas, com as etapas marcadas "tarefa";
  - folha do projeto com o resumo;
  - Cognição com 19 competências;
  - "Aplicar revisão" → "nada a revisar";
  - celular sem estouro horizontal;
  - 0 erros de console.
- **Modelo real:** gpt-oss-20b (GGUF MXFP4, llama.cpp, **CPU**, raciocínio baixo, semente 7). Foram reexecutados
  os pedidos EXATOS do núcleo, só a primeira etapa (escolha da ferramenta). Registros em
  `docs/validacao/m16_modelo_real.jsonl`. Duas rodadas: v1 = instruções iniciais; v2 = instruções reforçadas
  (commit "instrucoes cognitivas mais diretas").

  | Caso | v1 | v2 | Esperado |
  |---|---|---|---|
  | Pergunta simples (15% de 240) | resposta direta ✔ | resposta direta ✔ | nenhuma ferramenta nova |
  | Problema difícil + "pense com cuidado" | `executar_codigo` | `executar_codigo` | aprofundar *ou* cálculo — razoável, mas não aprofundou |
  | Comparar 3 notebooks com números | texto | texto | `decidir` ✘ |
  | Investigar conta de luz "nas próximas semanas" | texto + perguntas | **`investigacao` abrir** ✔ | `investigacao` |
  | Acompanhar romance (perfil novo) | pergunta o tratamento | pergunta o tratamento | `projetos` (o Reconhecimento teve prioridade) |
  | Plano de mudança em etapas | plano em texto | plano em texto | `planos` ✘ |
  | "Agora prefiro reuniões à tarde" com [m1] | `lembrar` | `lembrar` | `corrigir_memoria` (o `lembrar` avisa a memória parecida; a 2ª etapa não foi medida) |

  **Conclusão honesta:**
  - as estruturas funcionam quando chamadas;
  - o gpt-oss:20b no raciocínio baixo raramente as escolhe sozinho: 1 adoção nova em 5 casos aplicáveis na v2,
    0 na v1;
  - não houve uso indevido na pergunta simples.

  Por isso nenhuma competência nova subiu para o nível 4. A medição na GPU com raciocínio médio, no uso normal, é
  a próxima tarefa.
  Correção derivada do teste real: o projeto inventado pelo modelo não impede mais abrir uma investigação ou um
  plano.
- **Não executado:** Windows, GPU, internet real (proxy), uso prolongado.

## Sessão 15 (03/12/2026) — convivência, Reconhecimento contínuo, atualidade verificável, rotinas e ambiente reorganizado

Decisões, causas e limites: `ARCHITECTURE_REVIEW.md` §21. Diretrizes: `CLAUDE.md` › "Convivência, atualidade e
rotinas". Versão do produto: **3.1.0** (`VERSAO.json` = topo do `CHANGELOG.json`).

### Próxima tarefa (retomada)
**Validar a sessão 15 no uso normal (Windows, gpt-oss:20b), antes de qualquer função nova.**
1. Feche as janelas antigas e abra pelo START.bat (contrato da API 15).
2. Cenários:
   - **Grupo sem botão:** pergunta de fato ("quanto é 15% de 240?") deve ter uma resposta só; tema de opinião pode
     ter réplica de outro agente sem você apertar nada;
   - **Bom dia:** diga "bom dia" entre 05:00 e 11:00 → a rotina roda uma vez e os agentes apresentam; repita e ela não
     roda de novo. Cole um e-mail que comece com "Bom dia" → não deve acionar;
   - **Internet por rotina:** em Rotinas › Bom dia, ligue "Internet para esta rotina" e execute; clima e notícias
     devem vir com fonte e data (não validado aqui: o proxy bloqueou os hosts). Desligue e confira o passo "não autorizado";
   - **Notícias na conversa:** com 🌐 ligado, "quais as notícias de hoje?" → itens datados de hoje, anteriores separados;
   - **Tarefas:** peça a um agente para criar e depois "concluir" uma tarefa → ela fica "em revisão" até você confirmar;
   - **Sobre você / Reconhecimento:** o que foi dito aparece como declarado; inferências marcadas;
   - **Migração:** Tarefas mostra o banner se houver notas/tarefas antigas; as notas vão para Conhecimento.
3. Depois: pendências da sessão 15 no ROADMAP (Arquivos/Emergência nativos, agendador fora do app, celular), STT com
   Silero VAD, memórias "não confirmada", motor legado do celular.

### O que foi feito
- **B — conversa coletiva** (f50b9d5): sem botão "Deixar conversarem"; `coletivo.situacao` com "já respondida",
  quem falou e o quê; a última fala encerra a rodada sem chamada extra; cache compartilhado de ferramentas (30 min)
  e `resultados_recentes`; iniciativa por nível.
- **C — Reconhecimento e tempo** (66319b0): `tempo.py` + `Settings.fuso`; memória com `natureza`
  (declarada/inferida), `topico`, tipo `pendencia`; `reconhecimento_block`; `/api/sobre` e página "Sobre você";
  chip do perfil com o tratamento.
- **D — atualidade** (e61d404): `atualidades.py` (Google News RSS + ddgs.news, hoje no fuso, anteriores e sem data
  separados, agrupamento do mesmo fato), clima Open-Meteo, ferramentas `buscar_noticias`/`consultar_clima`, cache
  de páginas 2 h com aviso de idade; ajustes de fuso, feeds e local.
- **E/F — rotinas, tarefas, sistema e navegação** (8d78054): `rotinas.py` (gatilhos, condições, ações, agentes,
  internet por rotina, histórico, agendador local; "Bom dia" semeado e editável), `tarefas.py` (revisão humana),
  `sistema.py` (Central do Sistema real), rotas `/api/rotinas*`, `/api/tarefas*`, `/api/atividade`, `/api/sistema`,
  `/api/produto/novidades`, `/api/produto/migracao`; interface `js/atividades.js`; trilho Ambiente/Atividades/Sistema;
  Agentes como página; Conversa nova limpa; Notas/Calculadoras fora da navegação.
- **H — validação e documentos:** agrupamento de falas seguidas do mesmo agente; CLAUDE.md (inclui a obrigação do
  CHANGELOG/VERSAO), ARCHITECTURE_REVIEW §21, ROADMAP, interface, CHANGELOG.

### Validação (o que foi executado de verdade)
- **Determinístico:** núcleo 259/259; produto 1409 passaram e 25 falharam (as mesmas 25 antigas, nenhuma nova);
  novos: `test_coletivo`, `test_sessao15` (11), `test_rotinas` (13), `test_sessao15_produto` (4).
- **Simulado (FakeOllama, não prova inteligência):** navegador Chromium no servidor simulado: trilho com 10 itens,
  Conversa nova sem sugestões/telemetria, Tarefas (criar, concluir, grupos, folha), Rotinas (editor, executar →
  status "parcial" porque clima e notícias não tinham internet autorizada; passos registrados), Novidades 3.1.0,
  Central do Sistema com valores reais da máquina e GPU "indisponível (nvidia-smi não encontrado)", Agentes, Arquivos,
  Navegação, celular 390 px; zero erros de console.
- **Modelo real (gpt-oss-20b GGUF, llama.cpp, CPU):** pedidos EXATOS capturados do núcleo, 2 sementes cada, raciocínio baixo (como o coordenador). **Coordenador após fato respondido** ("15% de 240"): 2/2 encerraram (um devolveu `"Pessoa"`, outro a string `"null"`; ambos não casam com nenhum agente e o código encerra a rodada — efeito correto, formato ruidoso). **Coordenador após opinião** (morar perto × longe): 2/2 chamaram Todd com foco novo (custo-benefício), sem repetir. **Detecção do Bom dia:** "Bom dia! Dormi mal…" acionou 2/2; e-mail citado "Bom dia a todos…" 0/2; pergunta sobre a origem da expressão 0/2. Amostra pequena (10 chamadas): indica o comportamento, não o mede. Saídas brutas: `docs/validacao/sessao15_modelo_real.jsonl`.
- **Não executado:** notícias e clima reais (proxy 403 para Google News, DuckDuckGo e Open-Meteo); voz; Windows.

## Sessão 14 (03/12/2026) — separação definitiva entre sistema e agentes (conversa neutra revogada)

Decisão, causas e validação: `ARCHITECTURE_REVIEW.md` §20. Diretrizes: `CLAUDE.md` › "Sistema sem conversa neutra".
**A decisão anterior de permitir conversação neutra (sessões 12–13) foi substituída**: sem agentes existe um
ambiente funcional, mas não existe um interlocutor conversacional.

### Próxima tarefa (sessão 14 — substituída pela da sessão 15 acima)
**Validar a sessão 14 no uso normal (Windows, gpt-oss:20b), antes de qualquer função nova.**
1. Feche as janelas antigas e abra pelo START.bat (contrato da API 14; uma versão antiga aberta é recusada).
2. Cenários:
   - **A, Campanário vazio:** Ajustes › Agentes, remova ou desabilite só se quiser testar; o estado vazio e a
     criação rápida devem aparecer;
   - **B, conversa nova:** todos os agentes vêm marcados;
   - **C, só Todd:** "quanto é 25% de 80?";
   - **D, interpretação coletiva:** um tema com opinião;
   - **E, remover todos:** campo bloqueado e aviso do sistema;
   - **F, Reconhecimento:** botão ✶ no histórico; dizer como quer ser chamado(a) e conferir em Ajustes › Pessoas e
     perfis.
3. Medir com o modelo real:
   - a distinção explícita entre opinião própria e fato (fraca no teste: o agente falou "o que achamos" pelo grupo);
   - o uso de ferramenta em cálculos não triviais;
   - a qualidade do coordenador no Reconhecimento em grupo.
4. Depois:
   - itens pendentes da sessão 13 (memórias "não confirmada", STT com Silero VAD);
   - migrar o motor legado do celular (`chat/`), que ainda responde pelo registro de agentes próprio.

### O que foi feito
- **Núcleo** (759d96d):
  - `SemInterlocutor` → 409 com `codigo` antes de gravar ou gerar; evento SSE `sistema`; `_turno` exige agente;
  - `personas.habilitado`; `preencher_padrao` (todos os habilitados); `/api/interlocutor`;
  - prompt de agente (o Campanário é o sistema); guia com fato, inferência, hipótese, opinião e incerteza;
  - `usuarios.tratamento` e `registrar_tratamento`;
  - Reconhecimento (`conversations.modo`);
  - mensagens antigas `campanario` como "registro antigo".
- **Interface** (c29dc88):
  - estado vazio com criação rápida; seletor de integrantes na conversa nova;
  - campo, microfone e voz bloqueados, com a ação certa;
  - avisos `.sys-notice`; bolha só para agente;
  - Reconhecimento no histórico, no perfil e nas boas-vindas;
  - voz sem fallback do Campanário; Ouvir com a voz do agente;
  - Ajustes: habilitado e tratamento; API 14.
- **Reconhecimento em grupo:** recém-aberto, não fica mudo (abre quem tem mais iniciativa só nesse modo).
- **Dados preservados:** nenhuma conversa, memória, agente ou configuração é apagada. Ponto de restauração local:
  tag `checkpoint-s13-estavel` (3920955).

### Testes
- **Núcleo:** 232 passaram.
- **Produto:** 1405 passaram, com as mesmas 25 falhas antigas e nenhuma nova.
- **Interface no Chromium com modelo simulado:** 13 cenários, sem erros de console
  (`brainlab/viability/sessao14/`).
- **Modelo real (CPU, primeiro passo do laço, seeds 7 e 11):**
  - quem falou foi sempre o agente;
  - a abertura do Reconhecimento pergunta o tratamento;
  - "Pode me chamar de Lu" leva a `registrar_tratamento` 2/2;
  - 25% de 80 = 20, sem ferramenta;
  - Plutão: o fato está correto 2/2, com um erro secundário numa seed.
  - Detalhes em §20.4.

## Sessão 13 (03/12/2026) — correção urgente das regressões da sessão 12 e investigação de recusas

Decisões e causas: `ARCHITECTURE_REVIEW.md` §18 (regressões) e §19 (recusas). Princípios novos em `CLAUDE.md`
("Composição × endereçamento", contrato versionado, memória não confirmada).

### Próxima tarefa (retomada)
**Validar a sessão 13 no uso normal (Windows, gpt-oss:20b), antes de qualquer função nova.**
1. **Antes de abrir:** feche todas as janelas antigas do Campanário. Se uma versão antiga continuar aberta, o
   START.bat agora avisa e não abre o navegador nela.
2. **Fluxo do pedido:**
   - conversa neutra (0 agentes);
   - adicionar Morgana e Todd pelo botão "Integrantes";
   - mensagens seguidas: nem todos respondem; chamada pelo nome e por @;
   - "só ele responde";
   - silenciar, remover, reiniciar o app, voltar ao neutro, agente novo, voz em grupo.
3. **Medir a qualidade das decisões do coordenador com o modelo real:** quem fala, falas vazias, discordância,
   retomada de assunto, sem laços.
4. **Memória:** em Memória, revisar as memórias "não confirmada" (importadas e anteriores) e confirmar, corrigir ou
   apagar uma a uma.
5. **Depois:**
   - Etapa B da sessão 12 (STT em streaming com Silero VAD no servidor);
   - decidir se o adaptador de raciocínio da branch experimental (nível em vez de `think:false`, folga de tokens)
     entra no produto; recusas indevidas só voltam a ser tratadas se persistirem no uso normal (§19).

### O que foi feito
- **Correção urgente** (6ee90f7, branch `claude/focused-ride-cac98g`):
  - contrato `API_VERSION` com detecção de servidor antigo no lançador e na interface;
  - composição real no prompt: o Campanário não é agente, e sem integrantes são 0 agentes;
  - silenciado único não fala; menção é prioridade; `somente` explícito;
  - painel "Integrantes da conversa" e @menções, sem seletor por mensagem;
  - memória importada não confirmada fora do contexto automático, com botão Confirmar.
- **Investigação de recusas** (branch `experimental/contexto-recusas`, não integrada): origem nos pesos (canal
  `analysis`), reproduzida com o modelo real. O contexto interpretativo v1/v2 piorou a patrulha e foi descartado.
  Script e backup: `BACKUP_CAMPANARIO.bat` e `brainlab/viability/recusas/experimento.py` (na branch experimental).

### Testes
- **Núcleo:** 220 passaram (eram 212; mais 8 em `test_integrantes.py`).
- **Produto:** 1405 passaram, com as mesmas 25 falhas antigas e nenhuma nova (mais 3 em `test_iniciar_versao.py`).
- **Interface no Chromium** com modelo simulado: o fluxo completo de integrantes passou, todas as mutações HTTP
  retornaram 200 e não houve erros no console.
- **Modelo real (gpt-oss-20b em CPU, mesmos pedidos do núcleo):** "quantos agentes há?"
  - **neutra:** a9706dd errou 3/3 ("um agente: eu, o Campanário"); a versão nova acertou 3/3;
  - **grupo:** a9706dd acertou 1/3; a versão nova acertou 3/3 ("dois: Morgana e Todd");
  - detalhes em §18.3.

## Sessão 12 (03/12/2026) — comunicação, agentes como habitantes, conversa coletiva, pessoas e memória

Diretrizes permanentes: `CLAUDE.md` › "Sistema e agentes". Decisões e medições: `ARCHITECTURE_REVIEW.md` §17.

**Testes no marco:**
- núcleo: 212 passaram (eram 181);
- produto: 1402 passaram, com as mesmas 25 falhas antigas e nenhuma nova.

### Próxima tarefa (retomada)
**Etapa B · STT em streaming e chamada mais natural.**
- **Servidor:**
  - Silero VAD no servidor (o onnxruntime já vem com o faster-whisper; nada novo para instalar);
  - endpoint de fala em pedaços com transcrição parcial enquanto a pessoa fala;
  - fim de turno pela VAD neural, em vez de só silêncio por energia.
- **Interface:** trocar `ScriptProcessorNode` por AudioWorklet e mostrar o texto parcial no painel de voz.
- **Validar no uso normal (Windows, gpt-oss:20b):**
  - grupo com 2–3 agentes: quem responde a menções e pedidos, se há falas vazias, se a rodada para no ponto certo;
  - reflexões formadas, visíveis em Memória › autor "reflexão de X";
  - voz em grupo com alto-falante, verificando o filtro de eco;
  - START.bat numa máquina limpa: instalação automática de voz e GPU.
- **Depois:** aprovação de ações externas (a próxima tarefa da sessão 11, que segue pendente), celular com perfis
  e grupo.

### Etapas concluídas
- **A · Voz no Windows** (8624efb):
  - `fala.py` com instância única do faster-whisper e decodificador próprio (contorna PyAV `metadata_errors`);
  - DLLs CUDA registradas, GPU→CPU int8 automático, modelo automático com feixe 5 e prompt com os nomes;
  - `dependencias.py` chamado pelo START.bat (extras `voz` e `gpu`, vozes e modelo);
  - JSON em todo erro 500 e leitura robusta na interface; `instance.py` com trava correta.
  - **Real:** WER medido em CPU (tabela §17.1); large-v3-turbo + nomes 4,9% limpo e 4,5% com ruído.
- **C · Pessoas e escopos** (2ee6721):
  - perfis, sessão anônima, autoria das mensagens, dono, autor e origem das memórias; escopos por perfil e por
    agente; migração preservando dados;
  - causa da presunção de identidade corrigida (§17.2); 7 testes determinísticos.
- **D/E · Agentes e conversa coletiva** (738fd51):
  - identidade profunda, modo orgânico, memória relacional, reflexão com evidência;
  - participantes, coordenador (mesmo modelo, JSON), limites, discussão, `/continuar`, ferramentas reaproveitadas;
  - 14 testes, simulados e determinísticos.
- **G · Interface** (bdcf6ec):
  - barra de participantes com estados e direção ("falar só com X"); autor = agente;
  - criador rápido, detalhado ou em branco, com Experimentar;
  - Pessoas e perfis; seletor de perfil; Memória com dono, autor e origem;
  - voz própria em `voice25` (`/vozes`, `model`, `rate`).
  - Verificado no Chromium com modelo falso, sem erros de console.
- **F · Voz coletiva** (24cb153): fila sem sobreposição, voz por agente distinta na conversa, indicador de quem
  fala, abaixar o volume e só interromper com fala real, filtro de eco, palavra de ativação, voz silenciável.
  - **Real:** Piper com duas vozes distintas e ritmo; Piper → faster-whisper → filtro de eco reconheceu a própria
    voz e não marcou uma fala nova.

### Limites honestos
- Sem Ollama/GPU neste ambiente, o coordenador e a reflexão só foram testados com decisões roteirizadas
  (simulados). A qualidade das decisões com o gpt-oss:20b real **não foi medida**.
- WER medido com fala sintética. A fala humana, com sotaque e microfone real, pode ser pior.
- Só 3 vozes Piper pt-BR estão disponíveis; com mais agentes que vozes, alguma voz se repete.

## Sessão 11 (03/12/2026) — desenvolvimento contínuo dos quatro cérebros: etapas 1–5 concluídas

Diretrizes permanentes: `CLAUDE.md` › "Desenvolvimento contínuo". Decisões: `ARCHITECTURE_REVIEW.md` §16.

**Testes no marco:**
- núcleo: 181 passaram (eram 159 antes da sessão);
- produto: 1398 passaram, com as mesmas 25 falhas antigas de antes e nenhuma nova.
- Validação com modelo, visão, whisper e TTS reais: **não executada** (sem GPU/Ollama no ambiente).

### Próxima tarefa (retomada)
**Execução · aprovação de ações externas.**
- **Fluxo:** a ferramenta com efeito fora dos dados do app (abrir arquivo ou programa, comando no terminal, API
  externa) não executa; ela registra um pedido (tabela `approvals`: ação, argumentos, motivo, conversa, estado).
- **SSE e interface:** um evento `approval` mostra o pedido na conversa com Aprovar ou Recusar. Só a confirmação
  real executa, e o resultado volta ao modelo como observação. Nada é afirmado sem confirmação.
- **Registro:** todo pedido fica auditável.
- **Depois:** tarefas agendadas e em segundo plano (fila genérica, interromper e retomar, logs) e o Auto Forge,
  conforme o desenho do §16.
- **Validar no uso normal (Windows):** memória, visão (ex.: `ollama pull qwen2.5vl:7b`), áudio e voz
  (`pip install faster-whisper`), personas.

### Etapas concluídas
1. **Memória** (`campanario_nucleo/memoria.py`, no mesmo SQLite):
   - **Tipos:** `usuario`, `fato`, `procedimento`, `episodio` e `persona`. A memória da persona fica separada e
     nunca entra sem a persona ativa.
   - **Duplicatas:** o mesmo texto normalizado não é gravado de novo. Memórias parecidas são devolvidas ao modelo,
     que decide se é uma atualização.
   - **Correção com histórico:** a versão antiga fica fora do contexto, e o histórico pode ser consultado. Apagar
     remove de verdade, inclusive as versões anteriores.
   - **Recuperação por contexto:** em vez de injetar a lista inteira, o prompt recebe as memórias do usuário (até 40,
     as mais usadas) e as 8 mais relevantes para a última mensagem. A relevância vem de FTS5/BM25 e de embeddings,
     se houver. O uso de cada memória é registrado.
   - **Memória episódica:** índice FTS5 das mensagens; `recordar` busca memórias e conversas anteriores;
     `ler_conversa_anterior` lê em partes.
   - **Ferramentas novas:** `lembrar(informacao, tipo)`, `corrigir_memoria`, `esquecer_memoria`, `recordar`,
     `ler_conversa_anterior`. Um guia no prompt orienta a aprender com correções e reutilizar procedimentos.
   - **API:** `PUT /api/memorias/{id}` (corrigir) e `GET /api/memorias/{id}/historico`.
   - **Tela Memória:** tipo ao guardar, filtro por tipo, busca, corrigir, histórico e apagar.
   - **Testes:** `tests/test_memoria.py`, 8 determinísticos. O modelo real não foi testado.
2. **Percepção** (`campanario_nucleo/percepcao.py`):
   - **Anexos de mídia:** imagens e áudios enviados pelo clipe ou arrastados viram anexos da conversa (tabela
     `conv_media`, arquivos em `arquivos/<conversa>/anexos/`). Não passam pela biblioteca de documentos.
   - **`ver_imagem(imagem, pergunta)`:** usa um modelo de visão local do Ollama, detectado pela capacidade `vision`
     que o próprio servidor informa. Pode ser o modelo principal, se ele enxerga, ou um auxiliar. O auxiliar é
     descarregado logo após o uso (`keep_alive: 0`) para não disputar VRAM. O prompt pede que observação e inferência
     sejam separadas, além de OCR, gráficos, diagramas e interfaces. A imagem é reduzida a no máximo 1600 px.
   - **`transcrever_audio(audio, idioma?)`:** usa faster-whisper local (extra `voz` do pyproject), com VAD, marcas de
     tempo e idioma. Mede também a acústica de verdade: duração, volume por segundo, silêncios e picos.
   - **Ferramentas condicionais:** só são oferecidas quando há mídia daquele tipo na conversa. O prompt lista a mídia
     anexada. Sem modelo de visão ou sem whisper, a ferramenta diz isso em vez de inventar.
   - **API:** o upload em `/api/documentos?conversa=` aceita mídia; há `GET`/`DELETE /api/midia/{id}`; a conversa
     traz `media`; `/api/estado` traz `vision_model`, `vision_models` e `stt`.
   - **Interface:** chips com miniatura (imagem) ou onda (áudio), remoção, mídia listada no painel de contexto, e
     Ajustes › Modelo de IA › "Visão e audição" para escolher os modelos de visão e de fala.
   - **Testes:** `tests/test_percepcao.py`, 5 determinísticos com Ollama falso (que agora responde `/api/show`).
     Navegador validado com o modelo falso. Visão e transcrição reais não foram testadas: o ambiente não tem
     modelo de visão nem faster-whisper.
   - **Limites (roadmap):** classificação de eventos sonoros (música, ruídos) exige outro modelo; vídeo, GPS e
     sensores ainda não começaram.
3. **Execução: gráficos e arquivos**
   - **No sandbox:** `matplotlib.pyplot` é um import autorizado. A figura é gerada em memória, e
     `salvar_grafico('nome.png'|.svg|.pdf)` envia os bytes ao processo pai, que grava só na pasta da conversa e só com
     extensões permitidas.
   - **Planilhas:** `salvar_planilha('x.xlsx', df ou {'Aba': df})` envia as tabelas em JSON (`orient=table`, que
     preserva tipos). O pai monta o .xlsx com cabeçalho congelado e larguras de coluna. Motivo: o openpyxl usa
     arquivos temporários, e o sandbox mantém o limite de gravação em 0.
   - **Documentos:** `salvar_documento('x.docx'|'x.pdf', markdown)` é ferramenta e também função do sandbox.
     Converte títulos, listas, tabelas, código, negrito/itálico e imagens de gráficos já salvos (`![](grafico.png)`)
     com python-docx/reportlab, em `documentos_saida.py`.
   - **Proteções novas no filho:** `savefig`/`imread`/`imsave` só aceitam buffers, nunca caminhos. `SIGXFSZ` é
     ignorado, então gravar vira erro em vez de matar o processo.
   - **Interface:** gráficos aparecem como figura na própria resposta, além do cartão de download.
   - **Correção de UI:** um quadro pendente do rascunho podia repintar o cursor depois da resposta final.
   - **Dependências:** `matplotlib` e `reportlab` entram nas obrigatórias, ambas open source e locais.
   - **Testes:** `tests/test_execucao.py`, 4 determinísticos (gráfico, planilha, bloqueio de caminho, docx/pdf).
     Navegador validado com o modelo falso.
   - **Limites:**
     - No Windows não há limite de SO para gravação; vale o mesmo risco residual que o pandas já tinha
       (isolamento forte = container/VM).
     - Pendentes da execução: aprovação de ações externas, tarefas agendadas e em segundo plano, e conectores de
       sistema/apps.
4. **Personas opcionais** (`campanario_nucleo/personas.py`):
   - **Dados, sem código:** nome, resumo, identidade, jeito de falar e cor de acento, na tabela `personas` do mesmo
     SQLite. Morgana e Todd são criados uma única vez como exemplos; se o usuário apagar, não voltam.
   - **Por conversa:** coluna `conversations.persona`. Escolha pelo botão ao lado de Internet/Offline. Nova conversa
     começa sem persona.
   - **Prompt:** um bloco de identidade com regras fixas. Não muda fatos, cálculos, citações, ferramentas nem
     permissões; a persona se reconhece artificial e separa opinião de fato. O restante do prompt é idêntico ao
     neutro (há teste para isso).
   - **Evolução:** `lembrar(tipo="persona")` guarda lembranças, gostos e opiniões da persona ativa. Elas só entram
     no contexto com ela ativa.
   - **Remoção:** apaga a persona e as memórias dela, e as conversas voltam ao neutro.
   - **API:** `GET/POST/PUT/DELETE /api/personas` e `PUT /api/conversas/{id}/persona`. A resposta guarda
     `meta.persona`.
   - **Interface:**
     - acento do documento por `data-accent` (paleta ciano, âmbar, rubi, violeta e verde nos tokens);
     - rótulo "Campanário · Morgana" nas respostas;
     - Ajustes › Personas para criar, editar e remover.
   - **Testes:** `tests/test_personas.py`, 4 determinísticos. Navegador validado com o modelo falso. O estilo real
     depende do modelo e não foi medido.
   - **Pendentes:** expressividade adaptativa e uma interface para escolher a voz de cada persona. A voz por
     persona já funciona pela API de voz.
5. **Conversa por voz contínua** (`src/campanario/web/app/js/voz.js`, botão de onda no compositor):
   - **Escuta contínua com VAD:** energia com piso de ruído adaptativo, início após 140 ms de fala (300 ms enquanto o
     Campanário fala) e fim de turno após 800 ms de silêncio.
   - **Áudio:** captura PCM com 350 ms de pré-gravação, depois WAV 16 kHz mono enviado a `POST /api/voz/transcrever`
     do núcleo. Usa a mesma instância do faster-whisper que `transcrever_audio`, em uso serializado. O áudio é apagado
     logo após a transcrição. O ditado do microfone também passou a usar essa rota.
   - **Resposta falada progressiva:** frase a frase enquanto o texto chega (`Chat.S.onEvent`). Usa a TTS local do
     produto (`/api/v1/voice/speak`), agora com voz neutra `campanario` e qualquer persona. Sem TTS local, usa só
     vozes locais do sistema (`localService`). Markdown, código, links e citações não são lidos.
   - **Barge-in:** falar durante a resposta para a voz e a geração e abre um novo turno.
   - **Eco:** `echoCancellation`/`noiseSuppression` do navegador, mais limiar e início mais exigentes durante a fala.
   - **Estados visíveis:** ouvindo, ouvindo você, entendendo, pensando, falando e pausado, com nível do microfone e
     sigilo animado. Botões Pausar e Encerrar; Esc encerra. O estado é emitido como evento `voz:estado`.
   - **Testes:**
     - nucleus: 1 determinístico (rota, 415/503, áudio apagado);
     - Chromium com microfone falso (arquivo WAV), transcrição SIMULADA e TTS simulada: VAD → WAV de 2,41 s → envio →
       fala em 2 frases → interrupção pela fala seguinte em 9,6 s → novo turno. Sem erros no console.
     - Reconhecimento e síntese reais não foram testados (sem faster-whisper/piper e sem modelo no ambiente).
   - **Limites:**
     - O VAD é por energia: ruído forte e constante pode disparar turnos. Um VAD neural (Silero via onnxruntime-web
       empacotado) fica no roadmap.
     - Usa `ScriptProcessorNode` (obsoleto, mas suportado); migrar para AudioWorklet.
     - O cancelamento de eco depende do navegador e do hardware.

## Estado atual (sessão 10b — 03/12/2026): reintegração, redesign UI/UX e consolidação do produto

**Decisão (ARCHITECTURE_REVIEW §15):**
- O Campanário original (`src/campanario`) volta a ser **o produto**, versão **3.0.0**.
- A inteligência antiga da conversa foi substituída pelo **núcleo** da sessão 9 (`brainlab/campanario_nucleo`).
- O núcleo é montado no app do produto como `APIRouter`; ele **não** foi reconstruído e o laço não mudou.
- A interface da sessão 9 deixou de ser produto e virou diagnóstico técnico (`brainlab/DIAGNOSTICO_NUCLEO.bat`, porta
  8771).
- **Um só Campanário:** `START.bat` (ou `CAMPANARIO.bat` na raiz) abre `http://127.0.0.1:8770`.

**Implementado:**
- **Integração** (`src/campanario/nucleo_integracao.py`, `produto_api.py`, `main.py`):
  - proxy preguiçoso do núcleo e dados em `brainlab/campanario_dados` (os mesmos de antes);
  - `/api/produto` informa as versões e o estado do núcleo e da voz.
  - **Importação do histórico anterior**: conversas e memórias ativas. O banco antigo é lido sem alteração e a
    importação é idempotente.
  - `/` serve a nova interface; `/classico` serve a antiga (reversão); `/ferramentas/embutido` é a central de
    utilidades embutível.
- **Interface nova** em `src/campanario/web/app/`:
  - design system Dark Matter: tokens e componentes, fontes locais OFL, ícones próprios, sigilo com anéis e pulso;
  - cinco ambientes (Conversas, Biblioteca, Memória, Ferramentas, Ajustes);
  - painel "Nesta conversa";
  - mapa nativo com CARTO Dark Matter;
  - utilidades do legado embutidas;
  - celular com barra inferior e gavetas.
  - Detalhes, auditoria, inventário de funcionalidades e limitações: **`docs/INTERFACE_E_DESIGN_SYSTEM.md`**;
    capturas em `docs/capturas/`.
- **Organização das conversas** (núcleo: `db.py`, `service.py`, `web.py`):
  - título provisório e depois **título automático em segundo plano**, em fila que espera a GPU ficar livre;
  - o título dado pelo usuário é preservado;
  - arquivar e restaurar; busca em títulos e conteúdo com trecho;
  - paginação e contagem;
  - `/api/arquivos` (arquivos gerados em todas as conversas);
  - preferência `auto_titles`.
- **Correção Windows:** `salvar_arquivo` grava bytes exatos (sem `\n`→`\r\n`). O teste
  `test_arquivo_gerado_no_sandbox_e_memoria` ficou mais forte: compara os bytes do arquivo.
- **Privacidade:** os mapas online passaram a ser opt-in. A interface não carrega nada da internet (testado).
- **Lançador:** `python -m campanario.app.iniciar` (navegador). A janela nativa `campanario.app.desktop` continua.
  - Guarda `__main__` obrigatória: o sandbox usa `spawn`. Achado ao testar: um script sem guarda derruba o sandbox.
  - As dependências do produto entraram em `brainlab/pyproject.toml` (ambiente único).
  - `UPDATE.bat` também copia `src/` e `tests/`.

**Testes:**
- **Determinísticos:**
  - `brainlab`: **159 passaram**, com 7 novos em `tests/test_organizacao.py`;
  - produto (`tests/`): **1 398 passaram e 25 falharam**. As 25 são exatamente as que já falhavam antes da sessão
    (linha de base medida no início), por isso nenhuma é nova. `test_v08_platform::test_frontend_is_local_and_modular`
    foi atualizado para `/classico`, onde a interface antiga continua.
  - Novos: `tests/test_reintegracao.py` (6).
- **Simulados:** a interface foi percorrida no **Chromium real** com servidor de modelo **falso**, em 1440×900,
  1024×768 e celular 390×844. Fluxos percorridos:
  - importação do legado;
  - conversa com arquivo gerado;
  - título automático;
  - anexo com citação e trecho;
  - cálculo;
  - busca e arquivamento;
  - Biblioteca, Memória, Ferramentas (calculadoras embutidas, mapa) e Ajustes;
  - persistência após recarregar.
  - **0 erros de console.**
- **Modelo real: não executado** nesta sessão (sem GPU/Ollama). A qualidade dos títulos e respostas será vista no
  uso normal.

### Próxima tarefa (sessão 11)
1. Uso normal pelo usuário no Windows com gpt-oss:20b. Observar:
   - a qualidade dos títulos automáticos;
   - o tempo da fila de títulos com respostas longas;
   - a importação do histórico real.
2. Migrar a conversa do celular (gateway/Field) para o núcleo, para ter um mecanismo só.
3. Reescrever as utilidades embutidas com os componentes novos, se o uso mostrar atrito.

## Sessão 10 — 03/12/2026: competência de pesquisa e base de conhecimento

**Decisão:** a pesquisa na internet passa a ser uma **competência opcional do modelo** (ferramentas), não um fluxo
obrigatório. O registro está em `ARCHITECTURE_REVIEW.md`, seção 14. O laço (`agent.py`) não mudou.

**O que foi implementado:**
- `campanario_nucleo/web_acesso.py`:
  - busca sem chave e sem custo com `ddgs` (MIT, metabuscador);
  - opcionalmente, uma instância SearXNG do próprio usuário;
  - se a busca falhar, recorre à API pública da Wikipedia;
  - leitura de páginas com `trafilatura` (Apache-2.0): texto principal, título, autor, data e site. PDFs públicos
    passam pelo leitor de documentos.
  - **Segurança:**
    - só http(s);
    - endereços privados, locais e de loopback são bloqueados, com verificação a cada redirecionamento;
    - limites de 15 MB e 25 s.
- **Ferramentas novas**, oferecidas só com a internet ligada na conversa:
  - `pesquisar_web(consulta, quantidade)`: os resultados são pistas, não conteúdo verificado;
  - `ler_pagina(url, inicio, atualizar)`: cabeçalho de procedência, conteúdo marcado como dado e não instrução, e
    continuação por `inicio`.
- **Ferramenta sempre disponível:** `guardar_conhecimento(titulo, conteudo, fontes)`.
  - Grava uma nota na base local com as fontes e a data de acesso.
  - As páginas citadas que foram lidas são salvas junto, como itens "página web".
- **Base de conhecimento** (`conhecimento/store.py`):
  - cada item tem tipo (arquivo, página web ou nota), URL de origem, data de acesso e metadados;
  - **deduplicação:** conteúdo idêntico não entra duas vezes ("já existia"); a mesma URL ou o mesmo título de nota
    substitui a versão anterior ("atualizado").
  - As buscas em documentos mostram a origem de cada trecho, com URL e datas de acesso e de publicação.
  - Funciona offline, em qualquer conversa.
- **Cache de páginas** (3 dias) no SQLite: evita baixar de novo e permite reler offline.
- **Instruções:** com a internet ligada, o modelo recebe orientações de pesquisa:
  - consultar a base local primeiro;
  - usar várias fontes independentes, preferindo primárias, oficiais e recentes;
  - comparar datas;
  - apontar contradições e explicar a confiabilidade;
  - declarar a confiança;
  - citar como links;
  - guardar o que for útil.

  Com a internet desligada, o modelo é avisado de que pode sugerir ligá-la.
- **Proveniência pós-resposta:** links da resposta que não foram abertos nem encontrados na conversa geram um aviso
  na interface. Esse aviso não bloqueia nada (princípio 4).
- **Interface:**
  - botão 🌐 por conversa. Vem desligado por padrão; o padrão é configurável.
  - Painel **📚 Conhecimento**:
    - abas Tudo / Arquivos / Páginas web / Notas;
    - tipo, origem e data de cada item;
    - "Salvar página" por URL;
    - ver, anexar e apagar itens;
    - editar notas.
  - Configurações ganharam a seção "Internet (opcional)": padrão, buscador, URL do SearXNG e região.
- **Novas dependências:** `trafilatura` e `ddgs`. Ambas são locais e sem API paga. O `UPDATE.bat` as instala.

**Testes:**
- Determinísticos/simulados: 152 no total, dos quais 9 são novos em `tests/test_pesquisa.py`. Cobrem:
  - extração e metadados;
  - bloqueio de SSRF e de esquemas;
  - busca e fallback;
  - SearXNG;
  - fluxo completo com um modelo-pesquisador falso (busca → 2 páginas → guardar → aviso de link);
  - reuso offline sem duplicar;
  - atualização por título;
  - a API (internet, notas, páginas);
  - migração de banco antigo.
- Interface: verificada num Chromium real com o modelo falso e páginas locais:
  - botão 🌐;
  - processo de pesquisa;
  - aviso de link;
  - painel Conhecimento;
  - ver e editar nota;
  - configurações.

  Não houve erros de console.
- **Não executado:**
  - busca e leitura na internet real, porque o ambiente não tem rede pública;
  - qualquer teste com o gpt-oss real.

  A validação é o uso normal.

**Riscos conhecidos:**
- O DuckDuckGo e outros buscadores podem limitar requisições. Nesse caso, a busca recorre à Wikipedia. O SearXNG
  próprio é a alternativa robusta.
- Páginas que só existem via JavaScript vêm vazias ou incompletas.
- O bloqueio de endereços privados verifica o DNS antes de conectar, então resta um risco teórico de "DNS rebinding".
- O modelo pode citar links de memória: o sistema avisa, mas não impede.
- O gpt-oss pode pesquisar demais ou de menos. Isso é calibrado pelas instruções, conforme o relato de uso.

### Próxima tarefa (sessão 10)
1. O usuário usa o Campanário com 🌐 ligado em perguntas reais e relata:
   - a pergunta;
   - o que esperava;
   - o print do painel "Raciocínio e ferramentas".
2. As correções vêm pelo relato, em instruções, ferramentas ou extração, sem regras por pergunta.
3. Pendentes da sessão 9: busca semântica padrão, arquivos binários (xlsx/docx) e personalidade.

## Estado anterior (sessão 9 — 03/12/2026): núcleo do Campanário implementado e utilizável

**Decisão:** a arquitetura revisada foi adotada; o registro completo está em `ARCHITECTURE_REVIEW.md`, seção 13.
- O produto passa a ser o **núcleo mínimo** `brainlab/campanario_nucleo/`, com o gpt-oss:20b como modelo inicial e
  troca de modelo pela interface.
- O Brain Lab (`campanario_lab/`) fica como referência e abre pelo `BRAINLAB_ANTIGO.bat`.
- O `START.bat` agora abre o Campanário.

**Base da decisão:** o piloto real da sessão 8b (detalhes na seção abaixo), em que o laço nativo e o "documentos no
prompt" funcionaram e o arcabouço do Brain Lab atrapalhou, somado ao pedido do usuário para avançar no produto em vez
de mais experimentos.

**O que existe agora:**
- **Laço único** (`agent.py`): tool-calling nativo e resposta em texto natural. Não tem plano, monitor nem portão.
- **gpt-oss:**
  - formato harmony via Ollama, com esforço de raciocínio baixo, médio ou alto;
  - nenhuma ferramenta se chama `python` ou `browser`;
  - o raciocínio volta ao modelo dentro do turno;
  - a rejeição de formato ganha nova tentativa, que é contada.
- **Outros modelos:** qualquer um do Ollama, ou servidor compatível com OpenAI (llama.cpp, LM Studio).
- **Ferramentas:**
  - `executar_codigo` (sandbox com variáveis persistentes por conversa);
  - `salvar_arquivo`, `lembrar`;
  - `buscar_documentos`, `ler_documento`, `abrir_tabela` e `listar_documentos`, oferecidas só quando há documentos.
- **Contexto:**
  - anexos pequenos entram inteiros;
  - o histórico leva só as respostas finais;
  - há resumo automático das mensagens antigas;
  - os resultados antigos de ferramenta são encurtados dentro do turno.
- **Continuidade:** conversas persistentes, memória e preferências pessoais.
- **Interface:**
  - chat com streaming do raciocínio, das ferramentas e do texto;
  - parar e refazer;
  - anexar ou arrastar arquivos;
  - citações clicáveis e aviso de citação não encontrada;
  - arquivos para baixar;
  - painéis de documentos, memória e configurações;
  - download de modelo;
  - cópia da biblioteca do Brain Lab.

**Testes:**
- Determinísticos/simulados: 143/143 no total, dos quais 14 são novos em `tests/test_nucleo.py`, com servidor de
  modelo falso.
- Interface: verificada num Chromium real contra o servidor falso:
  - envio;
  - streaming;
  - ferramenta com sandbox real;
  - anexo;
  - citação e trecho;
  - painéis;
  - conversa reaberta do banco.
- Com modelo real: **nada executado nesta sessão**, porque o ambiente não roda o gpt-oss.
- A validação é o uso normal no PC do usuário.

**Riscos conhecidos:**
- O gpt-oss ainda pode tentar a ferramenta embutida `python`. A nova tentativa cobre isso, e a interface mostra
  quantas houve.
- O resumo automático custa uma chamada a mais em conversas longas.
- Sem modelo de embedding instalado, a busca em documentos grandes é só por palavras. Instalar um opcionalmente
  ajuda; ele é detectado sozinho.

### Próxima tarefa (sessão 9)
1. O usuário usa o Campanário normalmente (`UPDATE.bat` e depois `START.bat`) e relata o que falhar ou incomodar.
   Para isso, ajudam:
   - a pergunta;
   - o que esperava;
   - um print do painel "Raciocínio e ferramentas".
2. A próxima sessão corrige pelo relato:
   - instruções, ferramentas, contexto ou interface;
   - **nunca** com regra específica da pergunta;
   - sem recriar camadas do Brain Lab.
3. Depois, nesta ordem: busca semântica padrão (embedding local), geração de arquivos binários (xlsx/docx) e
   personalidade como camada sobre o núcleo (princípio 9).

## Estado anterior (sessão 8b — 02/12/2026): primeiro piloto real do experimento de viabilidade

**Origem:** pasta `20261202-200943` enviada pelo usuário: gpt-oss:20b, Ollama, num_ctx 32768, 1 repetição, 4 braços,
Windows 11, código `531fa80eaf`. A pasta `20261202-200644` (qwen3.5:9b) tem só 1 caso: foi interrompida.

**Tipo de evidência:** execução **com modelo real**, uma repetição, pontuação **automática** (presença de termos e valores).
A avaliação cega (`notas.csv`) ainda não foi preenchida. É um **piloto**, não o E1/E2 completo.

**Repontuado com o kit 8b, sem rerodar e com as mesmas respostas:**

| braço | geral | documentos | total | válidas | tempo médio | falhas de infra |
|---|---|---|---|---|---|---|
| bare | 13/14 | 1/14 | 14/28 | 14/28 | 19,1 s | 0 |
| contexto | — | 13/14 | 13/14 | 13/14 | 7,1 s | 0 |
| nucleo | 10/14 | 8/14 | 18/28 | **18/21** | 5,0 s | 7 (HTTP 500) |
| brainlab | 7/14 | 1/14 | 8/28 | 6/12 | 25,1 s | 16 (formato; **braço inválido**) |

**Leitura honesta:**
- **Sem documentos, o modelo puro é forte** (13/14 no geral, inclusive 1229 primos e juros compostos). Com documentos ele
  inventa: no `bare` acertou 1 de 14, e esse 1 foi o caso de ausência. Isso confirma C1: o problema era o arcabouço, não o
  conhecimento do modelo.
- **`contexto` (documentos inteiros no prompt) acertou 13 de 14 em 7 s.** As fixtures são pequenas e cabem na janela, então
  esse braço é o teto para elas, não para o livro real (E3).
- **`nucleo` acertou 18 de 21 execuções válidas.** As 7 falhas de infra são HTTP 500 do Ollama, todas em casos que exigiam
  cálculo, e houve **zero** chamadas bem-sucedidas à ferramenta `python` no piloto inteiro. A causa provável (não
  confirmada, porque o corpo do erro não foi gravado) é a colisão do nome `python` com a ferramenta nativa `python` do
  gpt-oss, que recebe código cru, não JSON.
- **`brainlab` não mede o gpt-oss:** o CodeAgent escreve `list_documents()` como texto e o renderizador harmony do Ollama
  tenta interpretá-lo como chamada de ferramenta, o que dá 500. Não comparar.
- **Erros reais de conteúdo:**
  - `contradicao_fontes` (contexto e nucleo): deu só 420 e ignorou o conflito com 350;
  - `nucleo/multiplos_requisitos`: respondeu "não possuo informações" sem consultar os documentos;
  - `g_plano_estudos`: o plano usa uma tabela com "**1**" em vez de "semana 1", o que é provável falso negativo do
    pontuador e precisa da nota humana.
- **Mudaram na repontuação (3):** o modelo escreveu "S‑04" com hífen não separável (U+2011). Isso é falso negativo do
  pontuador, não do modelo.

**Correções do kit (infraestrutura do experimento, não do Brain Lab):**
- A ferramenta `python` do núcleo passou a se chamar `executar_python`, para não colidir com a nativa do gpt-oss.
- Erros HTTP agora guardam a mensagem do servidor.
- Quando o servidor rejeita o formato da chamada de ferramenta, o núcleo tenta de novo até 2 vezes, com um aviso genérico.
  Cada rejeição é **contada** (`format_errors`), não escondida.
- A pontuação normaliza traços Unicode e espaços especiais na resposta. Os gabaritos não mudaram.
- O relatório separa "total ok" de "válidas ok", conta falhas de infra (formato/outro), marca ⚡ por caso e marca o braço
  como **incompatível** quando metade ou mais das execuções cai por formato.
- `--repontuar PASTA` recalcula a pontuação a partir de `runs/*.json` e guarda o original em `report.orig.json`.
- Testes:
  - `test_viability.py` ganhou 2 testes de infraestrutura com servidor falso (500 de formato com nova tentativa;
    traços, classificação e repontuação);
  - total 129/129.
- Risco registrado: renomear a ferramenta muda o braço `nucleo` entre o piloto e a próxima rodada. As duas não são
  diretamente comparáveis no braço `nucleo`.

**Não feito, de propósito:** não mexi no prompt do núcleo por causa de `multiplos_requisitos`. Um caso só é pouca evidência
e correr atrás dele seria sobreajuste. Fica para a análise do E1/E2 completo.

### Próxima tarefa prioritária (sessão 8b)
1. Atualizar e rerodar o gpt-oss **sem o braço brainlab**:
   ```bash
   VIABILIDADE.bat gpt-oss:20b bare,contexto,nucleo
   ```
   Confira no relatório "rejeições de formato" e "erros infra".
2. Rodar o qwen3.5:9b **completo**, com os 4 braços (o piloto foi interrompido no 1º caso):
   ```bash
   VIABILIDADE.bat qwen3.5:9b
   ```
3. Preencher `notas.csv` nas duas pastas e enviá-las em ZIP.
4. Depois disso seguem o E2 com um MoE maior e o E3 com o livro real, como na sessão 8.

## Estado anterior (sessão 8 — 02/12/2026): reavaliação estrutural

**Leia `ARCHITECTURE_REVIEW.md` antes de qualquer trabalho.** O projeto está num **ponto de decisão**. Até o experimento de
viabilidade rodar com modelos reais, não se acrescentam mecanismos ao Brain Lab.

**Diagnóstico (resumo; detalhes e evidências na revisão):**
- Reprocessei os registros reais. Na execução `155253` (código S6), **11 de 14 respostas tinham o conteúdo correto, mas só 2
  foram aprovadas**: 8 respostas corretas foram rejeitadas pela nossa própria verificação. Na `143447` (S5): 11 de 12
  corretas, 6 aprovadas. O "ok" do benchmark exige passar na nossa verificação, então mede o arcabouço, não a inteligência.
- Custo por pergunta: cerca de 8 a 10 chamadas, cerca de 56 mil tokens de entrada e 37 a 48 s, até para um fato de tabela.
- Causas fundamentais:
  - **C1:** o sistema foi construído como leitor de documentos, não como generalista ("conhecimento próprio não é fonte";
    28 de 28 casos documentais).
  - **C2:** verificação como portão dentro do laço, com autoanotação epistêmica feita pelo modelo.
  - **C3:** a resposta final é um dict Python escrito em código (CodeAgent).
  - **C4:** só um modelo de 9B foi medido.
  - **C5:** a metodologia não tem linha de base e pontua a própria verificação.
  - **C6:** camadas compensatórias.
  - **C7:** janela de 16k.
- Também revi as minhas decisões das sessões 1 a 7 (seção 4 da revisão). O CodeAgent, o portão de verificação, o
  `plan_task` e o monitor foram decisões erradas ou mal posicionadas. Ingestão, busca, sandbox, interface e registro
  estão certos e serão reaproveitados.

**Recomendação (condicionada ao experimento):**
- núcleo mínimo de **tool-calling nativo**, com resposta em texto natural e poucas ferramentas gerais (python no sandbox,
  conhecimento, arquivos);
- **verificação posterior e não bloqueante** (proveniência, origem dos números, crítico opcional);
- modelo escolhido por medição: provavelmente um MoE de cerca de 30B com experts na CPU, ou gpt-oss-20b;
- memória e personas como camadas sobre o núcleo.

**Entregue nesta sessão:**
- `ARCHITECTURE_REVIEW.md`;
- o kit de experimento `brainlab/viability/` com `brainlab/VIABILIDADE.bat`:
  - braços `bare`, `contexto`, `nucleo` e `brainlab`;
  - 30 casos: 16 gerais novos, com gabarito conferido por cálculo, e 14 documentais com gabaritos herdados e inalterados;
  - avaliação cega humana (`notas.csv` → `--consolidar`);
  - backends Ollama e compatível com OpenAI (llama.cpp/LM Studio);
  - `--docs-dir` e `--cases` para o livro real (modelo em `viability/casos_livro_real.template.json`).
- Nenhum código do Brain Lab foi alterado.

**Por nível de teste:**
- `tests/test_viability.py` (4 testes) valida **só a infraestrutura** do kit, com servidor de modelo **falso**: laço,
  sandbox real, ferramentas, pontuação, relatórios, avaliação cega e backend OpenAI.
- Nenhuma conclusão sobre inteligência foi tirada deles.
- Total: 127/127.
- Com modelo real: nada executado nesta sessão (o ambiente não roda modelos).

### Próxima tarefa prioritária (sessão 8)
No Windows, depois de atualizar:
1. **E1:** rodar `VIABILIDADE.bat qwen3.5:9b`, com os quatro braços (cerca de 1 h).
2. **E2:** repetir com 2 ou 3 modelos maiores já baixados, nos braços `bare,contexto,nucleo` (candidatos e cuidados na
   seção 5.3 da revisão; confira as tags em ollama.com antes de baixar):
   ```bash
   VIABILIDADE.bat modeloA,modeloB bare,contexto,nucleo
   ```
3. **E3:** com o livro real, escrever `casos_livro_real.json` a partir do modelo e rodar com `--docs-dir`.
4. Preencher `notas.csv` (avaliação cega) e rodar `--consolidar`.
5. Enviar as pastas de `lab_data\viabilidade\`.

A sessão seguinte **decide pela árvore da seção 10 da revisão**: reconstruir o núcleo sobre o laço nativo, ou manter o
atual, ou concluir que o gargalo é o modelo.

## Estado anterior (sessão 7b — 02/12/2026): primeiro experimento real de fluxo

**Entrada:** terminal de `EXPERIMENTO_FLUXO.bat` com **modelo real** (qwen3.5:9b, Ollama, Windows), 2 repetições,
sem crítico, código `d400f8b23c` (sessão 7). Só chegou a suíte **controlada**: a suíte geral ainda estava rodando
quando o terminal foi colado (parou em `[3/56]`). Conversas do chat: ainda não recebidas.

| Variante | Aprovados | Pontuação média | Verificadas | Com plano | Tempo médio |
|---|---|---|---|---|---|
| completo (plano, requisitos, seções) | 15/28 | 0,82 | 82% | 4% | 40,3 s |
| simples (sem acompanhamento) | 14/28 | 0,80 | 89% | 0% | 34,8 s |

Antes (sessão 6, mesmo modelo, gabaritos iguais): 8/28, pontuação 0,74, 32% verificadas, 55,8 s.

**Leitura honesta:**
- A melhora de 8/28 para cerca de 15/28 veio da correção dos falsos negativos e dos contratos (sessão 7). Não veio de mais
  inteligência. Com 14 casos × 2 repetições, a diferença de 1 caso entre as variantes **não é significativa**.
- O modelo planejou em 4% das execuções da variante completa. **O experimento quase não testou o mecanismo de
  planejamento**: na prática, as duas variantes rodaram quase o mesmo fluxo (a simples tem instruções menores e foi
  cerca de 14% mais rápida). Não dá para concluir, com estes dados, que o acompanhamento ajuda ou atrapalha. Para tarefas
  de uma pergunta, a variante simples basta.
- **Verificada ≠ correta:** houve respostas verificadas e erradas, e respostas certas rejeitadas. Exemplos:
  - `calculo_filtrado` na repetição 2 com valor errado;
  - `contradicao` respondida só com 420;
  - `comparacao_abrangente` só com o vencedor;
  - `ausencia_real` respondida com uma presunção.
  Sem crítico, isso passa como "ok" mecânico, e o rótulo de verificação já declara isso.

### Causas confirmadas no terminal (rejeições de conteúdo correto) → corrigidas (determinístico)
| Rejeição registrada | Causa | Correção (genérica; sem afrouxar a checagem de valores) |
|---|---|---|
| "fato documentado exige sources e quote literal" com fonte = tabela | o modelo cita a tabela sem quote nem linha | a linha é **localizada pelo conteúdo**: uma célula de texto única na coluna nomeia o item, todas as células nomeadas apontam para a mesma linha e todo token com dígitos da afirmação está nela. Aceita com alerta. Ambíguo ou valor de outra linha continua bloqueado |
| "a referencia t2:r5 aponta para linha inexistente"; t2:r3 usado para o índice 2 | contagem de linhas a partir de 1 | a mesma localização corrige a referência ("corrigida para t2:r2"), com alerta. Instruções e descrição de `load_table` dizem "índice a partir de 0" |
| "a quote 'Arco longo   1d8+2   Longo   1.0   45' nao aparece" | linha copiada do `print(df)`: colunas separadas por espaços, número convertido ("1.0" × "1,0"), índice no início | `_cells_match` separa colunas por 2+ espaços, compara números pelo valor e ignora o índice inicial. "5.5" na linha do Arco continua rejeitado |
| "fontes ['d1:t2:r3'] nao foram lidas" | id com prefixo do documento | `canon_source` corrige só a forma (`d1:t2` → `t2`, `T2` → `t2`); um id nunca lido continua não lido |
| "a quote '[tabela t2: ... \| colunas [...]' nao aparece" | o registro guardava o trecho original, mas o modelo **viu** o resumo | o resumo mostrado também fica no registro. Uma quote encontrada literalmente em outra evidência lida é aceita, com a fonte corrigida e um alerta |
| `final_answer` com repr de dict do Python | contrato | `ast.literal_eval` depois do JSON (só a forma) |

Ainda frequentes e **não** corrigidos por regra (exigem modelo, instruções ou crítico):
- `final_answer("texto")`;
- `web_search` inventado (a dica fez o modelo se recuperar);
- `import numpy`/`sklearn`;
- desistências ("não há informação");
- respostas incompletas classificadas como ok sem crítico.

### Por nível de teste
- **Determinístico:** `tests/test_session7b.py` (7 testes), que reproduzem as rejeições reais acima. Inclui uma
  tabela de outro domínio (vendas) e salvaguardas para ambiguidade, valor de outra linha e linha inexistente.
- **Total:** 123/123.
- **Com modelo real:** apenas a medição acima, **anterior** a estas correções. O efeito delas ainda não foi medido.

### Próxima tarefa prioritária (7b)
1. Atualizar e rodar de novo `EXPERIMENTO_FLUXO.bat qwen3.5:9b 2`, deixando a suíte **geral** terminar.
2. Rodar também com crítico: `EXPERIMENTO_FLUXO.bat qwen3.5:9b 1 qwen3.5:9b`. É o que mede "verificada ≠ correta".
3. Enviar o ZIP da avaliação e o **"Exportar diagnóstico completo"** (conversas do chat).
4. Decisão de arquitetura só depois da suíte geral. Ela tem tarefas de várias partes, onde o plano pode fazer
   diferença. Se o plano continuar abaixo de 20% de uso nessas tarefas, a recomendação é tirar o acompanhamento
   das instruções padrão e deixá-lo como ferramenta opcional.

## Estado anterior (sessão 7 — 02/12/2026): estabilização do núcleo

Entradas: o terminal de `COMPARAR_MODELOS.bat` (qwen3.5:9b, 2 repetições; controlada 8/28, pontuação média 0,74,
32% verificadas, 75% com plano, 55,8 s), o ZIP `avaliacao_20261202-155253` (14 execuções, 1 repetição; 2/14) e as
transcrições coladas do chat. **Os números da sessão 6 não são comparáveis com os anteriores** (gabaritos mais
exigentes) nem com os próximos (correção dos falsos negativos abaixo).

**Versão:** o commit `c0fcdf5` continuou aparecendo porque a pasta é um clone git e a atualização foi feita pelo ZIP
(o `UPDATE.bat` copia os arquivos, mas o HEAD continua no commit antigo). As execuções usaram o código da sessão 6:
os registros têm `plan`, `delivery` e status `partial`, que só existem a partir de `eb351d9`. Correção:
`shared/version.py` grava em cada registro, relatório e diagnóstico (e mostra na interface) o rótulo da entrega e
uma **impressão digital do código carregado** (`code_hash`, sha1 dos .py/.html/.json, igual em CRLF e LF), além
do commit git e se há alterações locais.

**O ZIP enviado é o da avaliação, não o "Exportar diagnóstico":** as conversas livres não estavam nele (os registros
do chat ficam em `lab_data/runs`). O diagnóstico agora inclui até 300 conversas e um `conversas.md` legível.

### Causas confirmadas (registros e terminal da sessão 6)
| Falha | Evidência | Causa | Correção |
|---|---|---|---|
| "C1 u; C2 s; C3 a..." | `plan_task(..., constraints="usar apenas informacoes do documento...")` no código do modelo | `TaskTracker.plan` iterava a **string** caractere a caractere (o mesmo com `assumptions`) | `as_text_list`: string → 1 item por linha; lista aninhada, dict e JSON em texto normalizados; prefixo "R1:" removido; itens de 1 caractere e duplicatas descartados; status com sinônimos. Planos corrompidos antigos são limpos ao continuar |
| Bloqueio por restrições "sem declaração" em cerca de 12 das 28 execuções | mensagens "requisitos do seu plano sem entrega: C1 (U), C2 (s)..." | o item acima + restrições tratadas como entregáveis | restrição não é entregável: só reprova quando declarada como **não atendida**; sem marcação = "não confirmada" (informativo) |
| "Arco longo, 1,0 kg" e "52.5 moedas" reprovados como parciais | "a resposta omite valores...: R2: [5.5]" (peso da Besta, usado só na comparação) | a completude exigia no texto **todo número das afirmações** ligadas ao requisito | checagem removida. Fundamentação ≠ entrega. Ficou só um **alerta** quando um requisito dado como entregue não tem nenhum dos seus valores no texto. Pedido de comparação completa ou de cálculo é requisito explícito |
| Citações de tabela rejeitadas (cerca de 8 execuções) | quote = várias linhas da tabela, ou o cabeçalho, ou o resumo "[tabela t1 \| colunas [...]]" | aceitava-se só UMA linha | várias linhas aceitas se cada linha corresponde a uma linha da tabela (o cabeçalho conta); **referência estruturada** `sources: ["t2:r3"]` (linha do DataFrame), sem quote, com os números da afirmação conferidos nessa linha; linhas misturadas continuam rejeitadas |
| `'140' - '130'`, `sum(['45'])`, "1,0" | erros TypeError no terminal | células como texto | `load_table` devolve colunas inteiramente numéricas já como número (o texto original continua no registro e é o que se cita); `to_number()` e `numeric_columns()` no sandbox; colunas mistas e ambíguas ("1.234") não são adivinhadas |
| `exp = ...` → "would erase the existing tool" | terminal | o interpretador reserva atalhos matemáticos (exp, log, sqrt...) | os atalhos foram retirados (continuam em `import math`); dica "renomeie" para os builtins |
| `import numpy`, `visit_webpage(...)`, `resultado.get` em lista | terminal | ergonomia | mensagens de recuperação acionáveis (imports permitidos e alternativas, ferramentas existentes, "a ferramenta devolveu LISTA"). **numpy não foi liberado**: tem leitura e escrita de arquivo próprias, fora do bloqueio do sandbox |
| `final_answer("Besta pesada")`, sources em string, coverage como dict | terminal | contrato rígido | `normalize_answer` corrige só a **forma** (JSON em texto, listas, ints, status); o conteúdo passa por todas as verificações; erro com exemplo mínimo |
| Plano no passo 3 a 6 ("Especialista NEX 50%" planejou no passo 6) | linha do tempo colada | lembrete fixo no passo 2 obrigava plano até em pergunta de um fato | plano **proporcional**: um fato vai direto; várias partes → `plan_task` no PRIMEIRO bloco, junto da primeira ferramenta; lembrete só no passo 4. Requisito silencioso é cobrado **uma vez** e depois vira alerta |
| Continuação repetiu a resposta (Bazuca, 106,5 s) | "Pendente: C1 U; C2 s; ..." | as únicas "pendências" eram as restrições corrompidas | a continuação lista **pendências reais** (requisitos abertos, restrições não atendidas, problemas da entrega), as afirmações já verificadas para reaproveitar e pede a resposta completa |

### Hipóteses (não confirmadas; exigem modelo real)
- A ficha de Ocultista genérica (176,7 s) e o cálculo da Bazuca não apresentado: sem o registro completo, a causa
  provável é o mesmo plano corrompido (o requisito real ficou escondido entre as restrições). Pode também ser
  limite do modelo para entregáveis longos. Os registros do chat são necessários (agora vêm no diagnóstico).
- Criatura diferente em cada sessão: a conclusão comparativa recebia status "ok" com verificação apenas mecânica
  (cada característica citada estava correta, mas ninguém avaliava a comparação). Agora o nível de verificação
  aparece na resposta ("mecânica, sem crítico: a conclusão não foi avaliada"), as instruções exigem critério,
  candidatas e exclusões, e o crítico avalia conclusões comparativas explicitamente. A estabilidade não foi medida.

### Avaliação da arquitetura (análise, sem experimento real ainda)
- Prompt do primeiro passo: cerca de 5.000 tokens (medido: 5.017 no caso do Especialista). As instruções do
  Campanário eram cerca de 1.750 tokens e agora são cerca de 1.000 (‑42%), sem remover regras de verificação.
- Nos registros da sessão 6, a maior parte das reprovações veio de **defeitos do nosso contrato** (restrições
  corrompidas, completude por números, citação de tabela, tipos), não de raciocínio errado do modelo: em vários
  casos o conteúdo estava certo e foi reprovado. Isso ainda não prova que o 9B dá conta de todos os mecanismos.
- Mecanismos tornados determinísticos ou mais simples: conversão numérica, normalização de contratos, pendências da
  continuação, referência de linha de tabela, plano opcional para pergunta simples.
- **Experimento controlado preparado** (não executado): `EXPERIMENTO_FLUXO.bat` /
  `run_eval.py --variants completo,simples`. Mesmo modelo, mesmas ferramentas e verificação; a variante simples não
  tem plano, requisitos nem seções. É o que vai dizer, com dados, se os mecanismos de acompanhamento ajudam ou
  sobrecarregam o 9B. Nenhuma arquitetura nova foi adotada.
- Continuação autônoma: `BRAINLAB_AUTO_CONTINUE=1` (padrão). Uma rodada extra só quando a resposta ficou parcial,
  com requisito aberto e ao menos um entregue; só é aceita se melhorar. Não há ciclo.

### O que foi feito, por nível de teste
| Item | Nível |
|---|---|
| Normalização de planos, listas, status, final_answer; completude; restrições; evidência tabular | determinístico |
| Executor: `exp`, auxiliares numéricos, dicas (numpy, ferramenta inexistente, lista, texto) | determinístico (processo-filho real) |
| Continuação autônoma (melhora aceita; sem melhora mantém a anterior, uma tentativa só) | **simulado** |
| Versão, diagnóstico com `conversas.md`, variantes do benchmark | determinístico + simulado |
| Inteligência com modelo real | **não executado** |

Testes (fim da sessão 7): **116/116** (Linux, sem Docling, sem Ollama). Três testes antigos tiveram assertivas ajustadas a contratos
alterados de propósito: mensagem da citação tabular, requisitos de 1 caractere ("a", "b" → "parte a") e "correta
porém incompleta" (agora alerta sem crítico e parcial com o crítico). Nenhum teste foi removido.

### Próxima tarefa prioritária
No Windows: atualizar (pull no GitHub Desktop **ou** ZIP; a interface mostra a versão e o código). Depois:
1. `EXPERIMENTO_FLUXO.bat qwen3.5:9b 2` (completo × simples, suítes controlada e geral); se possível, uma rodada
   com crítico (`EXPERIMENTO_FLUXO.bat qwen3.5:9b 1 qwen3.5:9b`).
2. Refazer no chat: ficha de Ocultista, arma de maior dano médio com cálculo, criatura mais poderosa, Especialista
   NEX 50%.
3. Enviar **"Exportar diagnóstico completo"** (tem as conversas) e os ZIPs das avaliações.
A próxima sessão decide, pelos números do experimento, se simplifica o fluxo (menos mecanismos para o modelo) ou
mantém o acompanhamento.

### Limitações (sessão 7)
- Sem crítico, conclusões comparativas e subjetivas são verificadas só mecanicamente (agora declarado na resposta).
- A conversão automática não trata colunas com moeda, unidade ou ausentes; isso fica com `to_number`, de propósito.
- Subtarefas com contexto próprio continuam ⏳: os registros não mostraram janela cheia (pico de 13,3k de 16k, sem
  truncamento), então não há evidência de que sejam necessárias agora.

## Estado anterior (sessão 6 — 02/12/2026)

Entrada: `avaliacao_20261202-143447.zip`, com benchmark controlado real (12 casos, 6/12, 67% verificadas, 47,9 s,
8,8 passos, pico de 11.610 tokens, nenhum truncamento, 6 respostas sintetizadas pelo motor), e as transcrições de
cinco conversas livres coladas pelo usuário (criatura mais poderosa: não verificada, 112,7 s, 60 chamadas e 65
compactações; ficha de Combatente: genérica, não verificada).

**Versão:** o `status.json` registra o commit `c0fcdf5`, que **não existe no repositório remoto** (a entrega da
sessão 5 foi `e54633b`). Os campos `config`, `packages`, `repeat` e `exploratory` do `status.json` só existem a partir
de `e54633b`. Conclusão provável: um commit local por cima de `e54633b` (por exemplo, feito pelo GitHub Desktop ou por
um merge local). Para confirmar no Windows: `git log -3 --oneline`.

**Limite do diagnóstico:** o ZIP contém apenas as 12 execuções do benchmark. As conversas livres (criatura, ficha,
Ocultista) **não estão no ZIP**. As causas desses casos abaixo são **inferidas** do mecanismo e das transcrições, não
lidas nos registros.

### Causas confirmadas (lidas nos registros reais)
| Sintoma | Evidência | Causa | Correção |
|---|---|---|---|
| "Arco longo" sem o peso aprovado; estimativa sem riscos aprovada; Cartógrafo "aprovado" falando de salário; contradição com "420" | os termos esperados estavam só nas **afirmações**, não na resposta | o benchmark pontuava `res.text` (resposta + afirmações + lacunas): **palavra presente ≠ entrega** | pontuação sobre a **resposta entregue** (`answer_text`), por **requisito** independente, valores esperados com tolerância e afirmações contraditórias (`must_not_include`) |
| Cartógrafo: 13 passos procurando salário | passo 1 interpretou "recebe" como salário; a tabela t1 tinha a coluna "Capacidades recebidas" e a interpretação nunca foi revista | **compreensão do pedido** não explícita nem revisável | `plan_task` (objetivo, entregável, requisitos, restrições, premissas) e instrução de interpretar palavras no sentido das fontes e revisar o plano |
| `entidade_fora_do_intervalo`: 34 chamadas a `outline` com 0 resultados | `outline(query)` comparava só títulos de seção; pdfplumber não gera seções | ferramenta | `outline` também busca no **conteúdo** dos trechos e nos títulos das tabelas; trechos sem seção são agrupados por página |
| `superlativo`: "defesa" não achava "Capítulo 4 - Equipamentos"; "documentos vazios" | `read_page` devolvia `[]` em md/docx (sem páginas) | ferramenta | `read_page` em documento sem páginas devolve os primeiros trechos; descrição atualizada |
| Erros com `row[0]` e citações de várias linhas (Windows/Docling) | cabeçalho da tabela virou linha de dados (colunas '0','1') | extração | `promote_header`: primeira linha completa e textual vira cabeçalho (inclusive em tabelas já importadas) |
| Agregação "Leste" correta bloqueada | "2025" (da pergunta e do nome do arquivo) tratado como número calculado não impresso | verificação rígida demais | números da pergunta e dos metadados são contexto aceito; autorreferência de `basis` e fonte não lida em `unknown`/`hypothesis` viram **alerta** |
| `contradicao`: "não tenho acesso à data atual" | o crítico marcou unsupported e o status ficou ok | faltava a data; o crítico não afetava o status | a data de hoje vai na tarefa; o veredito do crítico passa a entrar na avaliação da entrega (status `partial`) |
| Prorrogação de passos sem progresso real | o monitor contava qualquer id de trecho novo como progresso | progresso medido por evidência, não pela tarefa | progresso por **requisito** (assinatura do plano); evidência nova sem avanço não prorroga. Isso explica o caso da criatura (60 chamadas), mas aquele registro não estava no ZIP |

Também observados: `ambigua_criterio` sem critério declarado e `ausencia_real` com presunção rotulada `inferred`. Ambos ficam
cobertos pela instrução de comparação (critério, candidatos, mesmos dados) e pela avaliação da entrega. Não foram
criadas regras específicas.

### Hipóteses NÃO confirmadas (exigem modelo real)
- Que o modelo local chame `plan_task`, `mark_requirement` e `coverage` com regularidade (o monitor lembra no passo 2).
- Que o progresso por requisito evite os 60 passos da criatura e produza um critério estável entre execuções.
- Ficha de Combatente genérica e progressão extra do Ocultista: sem registro, causa não confirmada (hipótese:
  entregável não explicitado e afirmação sem suporte na resposta, ambos agora tratados pela entrega por seções e pela
  checagem de números da resposta).

### Limites de geração investigados (por leitura de código e configuração)
| Camada | Limite real |
|---|---|
| Ollama (geração) | sem `num_predict`; a saída é limitada pelo que sobra da janela: o prompt é ajustado a (janela − 2048) × 0,92, então sobram cerca de 3 mil tokens com prompt de 13 mil |
| Executor | `max_output_chars=4000` vale só para **observações** de código, não para a resposta final |
| Filho do sandbox | `repr` limitado a 20.000 apenas para objetos não JSON |
| Backend/render | sem corte |
| Frontend | sem corte da resposta (só prévias de `model_output` com 1.500) |

Conclusão: entregáveis longos não cabem numa única geração com janela de 16k. Por isso foi criada a **geração por
seções** (`write_section`), guardada fora do contexto e anexada à resposta. Não se aplica um limite uniforme de
tamanho.

### Sessão 6 — alterações
- `cognition/task.py` (novo): `TaskTracker` (plano, requisitos e restrições com estado, premissas, porte do
  entregável, seções, revisões), `budget_for` (orçamento de passos derivado do plano do modelo) e as ferramentas
  `plan_task`, `mark_requirement` e `write_section` (`Risk.COMPUTE`).
- `monitor.py`: progresso por requisito; orçamento recalculado quando o plano aparece; notas para plano ausente,
  requisito parado (lista os pendentes e sugere rever a interpretação) e lote de chamadas sem evidência nova;
  finalização `no_requirement_progress`; o plano abre a memória de trabalho.
- `answer.py`: `coverage` no `final_answer`; requisito pendente sem entrega nem declaração bloqueia; `review_delivery`
  com as dimensões fundamentação, matemática, completude, restrições e incerteza; número na resposta sem suporte →
  parcial; valores omitidos → parcial.
- Status novo **`partial`**: verificado, mas incompleto ou com alerta de entrega (não é recusa).
- `critic.py`: recebe pedido, requisitos e resposta entregue; devolve um veredito da entrega (`complete`, `partial`
  ou `off_target`).
- `brain.py`: instruções "ENTENDA O PEDIDO", comparação (critério, candidatos, mesmos dados, contagens), "RESPOSTA E
  TAMANHO"; data de hoje na tarefa; **continuação controlada** (`resume_from`: retoma plano, seções e evidências sem
  duplicar).
- `ingest.py` / `store.py` / `tools.py`: `promote_header`, `outline` por conteúdo, `read_page` sem páginas.
- Web: botão **"continuar o que falta"** com a lista de pendências; pílula "parcial"; pontuação no benchmark.
- `evaluation.py`: pontuação por requisito sobre a resposta entregue, `expected_values`, `must_not_include` como
  contradição, `score` fracionário, taxa de parciais e de planos. `diagnostics.py`: etapa `completude`.
- Casos: controlada com 14 casos (`multiplos_requisitos`, `comparacao_abrangente`; requisitos adicionados a
  `planejamento_risco`, `calculo_filtrado` e `conversao_valores`); geral com 14 casos (`multiplos_requisitos_geral`,
  `comparacao_completa_sensores`, `entregavel_extenso`). **Gabaritos só ficaram mais exigentes** (requisitos a mais),
  nunca mais fáceis. Os resultados da sessão 5 não são diretamente comparáveis.

### O que foi feito, por nível de teste
| Item | Nível |
|---|---|
| Rastreador, orçamento, monitor por requisito, avaliação da entrega, pontuação | determinístico |
| Laço completo com plano e seções, parcial → continuação sem duplicação | **simulado** (`ScriptedModel`) |
| Interface: parcial → "continuar o que falta" → verificada | Chromium com motor roteirizado (simulado) |
| `outline` por conteúdo, `read_page` sem páginas, promoção de cabeçalho | determinístico (fixtures geradas) |
| Inteligência com modelo real | **não executado**: nada desta sessão está validado com modelo real |

Testes: **88/88** aprovados (Linux, sem Docling, sem Ollama).

### Próxima tarefa prioritária
No Windows: `UPDATE.bat` → testes ok → `COMPARAR_MODELOS.bat <modelo> 2` com o crítico ligado (suítes controlada e
geral) → refazer as seis perguntas do chat (identificação, classes, Ocultista NEX 20%, criatura mais poderosa, ficha
de Combatente, Cartógrafo) → testar "continuar o que falta" numa resposta parcial → **Exportar diagnóstico** (ZIP com
as execuções do chat) e enviar. A próxima sessão confere se o modelo planeja de fato e se o progresso por requisito
contém o número de passos.

### Limitações (sessão 6)
- O plano depende do modelo. Sem `plan_task`, o sistema funciona como na sessão 5, com uma nota do monitor e um alerta
  de planejamento no diagnóstico.
- A checagem de números da resposta é mecânica: ignora inteiros de 0 a 10 e não entende unidades.
- O veredito de entrega do crítico depende de um segundo modelo e custa uma chamada.
- Subtarefas com contexto próprio continuam ⏳.
- Busca na web: apenas preparada no desenho (ARCHITECTURE §4b), **não implementada**.

## Estado anterior (sessão 5 — 02/12/2026)

Entrada: avaliação real no Windows (`avaliacao_20261202-133512`: qwen3.5:9b, num_ctx 16384, Docling 2.156,
"ORDEM PARANORMAL LIVRO DE REGRAS.pdf" com 330 páginas, 5.908 trechos e 32 tabelas), seis conversas livres e o log do
SETUP/START. Resultados relatados: testes no Windows 49 ok e 3 falhas; benchmark real 0/2 (gabaritos ainda com
"PREENCHA"); chat 2/6 verificadas; **todas** as respostas não verificadas pararam em exatamente 13 passos.

### Causas confirmadas (lidas nos registros reais, não supostas)
| Sintoma | Evidência no registro | Causa | Correção |
|---|---|---|---|
| Respostas truncadas, "'(' was never closed", 13 passos | tokens de entrada por chamada 3.376 → **16.296** (janela 16.384); a geração do passo 11 foi cortada no limite | **contexto saturado**: observações longas (trechos inteiros, prévias de tabela) acumulavam até a janela; o Ollama corta sem avisar | ajuste do contexto **antes de cada chamada** (compacta observações antigas preservando ids de evidência, reserva de saída), ferramentas compactas, trechos já vistos abreviados, saída do executor limitada a 4.000 caracteres (histórico completo guardado para verificação), registro de tokens por chamada e de truncamento |
| Texto livre "NÃO VERIFICADO" ao fim | `max steps reached` → o smolagents pede uma resposta livre fora do formato | **finalização** sem estrutura | finalização estruturada: memória de trabalho (ids lidos, buscas, saídas) → `final_answer` executado no sandbox → verificação → 1 nova tentativa |
| Passos desperdiçados, buscas e páginas repetidas | mesmas consultas e leituras após a evidência correta (d1:c536, p. 42, já vista no passo 2) | sem acompanhamento de **progresso** | `InvestigationMonitor`: orçamento adaptativo (passos extras só com progresso), estagnação (3 passos sem evidência/saída nova → síntese), notas de consulta repetida, resultado vazio e erros recorrentes |
| Verificação rejeitou "Bazuca III 10d8 x2 Médio I 2" (tabela t7) | a citação era de células de uma linha de tabela, não texto corrido | verificação de citação **literal demais para tabelas** | citação tabular aceita quando todas as células citadas estão na MESMA linha (`celula \| celula`); fora disso continua rejeitada |
| Valor esperado de 10d8 = 44 | fórmula `(n+1)*d/2` no código executado | premissa matemática errada sem conferência | instrução geral: validar fórmulas de forma independente (enumeração, simulação com `random`, caso trivial); o crítico recebe o **código executado** para checar premissas. *Eficácia não medida com modelo real.* |
| Busca só lexical | `ambiente.json`: `embed_model=''` com embeddinggemma instalado | embeddings desligados por padrão | `BRAINLAB_EMBED_MODEL=auto` (usa um modelo instalado com "embed" no nome), geração posterior para documentos já importados (botão na interface), falha de embedding vira aviso |
| 3 testes falhando no Windows | `IndexError` em `[t for t in tabs if 'Ferramentas' in t['title']][0]` com Docling instalado | testes dependiam do motor de PDF disponível; títulos de tabela do Docling vazios/genéricos | `tests/conftest.py` fixa pdfplumber e embeddings off nos testes; títulos de tabela do Docling = legenda, ou linha curta anterior na mesma página, ou seção (verificado com docling-core real) |
| "crítico: None", marcadores vazios na linha do tempo | veredito `None` exibido; eventos sem descrição | apresentação | vereditos normalizados (`sem_veredito`), só parcial/não sustentado aparecem; eventos novos descritos |
| WinError 10048 | porta 8765 ocupada pela instância anterior | START sempre subia outra instância | `/api/whoami`: se já é o Brain Lab, só abre o navegador; se é outro programa, usa a próxima porta livre; **nunca encerra processos** |
| venv perdido ao substituir a pasta | — | sem procedimento de atualização | `UPDATE.bat` (git pull ou ZIP; preserva `.venv`, `lab_data`, `brainlab.env`), `brainlab.env` para configurações locais |
| SETUP dizia "concluído" com testes falhando | — | código de saída ignorado | SETUP mostra "HÁ TESTES REPROVADOS" e sai com código 2 |
| Avisos de depreciação do Docling; `cryptography` ausente | log | — | avisos filtrados na conversão e no pytest; `cryptography>=3.1` nas dependências |
| Benchmark 0/2 | gabaritos com "PREENCHA" | casos inválidos foram executados e pontuados | casos com texto de preenchimento **não rodam** (CLI, API e interface) |

### Hipóteses NÃO confirmadas (dependem de rodar com modelo real no Windows)
- Que compactação + monitor + finalização estruturada aumentem a taxa de respostas verificadas e corretas.
- Que a instrução de validar fórmulas e o crítico com código evitem erros como o de 10d8.
- Que siglas (NEX → "Novo Experiência", VD → "Vitalidade") deixem de ser expandidas sem evidência: a instrução agora
  proíbe expandir sigla não definida no documento e manda procurar a definição, mas nada disso foi medido.
- Que "Vontade listada como atributo" e a falta de cobertura em comparações melhorem (instrução: cobrir TODOS os
  candidatos; ferramenta `outline` para listas e capítulos).
- Que a busca híbrida com embeddinggemma melhore a recuperação nesse livro.

### O que foi feito, por nível de teste
| Item | Nível |
|---|---|
| Ajuste de contexto, compactação, detecção de truncamento, contagem de tokens por chamada e acumulada | **simulado** (`ScriptedModel`) + determinístico |
| Monitor (estagnação, repetição, erros, orçamento) e finalização estruturada | determinístico + **simulado** |
| Verificação tabular por células, executor (pré-checagem de sintaxe, limite de saída, variáveis existentes) | determinístico |
| Títulos de tabela do Docling | **dependência real** (docling-core 2.109 num venv isolado, sem converter PDF) |
| Detecção de porta / instância | **dependência real** (uvicorn real) |
| Embeddings: cobertura, geração posterior, falha tolerada, resolução "auto" | determinístico (embedder falso; nenhum Ollama real) |
| Benchmark: validação, exploratórios, repetições, consistência, configuração, suíte geral, diagnóstico | determinístico + **simulado**; interface conferida no Chromium com motor roteirizado |
| Inteligência com modelo real | **não executado** (não há Ollama nem GPU aqui). Nada nesta sessão está validado com modelo real |

Testes: **73/73** aprovados (Linux, Python 3.13, sem Docling, sem Ollama). `.bat` revisados por leitura (não
executados: não há Windows aqui).

### Próxima tarefa prioritária
No Windows: `UPDATE.bat` (ou pull) → confirmar `SETUP`/testes sem falhas → `START.bat` → em "Busca semântica",
gerar embeddings do livro → rodar `COMPARAR_MODELOS.bat qwen3.5:9b 2` (suítes controlada e geral, 2 repetições) →
preencher `real_cases.json` com termos reais do livro (sem "PREENCHA") e rodar a suíte real ×2 → refazer as seis
perguntas do chat → enviar os ZIPs. A próxima sessão analisa as falhas pela etapa indicada no diagnóstico.

### Sessão 5 — alterações
- **Contexto** (`engines/smolagents_engine.py`): `_ObservedModel.fit` ajusta as mensagens a `(janela − reserva) × 0,92`
  com estimativa calibrada pelo `prompt_eval_count`; compacta primeiro observações antigas, depois recentes, depois
  pensamentos antigos, sempre mantendo os ids citáveis (`d1:c536`, `t7`); eventos `model` com tokens estimados,
  compactação, tokens reais e `truncated`; relatório por execução (`EngineOutput.context`).
- **Laço**: `core/contracts.py` ganha `Advice`, `RunMonitor` e `ReasoningEngine.run(..., monitor=None)` (opcional,
  compatível); `EngineOutput.finalization` e `context`. **Justificativa:** o motor precisa de um ponto neutro para
  aceitar orientação de processo e pedir síntese, sem que o núcleo conheça o smolagents. `cognition/monitor.py`
  (novo) implementa o monitor só com sinais estruturais (ids novos, saída nova, mensagens de erro, contagens).
- **Ferramentas** (`cognition/tools.py`): resultados compactos (`chunk_id`, `page`, `section`, `text`), trechos já
  vistos abreviados, tabelas resumidas com indicação de `load_table`, `outline()` (seções do documento com páginas),
  limites de `k` e de contexto.
- **Verificação** (`cognition/answer.py`): citação por células de uma linha de tabela; `render_details` separa a
  resposta natural dos detalhes técnicos. `cognition/critic.py`: recebe o código executado; vereditos normalizados.
- **Instruções** (`cognition/brain.py`): plano no primeiro passo, conhecido/faltante a cada passo, cobrir todos os
  candidatos, não expandir siglas não definidas, validar fórmulas, imprimir só o necessário, checar resultado vazio,
  citar tabela por células. Nenhuma regra de domínio, pergunta ou documento.
- **Executor** (`sandbox/`): pré-checagem `ast.parse` (aviso "código parece cortado"), saída limitada ao modelo com
  histórico completo, variáveis existentes informadas nos erros.
- **Recuperação** (`cognition/store.py`, `cli.py`): busca semântica com cache numpy; embeddings "auto"; cobertura e
  geração posterior (`/api/embeddings`).
- **Benchmark** (`evaluation.py`, `diagnostics.py`, `evals/`): validação de casos (rejeita "PREENCHA", grupos
  vazios, tipos desconhecidos, ids repetidos); casos exploratórios (rodam, não pontuam); `repeat` com consistência
  (concordância de acerto e de verificação, similaridade das respostas); configuração completa em `status.json`
  (modelos, num_ctx, temperatura, passos, PDF, embeddings, versões, Ollama, commit); linhas com resposta completa,
  finalização, pico de contexto, compactações, truncamentos, fontes e ferramentas; etapas novas `contexto`,
  `planejamento` e `finalizacao`; resultado errado sem sinal suficiente = `indeterminada` (não mais `compreensao`
  por padrão); suíte **geral** (`cases_geral.json` + `make_fixtures.main_geral`: calibração com sigla definida,
  cronograma com dependências, otimização sob orçamento em que a escolha gulosa erra, média ponderada, dados
  sujos, investigação entre documentos, ausência, 2 exploratórios) com gabaritos conferidos por cálculo
  independente num teste; `run_eval.py --suite --repeat --base` pula modelos não instalados; `COMPARAR_MODELOS.bat`.
- **Infraestrutura**: `conftest.py`, `UPDATE.bat`, `brainlab.env(.example)`, START com `brainlab.env` e detecção de
  instância, SETUP honesto, `cryptography`, filtros de depreciação, `BRAINLAB_PDF_ENGINE`, `BRAINLAB_EXTRA_STEPS`.
- **Interface**: resposta natural + "fontes, tipos de afirmação e verificação" recolhível; pico de tokens/janela,
  compactações, truncamentos e motivo da síntese; painel de busca semântica; suíte geral, repetições, "—" para
  exploratórios e tabela de consistência no benchmark.
- Testes novos: `tests/test_session5.py` (11) e `tests/test_session5_bench.py` (10).

### Limitações (sessão 5)
- Nenhuma melhoria cognitiva foi medida com modelo real. A estimativa de tokens antes da primeira chamada usa
  ~3,5 caracteres por token até ser calibrada pela resposta do Ollama.
- A compactação descarta texto de observações antigas: se o modelo precisar de um trecho antigo, deve relê-lo
  (os ids são preservados para isso).
- A comparação qwen3.5:9b × qwen3:14b × qwen2.5-coder:14b está **preparada**, não executada; nenhum modelo é
  instalado automaticamente.
- A similaridade entre respostas (difflib) mede estabilidade textual, não equivalência semântica.
- O diagnóstico por etapas continua sendo uma heurística declarada sobre o registro.

## Estado anterior (sessão 4 — 02/12/2026)

Primeira execução real no Windows (relato do usuário): Ollama, Qwen3.5:9b, RTX 5060 Ti 16 GB e Docling detectados
corretamente. Problemas relatados e **causas encontradas no código** (leitura + reprodução aqui, sem Windows):

| Sintoma relatado | Causa raiz | Correção |
|---|---|---|
| Importação de PDF parada em "Processando…" | `POST /api/docs` era `async` e chamava `store.add_file` **de forma síncrona dentro do laço de eventos** e **dentro da trava global de inferência**: o servidor inteiro congelava durante o Docling; não havia nenhum progresso emitido | importação vira operação em segundo plano (`?background=true`), fora da trava da GPU, com trava própria, progresso por etapa/lote, tempo decorrido e cancelamento; registro persistente na tabela `imports` |
| Avisos do RapidOCR de "resultado vazio" | Docling rodava com OCR em **todas** as páginas (padrão), inclusive as que já têm texto | camada de texto medida por página (pypdf); conversão em lotes de 8 páginas com `page_range`; **OCR só nos lotes com página sem texto** (o Docling preserva o texto nativo das demais áreas); logger do RapidOCR em ERROR; queda para pdfplumber por lote com aviso; aviso explícito de páginas sem texto quando não há OCR |
| Pergunta enviada antes do documento existir | nada verificava disponibilidade | `/api/ask` responde 409 com mensagem clara se há importação em andamento, se não há documentos ou se a fonte escolhida não existe; botão Enviar desabilitado com o motivo; documentos mostram "disponível" |
| Chat parado em "Investigando…" | a chamada ao modelo (minutos) não emitia eventos; a interface só mostrava o último evento | eventos ao vivo: modelo (início, tokens gerados, fim com tempo/tokens), execução de código (início/fim/erro), ferramentas com argumentos, passos, verificação, espera pela GPU; linha do tempo com cronômetro e botão cancelar |
| Não foi possível baixar a análise do benchmark | não existia endpoint de download (a interface só mostrava o caminho da pasta) e os relatórios só eram gravados **no fim** | relatório MD/JSON + `status.json` gravados (atomicamente) **após cada caso**; botões Markdown / JSON / ZIP; histórico de avaliações; interrompidas aparecem como "interrompida" com os resultados parciais |

| Item | Estado |
|---|---|
| Base SQLite: conexão por thread + WAL + busy_timeout; gravação de documento numa única transação com rollback (sem documento ou CSV pela metade); migração automática (`warnings`, `stats`) | ✅ testado (falha simulada no meio da gravação; leituras concorrentes durante importação) |
| Importação: etapas (analisando camada de texto → extraindo lote a lote → indexando → embeddings), fração, tempo, cancelamento, avisos por documento; importações interrompidas por queda do servidor marcadas na reinicialização | ✅ testado (Docling **simulado** para a política de OCR) |
| Cancelamento cooperativo (`cancel` opcional no contrato `ReasoningEngine.run`): antes de cada chamada ao modelo, durante o streaming do Ollama, antes de cada ferramenta, durante a execução de código (o processo-filho é encerrado) e entre casos do benchmark | ✅ testado (motor roteirizado, Ollama falso em streaming, executor real) |
| Benchmark: progresso por pergunta e modelo (índice/total, matriz modelo × caso, atividade atual), persistência incremental, cancelamento preservando o parcial, histórico, downloads MD/JSON/ZIP | ✅ testado + fluxo completo no Chromium com motor roteirizado |
| Testes | **52/52** (determinísticos + simulados). Modelo real: ainda **não executado por mim** (não há Ollama/GPU aqui) |
| Arquitetura cognitiva (instruções, ferramentas, verificação, laço) | **inalterada** (sem evidência de falha cognitiva; os problemas eram de infraestrutura) |

### Próxima tarefa prioritária
No Windows: `START.bat` → importar o PDF real (acompanhar etapas/tempo; conferir avisos de páginas sem texto) →
benchmark controlado com Qwen3.5:9b → benchmark real com os 2 casos históricos → baixar o ZIP da avaliação e o
diagnóstico completo e enviá-los. A próxima sessão corrige as falhas pela etapa indicada (nunca com regras
específicas).

### Sessão 4 — alterações
- `cognition/ingest.py`: pipeline de PDF em lotes com OCR sob demanda, progresso (`progress(etapa, fração, detalhe)`),
  cancelamento (`ImportCancelled`), `warnings`/`stats` no `ParsedDocument`; aviso de carregamento inicial do Docling.
- `cognition/store.py`: conexões por thread (WAL), transação atômica com limpeza de CSV, tabela `imports`
  (fila/processando/disponível/erro/cancelada/interrompida, etapa, progresso, job), `add_file(progress, cancel)`.
- `core/contracts.py`: `CancelToken`, `OperationCancelled`; `ReasoningEngine.run(..., cancel=None)` (opcional,
  compatível). **Justificativa:** cancelar operações demoradas exige que o motor pare entre etapas; sem isso o
  usuário só pode matar o servidor.
- `engines/smolagents_engine.py`: modelo observado (eventos de início/tokens/fim, sem alterar prompt nem resposta),
  cancelamento em ferramentas e passos (`agent.interrupt`). `sandbox/executor.py`: espera em fatias de 0,25 s com
  cancelamento e eventos `exec`. `shared/llm.py`: streaming cancelável do Ollama **somente quando há ganchos**
  (sem ganchos o pedido continua idêntico ao anterior, `stream: false`).
- `cognition/brain.py`: status `cancelled` (registro salvo). `evaluation.py`: persistência incremental atômica,
  eventos `start/prepare/case/activity/end`, cancelamento, `history()` com detecção de interrompidas.
- `web/app.py`: importação em segundo plano, `/api/imports`, `/api/jobs` (lista), `/api/jobs/{id}/cancel`, espera
  informada pela trava de inferência, 409 para perguntas sem documento disponível, `/api/evals`,
  `/api/evals/{id}`, `/report.md`, `/report.json`, `/download.zip`, limite de eventos por job, mensagens de erro.
- `web/static/index.html`: cartões de importação (etapa, barra, tempo, cancelar, erros), estado dos documentos,
  envio bloqueado com motivo, linha do tempo ao vivo da investigação com cancelar, progresso do benchmark
  (barra, matriz, atividade), downloads, histórico, retomada do acompanhamento ao recarregar a página, erro claro
  quando o servidor não responde.
- `cli.py ingest`: progresso por etapa e avisos. `evals/run_eval.py`: progresso `[i/total]`, Ctrl+C preserva parcial.
- `tests/test_session4.py`: 14 testes novos.

### Limitações (sessão 4)
- Nada foi executado em Windows nem com Docling/RapidOCR reais (não instalados aqui): a política "OCR só onde falta
  texto" foi testada com Docling **simulado**; a qualidade do OCR e o tempo real por lote precisam ser medidos aí.
- A primeira conversão do Docling carrega modelos (pode levar minutos); a interface informa, mas não há fração
  dentro de um lote. O cancelamento de importação acontece entre lotes (até ~8 páginas de atraso).
- O cancelamento durante a geração depende do streaming do Ollama; o crítico semântico opcional não é cancelável
  no meio da chamada.
- Avaliações e importações são retomadas apenas como registro (não continuam sozinhas após reiniciar o servidor).

## Estado anterior (sessão 3 — 02/12/2026)

| Item | Estado |
|---|---|
| Instalação e inicialização no Windows: `brainlab/SETUP.bat`, `brainlab/START.bat` | ✅ escritos (CRLF); **não executados num Windows real** |
| Verificação de ambiente (`cli doctor`, `/api/health`): Python, dependências, Ollama (versão), modelos, GPU (nvidia-smi), pasta de dados | ✅ testado contra Ollama falso |
| Modelos: usa os instalados (padrão ausente → primeiro instalado); instalação opcional pela interface (`/api/pull`) | ✅ testado contra Ollama falso |
| Benchmark pela interface: suíte controlada ou **real** (documentos importados + casos JSON editáveis) | ✅ testado com motor roteirizado |
| Diagnóstico por etapa (`diagnostics.py`): modelo → ferramentas → execução → extração → recuperação → compreensão → verificação | ✅ 9 testes |
| Exportação de diagnóstico completo (ZIP: ambiente, registros, relatórios, resumo de falhas, aviso de privacidade) | ✅ testado |
| `CLAUDE.md` com diretrizes permanentes | ✅ |
| Testes | **38/38** (determinísticos + simulados). Modelo real: **ainda nunca executado** |
| Arquitetura e competências | inalteradas nesta sessão (por decisão) |

### Próxima tarefa prioritária
No Windows: `SETUP.bat` → `START.bat` → benchmark controlado com os modelos disponíveis → importar o livro real →
benchmark real com os 2 casos históricos → **Exportar diagnóstico** e enviar o ZIP. A próxima sessão parte desse ZIP
para corrigir falhas na etapa indicada (nunca com regras específicas).

### Sessão 3 — alterações
- Novos: `brainlab/SETUP.bat`, `brainlab/START.bat`, `brainlab/.gitattributes`, `campanario_lab/diagnostics.py`,
  `campanario_lab/shared/health.py`, `tests/test_session3.py`, `CLAUDE.md`.
- Alterados: `web/app.py` (health, pull, cases, diagnosis, benchmark real, ZIP completo, busca de registros do
  benchmark), `web/static/index.html` (painel de ambiente, instalação de modelo, benchmark real, aba Diagnóstico),
  `evaluation.py` (base atual, diagnóstico e etapa da falha por caso, falhas por etapa no relatório, fábrica
  injetável), `cognition/store.py` (`contains`), `cli.py` (`doctor`, `web --open`).
- Limitações: os .bat não foram executados em Windows (não há Windows neste ambiente); o diagnóstico é uma
  heurística sobre o registro e depende do gabarito para separar extração, recuperação e compreensão; o Docling
  continua não testado; o processo-filho do sandbox não tem limite de memória no Windows.

## Estado anterior (sessão 2)


| Item | Estado |
|---|---|
| Núcleo desacoplado (`core/`: ToolSpec, Risk, ReasoningEngine, RunEvent, EvidenceLedger) | ✅ (teste garante que core/cognition não importam smolagents) |
| Motor: smolagents CodeAgent atrás de `ReasoningEngine` (`engines/`) | ✅ |
| Execução de código em processo isolado (`sandbox/`) | ✅ testado contra 8 vetores de fuga + travamento |
| Verificação revisada (6 tipos, bloqueio × alerta, cálculo conferido contra saídas reais) + crítico semântico opcional | ✅ determinístico; crítico ⏳ não executado com modelo real |
| Seleção de modelos (`shared/models.py`: instalados, VRAM via /api/ps, perfis) | ✅ (sem Ollama aqui: lista vazia, testado) |
| Escopo de fontes selecionáveis | ✅ testado |
| Interface web do laboratório (`brainlab web`) | ✅ testada com motor roteirizado + captura de tela |
| Avaliação multi-modelo (12 casos controlados + modelo para casos reais) | ✅ pronta; **nunca executada com modelo real** |
| Testes | **27/27** (determinísticos + simulados) |
| Execution/Perception/Communication, memória, personas, Auto Forge | ⏳ só arquitetura (de propósito) |

### Próxima tarefa (sessão 2)
**Rodar a avaliação com modelos reais no Windows** (VALIDATION_PROTOCOL §5) e enviar `report.md` + diagnóstico ZIP.
Sem isso, nenhuma afirmação sobre a inteligência do sistema é sustentável.

---

## Sessão 2 — revisão crítica e consolidação

### Autocrítica da sessão 1 (o que estava errado ou frágil)
| Problema | Evidência | Correção |
|---|---|---|
| **Executor inseguro**: o código gerado lia e gravava qualquer arquivo via `pandas.read_csv`/`to_csv`/`numpy.loadtxt` | probe reproduzido (leitura de /etc/hostname, gravação em /tmp) | `SubprocessExecutor`: processo-filho, RPC, E/S e rede bloqueadas, numpy fora, rlimits (Linux), kill por timeout |
| Timeout não interrompia o código (thread) | documentação do smolagents + teste | kill do processo; estado reconstituído |
| Acoplamento: ferramentas eram subclasses de `smolagents.Tool`; a verificação lia a memória do smolagents | leitura do código | `ToolSpec` neutro + adaptador; a verificação recebe observações via contrato |
| Verificação exigia fonte em toda inferência; "computed" aceitava qualquer código executado | revisão | inferência apoiada em `basis` + `reasoning`; `computed` exige que o número tenha aparecido nas saídas; `estimate` adicionado; alertas não bloqueiam; resposta com pendência entregue marcada |
| Descarte apressado de AnythingLLM/Open WebUI/Khoj | revisão | reavaliados como fontes de componentes (TECHNOLOGY_MAP) |
| Avaliação estreita (8 casos), sem ambiguidade, injeção ou planejamento | revisão | 12 casos + multi-modelo + recursos + suíte real |

### Respostas às perguntas de revisão
- **O smolagents é a melhor fundação?** Como *implementação do laço*, é a melhor opção avaliada para análise de
  dados (código > JSON para compor operações). Como *fundação do sistema*, não: a fundação são os contratos do
  núcleo. Decisão: o smolagents fica como motor substituível.
- **Dependência do modelo:** alta. O modelo precisa gerar Python, seguir o formato e decidir. Isso é inerente a
  qualquer sistema que "pensa" com um LLM; a mitigação é medir (avaliação multi-modelo) e manter um motor
  alternativo como plano B.
- **Raciocínio complexo / planejamento:** o laço permite. O limite prático é o contexto (16k em local). Desenho:
  subtarefas com contexto próprio usando o mesmo motor (ARCHITECTURE §6).
- **Generalização:** nenhuma regra depende do domínio. Só será comprovada com modelo real + documentos inéditos.
- **Risco de repetir o legado:** existe se voltarmos a corrigir falhas com regras específicas. Proibido no núcleo
  (ver os riscos no ROADMAP).

### Projetos inspecionados nesta sessão
Código lido: Khoj (laço de pesquisa, sandbox de código externo), mem0 (ADD/UPDATE/DELETE/NONE), Graphiti (validade
temporal), GPT Researcher (planejar → subperguntas → relatório), smolagents (executores, limites). Detalhes e níveis
de evidência em TECHNOLOGY_MAP.md.

### Medições
- Prompt do agente: ~3,2 mil tokens no 1º passo, +300 a 500 por passo (modelo roteirizado, estimativa de 4
  caracteres por token).
- Sandbox: arranque do processo-filho ~0,6 s; travamento encerrado no tempo configurado; recuperação automática.

### Limitações conhecidas (novas)
- No Windows não há limite de memória/CPU do processo-filho (só timeout). Para escrita/execução geral será
  necessário Docker/WSL2 ou Job Objects.
- Multiprocessing `spawn`: scripts próprios que usem o motor precisam de `if __name__ == "__main__":` (a CLI e o
  servidor já cumprem).
- O crítico semântico e o caso de injeção ainda não foram exercitados com modelo real.
- A interface não tem autenticação: escuta só em 127.0.0.1.

---

# Histórico — Sessão 1

## 1. Auditoria do legado (R3.23)

Escopo lido: documento de conceito V3.1, `AUDIT_PROGRESS.md`, CHANGELOGs, fluxo `chat/service.py::stream_turn`,
`chat/document_intent.py`, `utilities/table_analysis.py`, `model/`. 196 arquivos Python, ~34 mil linhas.
O ZIP enviado é idêntico ao repositório (exceto artefatos de build Android).

### Causa-raiz (comprovada por leitura de código)
**O modelo de linguagem nunca trabalhou com os dados. Ele só redigia o texto final.**

1. `ModelRequest` (`model/protocol.py`) não tem ferramentas; o adaptador Ollama só faz streaming de texto.
   O modelo não pode pedir mais evidências, ler a página vizinha, carregar uma tabela, calcular ou tentar de novo.
2. Toda a "compreensão" fica em heurísticas antes do modelo: `stream_turn` decide o caminho com regex
   (`document_request`, `implicit_document_request`, `web_intent.decide`, `_NO_WEB`, `_QUESTION`,
   `is_data_request`, `standalone_wake_target`, `capability_router.plan`). 15 módulos usam `re.compile`
   para intenção/roteamento.
3. A análise foi codificada à mão: `table_analysis.py` tem um dicionário de adjetivos
   (`'forte' -> ('forca','max')`, 7 temas), e `investigation.py` tem 6 estratégias fixas.
4. Consequência, e isso explica os **dois** sintomas:
   - quando a heurística não reconhece a pergunta → o modelo responde com o que já sabe → **invenção**
     (caso do Ocultista; achado #6 do AUDIT: `model_calls=1`, resposta inventada);
   - quando reconhece, mas não sabe analisar → o portão de evidência bloqueia → **recusa**
     (caso da "arma mais forte": `compare_items` → "0 itens comparáveis" → `DocumentLookupFailure`).
   Cada correção (R3.16 → R3.23) acrescentou mais um caso especial. Isso não generaliza para documentos inéditos.

### Outros problemas comprovados
- `chat/service.py` tem 1741 linhas; um único turno passa por wake word, web, ZIM, documento, dados, cérebros,
  guarda, auditoria e personas. É difícil saber qual camada produziu uma resposta.
- Validação com modelos simulados: 23 arquivos de teste usam `FakeModelProvider`. O próprio AUDIT declara que
  nunca houve medição com Ollama real nem com o livro real.
- O escopo cresceu (Ren'Py factory, mapas, Android, voz) antes do núcleo factual ser validado.

### Hipóteses verificadas e descartadas
- *Truncamento por `num_ctx`*: o adaptador legado envia `num_ctx` quando `model_context_window` está
  configurado (`config.py:148`). Não é a causa provável; o Brain Lab envia esse valor sempre.

### Hipóteses NÃO verificadas (dependem do PDF real)
- O PDF real de Ordem Paranormal pode ter tabelas como imagem ou com um layout que `pypdf` desmonta.
  O legado extraía só texto (`pypdf`). Para testar, ingerir o livro com Docling no Brain Lab (`brainlab docs`)
  e conferir se a tabela de progressão aparece estruturada.

### Inventário (destino no novo sistema)
| Componente legado | Classificação | Destino |
|---|---|---|
| Roteamento por regex (`document_intent`, `web_intent`, `data_intent`, `agents/router`) | introduz o problema | **descartar** da cognição (no máximo um atalho opcional para comandos como `/pesquisar`) |
| `table_analysis.py` / `investigation.py` (estratégias fixas) | parcial, não generaliza | **substituído** por pandas + agente; a ideia de tabelas tipadas continua |
| Busca FTS5/BM25 com stemming leve | funciona | **reimplementado** de forma compacta em `brainlab/.../store.py` |
| `action_claims.py`, `chat/trace.py` | boa ideia | conceito reaproveitado: ledger de evidências + registro JSON por execução |
| Adaptador Ollama (`think` no nível superior, `num_ctx`) | funciona | conhecimento reaproveitado em `shared/llm.py` |
| Kiwix/ZIM (Wikipedia offline), Meilisearch, SearXNG | não auditados a fundo | **futuras ferramentas** do Cognition Brain (busca externa/offline) |
| Voz, mapas, Android, Field PWA, Ren'Py | fora do núcleo | Perception/Communication/Apps; reavaliar depois das fases 1–3 |
| Agentes Morgana/Todd (`agents/`) | personas | fase 6; o núcleo não depende delas |

---

## 2. Open source: por que se reconstruía tudo e o que reutilizar

**Diagnóstico:** o legado tentou *imitar resultados* dos projetos externos (busca, citações, guardas) com
código próprio, sem adotar o princípio comum a todos eles: **o LLM opera num laço com ferramentas**
(raciocinar → agir → observar → repetir). Faltando esse laço, cada competência exigia mais código especial.

Análise por arquitetura (baseada na documentação pública e no conhecimento dos projetos; a engenharia reversa em
código-fonte nesta sessão foi feita **só no smolagents**, instalado e inspecionado):

| Projeto | Licença | O que faz bem | Decisão |
|---|---|---|---|
| **smolagents** (HF) | Apache-2.0 | CodeAgent: o modelo age escrevendo Python que chama ferramentas e manipula dados; interpretador AST restrito; `final_answer_checks`; memória de passos | **ADOTADO como motor** do Cognition Brain |
| **Docling** (IBM) | MIT | layout de PDF, tabelas estruturadas (TableFormer), OCR, DOCX/PPTX/HTML | **ADOTADO** como extrator preferencial (opcional; baixa modelos na 1ª execução) |
| **pdfplumber** | MIT | tabelas em PDF digital, leve | **ADOTADO** como alternativa quando o Docling não está instalado |
| Pydantic AI | MIT | saída tipada, ferramentas tipadas | não adotado agora (pydantic já valida o contrato); candidato se trocarmos o laço para tool-calling JSON |
| GPT Researcher | Apache-2.0 | planejador → subperguntas → pesquisa paralela → relatório | **referência** para a ferramenta de pesquisa web (próximas etapas) |
| Open Interpreter / OpenHands | AGPL-3.0 / MIT | execução de código, agente de engenharia em sandbox | referência para o Execution Brain e o Auto Forge (OpenHands: sandbox Docker + edição + testes) |
| RAGFlow | Apache-2.0 | "deep document understanding", chunking por template | pesado (Docker, ES/Infinity); ideia já coberta pelo Docling |
| AnythingLLM / Open WebUI / Khoj | MIT / BSD-3* / AGPL-3.0 | produtos completos (UI + RAG + agentes) | não usar como núcleo: o RAG deles é "recupera trechos → responde" de uma só vez, que é justamente o padrão que falhou. Open WebUI pode servir de **interface** futura via API |

\* Open WebUI tem cláusula de marca nas versões recentes; confira antes de redistribuir.

---

## 3. Arquitetura do Brain Lab

```
brainlab/
  campanario_lab/
    shared/        infraestrutura comum aos 4 cérebros: config, adaptadores de modelo (Ollama nativo)
    cognition/
      ingest.py    PDF(Docling→pdfplumber) DOCX XLSX CSV MD → blocos de texto + TABELAS (DataFrame)
      store.py     SQLite: trechos (FTS5 sem acentos) + tabelas (CSV) + embeddings opcionais; busca híbrida RRF
      tools.py     ferramentas reais do agente + EvidenceLedger (tudo que foi lido de fato)
      answer.py    contrato epistêmico + verificação mecânica
      brain.py     CodeAgent (smolagents) + instruções de método + registro JSON por execução
    cli.py         ingest | docs | ask | check
  evals/           fixtures inéditas geradas + 8 casos + run_eval.py (modelo real)
  tests/           testes sem LLM (mecânica, não inteligência)
```

**Fluxo de uma pergunta:** pergunta → CodeAgent decide (sem regex) → `list_documents`/`list_tables`/
`search_documents`/`read_context`/`read_page`/`load_table` → código pandas executado de verdade → observações →
novas buscas ou cálculos, se necessário → `final_answer(dict)` → **verificação**:
- `documented` exige fonte **lida nesta execução** e `quote` literal presente nela;
- `computed` exige código executado sem erro;
- `inferred` exige fontes; `hypothesis`/`unknown` são permitidos;
- responder só "desconhecido" sem ≥2 buscas ou sem carregar tabela é **rejeitado** (contra a recusa preguiçosa).
Se a verificação reprovar, o erro volta ao agente, que corrige (testado). Se o limite de passos acabar, a resposta
sai marcada como `[NAO VERIFICADO]`.

**Decisões técnicas**
- *CodeAgent em vez de tool-calling JSON*: analisar dados exige compor operações (filtrar, converter notação,
  ordenar). Em código isso é natural; em JSON exigiria uma ferramenta para cada operação, e voltaríamos às
  heurísticas.
- *API nativa `/api/chat` do Ollama* (adaptador próprio de cerca de 40 linhas) em vez do endpoint compatível com
  OpenAI: só a nativa aceita `num_ctx`. Sem isso, o Ollama corta o prompt sem avisar.
- *Nenhum classificador de intenção.* Palavras funcionais (stopwords) só ajudam o BM25.
- *Personas ausentes por construção*: as instruções são neutras; uma persona futura só mudará a expressão da
  resposta já verificada.
- *Preparado para o Auto Forge*: o registro JSON de cada execução (código, observações, erros, ferramentas) e os
  evals reprodutíveis formam a base para comparar uma versão com a anterior.

**Dependências:** smolagents 1.26, pandas, openpyxl, python-docx, pypdf, pdfplumber, httpx, pydantic;
opcional: docling. Dev: pytest, reportlab. Modelo: Ollama (`qwen3:14b` sugerido para 16 GB; alternativa
`qwen2.5-coder:14b`); embeddings opcionais `nomic-embed-text` ou `bge-m3`.

---

## 4. Resultados de testes (sessão 1, Linux, Python 3.12, sem GPU/Ollama)

`python -m pytest -q` → **9 passed**
- ingestão real de PDF (pdfplumber), DOCX, XLSX e MD com tabelas como DataFrames (colunas e linhas conferidas);
- deduplicação por hash; busca sem acento e com flexão;
- ferramentas registram evidências; a verificação rejeita fonte não lida, citação inventada, "desconhecido" sem
  investigação e `computed` sem código;
- laço completo com `ScriptedModel`: list_tables → load_table → cálculo pandas executado → resposta com fonte falsa
  **rejeitada** → corrigida → `status=ok`;
- contrato HTTP do adaptador Ollama contra um servidor falso (`num_ctx`, `stop`, papéis).

**Não validado:** competência com modelo real (este ambiente não tem acesso a ollama.com nem a huggingface.co);
o caminho Docling (não instalável aqui: torch + modelos do HF); embeddings.

---

## 5. Limitações conhecidas
- O executor local do smolagents restringe imports e operações, mas **não é um sandbox de SO**. Ele serve para
  analisar dados no Lab. Executar código arbitrário (Execution Brain) exige um sandbox de verdade (Docker/WSL ou
  processo isolado).
- pdfplumber: o texto de cada página fica antes das tabelas da página (a ordem fina se perde) e tabelas sem bordas
  podem não ser detectadas. Docling resolve melhor.
- PDFs escaneados exigem Docling com OCR.
- Busca semântica: implementada, mas não medida. Cosseno em Python puro (adequado até dezenas de milhares de
  trechos).
- Ainda não há memória persistente nem pesquisa web no Cognition Brain.

---

## 6. Próxima tarefa prioritária
1. **No Windows:** `powershell -ExecutionPolicy Bypass -File brainlab\scripts\setup_windows.ps1 -Docling`
   e depois `python evals\run_eval.py`. Envie `report.md` e os JSON de `lab_data/evals/<data>/runs/`
   dos casos que falharem.
2. Ingerir o **livro real** (`brainlab ingest livro.pdf`, depois `brainlab docs`) e fazer as duas perguntas
   históricas (o que o Ocultista recebe com 20% de NEX; qual a arma mais forte). Comparar com o legado.
3. Com base nos resultados: ajustar as instruções e as ferramentas (não o roteamento), testar 2 modelos
   (qwen3:14b × qwen2.5-coder:14b) e ligar os embeddings se a cobertura da busca for baixa.
4. Depois: ferramenta de pesquisa web/offline (SearXNG / Kiwix) com o mesmo ledger; memória persistente;
   e então o Execution Brain com sandbox real.
