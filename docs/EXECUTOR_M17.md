# Cérebro Executor (M17) — capacidades, permissões, tarefas e mídia

Versão 4.0.0-rc12. Decisão de arquitetura: `ARCHITECTURE_REVIEW.md` §36. Código: `brainlab/campanario_nucleo/executor/`.

## 1. O que é

Um **executor central único**, não sete agentes. Morgana, Todd e qualquer outro habitante recebem as mesmas
ferramentas; a personalidade muda só a conversa. O fluxo é o da V4, sem pipeline paralelo:

```
pessoa → habitante (laço único do V4) → ferramenta da capacidade (tools.py)
       → Executor.operar → autorização → operação → conferência → registro → resultado ao habitante → pessoa
```

- **Operação direta** (tocar, pausar, abrir, ler um arquivo): roda dentro do turno.
- **Tarefa** (objetivo com etapas e dependências, trabalho longo): é gravada e roda numa thread própria, sem prender a
  conversa. Pode ser acompanhada, pausada, cancelada e retomada, inclusive depois de reiniciar o Campanário.
- Rotinas e "continuar" já usavam o `_fala` do V4. Uma etapa de tarefa escrita como **instrução** é um turno normal
  do V4 (`motor_v4.send(origem="execucao")`), com as mesmas ferramentas.

| Arquivo | Papel |
|---|---|
| `registro.py` | catálogo de operações (`capacidade.acao`), níveis, `resultado()` (ok, resumo, **verificado**, verificação) |
| `autorizacao.py` | pedidos de aprovação (`exec_aprovacoes`), uso único, chave = operação + argumentos, validade |
| `nucleo.py` | `Executor`: `operar`, tarefas (`exec_tarefas`, `exec_etapas`), eventos (`exec_eventos`), estado (`exec_estado`), recuperação |
| `ferramentas.py` | as 7 ferramentas do laço (`arquivos`, `codigo`, `computador`, `midia`, `dados`, `execucao`, `dossie_web`) |
| `arquivos.py` `codigo.py` `computador.py` `web.py` `dados.py` `midia.py` | as capacidades |
| `win.py` + `win_helper.ps1` + `audio.cs` | ponte com o Windows (uma PowerShell 5.1 persistente): sessões de mídia, áudio, UI Automation, menu Iniciar |

Os dados ficam no mesmo SQLite do Campanário (tabelas `exec_*`, aditivas) e em `<dados>/execucao/`: versões
anteriores, lixeira, registros de organização e logs de processos. A pasta de trabalho de cada conversa é
`<dados>/arquivos/<conversa>/`, a mesma dos arquivos que a conversa já mostra.

## 2. As sete capacidades

| Capacidade | Operações | Conferência |
|---|---|---|
| **Arquivos** | listar, ler (txt/md/pdf/docx/xlsx/csv), info (SHA-256), procurar (nome/extensão/conteúdo), duplicados, criar, criar_pasta, editar (trocar/por ou acrescentar), renomear, mover, copiar, organizar (plano primeiro), converter, documento (docx/pdf/md), excluir (lixeira própria), restaurar | releitura do disco e hash; nunca sobrescreve sem pedido; versão anterior guardada |
| **Código** | rodar_python (venv do projeto), testes (pytest), criar_venv, instalar, comando (sempre aprovação), git (leitura livre; add 2; commit 3; push 4), ver_no_navegador | processo separado, código de saída, saída, duração, cancelável (mata a árvore) |
| **Computador** | programas, abrir_programa, **abrir_arquivo**, fechar, encerrar_processo, janelas, focar, elementos, acionar, preencher, digitar, teclas, clicar, abrir_endereco, volume, audio, processos | janela nova ou fechada, valor relido do campo, volume relido |
| **Web** | pesquisar_web e ler_pagina (já existentes) + `dossie_web` (várias buscas, várias páginas lidas, dossiê em markdown com conclusões separadas) | só com a internet da conversa ligada |
| **Dados** | perfil (tipos, ausentes, duplicadas, atípicos), carregar (sandbox), comparar, sqlite (somente leitura), gráfico, exportar | nunca altera o original; o método vai junto com o resultado |
| **Tarefas** | ferramenta `execucao`: criar, ver, listar, pausar, cancelar, retomar, operacoes | etapa só é "concluída" com resultado; tarefa "concluída" só se todas as etapas foram conferidas, senão "concluída com ressalvas" |
| **Mídia** | tocar (Spotify ou YouTube), controlar (pausar, continuar, alternar, próxima, anterior, avançar, voltar, posição, tela cheia, fechar, volume, repetir), live, abrir, estado | a sessão de mídia do Windows precisa dizer "tocando" com o título esperado |

