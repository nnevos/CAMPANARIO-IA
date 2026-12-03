# Campanário — interface unificada e design system Dark Matter (sessão 10b)

> Produto oficial: `src/campanario` (servidor, ferramentas, mapa, voz, celular) **+** núcleo cognitivo
> `brainlab/campanario_nucleo` (inteligência) **+** interface nova em `src/campanario/web/app/`.
> A interface anterior continua em `/classico` só para reversão. A interface técnica da sessão 9 virou
> ambiente de diagnóstico (`brainlab/DIAGNOSTICO_NUCLEO.bat`, porta 8771) e não é um segundo produto.

Capturas: `docs/capturas/` (geradas no Chromium real com servidor de modelo **falso**; ver "Honestidade").

## 1. Auditoria de UI/UX (antes da mudança)

**Interface anterior (`/classico`):**
- Mais de uma dúzia de áreas no mesmo nível: chat, Patrulha, Database, Ferramentas, Cérebros, Forja, Pesquisa,
  Biblioteca e outras. O usuário precisava conhecer a arquitetura interna para achar uma função.
- **Redundância:**
  - três lugares para documentos: Biblioteca, Documentos e Meus arquivos;
  - dois para pesquisa: Pesquisa Web e o chat;
  - dois para memória: Memórias e o banco.
  - As configurações estavam espalhadas por `.env`, telas de modelo, voz e mapa.
- **Hierarquia:**
  - a identidade dourada concorria com o conteúdo;
  - os títulos usavam serifada decorativa;
  - painéis de mesma importância tinham pesos visuais diferentes.
- **Fluxos:**
  - anexar e consultar documentos exigia sair da conversa;
  - arquivos gerados e fontes não apareciam junto da resposta;
  - não havia título automático, arquivamento nem busca no conteúdo das conversas.
- **Estados:** carregamento e erro inconsistentes. O botão de enviar não indicava a geração em andamento, e as falhas
  do modelo apareciam como texto cru.
- **Celular:** a lateral fixa ocupava a tela; o mapa e os painéis transbordavam.
- **Dependências externas:** fontes do Google Fonts (CDN), o que violava o princípio "local e offline".
- **Funcionalidades simuladas visíveis:**
  - níveis operacionais da Patrulha sem efeito no núcleo novo;
  - Cérebros e Forja, que dependem da fase de personas.

**Interface da sessão 9 (núcleo):** funcional, mas com cara de ferramenta técnica e com outra identidade visual. Não
tinha mapa, ferramentas, voz nem celular. Mantê-la como produto criaria dois Campanários.

## 2. Arquitetura de informação (depois)

Cinco ambientes fixos, sempre no mesmo lugar: lateral no computador, barra inferior no celular (≤ 760 px).

| Ambiente | Para quê | O que reúne |
|---|---|---|
| **Conversas** | uso diário (centro do produto) | histórico com busca, filtro Recentes/Arquivadas e grupos por data; conversa; painel “Nesta conversa” com anexos, fontes, arquivos gerados, atividade e estado da internet |
| **Biblioteca** | o que o Campanário consulta | arquivos, páginas web e notas com origem e data; arquivos gerados em todas as conversas; importar; salvar página; ver, editar nota, usar na conversa, excluir |
| **Memória** | o que vale para todas as conversas | listar, acrescentar e apagar; memórias do Campanário anterior importáveis |
| **Ferramentas** | recursos usados diretamente, sem IA | mapa e navegação (visão nativa); notas, tarefas, calculadoras, arquivos, emergência; manutenção: backups, diagnóstico da máquina, histórico de operações |
| **Ajustes** | configurações centralizadas | Geral · Modelo de IA · Internet · Documentos · Voz · Dados e histórico · Sistema (avançado) |

**Princípios aplicados:**
- **Competência não é aba.** Pesquisa, cálculo com código, leitura de documentos e memória são escolhidos pelo modelo
  durante a conversa. Aparecem *em contexto*: cartões de atividade, fontes, arquivos e citações.
