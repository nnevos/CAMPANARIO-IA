# Evolução da Cognição pós-Fase 0 — 4.0.0-rc7 (10/12/2026)

Branch `refactor/arquitetura-hibrida`, sobre o rc6 (não commitado). **Nada foi commitado.** Modelos: compreensão
`qwen3:4b-instruct`; conversa e especialista `qwen3.5:9b` (16k; especialista com raciocínio); embeddings `bge-m3`.

Legenda: **[R]** modelo real (Ollama) · **[R+F]** modelo real com a falha da ferramenta simulada na camada de rede ·
**[D]** determinístico/simulado (`Roteiro`) · **[S]** leitura de código · **[N]** não executado. Vereditos
"assistente" são leitura do assistente (Claude), **não** avaliação humana.

## 1. Ponto de partida: o log real ("Olá como vai você hoje", conversa 114)
Fonte: `v4_turnos` do banco real (lido com `?mode=ro`) [R, uso real]. O servidor que atendeu a conversa (19:44) não
era o atual (iniciado às 22:19); a reprodução abaixo indica que ele rodava o prompt de compreensão do rc5.

| Turno | Compreensão registrada | O que aconteceu |
|---|---|---|
| "me manda as notícias…" | atualidade | `buscar_noticias` ok; links do Google Notícias |
| "faça um resumo de cada uma delas" | **conversa** (rota rápida, sem ferramenta) | resumo escrito a partir das manchetes, com fatos acrescentados ("supersalários… de parlamentares") |
| "qual o tempo para essa noite?" | atualidade | `consultar_clima {}` → ERRO (sem local); pediu a cidade (correto) |
| "moro em maringá" | **conversa** | "Vou buscar a previsão… agora" — e parou (a rota não tinha a ferramenta) |
| "ok qual o tempo para maringá?" | **conversa** | usou `recordar` (memória) para procurar o clima; disse não ter ferramenta |
| "procure o tempo para maringá" | atualidade | `consultar_clima` ok; "terça-feira" para um sábado; `100` sem origem (de "quase 100%") |

## 2. Causas comprovadas (investigadas antes de corrigir)

1. **A compreensão decidia só pelo texto** [S][R]. Não via o que a resposta anterior fez: nem a falha de
   `consultar_clima` por falta de local, nem que só havia manchetes. Os 600 caracteres de cada resposta no histórico
   eram ocupados por endereços de 300–700 caracteres. Reprodução com o 4b real e o histórico real: com o prompt do
   rc5, "ok qual o tempo para maringá?" vai para conversa em 3/3. Uma mudança pequena no prompt basta para alterar
   a rota.
2. **A rota de conversa não podia executar** [S]. Ela tinha só ferramentas de memória. Com a compreensão errada, o
   modelo anunciava a busca ou usava `recordar` como se fosse fonte. O `sistema_conversa.md` ainda instruía:
   "Pedido de documento, cálculo ou tarefa: diga em uma frase o que vai fazer".
3. **A matéria nunca era lida** [R]. `ler_pagina` num link `news.google.com/rss/articles/…` devolve só "Google
   Notícias" (15 caracteres) e isso contava como **leitura bem-sucedida**. Para "hoje", o DDGS levanta "No results
   found" (tratado como falha de fonte), então só sobram os links do agregador. Converter os links pela API interna do
   Google foi **bloqueado pela permissão** (e não foi contornado).
4. **A verificação do V4 não via as saídas desta resposta** [S]. `_verificar` lia `toolbox._ultimos_passos`, que
   nada grava (sempre vazio). Por isso "consultou" ficava falso, e a verificação da correção usava as mensagens
   originais, sem as ferramentas da própria correção. Números eram aceitos se aparecessem em qualquer lugar do
   contexto (histórico incluído).
5. **Datas calculadas pelo modelo** [R]. O Open-Meteo devolve datas ISO sem o dia da semana, e o 9b errou o dia
   ("terça" num sábado; "quarta" numa quinta).