## 3. Permissões

| Nível | O quê | Aprovação |
|---|---|---|
| 0 | leitura (listar, ler, perfil, estado da mídia, janelas) | não |
| 1 | criação (arquivo novo, cópia, conversão) | não |
| 2 | modificação e execução controlada: editar com versão, mover, organizar, rodar script, abrir programa, mídia, volume | não |
| 3 | sensível: fora das pastas permitidas, instalar pacote, comando livre, commit, encerrar processo, trocar a saída de áudio, **digitar, teclas ou clique em janela de outro programa** | sim, antes |
| 4 | crítico ou externo: excluir, push, enviar/publicar/comprar (consequência declarada), qualquer coisa nos dados do próprio Campanário | sim, imediatamente antes (vale 10 min) |

- **Pastas permitidas** sem aprovação: a pasta de trabalho da conversa, Documentos, Área de Trabalho, Downloads,
  Músicas, Imagens, Vídeos e OneDrive, mais `executor_pastas` em Configurações. Fora delas, o nível mínimo é 3.
  A pasta de dados do Campanário é protegida (nível 4), menos a pasta de trabalho.
- **Só a pessoa aprova**, pela interface (cartão "Aprovação #N" acima do campo de mensagem) ou pela API. O modelo
  recebe "AGUARDANDO APROVAÇÃO — nada foi feito" e tem de explicar efeito e risco sem dizer que fez.
- A aprovação vale para a **operação exata**, com os mesmos argumentos, e **uma única vez**. Aprovar uma etapa não
  aprova as seguintes. Os níveis 3 e 4 expiram (60 e 10 minutos).
- `executor_nivel_livre` (padrão 2) pode baixar o limite. Os níveis 3 e 4 nunca ficam livres.
- Clique em elemento (`acionar`/`preencher`) usa a **consequência** que o modelo declara (nenhuma, altera_local,
  sistema, envia_ou_publica, compra, apaga). Enviar, publicar, comprar ou apagar sempre pedem aprovação.

## 4. Tarefas: rodar, acompanhar, pausar, cancelar, retomar

- O habitante cria com `execucao(acao="criar", objetivo, etapas=[{titulo, operacao, args} | {titulo, instrucao},
  depende])`. A conversa recebe a resposta na hora; o trabalho segue em segundo plano.
- A **barra de execução** aparece acima do campo de mensagem enquanto houver aprovação pendente ou tarefa aberta. Ela
  mostra o estado, a etapa atual, o progresso e os botões Pausar, Retomar, Cancelar e "Refazer a etapa incerta".
  Quando a tarefa termina, um aviso do sistema com cada etapa e a conferência entra na conversa.
- Pausar: a etapa em curso termina e a seguinte não começa. Cancelar: a etapa em curso recebe o cancelamento
  (processo encerrado com a árvore) e as restantes ficam canceladas.
- **Reinício:** ao abrir, tarefa "em execução" vira **interrompida**. A etapa que rodava volta a pendente se repeti-la
  for seguro, ou fica **incerta** se repetir duplicaria o efeito; nesse caso, só é refeita com confirmação
  (`refazer_incertas`).
