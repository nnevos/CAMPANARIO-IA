# Pesquisa web e Google — relatório de encerramento (15/12/2026)

Branch `refactor/arquitetura-hibrida`, sobre o rc10 §16 (não commitado). **Nada foi commitado nem enviado.** Encerrado
a pedido da pessoa antes do fim da bateria V do código novo (resultado parcial abaixo).
Pasta de validação: `docs/validacao/pesquisa_web_20261215/` (`CHECKPOINTS.txt`, `diagnostico/`, `antes/`, `depois/`).
Legenda: **[D]** determinístico, **[S]** simulado (`Roteiro`), **[R]** modelo e internet reais, **[L]** só documentação lida.

## 0. Resumo
- **Google [L]:** não há hoje forma oficial, sem custo obrigatório e permitida pelos termos de obter resultados do
  Google para o Qwen sintetizar. **Nada do Google foi integrado** (condição de parada). Detalhes em §2.
- **Implementado (sem dependência nova nem custo):** busca trocável por provedor, higiene dos resultados, ddgs sem
  sorteio de motores nem Grokipedia, reserva da Wikipédia rotulada, e **as palavras da pessoa entram na primeira busca
  do turno** (antes a consulta era só do 9b, com o palpite dele).
- **Medido [R]:** "Quem é Cellbit?" (D) **1/3 → 3/3**; conjunto D **4/9 → 7/9**; páginas lidas fora do pedido
  10/18 → 3/16; listas de endereços inválidos e anúncios 8 → 0. A bateria V do código novo foi **interrompida**
  (10 de 26 casos): sem conclusão estatística sobre V.
- **SHA do núcleo validado:** `ed3b329a5ec3c4cf` (`prompts/compreensao.md`: `f5cb960b5b71911e`). Início: `517c737cdb33004a`.

## 1. Fase 1 — diagnóstico do fluxo atual

### 1.1 O fluxo, etapa por etapa (código lido; sha do núcleo no início `517c737cdb33004a`, igual ao final da §16 do RC10)

| Etapa | Onde | Quem decide | Observação |
|---|---|---|---|
| Compreensão | `v4/compreensao.py` + `prompts/compreensao.md` (4b, JSON) | modelo (4b) | Devolve `estrategias` (`atualidade` = internet) e `pergunta_autonoma`, sem palpite de habitante (regra da Fase 0). |
| Decisão de pesquisar | `MotorV4.compreender`/`_fonte_pedida` + `FERRAMENTAS["atualidade"]` | compreensão + motor | Com `atualidade` e internet ligada, o laço recebe `pesquisar_web`, `ler_pagina`, `buscar_noticias`, `consultar_clima`. Com a internet desligada entra `WEB_OFF`. |
| Resolução da entidade | — | **ninguém** | Não existe etapa própria. A entidade está só no texto da pergunta reescrita. |
| Formulação da consulta | `tools._t_pesquisar_web(consulta)` | **o modelo que responde (9b)**, dentro do laço | Ao contrário da biblioteca (onde a "busca é do sistema" e a mensagem original sempre entra, M17), na internet a consulta era só do modelo. |
| Mecanismo de busca | `web_acesso.search` → `ddgs` 9.16.1, `backend="auto"`; reserva: busca textual da Wikipédia | sistema | Ver 1.2. |
| Leitura das páginas | `tools._page` → `web_acesso.fetch` (httpx + trafilatura; PDF pelo leitor local) | modelo escolhe o endereço | Proteções boas: só http(s), sem endereço privado, redirecionamento conferido, `PAGINA_MINIMA`, User-Agent identificado só para a Wikimedia. |
| Registro das fontes | `v4/evidencias.py` (`v4_evidencias`, `wN`, `wN:pM`) | sistema | Todo resultado de busca vira `wN` ("só busca"); a página lida vira passagens `wN:pM`. |
| Validação | `verificacao.verificar` + `confronto` (correção única) | sistema | `fonte_nao_lida`, `numero_sem_origem`, `relacao_numerica`, `atribuicao`, `moldura`… Não há conferência de **qual entidade** a fonte descreve. |
| Resposta | 9b (especialista) | modelo | Cita `[wN:pM]`. |