- **Uso diário separado da administração.**
  - O estado bruto, os dispositivos, as versões, a interface anterior e a central completa ficam em
    Ajustes › Sistema.
  - O ponto de estado no rodapé da lateral leva até lá.
- **Revelação progressiva.**
  - A atividade da resposta vem recolhida.
  - As opções avançadas do modelo (servidor, contexto, etapas, temperatura) ficam em "Avançado".
  - O painel "Nesta conversa" é opcional.
- **Sem controles duplicados.**
  - A internet é ligada por conversa no botão do compositor; o padrão fica só em Ajustes › Internet.
  - O modelo aparece no chip do topo, que leva a Ajustes › Modelo.
- **Permissões explícitas:**
  - internet por conversa (desligada por padrão);
  - mapas online opt-in (agora desligados por padrão);
  - exclusões com confirmação;
  - importação do legado só sob pedido.

**Interações reduzidas:**
- anexar: botão, arrastar e soltar, ou "Usar na conversa" na Biblioteca;
- nova conversa: Ctrl+Shift+O;
- parar: Esc;
- citação: clique abre o trecho;
- arquivo gerado: baixa direto da resposta.

## 3. Organização das conversas

| Requisito | Implementação |
|---|---|
| Título automático | Primeiro um título provisório (início da mensagem); após a 1ª resposta, o modelo gera 2–6 palavras em **segundo plano**. Uma fila só roda quando nenhuma resposta está em andamento e sob o mesmo `gpu_lock`, com raciocínio "baixo", e não compete com a resposta principal. A interface acompanha e troca o título sozinha. |
| Renomear | Clique no título ou menu ⋯. O título do usuário (`title_source='usuario'`) **nunca** é trocado. "Gerar título automático" devolve ao modo automático. |
| Histórico | Ordem cronológica por última atividade, agrupado em Hoje, Ontem, Últimos 7 dias e mês. |
| Busca | Em títulos **e** no conteúdo das mensagens, com trecho do resultado. Curingas do SQL são escapados. |
| Arquivar/restaurar/excluir | Menu ⋯; o filtro Arquivadas mostra a contagem; a exclusão pede confirmação. |
| Escala | Paginação (80 por página, "Mostrar mais") e contagem separada; testado com 130 conversas. |
| Categorias | **Não implementadas** de propósito: busca + arquivo cobrem o uso sem complexidade extra. Ficam no roadmap se o uso pedir. |
| Exportar | Markdown por conversa. |

## 4. Design system Dark Matter

Arquivos:
- `web/app/ds/tokens.css` — tokens;
- `web/app/ds/components.css` — componentes;
- `web/app/app.css` — layout do produto;
- `web/app/ds/legacy-ferramentas.css` — alinha a central de utilidades anterior aos tokens.

**Tokens:**
- **Profundidade:** `--bg-0` #060708 até `--bg-5`. Seis superfícies de grafite, cada nível um pouco mais claro;
  sombras discretas.
- **Linhas:** `--line-1..3`, translúcidas e sutis.
- **Texto:** `--text-1..4`, de #e6e8ea a cinzas dessaturados. O contraste do texto principal passa WCAG AA.
- **Acento:** `--accent` #7fc3c6, ciano frio dessaturado, usado com parcimônia (ação primária, foco, item ativo).
  `--ok`, `--warn` e `--danger` são dessaturados.
- **Personas:** `--persona-morgana` #c9a75f (dourado) e `--persona-todd` #c9605f (vermelho). Só entram como acento
  quando `[data-persona]` está presente. Hoje nunca estão: as personas são fase futura.
- **Tipografia** (**locais**, OFL, `ds/fonts/` com licenças; nenhuma fonte remota):
  - Chakra Petch para títulos e marca;
  - IBM Plex Sans para o corpo;
  - JetBrains Mono para dados e rótulos.
  - Escala `--fs-2xs`…`--fs-3xl`.
- **Espaço, raios e movimento:**
  - espaçamento em base 4 (`--sp-1`…);
  - raios `--r-1..4`;
  - durações e curvas `--dur-*` e `--ease`;
  - `prefers-reduced-motion` desliga as animações.