- API (21): `GET /api/execucao?conv_id=`, `GET /api/execucao/tarefas/{id}`,
  `POST /api/execucao/tarefas/{id}/{pausar|cancelar|retomar}`, `POST /api/execucao/aprovacoes/{id}` com
  `{"aprovar": true|false}`.

## 5. Mídia: como funciona e limites

**Sem API paga, sem login, sem instalar nada.**

- **O que toca e o controle:** as sessões de mídia do Windows (SMTC, as mesmas das teclas de mídia). Spotify e o
  navegador informam app, título, artista, estado e posição. "pausa" age na única mídia tocando. Com duas tocando, o
  habitante pergunta qual. "continua" retoma a última controlada (estado `midia` do executor).
- **Spotify:** abre `spotify:search:<busca>` no aplicativo e lê os resultados pela automação de interface (UI
  Automation): resultado principal e lista de músicas, com título e artistas. Escolhe o mais próximo do pedido,
  aciona "Tocar <título>" e confere na sessão. Espera a grade de resultados **mudar** e ter relação com a busca: a
  busca anterior fica na tela por um instante (uso real: tocou a música errada antes dessa correção).
  - Com **"Repetir uma faixa" ligado**, "próxima" recomeça a mesma música. O executor detecta, diz o motivo e oferece
    `repetir` (desligar). Não muda essa preferência sem pedido.
  - "anterior" no meio da faixa volta ao início; o executor pede de novo para trocar de faixa.
- **YouTube:** com a internet da conversa ligada, lê a página pública de resultados (id, título, canal, duração, ao
  vivo), abre `watch?v=` no navegador padrão e confere a sessão tocando. Avançar e voltar usam a posição da sessão;
  tela cheia usa a tecla do player e confere o tamanho da janela; fechar fecha só a aba do vídeo.
  - Sem internet, abre a página de busca e **diz** que não escolheu nem conferiu.
- **Lives:** Twitch (`isLiveBroadcast` na página do canal) e YouTube (`/@canal/live` com `isLiveNow`). A identidade é
  conferida pelo **nome exibido** do canal, não pelo endereço montado a partir do pedido. Uso real: `@cellbit` no
  YouTube é de outra pessoa. Se nenhum canal for claramente o pedido, as opções voltam e nada abre. Precisa da
  internet da conversa.

**Limites reais:**
- Depende do texto da interface do Spotify (pt/en): se o app mudar os rótulos ("Tocar", "Search results"), a leitura
  falha, e falha dizendo que não leu.
- Só controla o que registra sessão de mídia no Windows. O YouTube Music no navegador funciona como YouTube; apps sem
  SMTC não.
- O navegador pode bloquear a reprodução automática; aí o resultado diz "aberto, não vi tocando".
- Uma reprise 24 h marcada como ao vivo pelo YouTube conta como live.
- A API Web oficial do Spotify (fila, playlists da conta) exige credenciais de desenvolvedor e **não** é usada.
  Nenhuma credencial é guardada.

## 6. Controle do computador: cuidado com janelas de outros programas

Uso real, 16/12: o Bloco de Notas do Windows 11 reabre as abas da sessão anterior. O primeiro teste digitou na aba
de um documento da pessoa. Nada foi salvo e a alteração foi desfeita (ver §36), mas o defeito era do produto.
Correções:
- `digitar`, `teclas` e `clicar` em janela de outro programa são **nível 3**, e o pedido mostra o título da janela.
- O caminho seguro é `arquivos.criar` e `computador.abrir_arquivo`: a janela fica registrada como do Campanário, e
  digitar ou salvar nela é nível 2.
- `abrir_programa` avisa quando a janela reabriu documentos da pessoa.
- O foco não usa mais um ALT solto, que ativava as teclas de acesso do menu: letras viravam atalhos e o Ctrl+W do
  Opera ia para o menu. Agora usa F24.