### 1.2 Medições do mecanismo de busca (internet real, 15/12; `diagnostico/busca_atual_ddgs.jsonl`)
14 consultas × 3 repetições idênticas, pelo `web_acesso.search` do produto:
- **Resultado sorteado.** O `ddgs` em `auto` embaralha os motores a cada chamada (`random.shuffle` em `DDGS._get_engines`). A mediana do Jaccard entre duas repetições da mesma consulta foi **0,2**; 24 de 42 pares ficaram em ≤ 0,2 e só 10 de 42 foram idênticos.
- **Motor que gera texto por IA.** O `auto` põe Wikipédia (prioridade 2) e **Grokipedia** (1,9, enciclopédia gerada por IA, devolvida só com o título pela API de sugestão) na frente; a Grokipedia apareceu em 18 de 42 rodadas. Também inclui o Anna's Archive (livros).
- **Endereço inválido vira fonte.** Em 6 de 42 rodadas vieram endereços **relativos** (`/go/v1/AVqud…`). Na bateria D, **5 de 23 buscas** tiveram a lista inteira assim, e cada item virou `wN` sem poder ser lido.
- **Anúncio vira fonte.** `https://www.bing.com/aclick?...` apareceu em 3 de 23 buscas da bateria D e foi registrado como `wN`.
- **Reserva da Wikipédia sem rótulo e fora do assunto.** Quando o `ddgs` falha, a busca textual da Wikipédia devolve páginas sem relação: "quem é Rafael Lange" → *Quem é judeu?*, *ChatGPT*; "quem é Luciano Hang" → *Hang loose*; "PEC 26/2026" → *Gabriel Pec* (8 de 42 rodadas foram só reserva). O modelo não sabia que era reserva.
- **Motores do Google e do Bing desligados no próprio `ddgs`** (`disabled = True`; o motor `google` raspava uma interface WML de celular com agente de Nokia).

### 1.3 Ponta a ponta com o modelo real (bateria D, código antes, 3 repetições; `diagnostico/bateria_D_20261215_172139.jsonl`)
**D = 4/9** (Cellbit 1/3, fluxo do log 0/3, Havan 3/3).
- **A consulta leva o palpite do modelo.** Nos 6 turnos de Cellbit com busca, a **1ª consulta do 9b** foi do tipo "Cellbit **empresa tecnologia segurança** celular Brasil" / "CellBit **empresa forense** móvel Brasil", mesmo com a pergunta reescrita limpa ("quem é cellbit?"). O 9b "acredita" que Cellbit é empresa de forense. Quando passou, foi porque a Wikipédia (prioridade 2 no `ddgs`) trouxe o verbete do Cellbit; na 3ª repetição a resposta foi "**Cellbit — mais precisamente Cellebrite — é uma empresa israelense**".
- **Perda de identidade na compreensão.** "busque na internet" foi reescrita como "busque na internet" em 2 de 3 rodadas (repetição do conjunto da Fase 0, 15/12). No fluxo do log, a busca passou a ser só o palpite, a Cellebrite foi lida e a resposta juntou as duas entidades.
- **Internet desligada:** com `atualidade` e `WEB_OFF`, o 9b respondeu "Cellbit é uma empresa brasileira de forense digital" atribuindo isso às "memórias" (3/3). **Não corrigido aqui** (resposta offline; ver pendências).
- Citação de fonte vista só na busca como fato (`w3`, `w6`, `w11`), mesmo com `fonte_nao_lida` detectado pela verificação.
- Leitura de página de **busca** de outro site (`jusbrasil.com.br/busca?q=cellbit`, 403).

### 1.4 Por que o 27/27 do Cellbit não protegia a pesquisa
O conjunto da Fase 0 (`comp_eval.py`, 9 casos × 3) mede **só a rota** da compreensão (`atualidade` sim/não). Repetido hoje com o código atual: **27/27** (sem regressão de rota). Mas:
1. ele não confere a `pergunta_autonoma`, que perdeu a entidade em "busque na internet" 2 de 3 vezes;
2. a pergunta reescrita **não chegava à busca**: quem escrevia a consulta era o 9b, dentro do laço, com o palpite dele;
3. o resultado dependia de o `ddgs` sortear a Wikipédia.

Não foi regressão de código (sha igual ao da última validação): foi uma diferença de execução que nunca tinha sido medida. A rota estava protegida; a consulta, o mecanismo de busca e a resposta, não.