**Componentes:**
- botões (primário, padrão, ghost, perigo), botão-ícone, campos, select, textarea, busca, interruptor e segmentado;
- chip, badge, ponto de estado (com "respiração" quando ocupado), cartão, aviso, lista e linha;
- folha lateral, modal, menu, toasts, vazio, spinner, progresso e skeleton;
- `.prose` para Markdown;
- `.sigil`: o logo do campanário com **anéis orbitais** e **pulso**, nos estados idle, thinking, speaking e offline.
- Ícones: um conjunto único de traço fino (`UI.icon`), sem bibliotecas externas.

**Identidade preservada:**
- o logo do campanário (sigilo SVG), as animações de pulso e anéis (rail, avatar, tela inicial, splash);
- a linha de telemetria "CORE / LOCAL NODE".
- O mapa usa **CARTO Dark Matter**: basemap público sem chave, com chave opcional; a inversão de cores ficou só para
  o estilo OSM escurecido.
- Nada de neon nem brilho saturado.

**Conteúdo das respostas:**
- Markdown com tabelas (colunas numéricas alinhadas à direita, inclusive no formato brasileiro e com `---:`);
- código com botão copiar;
- citações `[dN:cM]` clicáveis, que abrem o trecho e a origem;
- links autodetectados, cartões de arquivo, chips de fonte;
- avisos de citação ou link não verificado, de limite de etapas e de cancelamento;
- rodapé com tempo, chamadas e modelo;
- copiar, ouvir (voz do sistema) e regenerar.

## 5. Funcionalidades: antigas × novas × destino

| Funcionalidade | Origem | Situação na 3.0 |
|---|---|---|
| Conversa | legado (mecanismo antigo) → **núcleo** | Reintegrada com o núcleo: tool-calling, sandbox, documentos, internet por conversa e citações. |
| Histórico do legado | legado | **Importável** (Ajustes › Dados ou aviso inicial). Lê o banco antigo somente para leitura e não duplica. |
| Memórias do legado | legado (`experience_memories` ativas) | Importáveis como memória do núcleo. |
| Documentos, Biblioteca, Meus arquivos, Pesquisa Web, Análises | legado | **Substituídas** pela Biblioteca e pelas competências do núcleo (sem duplicar). Ainda acessíveis na central completa. |
| Mapa, navegação, trilhas do celular | legado | **Reintegrado** como visão nativa em Ferramentas, com CARTO Dark Matter. |
| Notas, Tarefas, Calculadoras, Arquivos, Emergência, Backups, Diagnóstico, Histórico | legado | **Reintegrados** embutidos (`/ferramentas/embutido`), com o visual Dark Matter. |
| Voz: ditado (faster-whisper) | legado | Botão de microfone na conversa quando instalado. |
| Voz: ouvir resposta | novo | Voz do sistema (`speechSynthesis`). As vozes neurais do legado (Piper/XTTS) estão ligadas às personas: roadmap. |
| Celular (Field), pareamento, dispositivos | legado | Ajustes › Sistema. **A conversa pelo celular ainda usa o mecanismo antigo** (roadmap). |
| Níveis operacionais da Patrulha | legado | **Não reintegrados**: sem efeito real no núcleo; não seriam apresentados como funcionais. Roadmap. |
| Central de Cérebros, Forja de Agentes | legado | **Dependem das personas** (fase 6/8). Só na central completa, com aviso. Roadmap. |
| Casos, Rotinas | legado | Na central completa; integração futura no roadmap. |
| Títulos automáticos, arquivar, busca no conteúdo | **novo** | Implementados. |
| Painel “Nesta conversa” | **novo** | Implementado. |
| Arquivos gerados em todas as conversas | **novo** | Biblioteca › Gerados. |
| Interface da sessão 9 | sessão 9 | Rebaixada a diagnóstico técnico (8771). |

## 6. Rotas e reversão

- `/` serve a nova interface; `/app/*` os arquivos estáticos;
- `/classico` serve a interface anterior, intacta;
- `/ferramentas` é a central completa em aba própria; `/ferramentas/embutido` é a versão embutível (CSP
  `frame-ancestors 'self'`);