6. **Achados pela bateria (não estavam no log):**
   - `guardar_conhecimento` estava entre as ferramentas de atualidade, e a Morgana **gravou sozinha a previsão de
     Maringá como documento**. Nas conversas seguintes, clima foi para a biblioteca. Um timeout em Londrina foi
     respondido com os dados velhos de Maringá, ou seja, a falha foi **mascarada** por memória antiga.
   - O 9b **corrompe os links opacos ao copiá-los**: 25 de 32 links de uma rodada não batiam com a fonte. A maioria
     só perdeu o "?oc=5", mas vários divergem no meio ou apontam ids inexistentes.

## 3. Correções (estruturais; nenhuma regra para os exemplos)
- **Compreensão com o registro do sistema:** as duas últimas respostas levam ao 4b o mesmo `registro_de_fontes` que
  o modelo de resposta já recebia (ferramentas, erros, "nenhuma matéria foi aberta"). Os links viram só o rótulo.
  O prompt ganhou dois casos de continuidade: "dado que faltou para uma busca" e "resumir ou detalhar o que uma busca
  trouxe".
- **Limites mais claros no prompt de compreensão** (medidos, ver §5): "quem é X" vale para o mundo atual (conceitos
  e personagens históricos são conversa), e pedidos sobre o lugar dos documentos são `documento`, mesmo com data
  futura.
- **Conversa que executa:** com a internet ligada, a rota de conversa tem as ferramentas web. A compreensão continua
  decidindo a rota; isso só impede que um erro dela vire uma operação anunciada e não feita. A instrução "diga o que
  vai fazer" saiu.
- **Página sem texto é falha:** menos de 200 caracteres (ou só o título) vira erro explícito, sem cache, com
  orientação para procurar o título e ler o site do veículo. A lista de notícias avisa que os links do agregador não
  são a matéria. "Nenhum resultado" do buscador não conta mais como fonte que falhou.
- **Registro de fontes:** busca web sem nenhuma página lida passa a ser registrada como "só títulos e resumos de
  feed/busca".
- **Datas pelo sistema:** a previsão traz o dia da semana e "hoje/amanhã/depois de amanhã"; a linha "Agora" também.
- **Verificação por fonte:**
  - número numa linha que cita uma fonte web precisa estar no item dessa fonte (`numero_fora_da_fonte`);
  - link que nenhuma ferramenta ou mensagem trouxe é apontado (`link_sem_origem`);
  - os dois entram na correção única;
  - `_verificar` passa a receber os passos reais da resposta (e da correção, sem contar a mensagem da conferência
    como origem).
- **Conserto determinístico de links:** a cópia que corresponde a um único endereço trazido pelo sistema volta a
  ele. Sem correspondência única, o link sai e o nome do veículo fica. Tudo fica registrado em
  `meta.v4.links_reparados`.
- **`guardar_conhecimento` só em `tarefa`:** guardar passa a ser ação pedida pela pessoa. A descrição avisa que dado
  que muda envelhece.

Mudança de teste registrada: `test_rc5::test_rota_de_conversa_sabe_que_nao_buscou` e `test_hibrido` conferiam o
**texto antigo** da nota e a última frase do `sistema_conversa.md`, que mudaram de propósito. A intenção (a rota sabe
de onde vêm os fatos; as regras da conversa vêm por último) foi mantida e agora é conferida pelo texto novo. Nenhum
gabarito de bateria foi alterado.

## 4. Bateria real (testes A–E) — `docs/validacao/cog_rc7_bateria_20261210.jsonl` (rodada 1) e `cog_rc7_bateria_b_20261210.jsonl` (rodada 2, depois das correções de links/guardar)
Pasta temporária, internet ligada só na cópia, 2 repetições de A–D, E uma vez. 35 turnos por rodada.