### 1.5 O que foi preservado
Internet por conversa, `WEB_OFF`, `fonte_pedida`, registro `wN`/`wN:pM`, leitura com `fetch` (segurança de rede, Wikimedia), `PAGINA_MINIMA`, verificação e confronto, evidência anterior, `buscar_noticias` (Google Notícias RSS como pista), SearXNG próprio como opção.

## 2. Fase 2 — opções reais de integração com o Google (só documentação lida; nada foi contratado nem chamado)

Fontes lidas em 15/12/2026 (os endereços `ai.google.dev/gemini-api/docs/*` redirecionam com 301 para
`aistudio.google.com/docs/*`; li o destino):
- Grounding with Google Search (Gemini API): `aistudio.google.com/docs/google-search` (visões Interactions e
  generateContent);
- preços e limites: `aistudio.google.com/docs/pricing`, `aistudio.google.com/docs/rate-limits` (sem data de
  atualização na página; o fim da página de preços veio resumido pela ferramenta de leitura, não literal);
- termos adicionais da Gemini API: `aistudio.google.com/docs/terms` (vigência 23/03/2026), seção
  "Grounding with Google Search";
- Grounding no Google Cloud (Vertex): `docs.cloud.google.com/gemini/platform/models/tools/grounding/grounding-with-google-search`;
  os termos específicos do Cloud (`cloud.google.com/terms/service-terms`, §20 k–l) foram lidos só em parte (cerca de 40k
  de 144k caracteres): o que vem deles abaixo está marcado **[parcial]**;
- Custom Search JSON API: `developers.google.com/custom-search/v1/overview`.

| Opção | O que entrega | Custo e cota (documentação) | Autenticação | Compatível com "o Qwen sintetiza a partir de evidências rastreáveis"? |
|---|---|---|---|---|
| **Grounding with Google Search — Gemini API** | Sempre uma resposta **gerada pelo Gemini**; `groundingMetadata` traz `webSearchQueries`, `groundingChunks` (`web.uri` em `vertexaisearch.cloud.google.com…` e `web.title`, que no exemplo é só o domínio), `groundingSupports` (trecho da resposta → índice da fonte) e `searchEntryPoint` (HTML das "Search Suggestions"). A página não descreve nenhum modo de obter resultados, resumos ou texto de página sem a resposta gerada. | Gemini 3 e mais novos: sem nível gratuito; no pago, 5 000 buscas/mês grátis (compartilhadas) e depois **US$ 14 por 1 000 buscas**, cobradas **por consulta que o modelo decide fazer** (um pedido pode gerar várias; a resposta não informa o total cobrado); limite padrão de 1 500 pedidos/dia. Gemini 2.5 Flash-Lite: nível gratuito de até 500 pedidos/dia; no pago, 1 500/dia grátis e depois US$ 35 por 1 000 prompts [resumo da página, não literal]. Mais o custo dos tokens do próprio Gemini. | Chave de API do AI Studio (projeto Google). Nível gratuito: o Google usa o conteúdo enviado para melhorar produtos e revisores humanos podem lê-lo ("não envie informação pessoal"). 18+ anos. | **Não.** Os termos mandam exibir os resultados "com as Search Suggestions associadas" e só para quem fez o pedido; proíbem modificar ou **intercalar outro conteúdo** com os Grounded Results, **armazenar em cache, analisar ou aprender com eles**, e dizem que é violação usar o Grounding "para extrair ou coletar" esses componentes para outra finalidade (ex.: coletar os links por meios automáticos). Pegar os links do Gemini para o Qwen ler e reescrever é exatamente isso. Também não é uma API de busca: a consulta, a escolha de fontes e a síntese são do Gemini. |
| **Grounding with Google Search — Google Cloud (Vertex)** | O mesmo (resposta gerada + `groundingMetadata`, com `domain` e `confidenceScores`). Sem modo só de resultados. | Cobrança "por consulta gerada pelo Gemini e enviada à Busca"; preços na página de preços do Model Garden (**não lida**); limite de 1 milhão de prompts/dia. | Projeto do Google Cloud com faturamento; exemplos com `gcloud auth print-access-token`. | **Não**: Search Suggestions obrigatórias, exibidas "exatamente como fornecidas", sem outros resultados ao lado; [parcial] mesmas proibições de cache, análise, modificação e extração. |
| **Custom Search JSON API (Programmable Search)** | Era a API oficial de resultados estruturados (título, link, resumo). | 100 consultas/dia grátis; US$ 5 por 1 000, até 10 mil/dia. | Chave de API + mecanismo de pesquisa programável. | Seria compatível, mas está **fechada a clientes novos**, e os clientes atuais têm até **1º/01/2027** (daqui a 17 dias) para migrar. Inviável. |
| **Vertex AI Search** (sugerida pela própria página da Custom Search) | Busca em **até 50 domínios** escolhidos; busca na web inteira só "entrando em contato" com o Google. | Pago (preço não lido). | Projeto do Google Cloud. | Não para "quem é X?": não é busca geral na web. |
| **Raspar a página de resultados do Google** (direto, pelo `ddgs` ou por um SearXNG) | HTML da SERP. | — | — | **Descartada**: as políticas da Busca chamam de "Machine-generated traffic" o envio de consultas automatizadas ao Google, "inclusive raspar resultados (...) sem permissão expressa" (`developers.google.com/search/docs/essentials/spam-policies`); os Termos de Serviço (vigência 30/07/2026) proíbem acessar conteúdo por meios automatizados contra as instruções legíveis por máquina, e o `google.com/robots.txt` (lido em 15/12) tem `Disallow: /search` para todo agente. Além disso, é instável. O próprio `ddgs` 9.16.1 traz o motor `google` marcado `disabled = True`, raspando uma interface WML de celular com agente de usuário falso de Nokia; o mesmo vale para `bing` e `yandex`. |
| **Google Notícias RSS** (já usado por `buscar_noticias`) | Título, veículo e data por item. | Grátis, sem chave. | — | Só como pista: os links são do agregador `news.google.com`, a página devolve só "Google Notícias", e converter esses links pela API interna `batchexecute` foi **negado** pela permissão. Não há documentação oficial de API para esse feed. |