- A digitação usa a tecla real com código de varredura (o Notepad WinUI perdia letras no modo Unicode e ignorava
  Ctrl+S sem o código).

## 7. O que nunca é feito

- Credencial em texto puro, login em serviço ou API paga.
- Operação crítica sem aprovação explícita.
- Sobrescrever arquivo sem pedido, ou apagar sem lixeira.
- Repetir sozinho uma etapa que pode duplicar efeito.
- Dizer "concluído" sem conferência. O que não pode ser conferido volta como **NÃO CONFERIDO**, e o habitante tem de
  dizer isso.

## 8. Validação e limites conhecidos (16/12/2026)
Roteiro: `brainlab/viability/executor_real.py operacoes|conversa|tudo`, numa pasta temporária. Resultados em
`docs/validacao/executor_<data>/`. Detalhes em `ARCHITECTURE_REVIEW.md` §36.

- **Operações reais nesta máquina: 14/14.**
  - Arquivos, código e planilha.
  - Bloqueio sem aprovação.
  - Notepad pelo caminho seguro.
  - Volume.
  - Spotify: tocar, próxima, anterior, pausar e continuar.
  - YouTube: tocar, pausar, continuar e avançar.
  - Lives.
  - Cancelar tarefa.
  - Reinício com etapa incerta.
- **Conversa com o modelo real: 11/14 pedidos com a ferramenta certa na rodada de 16/12 de manhã.**
  - Nos outros três ("passa pra próxima", "pausa de novo", "apaga o arquivo"), o 9b respondeu sem chamar a
    ferramenta. A causa medida foi o histórico só em texto (o modelo imitava "Pausado.") e, num caso, duas mídias
    tocando. Depois da finalização (§36.1: chamadas reais no histórico, estado real no fim da resposta, última mídia
    controlada), uma rodada nova curta teve 6/6 pedidos de ação com ferramenta.
  - Se uma ação falha ou espera aprovação, a resposta termina com "_(Registro do sistema: ...)_" com o estado real.
  - Se nenhuma ferramenta foi chamada, a resposta avisa que nada foi feito. Peça de novo.
- **Caminhos:** o modelo às vezes inventa um caminho (`~/.camp/...`). Fora das pastas permitidas, isso vira pedido de
  aprovação, nunca acesso direto. Caminho relativo é a pasta de trabalho da conversa.
- **Spotify:**
  - controlado pela interface do aplicativo instalado (UI Automation), sem API;
  - uma mudança grande no aplicativo pode quebrar a busca: a operação falha e diz, nunca toca outra coisa;
  - com "Repetir uma faixa" ligado, "próxima" recomeça a mesma música: o executor explica e oferece desligar.
- **YouTube e lives:**
  - leem a página pública (sem login), o que exige a internet da conversa;
  - a identidade do canal vem do nome exibido;
  - página aberta sem reprodução detectada é "não conferido".
- **Navegador:** o Opera pode abrir uma janela "Picture in Picture" quando a aba do vídeo perde o foco. Ela fecha
  junto com a aba.
- **Interface:** os cartões de aprovação e de tarefa (barra acima do campo de mensagem) foram clicados numa instância
  com dados temporários: aprovar, recusar, retomar, refazer a etapa incerta, pausar, cancelar e os avisos de
  conclusão e cancelamento na conversa. Ainda não foram usados pela pessoa no dia a dia.
- **Conversa simples depois de uma ação** vai para a rota rápida, sem ferramentas do executor.
  - **Estado factual (§36.3):** o estado de cada operação vem do banco do executor (`executor/estado.py`), com o
    texto escrito pelo sistema. Ele entra no turno quando a compreensão liga a mensagem às operações ou quando a
    operação mudou desde a mensagem anterior da pessoa. Chega ao habitante como consulta do sistema e à pessoa como
    o quadro "Estado registrado", ao lado da fala.
  - O texto do modelo pode, mesmo assim, contradizer o quadro (modelo pequeno). O que vale é o quadro e o cartão.