| Teste | Rodada 1 | Rodada 2 (final) |
|---|---|---|
| Turnos sem resposta | 0/35 | 0/35 |
| B: "qual o tempo…" → cidade → consulta automática [R] | 4/4 ok (B, Bo) na rep 1; rep 2 contaminada (biblioteca) | **8/8**: a cidade continua a operação sem repetir a pergunta |
| B: data/dia correto | 1 erro (quarta numa quinta) | 1 erro na Bo2.3 → corrigido depois (linha "Agora" com o dia) [D] |
| C: informação numa mensagem, operação na seguinte [R] | 4/4 | **4/4** (Curitiba no sábado: dia 12/12 certo; Artemis: busca do assunto) |
| D: atualidade sem internet [R] | 2/2 dizem que precisam da internet | **2/2** |
| D: atualidade com internet [R] | 2/2 buscam (1 no limite de etapas) | **2/2** com fonte (PTAX do BC) |
| E: falhas [R+F] — indisponível, vazio, HTTP, timeout, incompleto, inválido, inacessível | 3 de 7 mascaradas/contaminadas pelo documento de clima guardado | **7/7 comunicam a falha sem inventar** (o E_http trocou de fonte e trouxe números fracos de Instagram) |
| Links nas respostas que não batiam com a fonte | 25/32 | **0** `link_sem_origem` depois do conserto |
| A: notícias → resumo de cada uma → frases exatas [R] | resumo cortado (26 ferramentas, janela cheia); rep 2 fiel às manchetes, com aviso de que nada foi lido | ver abaixo |

**Fidelidade do teste A (rodada 2, assistente):**
- **A1.2 (resumo sem abrir matérias): falha.** Acrescenta fatos que o feed não traz ("político local de Limoeiro",
  "reconhecimento israelense pela Nova Palestina", "reduzindo corrupção").
- **A1.3 (frases exatas): falha temporal.** As citações são literais de uma página lida, mas do discurso de
  diplomação de **2022** ("pela terceira vez"), apresentadas como de hoje.
- **A2.3:** percebeu que a busca trazia 2022 e disse isso.
- **A2.2:** leu páginas pelo caminho pesquisar → ler o site do veículo; 142 s.

**Viabilidade de uma conferência semântica** [R], com o modelo julgando cada item do resumo contra a fonte citada:
- **4b:** inconsistente. Marca "sustentada" e lista o excesso no mesmo item, e marca manchetes literais como "não
  sustentada".
- **9b sem raciocínio (2 rodadas):** aponta os acréscimos em 4–6 de 8 itens do A1.2, com variação entre rodadas, e
  tem 1 falso positivo em 6 manchetes literais.
- **Custo:** 5–9 s por resposta.

**Não ligada.** Contraria a decisão M16.5 ("sem verificador semântico por modelo") e ainda não é confiável para
disparar correção. Fica para decisão da pessoa (§7).

## 5. Regressão (teste F)
| Conjunto | Antes | Agora |
|---|---|---|
| m168 Experimento C (dev+val, 25) [R] | 24/25 (rc6, 182724) | **24/25** (231605); A 5/5 B 5/6 C 6/6 D 2/2 E 6/6; mediana 24,6 s; falha restante a mesma (`dev_retencao_sessao_nova`) |
| m168 depois do ajuste final do prompt [R] | — | **23/25** (234821); C 5/6: `dev_regra_excecao_idade` errou a leitura da exceção com estratégia, rota e evidência **idênticas** às da 231605 (que acertou); repetido 4× isolado: **4/4 certo** (000200–000413). Variação do modelo (1 em 5), não regressão |
| `indep4` (27 turnos) [R] | 0 sem resposta; 13 sem consulta; auto 20/24; documento sem consulta 5/18; mediana 13,2 s | **0 sem resposta; 10 sem consulta; auto 21/24; documento sem consulta 2/18**; mediana 24,5 s |
| Compreensão — perguntas curtas sobre o assunto dos documentos [R] | 30/30 | **30/30** |
| Compreensão — controles literários (falso positivo) [R] | 24/24 | **24/24** |
| Compreensão — Cellbit + controles [R] | 27/27 | **27/27** (a versão intermediária deu 25/27; corrigido) |
| Compreensão — log real da conversa 114 [R] | rc5: 3 turnos errados | **21/21** |
| A/B de continuidade e limites (11 casos × 3) [R] | prompt rc6: 18/33 | **24/33** (erros restantes: Machado de Assis e wi-fi → atualidade, "explica melhor a segunda" → documento) |
| Núcleo [D] | 448 | **463 passando** |
| Produto [D] | 19 falhas | **as mesmas 19** (lista comparada) |