**Conclusão (condição de parada atingida para o Google):** não existe hoje uma forma oficial, sustentável e sem cobrança
obrigatória de obter **resultados de busca do Google** como dados estruturados para o Qwen sintetizar. O Grounding é
um produto de **resposta**, não de busca, e os termos dele proíbem justamente o uso que o Campanário precisa (extrair
os links, guardar o texto como evidência `wN`, intercalar com outras fontes e reescrever pelo Qwen). A Custom Search,
que era a API certa, acaba em 17 dias. Por isso **nenhuma integração com o Google foi implementada** e nenhuma
dependência ou custo foi introduzido.

## 3. Fase 3 — o que foi implementado (sem Google, sem dependência nova, sem custo)

Como a condição de parada valeu para o Google (§2), nada do Google foi integrado. Foram corrigidos os defeitos medidos
na §1, que não dependem do provedor, e a busca ficou separada da leitura e da síntese, para um provedor oficial
futuro entrar sem mexer no resto.

| Arquivo | Mudança |
|---|---|
| `brainlab/campanario_nucleo/web_acesso.py` | **Provedor trocável:** `PROVEDORES = {nome: (descrição, função(consulta, n, cfg))}` (`duckduckgo` = ddgs, `searxng`). `search()` devolve `Resultados` (uma `list` com `.provedor` e `.avisos`), então quem já usava a lista continua igual. **Higiene** (`limpar`): só endereço absoluto http(s), fora do próprio buscador (anúncio/redirecionamento: bing.com, duckduckgo.com, search.yahoo.com…), sem repetir. **ddgs com motores fixos** (`MOTORES_DDGS`: wikipedia, duckduckgo, brave, mojeek, startpage, yahoo), sem Grokipedia nem Anna's Archive. **Reserva da Wikipédia rotulada** ("Wikipedia (reserva)" + motivo). SearXNG escolhido sem endereço usa o padrão, como antes, mas agora com aviso. |
| `brainlab/campanario_nucleo/tools.py` | `_t_pesquisar_web`: a **primeira busca do turno também usa a pergunta da pessoa** (`toolbox.pedido`), e o que ela trouxe vem antes do que a consulta do modelo trouxe; o mesmo endereço aparece uma vez só. Cada resultado sem nenhum termo do pedido (a sobreposição de termos da sondagem, `store._terms`; nada é descartado por isso) ganha a marca "(nao contem os termos do pedido: …)" e vai para o fim do seu bloco. A saída mostra o buscador usado, os avisos e a falha de cada busca. Falha das duas buscas = `ToolError` com o motivo (sem fonte registrada). |
| `brainlab/campanario_nucleo/v4/motor.py` | `_fala` entrega `c.pergunta_autonoma` à caixa (`toolbox.pedido`) quando a internet está em uso e grava `meta.v4.pesquisa = {pedido, provedor}`. |
| `prompts/compreensao.md` | Um exemplo na regra de referências: "um 'busque na internet' sem objeto retoma o que a pessoa perguntou antes". |
| `brainlab/tests/test_pesquisa_web.py` (novo, 13 testes) | Determinísticos e simulados: higiene, motores do ddgs, reserva rotulada, provedor novo pelo registro, SearXNG sem endereço, falha total, palavras da pessoa antes do palpite, consulta igual não duplica, sem pedido continua igual, falha declarada sem fonte, só a busca do modelo falha, reserva visível, o motor entrega o pedido. |
| `brainlab/viability/pesquisa_web_bateria.py` + `viability/pesquisa_web/casos.json` (novos) | Bateria com modelo e internet reais (conjuntos D e V; falha de rede e do provedor simuladas com o modelo real). |
| `CHANGELOG.json` | 3 itens no 4.0.0-rc10 (a versão instalada continua a mesma; `VERSAO.json` não mudou). |