- as rotas do núcleo são `/api/*`, num `APIRouter` montado no app do produto por proxy preguiçoso. Se o núcleo falhar,
  o produto abre e mostra o erro;
- `/api/produto` informa versões, o estado do núcleo e da voz e o banco anterior; `/api/produto/legado[/importar]`
  cuida da importação;
- **Dados:**
  - os do núcleo ficam em `brainlab/campanario_dados` (os mesmos da sessão 9; `CAMPANARIO_NUCLEO_DADOS` altera);
  - o banco do legado continua onde estava e nunca é alterado pela importação.

## 7. Limitações conhecidas

- **Validação feita com modelo FALSO.** A inteligência não foi medida nesta sessão: o ambiente não tem GPU nem
  Ollama real. Os títulos reais dependem do gpt-oss.
- As capturas do mapa estão sem tiles: o ambiente de teste não tem internet, e os mapas online agora são opt-in.
- A conversa pelo celular ainda usa o mecanismo antigo.
- Não há vozes neurais para "ouvir resposta" fora das personas.
- A central de utilidades embutida mantém o layout próprio, com tokens novos mas sem os componentes novos. A
  reescrita fica no roadmap.
- Leitor de tela: há rótulos ARIA, foco visível e navegação por teclado, mas não houve auditoria com leitor real.

## Sessão 12 — grupo, agentes e perfis
- **Barra de participantes** (`#partBar`, `.part`): cada agente aparece com o estado (`data-state`: idle, pensando,
  falando ou silenciado). Um clique abre o menu: falar só com ele, silenciar, deixá-lo só no texto, remover ou editar.
  "Deixar conversarem" dispara `/continuar`. A direção da mensagem aparece em `#paraRow`.
- **Autor da mensagem:** o nome do agente com `.agent-av`, na cor dele (`data-accent`). Desde a sessão 14 toda resposta tem agente; "Campanário · registro antigo" só em mensagens anteriores.
- **Perfil** (`.profile-chip` no topo do histórico): troca o perfil, entra em sessão anônima ou cria um perfil.
- **Criador de agentes** (Ajustes › Agentes): rápido, detalhado (`.trait-row` com controles deslizantes) ou em
  branco; voz, ritmo e "Ouvir amostra"; "Experimentar" abre uma conversa só com o agente.
- **Pessoas e perfis** (Ajustes) e **Memória**, que mostra dono, sobre quem, autor e origem.
- Só tokens do design system; nenhuma cor solta.

## Sessão 14 — sistema × agentes (sem conversa neutra)
- **Estado vazio** (`.welcome--empty`): sem nenhum agente, "Seu Campanário está vazio" com criação rápida
  (`#quickAgent`: nome e resumo → `POST /api/personas`) e link para a criação detalhada ou em branco. Biblioteca,
  Memória, Ferramentas e Ajustes continuam acessíveis.
- **Conversa nova** (`#picker`, `.pick`): avatares dos agentes, todos os habilitados marcados (`aria-pressed`);
  Todos/Nenhum, "Criar agente" e "Ver identidades". A conversa é criada num único `POST /api/conversas
  {participantes}` ao enviar a primeira mensagem. Selecionado não quer dizer obrigado a responder.
- **Campo bloqueado** (`.composer--blocked`, `#gateBar`): sem interlocutor, o campo, o envio, o microfone e a voz
  ficam desabilitados e o aviso do sistema traz a ação certa: Criar agente (`sem_agentes`), Selecionar todos
  (`sem_selecao`, só na conversa nova), Integrantes (`sem_integrantes`, `agentes_indisponiveis`) ou Reativar
  (`todos_silenciados`). A situação local espelha `/api/interlocutor`; o núcleo confere de novo (409).
- **Avisos do sistema** (`.sys-notice`, `.msg-sys`): borda tracejada, rótulo "SISTEMA" em mono, sem avatar, sem voz.
  Usados para 409, para o evento SSE `sistema` e para falhas técnicas (modelo/servidor) — nunca dentro de uma bolha
  de agente. Se o núcleo recusar, a mensagem volta para o campo (`.msg-unsent`).