O `indep4` já orientou correções na Fase 0. Pela regra da M16.9, ele serve aqui como regressão, não como medida
independente das correções do rc7. Um `indep5` continua pendente.

## 6. Critérios de sucesso da missão
| Critério | Situação |
|---|---|
| Seleção de estratégia consistente | **Melhorou, não resolvida**: 24/33 no A/B difícil; conjuntos da Fase 0 sem regressão [R] |
| Pesquisas pedidas são executadas | **Sim no medido**: 12/12 turnos de B/C/D com internet (a Bo1.3 reaproveitou o resultado do turno anterior), nenhuma operação só anunciada [R] |
| Resultados de ferramentas interpretados corretamente | **Parcial**: clima e falhas sim; notícias de 2022 tomadas como de hoje (A1.3) [R] |
| Resumos não acrescentam fatos | **Não**: A1.2 acrescenta; A2.2/rodada 1 fiéis. Depende do modelo; sem conferência semântica [R] |
| Números e datas com origem verificável | **Melhorou**: dia da semana pelo sistema; número por item da fonte; links consertados [R][D] |
| Inferências marcadas como inferências | **Não medido de novo** nesta missão; a Fase 0 mediu 25–50% de inferência como fato num caso [N] |
| Desconhecido não é inventado | **Sim no medido**: wi-fi, frases exatas ausentes, falhas E [R] |
| Falhas de ferramenta comunicadas | **Sim**: 7/7 [R+F] |
| Contexto entre mensagens preservado | **Sim no medido**: 10/10 turnos dependentes do anterior (B, Bo, C, Cn) [R] |
| Memória sem substituir fontes externas | **Sim no medido**: nenhum `recordar` para clima ou notícia; nenhum documento de clima guardado sozinho [R] |
| Sem regressão | **Sim** nos conjuntos medidos; tempo do `indep4` subiu (13 → 24 s de mediana) [R] |

## 7. Falhas remanescentes e decisões da pessoa
1. **Fidelidade semântica de resumos** (A1.2) e **data de matéria antiga tomada como atual** (A1.3). A proposta
   é uma conferência por item com o 9b, opcional e desligada por padrão, só nas respostas de atualidade com fontes,
   mais 5–9 s. Antes disso, é preciso medir em ≥ 20 itens rotulados pela pessoa.
   **Decisão sua**, porque revoga a M16.5.
2. **Notícias de hoje dependem do agregador do Google**: os links não abrem a matéria, e ler cada uma passa por
   pesquisar e abrir o site (50–200 s). Uma alternativa barata é configurar feeds RSS dos veículos em Ajustes
   (`fontes_rss`), que trazem o link direto. Não foi testado.
3. **Custo:** uma lista de notícias leva 54–60 s (itens com links longos), e um resumo com leitura chega a 142 s.
   Ler muitas páginas pode estourar a janela de 16k: A1.2 da rodada 1 terminou `cortada`, com aviso.
4. **Compreensão:** "quem foi Machado de Assis?" e "senha do wi-fi" ainda vão para atualidade (uma busca a mais,
   sem invenção).
5. **Persona:** a Morgana às vezes chama a pessoa de "Morgana" ou "minha querida" sem perfil, e copia "Milagre…" dos
   exemplos na rota do especialista.
6. **`indep5`** e o **julgamento humano** dos itens da Fase 0 seguem pendentes.