Preservado: internet desligada por padrão e por conversa (as ferramentas web só existem com ela ligada; `toolbox.pedido`
fica vazio sem internet), `fonte_pedida="offline"`, ids `wN`/`wN:pM` e o registro `v4_evidencias`, leitura e segurança
de rede (`fetch`), verificação e confronto, evidência anterior, notícias e clima. Nenhuma decisão por palavra-chave:
a marca usa a mesma sobreposição de termos da sondagem da biblioteca, só ordena e marca, e quem decide o que ler e o
que afirmar continua sendo o modelo, conferido pela verificação.

**Para pôr o Google no futuro:** se o Google abrir uma API oficial de resultados (ou a pessoa contratar uma), basta
uma função `(consulta, n, cfg) -> [{titulo, url, resumo}]` em `PROVEDORES`, a opção em Ajustes (`views.js`,
`config.search_provider`) e a chave no `.env`. Leitura, registro `wN`, verificação e síntese pelo Qwen não mudam.

## 4. Fase 4 — resultados

### 4.1 Testes
- [D/S] `tests/test_pesquisa_web.py` (13 novos) + `test_pesquisa`, `test_rc5`, `test_rc7`, `test_rc8`, `test_rc9`,
  `test_rc10`, `test_hibrido`, `test_m17_v4`: **174/174** com o núcleo `ed3b329a5ec3c4cf`. **Atenção:** rodaram antes
  da redação final de `prompts/compreensao.md` (as variantes 2 e 3 vieram depois) e não foram repetidas.
- **As suítes completas (núcleo 562 e produto) NÃO foram executadas** nesta frente.
- Uma execução de `test_pesquisa_web.py` (simulada, sem Ollama) coincidiu com a bateria D antes; não afeta o modelo,
  mas contraria a regra de não rodar testes junto com baterias.

### 4.2 Compreensão (rota) [R]
| Conjunto | Antes | Depois |
|---|---|---|
| Cellbit da Fase 0 (9 × 3; orientou a mudança: só regressão) | 27/27; "busque na internet" com a entidade 1/3 | variante adotada 45/45 em 5 rodadas; entidade 5/5 (variantes rejeitadas: 24/27 e 26/27, "fotossíntese" ia para atualidade) |
| "busque na internet" pela entrada real do motor (4 conversas × 3) | 12/12 | 12/12 |
| Perguntas curtas sobre a biblioteca | 27/30 | 27/30 (iguais) |
| Controles literários | 18/24 | 18/24 (iguais) |
| Destinatários (rc10) | — | 24/24 |

A Fase 0 tinha 30/30 e 24/24: a queda é **anterior a esta frente** (os mesmos números com o prompt antigo).