- **Autoria:** bolha só para agente (`.msg-agent`); mensagens antigas do Campanário em `.msg-legacy`
  ("registro antigo"), sem Refazer nem Ouvir. "Ouvir" usa a voz do agente responsável.
- **Reconhecimento:** botão `#reconBtn` no topo do histórico, item no menu do perfil e link nas boas-vindas. Folha com
  os agentes (todos os habilitados marcados) → conversa no modo `reconhecimento` aberta pelos próprios agentes.
- **Ajustes:** Agentes › interruptor "habilitado" (`data-hab`); Pessoas e perfis › "como prefere ser chamado(a)".

## Sessão 15 — ambiente reorganizado
- **Trilho agrupado** (`.rail-group`): AMBIENTE (Conversas, Agentes, Conhecimento, Sobre você) · ATIVIDADES (Tarefas,
  Rotinas, Navegação, Arquivos) · SISTEMA (Novidades, Configurações). Em telas baixas os rótulos somem; no celular o
  trilho rola na horizontal. Rotina em execução acende um ponto real no item Rotinas (`data-busy`, vindo de
  `/api/estado`.rotinas), nunca uma animação decorativa.
- **Conversa nova** limpa: sem sugestões, sem telemetria ("CORE / LOCAL NODE") e sem botão de Reconhecimento; só
  integrantes e o campo. Sem "Deixar conversarem": a continuação entre agentes é decidida pelo coordenador.
- **Indicador de rotina** no chat: o evento SSE `rotina` (fases inicio/passo/fim) atualiza `#composerStatus`.
- **Tarefas** (`js/atividades.js`): formulário rápido, filtro Abertas/Com agentes/Todas, grupos por prazo
  (atrasadas, hoje, revisão, próximas, sem prazo), subtarefas recuadas (`.row--sub`), `.task-check`, folha de edição
  com responsável e histórico; banner de migração das ferramentas antigas.
- **Rotinas**: lista com interruptor, gatilhos legíveis, etiqueta "sem internet"/"internet autorizada", Executar/Parar,
  editor em folha larga e histórico expansível com cada passo (`.hist-row`, `.hist-step`).
- **Novidades**: lê `/api/produto/novidades` (CHANGELOG.json); acusa versão incoerente.
- **Configurações**: Central do Sistema (valores reais ou "indisponível"), Atividade e auditoria, Emergência
  (`.frame-inline`) e Avançado. Agentes virou página própria; Memória é subpágina do Conhecimento.


## Macrossessão 16 — Cognição na interface (sem assistente paralelo)
- **Configurações › Cognição** (`Atividades.secCognicao`, `/api/cognicao`):
  - estado lido agora: modelo, contexto, raciocínio e limite de etapas, documentos e embeddings, memórias por
    tipo, estruturas, e o que está indisponível e por quê;
  - revisão da memória, com o botão "Arquivar duplicatas e marcar vencidas" (diálogo; nada é apagado);
  - falhas das respostas recentes por categoria;
  - catálogo de competências por área, com nível 0–5, "era N" quando mudou e um `<details>` com evidências,
    limites e próximos passos.

  Nenhuma porcentagem de inteligência.
- **Tarefas › Planos** (`#planList`, `.plan-card`, `.plan-step`, `.plan-mark[data-state]`, `.progress`):
  - Aprovar só aparece em plano sugerido (a única aprovação possível é a da pessoa);
  - Iniciar, Concluir, Interromper e Criar tarefas (quando há etapa-folha sem tarefa);
  - etapas recuadas por nível, "tarefa" e "aguarda etapa anterior" como etiquetas, e histórico de revisões em
    `<details>`.
- **Tarefas › Projetos**: linha com estado (seletor), contagem de itens por tipo, conversas vinculadas, e "Ver" (folha
  larga com o resumo completo, `.plan-pre`).
- **Tarefas › Investigações**: pergunta, estado, escopo e conclusão; "Ver" abre hipóteses, evidências, avaliação de
  independência e cronologia.
- Importação aceita também `.html`, `.htm`, `.epub` e `.json`.