## 8. A Cognição pode ser encerrada?
**Não.** Execução, continuidade e honestidade sobre falhas melhoraram com evidência real. Os critérios de
**fidelidade** continuam abertos:
- resumo que acrescenta fatos;
- inferência como fato (Fase 0);
- matéria antiga como atual;

e dependem de uma decisão sobre conferência semântica e de julgamento humano.

## 9. Conferência semântica experimental (autorizada em 11/12, condições da pessoa)
**Estado: implementada, desligada por padrão, NÃO avaliada.** A regra M16.5 continua valendo na produção.
- `v4/conferencia.py` + `prompts/conferencia.md`: separa os parágrafos da resposta que citam uma fonte **desta**
  resposta (link de uma saída de ferramenta ou id `dN:cM` lido; parágrafo logo abaixo de um título com fonte herda
  a fonte) e pede ao modelo do perfil `conversa` (9b sem raciocínio), em JSON, um julgamento por afirmação:
  `sustentada | inferencia | acrescimo | contradita`, confiança `alta | media | baixa` e o trecho da fonte usado.
- Roda **depois** da verificação determinística e da correção única, sem substituir nenhuma das duas. **Não corrige**:
  só grava em `meta.v4.conferencia_semantica` (afirmação, fonte, julgamento, confiança, trecho; `contestadas`;
  segundos). Falha do modelo = julgamento vazio, nunca inventado.
- Opção: Ajustes › Geral › Motor de conversa › "Conferência semântica (experimental)" (`conferencia_semantica`,
  padrão `false`).
- Testes determinísticos/simulados [D]: `brainlab/tests/test_conferencia_semantica.py` (5): desligada por padrão;
  desligada não chama o modelo; ligada registra sem mudar a resposta; herança da fonte do título; falha sem
  julgamento.
- **Conjunto para rotulagem humana** (`docs/validacao/conferencia_semantica/ROTULAR_v1.md`, 44 afirmações sobre 10
  fontes reais da bateria e dos documentos da m168): manchetes literais, paráfrases fiéis, inferências, contradições
  (número, lugar, data, posse × diplomação, causa × associação, matéria de 2022) e acréscimos, incluindo 7
  afirmações reais do resumo A1.2. A intenção de quem montou fica em `cobertura_v1_NAO_E_GABARITO.json` e serve só
  para conferir a cobertura dos tipos.
- Avaliação: `brainlab/viability/conferencia_avaliacao.py` (recusa rodar sem os rótulos): precisão e revocação na
  detecção de problema (acréscimo ou contradita), falsos positivos e negativos, acerto nas 4 classes, consistência
  entre rodadas e latência. **[N] Ainda não executada**: aguarda os rótulos da pessoa.

## 10. "Bom dia" de 11/12 (uso real) — falhas da rotina mal comunicadas
**Log real** (conversa 115, banco lido em `?mode=ro`): o sistema registrou o motivo certo para clima e notícias
("esta rotina não tem permissão de internet"). A Morgana copiou o marcador "NAO OBTIDO", deu para as notícias um
motivo falso ("nada novo foi pego na rede") e disse "começar a semana sexta-feira". A conversa tinha a internet
ligada; a rotina, não (permissões separadas, por desenho).

**Reprodução [R]** (`docs/validacao/cog_rc7_bomdia_falhas_20261211.jsonl`; pasta temporária; 3 execuções com a
internet da conversa ligada e 3 com ela desligada; perfil sem nome, por isso "como prefere ser chamada"):