### 4.3 Ponta a ponta [R] (`viability/pesquisa_web_comparar.py`)
| Métrica | D antes | D depois | V antes (2 reps) | V depois (**parcial**, 10 casos, 1 rep) |
|---|---|---|---|---|
| casos que passaram (critério léxico) | 4/9 | **7/9** | 21/26 | 9/10 |
| 1ª busca do turno = palavras da pessoa | 0/10 | **11/11** | 3/17 | 6/6 |
| páginas lidas sem termo do pedido | 10/18 | **3/16** | 9/60 | 2/12 |
| buscas com lista toda de endereços relativos | 5/23 | 0/31 | 5/54 | 0/10 |
| buscas com anúncio `bing.com/aclick` | 3/23 | 0/31 | 0/54 | 0/10 |
| buscas com erro (ddgs "No results", Wikipedia 429, timeout) | 3/23 | **11/31** | 12/54 | 0/10 |
| citações de fonte vista só na busca | 3 | **6** | 11 | 0 |
| turnos de atualidade sem nenhuma busca | 2 | 1 | 4 | 2 |
| tempo mediano por turno | 66 s | 54 s | 45 s | 68 s |

Por caso: `d_cellbit` 1/3 → **3/3**; `d_cellbit_log` 0/3 → 1/3; `d_havan` 3/3 → 3/3. Na V, os casos que mudaram na
parcial (Gaules 0/2 → 1/1; Tim Maia 2/2 → 0/1) mudaram pela **rota** da compreensão (atualidade × conversa), não pela
busca. Não houve tempo de leitura humana completa das respostas; os critérios são léxicos (ex.: Tim Maia "nascido em
Belo Horizonte" passou no critério e está errado).

### 4.4 Comparação com a bateria anterior do Cellbit
O 27/27 da Fase 0 media só a rota e continua 27/27. A pesquisa ponta a ponta do Cellbit nunca tinha sido medida: hoje,
com o código anterior, 1/3 (a resposta chegou a dizer "Cellbit — mais precisamente Cellebrite"); com o novo, 3/3 no
turno isolado e 1/3 no fluxo do log real.

## 5. Regressões e limitações
- **Mais buscas, mais bloqueio:** a busca extra com as palavras da pessoa elevou as buscas com erro no D (3/23 → 11/31;
  `ddgs` "No results found" e HTTP 429 da Wikipédia). Parte pode ser da carga desta sessão de testes; não separado.
- **Mais citação de fonte só de busca no D** (3 → 6); na V parcial, 0.
- **"busque na internet" no fluxo do log:** a bateria D gravou a pergunta reescrita literal ("busque na internet") em
  3/3 antes e 3/3 depois, enquanto a reprodução pela entrada do motor deu 12/12 com a entidade. **Diferença não
  explicada.** Quando acontece, a busca "da pessoa" é "busque na internet" e traz lixo (WikiHow, Speedtest) primeiro.
- A marca "não contém os termos do pedido" é lexical: nome grafado diferente ou apelido não casa; nome igual de
  entidade diferente (Jaguar) não é marcado.
- Bateria V do código novo **incompleta** (sem entidade inventada, falha de rede e provedor indisponível).

## 6. O que continua aberto (não tratado aqui)
1. **Turnos sem busca:** "quem é o Gaules?"/"quem foi Tim Maia?" vão para `conversa` e o 9b responde de memória
   (Gaules = "deus celta", Tim Maia "nascido em Belo Horizonte"); em `atualidade` o 9b às vezes não chama a busca
   (Magalu "do Mercado Livre"). A correção desta frente só age quando o modelo busca. Decisão pendente: o sistema
   fazer a busca em `atualidade` antes do laço (como faz na biblioteca).
2. **Internet desligada:** com `WEB_OFF`, o 9b afirmou "Cellbit é empresa de forense digital" atribuindo às "memórias".
3. Falha de rede/provedor só é testada quando o modelo tenta buscar; nos casos V antes ele não tentou.
4. Limite de requisições dos buscadores gratuitos (ddgs, Wikipédia 429) e a diferença não explicada do item 5.
5. Completar a bateria V do código novo (2 repetições) e ler as respostas; rodar as suítes completas.
6. Deriva da compreensão desde a Fase 0 (biblioteca 27/30, literários 18/24).
7. Registrar esta frente no `CLAUDE.md` (a edição foi **negada pela permissão** nesta sessão; texto proposto em §8) e
   no `DEVELOPMENT_PROGRESS.md`. Commit pendente (rc6–rc10 + esta frente).

## 7. Alternativa recomendada e custos
- **Recomendada agora:** manter o buscador sem chave (ddgs, ou um **SearXNG da própria pessoa**, já suportado) com as
  correções desta frente. Custo zero, sem conta, sem dado pessoal enviado. Limite: instabilidade e bloqueio por volume.
- **Google, se a pessoa quiser pagar e aceitar as regras:** só o Grounding do Gemini é oficial e disponível, e ele **não
  serve** para o Qwen sintetizar (termos: sem extrair/guardar/intercalar os resultados; Search Suggestions
  obrigatórias). Custo, se usado como resposta do Gemini: Gemini 3+ US$ 14 / 1 000 buscas após 5 000/mês grátis no
  nível pago (limite 1 500/dia), mais tokens. Não recomendado: troca evidência rastreável por resposta pronta.
- **Se surgir API oficial de resultados** (ou a pessoa obtiver acesso à busca na web inteira por contato com o Google):
  entra como um item de `web_acesso.PROVEDORES`, sem mexer em leitura, registro `wN` ou síntese.

## 8. Texto proposto para o `CLAUDE.md` (não aplicado: edição negada)
## Pesquisa web (15/12/2026; `docs/RELATORIO_PESQUISA_WEB.md`)
- **Google:** não há hoje forma oficial, gratuita e permitida de obter resultados do Google para o modelo local
  sintetizar (Custom Search JSON API fechada a clientes novos e encerrada em 01/01/2027; o Grounding do Gemini devolve
  resposta gerada e os termos proíbem extrair, guardar ou intercalar os links; raspar a página de resultados contraria
  as políticas da Busca e o `robots.txt`). Não integre o Google sem nova decisão da pessoa; o Gemini nunca é requisito
  nem quem responde.
- **Mecanismo trocável:** `web_acesso.PROVEDORES` (nome → descrição, função `(consulta, n, cfg)`); `search()` devolve
  `Resultados` (`list` + `.provedor`, `.avisos`). Leitura (`fetch`), registro `wN` e síntese não dependem dele.
- **Higiene:** só endereço absoluto http(s), fora do próprio buscador, sem repetir (`web_acesso.limpar`); ddgs com
  `MOTORES_DDGS` fixos (sem `auto`, sem Grokipedia); a reserva da Wikipédia vem rotulada.
- **As palavras da pessoa entram na busca:** a primeira `pesquisar_web` do turno também busca `toolbox.pedido` (a
  pergunta reescrita, entregue pelo motor) e mostra esses resultados primeiro. Medido: a 1ª consulta do 9b levava o
  palpite dele em 6 de 6 turnos de Cellbit. Resultado sem nenhum termo do pedido é marcado, não descartado.
- **O 27/27 do Cellbit mede a rota da compreensão, não a pesquisa.** Meça a pesquisa com
  `viability/pesquisa_web_bateria.py` (internet e modelo reais; D orientou correções, V só mede) e compare com
  `viability/pesquisa_web_comparar.py`.

## 9. Arquivos
Alterados: `brainlab/campanario_nucleo/web_acesso.py`, `brainlab/campanario_nucleo/tools.py`,
`brainlab/campanario_nucleo/v4/motor.py`, `prompts/compreensao.md`, `CHANGELOG.json` (3 itens no rc10; `VERSAO.json`
inalterado). Novos: `brainlab/tests/test_pesquisa_web.py`, `brainlab/viability/pesquisa_web_bateria.py`,
`brainlab/viability/pesquisa_web/casos.json`, `brainlab/viability/pesquisa_web_comparar.py`, este relatório e
`docs/validacao/pesquisa_web_20261215/`. Também gravado: `docs/validacao/rc10/ab_destinatarios_pesquisa_web_20261215_174413.jsonl`.
Cópia do código anterior usada nas baterias "antes": scratchpad desta sessão (temporário; sha `517c737cdb33004a`).

## 10. Provedor Google (15/12/2026, depois do commit 85c251c; sem commit)
**Fluxo:** Google (Custom Search JSON API) → títulos, links, trechos, site e data → `limpar` (só http(s), sem a página
de busca, sem repetir) → `pesquisar_web` (palavras da pessoa primeiro, fontes `[wN]`, marcação do pedido) →
`ler_pagina` (`fetch` + trafilatura, passagens `[wN:pM]`) → Qwen local (9b) → resposta com as passagens citadas.
O Google só encontra as páginas: não gera nada.

**Por que essa API:** é a única interface oficial que devolve RESULTADOS do Google (lida em 15/12:
developers.google.com/custom-search/v1/overview, /introduction, /reference/rest/v1/cse/list). Limites reais:
- fechada a clientes novos ("closed to new customers"); clientes atuais até **01/01/2027**;
- 100 consultas/dia grátis; acima disso **US$ 5 por 1 000**, até 10 mil/dia, só com faturamento ativo no projeto;
- até 10 resultados por chamada e 100 por consulta (`start + num ≤ 100`);
- a busca na web inteira para quem não tem acesso é só por contato com o Google ("full web search solution");
  o Vertex AI Search cobre até 50 domínios. Nenhum dos dois foi implementado.

**Descartados:** o Grounding do Gemini (gera a resposta; vetado por esta tarefa e pelos termos, §2); APIs de terceiros
que raspam a página do Google (SerpApi e afins; o scraping viola os termos do Google); raspar o Google diretamente.

**Implementado:**
- `web_acesso._google` + `PROVEDORES["google"]`. Credenciais `CAMPANARIO_GOOGLE_API_KEY` e `CAMPANARIO_GOOGLE_CSE_ID`
  lidas do ambiente ou do `.env` da raiz (`dotenv_values`, sem alterar `os.environ`). Não são campo de `Settings`:
  nunca vão a `configuracoes.json`, a `/api/config` ou ao registro.
- Ao Google vão só `q`, `num`, `safe=active`, `gl`, `hl` (e a chave e o cx). A chave nunca entra em mensagem de erro
  (a exceção do httpx, que traz o endereço com a chave, não é repassada).
- Reserva: sem credencial, depois de 01/01/2027, com o limite local atingido, cota esgotada (429), erro HTTP, resposta
  inválida ou falha de rede → ddgs rotulado "(reserva)" com o motivo; depois a Wikipédia; depois erro declarado.
- Limite local `google_limite_dia` (padrão 100, Ajustes › Internet) contado por dia do Pacífico em
  `busca_google_uso.json` na pasta de dados: o Campanário não gera cobrança sozinho.
- O site (`displayLink`) e a data (`pagemap.metatags`) do Google vão ao registro da fonte.
- `meta.v4.pesquisa.buscadores`: o buscador que respondeu de fato em cada busca, com os avisos.
- `support.google.com`, `blog.google` etc. deixaram de ser descartados como "página do buscador" (só google.com(.br)).
- Ajustes › Internet: opção "Google (Custom Search, sua chave)" e o limite diário; `.env.example` com as variáveis.

**Testes:**
- [D/S] `tests/test_pesquisa_google.py` 14/14 (API do Google SIMULADA): campos, deduplicação, só a consulta enviada,
  sem credencial, `.env`, 4 tipos de falha com reserva e sem vazar a chave, Wikipédia e erro final, limite diário,
  encerramento, configuração; motor inteiro com Google simulado → leitura → texto lido na chamada do modelo → `[w1:p1]`.
- Direcionados (pesquisa, pesquisa_web, rc5, rc7–rc10, hibrido, m17_v4): **188/188**; `test_web` 1/1. Suítes completas
  não rodadas.
- [R] `viability/pesquisa_google_real.py` (`docs/validacao/pesquisa_google_20261215/`):
  - credenciais: **ausentes** (nem no ambiente nem no `.env`);
  - conexão: a API respondeu daqui (HTTP 403 `PERMISSION_DENIED` sem chave, 0,6 s);
  - busca real no Google: **não executada** (sem chave). **A integração com o Google real NÃO está validada.**
  - turno real com o buscador "google" e sem chave: aviso registrado, reserva ddgs, Wikipédia lida (`w1`, lida),
    resposta do qwen3.5:9b citando `[w1:p2]`, `[w1:p3]`… (56 s). Valida a reserva e o fluxo, não o Google.

**Para ativar:** ver o `.env.example` (chave em console.cloud.google.com › Credenciais, com a Custom Search API
ativada no projeto; cx em programmablesearchengine.google.com, mecanismo configurado para pesquisar a web), Ajustes ›
Internet › Serviço de busca = Google. Depois: `python viability/pesquisa_google_real.py --saida <pasta> --turno`.
Só serve a quem já era cliente da API; para conta nova, hoje não há caminho oficial.