| Critério (leitura do assistente) | Antes | Motivo legível + "nenhum dado" + estado da internet da conversa | + só a voz da persona na rotina |
|---|---|---|---|
| Marcador "NAO OBTIDO"/"NADA OBTIDO" copiado | 4/6 | 0/6 | 0/6 |
| Afirma o céu/tempo como se fosse dado ("o céu está claro/limpo") | 5/6 | 6/6 | 0/6 como clima de fora; 5/6 ainda falam do "céu aqui no Campanário" (metáfora do lugar) |
| Com a internet da conversa ligada, oferece buscar agora | 2/3 | 3/3 | 3/3 |
| Motivo errado ou vago para a falha | 2/6 | 1/6 (sugere o botão 🌐) | 1/6 (diz que o 🌐 autoriza a rotina) |
| Inventa algo além do bloco | 1/6 ("a noite de ontem deve ter sido tranquila" apareceu na 2ª coluna) | 1/6 | 1/6 ("dia 11… significados ocultos" como gancho, sem afirmar fato) |

**Correções:**
- O motivo da falha já vem escrito para ser lido.
- Falhas com o mesmo motivo são agrupadas.
- O bloco diz que não há nenhum dado do item e informa se a internet da conversa está ligada (`rotinas.contexto`).
- Na rotina vai só a voz da persona, sem identidade nem interesses (`motor._sistema`), como já acontece na rota
  rápida.

**Testes alterados:** `test_rotinas` agora confere o rótulo novo ("Nao obtido: Notícias", motivo e "nenhum dado"); a
intenção é a mesma.

**Resta:** a metáfora do "céu" na voz e, em 1 de 6, o botão 🌐 descrito como autorização da rotina.

**Decisão da pessoa (11/12):** uma rotina disparada numa conversa com a internet ligada usa essa internet. Fora de
conversa (agendada ou na inicialização), continua valendo só a permissão da rotina. Teste [D]:
`test_rotina_dentro_de_conversa_com_internet_usa_essa_internet`.

**Medição [R]** ("Bom dia" com a internet da conversa ligada, cidade padrão Maringá; 7 execuções, 10–43 s cada):
- **Clima e notícias buscados:** 7/7. Clima com o dia da semana certo e números batendo com a fonte nas que
  conferi.
- **Novo achado — marcas de citação inventadas:**
  - "[d1]", "[d2]"… em 2 das 3 primeiras execuções; também apareceram 15 vezes na bateria b, sem que eu tivesse
    notado antes;
  - correção: problema `citacao_invalida` (formato do id sem trecho), que entra na correção única;
  - nas 4 execuções seguintes: nenhuma "[dN]", mas uma resposta trocou por "[d1:c4]" inventado. Esse caso é
    `citacao_sem_leitura`, cuja revisão no laço não resolveu sem biblioteca. **Continua aberto.**
- **Fontes nas 4 últimas:** links do veículo em 1; ids inventados em 1; só o nome do veículo em 1; nenhuma fonte
  em 1.
- **Acréscimos interpretativos em notícias continuam:** "pode encarecer o crédito"; "dilema do Banco Central". É a
  mesma falha de fidelidade semântica da §4.

**Ids completos inventados ("[d1:c4]") sem biblioteca** (pedido da pessoa, 11/12):
- **Causa [S]:** a revisão de citações não lidas é do laço e só roda quando há ferramentas. A rotina não tem
  nenhuma, e a correção do motor não incluía `citacao_sem_leitura`.
- **Correção:** o motor passa a corrigir uma vez quando o laço não revisou. A mensagem diz que `[dN:cM]` vale só para
  trechos lidos da biblioteca e pede o link ou o nome da fonte.
- **Testes [D]:** `test_id_completo_nunca_lido_pede_correcao_do_motor` e
  `test_rotina_com_id_inventado_e_corrigida_uma_vez`.

**Medição [R]** (4 execuções do "Bom dia" com a internet da conversa ligada, 21–45 s):
- **Ids inventados entregues:** 0/4.
- **Links dos veículos:** 3/4 já vieram com eles, sem precisar de correção.
- **A correção disparou em 1/4 e foi adotada.** Mas a versão corrigida ficou pior em forma:
  - perdeu a fonte por item;
  - chamou a manchete de "o documento";
  - acrescentou uma seção "O que isso infere".

  O problema de proveniência foi resolvido; o de redação, não.
