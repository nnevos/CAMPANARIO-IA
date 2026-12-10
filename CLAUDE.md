# CLAUDE.md — diretrizes permanentes do Campanário

## Estado (sessão 10b; ver também sessão 14 abaixo)
O produto oficial é o **Campanário original** (`src/campanario`, versão 3.0) com a inteligência substituída pelo
**núcleo** (`brainlab/campanario_nucleo`), montado como `APIRouter`, e uma **interface unificada Dark Matter**
(`src/campanario/web/app/`). Abre pelo `START.bat`/`CAMPANARIO.bat` (`python -m campanario.app.iniciar`, porta 8770),
com a arquitetura híbrida de modelos (seção "Arquitetura híbrida" abaixo). Não existem dois produtos: a interface da sessão 9 é só diagnóstico
(`DIAGNOSTICO_NUCLEO.bat`, 8771). A interface anterior (`/classico`) e o pipeline legado foram removidos em 4.0.0-rc4.
O Brain Lab (`brainlab/campanario_lab/`) é **referência**: não evolua, não o torne dependência do núcleo e não
reconstrua as camadas dele. A validação é o **uso normal**. Não crie novos kits de benchmark sem pedido explícito.
Decisões: `ARCHITECTURE_REVIEW.md` §13–15; interface e design system: `docs/INTERFACE_E_DESIGN_SYSTEM.md`.

## Desenvolvimento contínuo (desde a sessão 11)
Missão: uma IA generalista que compreende, aprende, raciocina, percebe, age e se comunica. Os **quatro cérebros**
(Cognitivo, Execução, Percepção, Comunicação) são **conjuntos de competências** do mesmo sistema, não modelos,
agentes ou processos separados. Por cima deles: integração, Auto Forge e personas.
- **Ordem:** competência → integração → personalidade. Os agentes (antes "personas") não mudam fatos,
  cálculos nem permissões. Sem agentes, as áreas do sistema funcionam, mas não há conversa (sessão 14).
- **Como evoluir:** capacidades novas entram como ferramentas ou como contexto do mesmo laço, nunca como orquestrador
  ou camada em volta dele. Reaproveite a infraestrutura existente (mesmo SQLite, base de conhecimento, sandbox,
  eventos SSE) e o open source maduro.
- **Interface:** sem abas por competência; tudo acessível pela interface principal.
- **Proibido:** funções simuladas, dependências externas obrigatórias, regras para perguntas ou benchmarks
  específicos.
- **Autonomia:** decisões técnicas seguras e reversíveis não pedem aprovação. Ações destrutivas, externas,
  financeiras ou de permissão exigem autorização do usuário. O Auto Forge nunca altera as próprias permissões nem as
  proteções.
- **Sem hardware, internet ou modelo:** valide o possível, documente o limite e siga outra frente.
- **Entrega:** um commit por etapa funcional, com push. Testes direcionados a cada etapa e a suíte completa nos
  marcos. Ao final, um relatório consolidado.
- **Retomada:** a **próxima tarefa** fica sempre no topo do `DEVELOPMENT_PROGRESS.md`, sem precisar repetir o
  pedido original.

## Sistema e agentes (desde a sessão 12)
O **Campanário é o sistema; os agentes são a ponte com a pessoa.** Fluxo: pessoa → agentes → competências → agentes →
pessoa. **Sessão 14: a conversa neutra foi revogada** (substitui a decisão da sessão 12 de "tudo funciona sem agentes
(modo neutro)"). Sem agentes existe um ambiente funcional (biblioteca, memória, ferramentas, ajustes), mas não existe
interlocutor conversacional.
- **Agentes:**
  - têm identidade, valores, gostos, iniciativa, voz e memória individual (`persona`) e relacional (`relacao`);
  - sabem que são artificiais e não inventam experiências físicas;
  - todos usam o **mesmo modelo, laço e ferramentas**;
  - a personalidade **nunca** muda fatos, cálculos, fontes, competências ou permissões;
  - evoluem só por experiência real: reflexão (`reflexao.py`) que cita as mensagens de evidência. Nada roteirizado.
- **Conversa coletiva:** participantes por conversa (`coletivo.py`).
  - O Campanário **coordena** a vez (chamada curta ao mesmo modelo, JSON), mas **não é uma personalidade**.
  - Quem fala é decidido pelo modelo, nunca por regex: mencionar um nome não equivale a chamar o agente.
  - Proteções: limite de falas, ninguém duas vezes seguidas, nada de concordância vazia, ferramentas
    reaproveitadas entre falas.
- **Pessoas:**
  - perfis (`usuarios.py`) e sessão anônima; o criador é um perfil marcado, **nunca** suposto como quem digita;
  - cada mensagem tem autor e cada memória tem dono, autor e origem;
  - escopos: `usuario`/`episodio` por perfil; `persona` por agente; `relacao` por agente e participante presente;
    `fato`/`procedimento` globais;
  - nada pessoal vaza entre perfis ou agentes. Memória importada ou antiga é "confirme antes de afirmar".
- **Voz:**
  - um motor de fala (`fala.py`), com GPU→CPU automático e dependências instaladas pelo START.bat
    (`dependencias.py`), sem configuração manual;
  - voz própria por agente, fila sem sobreposição, filtro de eco da própria voz.
- **Composição × endereçamento (sessão 13):**
  - a pessoa escolhe **quem integra** a conversa (painel "Integrantes da conversa", persistente), nunca quem
    responde a cada mensagem; o campo de mensagem é coletivo por padrão e não tem seletor de agentes;
  - o Campanário **não conta** como agente nem integrante: sem integrantes são 0 agentes. Contagens, nomes e
    estados vêm do gerenciamento real (`integrantes_block`), nunca de suposição do modelo;
  - chamada pelo nome ou @menção dá prioridade sem mudar a composição; "só ele responde" é opção explícita
    (`somente`); silenciado acompanha e não fala.
- **Contrato versionado:** `API_VERSION` (`campanario_nucleo/web.py`) em `/api/whoami` e `/api/estado`. Mudou uma
  rota ou um campo que a interface usa? Suba a versão e a constante em `js/main.js`. O lançador recusa abrir o
  navegador num servidor de outra versão.
- **Memória não confirmada** (`importado`/`anterior`) não entra sozinha no prompt; só por `recordar`, com rótulo,
  ou depois de confirmada pela pessoa.
- **Sistema sem conversa neutra (sessão 14):**
  - sem agente disponível o núcleo **não gera** (nem por API): `SemInterlocutor` → HTTP 409 com `codigo`
    (`sem_agentes`, `sem_integrantes`, `agentes_indisponiveis`, `todos_silenciados`) e mensagem operacional
    determinística. Nada de agente invisível, implícito, temporário ou "fallback" do Campanário;
  - toda resposta conversacional tem autor `agente:<slug>`; mensagens antigas `campanario` ficam como registro
    histórico ("Campanario (registro antigo)"), nunca reatribuídas;
  - avisos do sistema são visualmente distintos (`.sys-notice`), sem personalidade e sem voz;
  - conversa nova recebe todos os agentes **habilitados** (`personas.habilitado`); a escolha vale só para ela;
  - **Reconhecimento** (`conversations.modo='reconhecimento'`): o sistema só abre a conversa; os agentes se
    apresentam e aprendem como a pessoa quer ser chamada (`registrar_tratamento` → `usuarios.tratamento`).
    "Perfil principal" é identificador interno, nunca nome nem tratamento;
  - os agentes distinguem fato verificado, inferência, hipótese, opinião e incerteza; a personalidade nunca muda
    fatos. Selecionado não significa obrigado a responder nem N chamadas ao modelo.
- Decisões: `ARCHITECTURE_REVIEW.md` §17–20.

## Convivência, atualidade e rotinas (desde a sessão 15)
- **Conversa entre agentes sem botão:** o coordenador recebe a situação ("já respondida", quem falou, o que foi
  dito) e decide continuar ou parar; resultados de ferramentas são compartilhados entre as falas (cache da caixa de
  ferramentas). Não recrie botões do tipo "Deixar conversarem" nem gatilhos artificiais equivalentes.
- **Tempo:** `tempo.py` + `Settings.fuso`; o prompt recebe data, hora, dia da semana e fuso reais.
- **Atualidade:** notícias e clima só por ferramenta (`buscar_noticias`, `consultar_clima`, `atualidades.py`), com
  data por item e fonte; o que não foi encontrado é dito como não encontrado, nunca completado pelo modelo.
- **Rotinas** (`rotinas.py`): motor geral (gatilhos, condições, ações reutilizáveis, agentes, histórico). Gatilhos
  de frase ou intenção são decididos pelo modelo (`detectar`), nunca por regex. Internet **por rotina**, autorizada só
  pela pessoa; um agente nunca cria rotina com internet. "Bom dia" é só a rotina de referência, editável.
- **Tarefas** (`tarefas.py`): um agente nunca conclui uma tarefa: pede "revisão" e a pessoa confirma.
- **Central do Sistema** (`sistema.py`): só valores lidos do sistema; o que não pode ser lido é "indisponível".
- **Novidades e versão — obrigação permanente:** toda entrega que mude o produto atualiza `CHANGELOG.json`
  (estruturado, escrito à mão, item com `tipo` novo/melhoria/correcao/removido) **e** `VERSAO.json`, com a versão
  mais recente do CHANGELOG igual à instalada (o teste `test_sessao15_produto` confere). A tela Novidades lê esse
  arquivo; nunca gere o histórico por IA.
- **Navegação:** Ambiente (Conversas, Agentes, Conhecimento, Sobre você) · Atividades (Tarefas, Rotinas,
  Navegação, Arquivos) · Sistema (Novidades, Configurações). Notas e Calculadoras saíram da navegação; as notas
  antigas migram para o Conhecimento sem apagar os originais (`/api/produto/migracao`).
- Decisões: `ARCHITECTURE_REVIEW.md` §21.

## Roteiro em macrossessões e Cognição (desde a macrossessão 16)
- **Roteiro:** Fundação (sessões 01–15, versão 3.1.0) → **M16 Cognição** → M17 Execução → M18 Percepção →
  M19 Comunicação → M20 Integração → expansões posteriores (Auto Forge avançado, Mobile, Modo Patrulha,
  integração ambiental).
  - Subdivisões (16.1, 16.2…) são permitidas; avançar depende de maturidade medida, não de número de sessões.
  - Não avance para a macrossessão seguinte nem antecipe expansões sem pedido explícito.
  - Critérios: `DEVELOPMENT_ROADMAP.md`.
- **A Cognição não é um agente.** É o conjunto de competências que todos os agentes usam. Nunca crie um agente
  "Cognitivo" nem reintroduza o Campanário como interlocutor.
- **Competências cognitivas são ferramentas do laço único**, uma por área com `acao`: `aprofundar`,
  `autoconhecimento`, `projetos`, `relacoes`, `planos`, `decidir`, `investigacao`, `aprender`.
  - Estruturas em `cognicao.py`; cálculos e revisões em `metacognicao.py`.
  - Nada é obrigatório: o modelo decide quando usar.
- **Esforço adaptativo:** só o modelo amplia (`aprofundar`), uma vez por resposta, com restauração garantida. Nunca
  crie classificador de esforço nem inferência extra obrigatória por mensagem.
- **Supervisão:**
  - só a pessoa aprova planos;
  - etapa concluída por agente exige evidência;
  - procedimentos e experiências nunca executam nada nem concedem permissões;
  - a consolidação só arquiva ou marca, nunca apaga;
  - investigação externa só com internet autorizada;
  - nenhum ajuste de pesos em produção.
- **Sem inventar:**
  - valor ausente fica ausente (a decisão mostra um intervalo);
  - a mesma origem não é corroboração;
  - confiança é qualitativa (sem porcentagens);
  - níveis do catálogo só sobem com evidência (testes simulados não contam).
- **Catálogo persistente:** `docs/COMPETENCIAS_COGNITIVAS.json`. Atualize nível, evidências e limitações a cada
  entrega cognitiva. Arquitetura e pesquisa: `docs/ARQUITETURA_COGNITIVA.md`. Decisões: `ARCHITECTURE_REVIEW.md`
  §22.

## Confiabilidade do conhecimento (desde a M16.2)
- **Proveniência no histórico:** cada resposta de assistente recente leva, no histórico enviado ao modelo, um
  "registro do sistema" (`service.registro_de_fontes`) com o que foi realmente consultado e o que foi citado sem
  leitura. É gerado pelo sistema, nunca gravado no texto da resposta. Não remova: é a base da contestação.
- **Citação sem leitura:** `[dN:cM]` que nenhuma ferramenta mostrou volta **uma vez** ao modelo para consultar e
  reescrever (`agent.citacoes_sem_leitura`). Não é portão: se persistir, a interface só avisa. Não crie validador
  rígido nem segunda revisão.
- **Falha de ferramenta:** o erro volta ao modelo com orientação de recuperação (`agent.RECUPERACAO`), nunca com
  "peça para repetir". O limite de etapas segue sendo a única proteção contra laço.
- **Documentos:** o nome de uma tabela ou capítulo não diz o conteúdo; documento sem paginação responde isso
  explicitamente; numeração impressa do PDF (PageLabels) é informada ao ler uma página. Aplicar regras = localizar a
  estrutura e as regras de cada parte, aplicar, calcular com `executar_codigo`, marcar pendências.
- Nada disso usa regex de conteúdo: os únicos padrões são os ids que o próprio sistema gera. Decisões:
  `ARCHITECTURE_REVIEW.md` §23.
- **M16.3 (consolidação, §24):** antes de mexer no prompt ou no modelo, verifique a **extração e o contexto entregue**
  (o que a busca devolve, em que ordem, com quanto contexto contínuo). PDF sem Docling é lido por colunas
  (`ingest._texto_por_colunas`); trechos juntam parágrafos da mesma página/seção; resultados são gravados inteiros e
  o cache só reaproveita resultados completos; documentos antigos melhoram só com `reprocess_document`. No grupo, a
  última mensagem de outro agente leva a nota de vez (`nota_de_vez`) — não troque papéis de mensagem. Validação com
  modelo real: `brainlab\M163_CONHECIMENTO.bat` no PC de referência (casos fixos; não crie baterias novas).
- **M16.3.1 (§25):** trechos de PDF têm caminho de seção (`leitura_pdf = 3`, títulos por tamanho de fonte; Docling por
  nível). A revisão única também confere se o trecho citado **contém** o que a frase afirma
  (`agent.citacoes_sem_sustentacao`, lexical/numérica, nunca portão); o resto vai para `meta.sem_sustentacao`, aviso e
  `registro_de_fontes`. `tokens_in` é soma; o contexto é `tokens_por_chamada` vs `contexto_max`.
- **M16.4 (§26):** antes de culpar o modelo, meça a recuperação com o texto real (consulta → trecho certo no top-6).
  Título sozinho e seção minúscula não viram trecho (`store._so_titulo`, `BLOCO_MINIMO`); a seção anterior entra no
  índice e no cabeçalho ("antes:"); TXT ganha títulos pela tipografia; `listar_documentos(documento_id, secao)` é o
  sumário. Frase mal citada recebe `sugestao` do trecho lido certo. Dado ausente do texto extraído é extração, não prompt.
- **M16.5 (§27):** texto entre aspas com citação é conferido **palavra por palavra** (`agent._literal_confere`) e sai da
  afirmação avaliada; aspas sobre o que já foi dito na conversa (`texto_da_conversa`) não são do documento. Fala de outro
  agente é afirmação, não fonte. Depois de atendido um pedido de tarefa, fala extra do grupo precisa servir a ele; a
  última fala da rodada é avisada pelo contador. `meta.vez` guarda a vez dada pela coordenação. Sem verificador
  semântico por modelo (seria segunda revisão).
- **M16.6 (§28):** um turno lê ~2% de um livro e só ids sobrevivem à resposta: compreensão de documento longo é o
  **estudo** (`conhecimento/estudo.py`): uma chamada por unidade, em segundo plano e sob pedido, ficha conferida contra
  os próprios trechos (id de fora descartado; sem sustentação = "a conferir"); níveis acima por **agregação
  determinística**, nunca resumo de resumo. Acesso por `listar_documentos(secao|conceito)`; `estudar_documento` inicia.
  Fichas são do Campanário (não do agente); conversas nunca escrevem nelas; reprocessar = `desatualizado`. Sumário
  sem filtro cobre o documento inteiro.
- **M16.7 (§29):** antes de adotar um mecanismo de outro projeto, leia o código dele e meça a lacuna no Campanário
  (pesquisa em `docs/PESQUISA_M167_REFERENCIAS.md`). O sumário sem filtro nunca amostra (`tools._mapa`: nível de
  títulos que separa, grupos consecutivos por linha, assuntos de todas as unidades que cruzam a linha); itens de ficha
  levam `evidencia` literal localizada (não achada = "a conferir"); fichas entram em `buscar_documentos` pela tabela
  `estudo_busca` (só conferidos liberam citação). Sem resumo hierárquico, grafo ou reranker sem medição real.
- **M16.8 (§30):**
  - bateria geral congelada em `brainlab/viability/m168/`, com documentos inéditos e conjuntos dev, val e final; o
    final nunca orienta correções;
  - executor `viability/m168_bateria.py` (`--componentes` determinístico; o resto com modelo real, sempre em pasta
    temporária); lançador `brainlab\M168_BATERIA.bat`;
  - toda ingestão guarda o **caminho de títulos** pelo nível (não só o último título);
  - não altere gabaritos nem cenários da bateria para passar.
- **M16.9 (§31):**
  - títulos sublinhados (RST e Setext) e código (cercado, indentado, `<pre>`) são tratados pela sintaxe;
  - PDF tira a moldura e intercala as tabelas;
  - seções juntadas continuam no sumário (`chunk_secoes`);
  - o resumo da conversa e o `_fit` guardam os ids lidos;
  - meça `titulos_no_sumario` (o que o agente vê);
  - bateria em `viability/m169/` (dev, indep, indep2) com o lançador `brainlab\M169_BATERIA.bat`;
  - um conjunto independente que orientou uma correção exige um novo conjunto para medir.
- **M16.10 (§32):**
  - antes de mexer em prompt ou modelo, conte os turnos **sem consulta**;
  - mensagem nova da pessoa sempre tem uma resposta ("ninguém" vale só para falas extras);
  - o registro de fontes marca ids citados sem reler nesta resposta;
  - seções juntadas guardam a posição real, e o sumário diz onde o corpo continua;
  - a reavaliação de respostas gravadas vai para arquivo novo, sem mudar gabaritos;
  - `indep3` já orientou uma correção, então uma nova correção orientada por ele exige um `indep4`.
  - rodada real pós-correção: a iniciativa sozinha não fez Morgana abrir as respostas. A coordenação recebe os
    agentes em ordem de iniciativa e "reservado não abre a resposta" (3.2.11);
  - tabelas entram no sandbox só por `abrir_tabela`;
  - a bateria grava `vez` por fala;
  - resposta sem consulta em conversa longa continua sendo a maior fonte de erro, e como tratá-la é decisão pendente
    da pessoa.

## V4 — o sistema conduz o procedimento (desde a M17, §34)
- **Motor:**
  - padrão `campanario_nucleo/v4/motor.py` (`Settings.motor`);
  - o v3 continua como reversão; os testes antigos fixam `CAMPANARIO_MOTOR=v3` no conftest.
- **Revisões de regras anteriores:**
  - **sessão 14:** sem habitante disponível, o sistema responde em **modo neutro** (autor `sistema`, sem
    personalidade e sem voz). "Todos silenciados" continua sem resposta;
  - **"sem inferência extra obrigatória por mensagem":** uma compreensão estruturada (JSON Schema, raciocínio baixo)
    por mensagem substitui a coordenação por fala do v3. Se ela falhar, vale o caminho determinístico.
- **A busca é do sistema:**
  - a mensagem original da pessoa sempre entra nas consultas;
  - a sondagem é sobreposição de termos, nunca lista de palavras;
  - não volte a deixar a consulta só à iniciativa do modelo.
- **Habitantes:**
  - ordem: interface > @menção > compreensão validada contra os participantes > `respondente_padrao` (morgana);
  - uma resposta por padrão; debate só pedido, até `debate_falas`;
  - o modelo nunca é o único seletor.
- **Verificação:**
  - números sem origem e resposta documental sem citação, além das conferências do laço;
  - no máximo uma correção, adotada só se não piorar; nunca uma segunda revisão.
- **Memória:**
  - extraída só com citação literal da pessoa, autor `extraido` (não confirmada);
  - estado estruturado em `v4_estado`; fato sem leitura vira hipótese.
- **Planos:**
  - só planos aprovados são executados (`v4/planos.py`);
  - etapa concluída exige conferência sem problemas graves; senão fica bloqueada com o motivo.
- **Migração:**
  - aditiva (só tabelas `v4_*`);
  - backup que nunca sobrescreve; restauração que preserva a pasta atual (`v4/migracao.py`).
- **Contrato:** `turn_start` abre cada fala (com `de` = total da rodada), inclusive no modo neutro. API 18.
- **Validação:** nada sobre qualidade é afirmado sem o `brainlab\M17_LABORATORIO.bat` com modelo real.
  Versão 4.0.0-rc1 até lá.

## Arquitetura híbrida de modelos (desde 4.0.0-rc2)
- **Hardware de referência:** RTX 5060 Ti 16 GB, 16 GB de RAM. Tudo tem de caber na VRAM: modelo que transborda
  para a RAM torna até uma saudação lenta (o qwen3.5:27b tem 17 GB só de pesos).
- **Perfis** (`Settings.perfil`), ambos com o mesmo laço e as mesmas ferramentas:
  - **rápido** (`qwen3:4b-instruct`, 8k, `think=false`): compreensão estruturada da V4, conversa simples e as
    chamadas auxiliares (títulos, coordenação, rotinas, memória, compactação, reflexão). Use a variante
    *instruct*: a tag `qwen3:4b` é a thinking-2507 e ignora `think=false`;
  - **especialista** (`qwen3.5:9b`, 16k): documentos, evidência, estudo, dados, tarefas e extração estruturada.
- **A rota é da compreensão** (`MotorV4.rota`): só `estrategias == ["conversa"]` com compreensão válida vai ao rápido.
  Compreensão que falhou fica no especialista. Nunca decida a rota por regex ou palavras da mensagem.
- **Configuração:** `config.yaml` (raiz, versionado) < `configuracoes.json` (interface) < `CAMPANARIO_<CAMPO>`.
  Prompts da V4 em `prompts/*.md` (`campanario_nucleo/prompts.py`). Segredos e caminhos ficam só no `.env`.
- **Embeddings:** `bge-m3`. Trocar o modelo reindexa em segundo plano (`service._reindexar_embeddings`).
- **Ollama** (variáveis do Windows): `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`,
  `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=3`. `keep_alive` por perfil em cada chamada.
- **Testes:** o conftest isola o `config.yaml` e fixa o cenário antigo (gpt-oss:20b, 32k, sem roteamento); o
  roteamento é testado em `brainlab/tests/test_hibrido.py`.
- A pasta `CAMPANARIO-PYTHON` foi removida: o único ambiente é `brainlab/.venv`.
- **Desde 4.0.0-rc3:**
  - **Uma trava por modelo** (`service.trava(perfil)`): `gpu_lock` = especialista (estudo, respostas documentais);
    `trava_rapida` = perfil rápido (compreensão, conversa, títulos, coordenação, rotinas, memória, reflexão). Sem
    roteamento as duas são a mesma. Não volte a pôr chamada do perfil rápido sob o `gpu_lock`.
  - **Raciocínio no Qwen é liga/desliga:** `baixo` e `desligado` → `think=false`; `medio`/`alto` → `think=true`.
    Só o gpt-oss tem nível de esforço.
  - **Rota de conversa** (`MotorV4.rota`, independente do roteamento de modelos): prompt `prompts/sistema_conversa.md`
    com a persona primeiro e sem regras de documentos. `personas.prompt_block` compacta os campos e tira texto
    duplicado entre eles.
  - **Rascunho:** na rota do especialista o texto parcial não vai à interface (`v4.motor.sem_rascunho`;
    `interface.transmitir_rascunho`). A revisão de citações cita o pedido original e proíbe narrar a revisão.
  - **Conversa no modelo pequeno:** `personas.prompt_block(slug, so_voz=True)` (resumo, jeito de falar, temperamento,
    iniciativa, regras) e `prompts/sistema_conversa.md` POR ÚLTIMO no prompt; `modelos.rapido.temperatura` (0.4).
    Listas de interesses e o texto de identidade viravam gancho puxado do nada num "oii". Não volte a pôr o bloco
    completo da persona na rota rápida sem medir com o modelo real.
  - **Celular:** a pessoa decidiu (10/12) descartar o APK atual e fazer um APK novo do zero, numa frente própria.
    O companion (`/api/companion/v1`) saiu em rc4; o APK antigo não conversa mais com o PC. Ficam o pareamento e os
    dispositivos em `/api/app/*` (`app/pareamento.py`), base para o APK novo.

## Desde 4.0.0-rc4
- **Legado removido** (decisão da pessoa, 10/12): `chat`, `brains`, `agents`, `response`, `runtime`, `gateway`,
  `companion`, `e2e`, `mobile`, `api.py`, `bootstrap`, `composition`, `storage`/Alembic, `/classico` e os testes que
  só cobriam isso. O produto (`src/campanario`) é: `main.py`, `nucleo_integracao`, `produto_api`, `voice25`
  (`/api/v1/voice/*`), `app/*` (lançadores, pareamento, mapa, atualizações, segurança local), `utilities`
  (`/ferramentas`, modo pessoal; o modo V9/PF6 fica fechado com 503) e `model/` (usado por `config.py`).
  `/api/app/status` lê o núcleo e o Ollama. Os dados antigos (`campanario.sqlite3` do legado) só são lidos por
  `nucleo_integracao.legacy_db_path` para a migração de notas e tarefas.
- **Estratégia `atualidade`** na compreensão (notícias, clima, acontecimentos, preços, pesquisa na internet): ferramentas
  web sem a biblioteca e sem sondagem. Com a internet desligada entra `WEB_OFF`. O estado da internet vai sempre ao
  prompt, depois do bloco de tempo.
- **Verificação:** o prompt de sistema (tempo, perfil, memória) conta como origem de números. `numero_sem_origem` só
  pede correção quando a resposta dependia de consulta. A correção pede uma resposta sem notas de correção.
- **Quem responde:** interface > @menção > compreensão > **quem respondeu antes** (`MotorV4._quem_respondeu`) > padrão.
  Falar sobre um habitante não é chamá-lo (prompt da compreensão).
- **Voz na rota rápida:** `personas.GUIDE_VOZ` (curto e afirmativo) e `prompts/sistema_conversa.md` sem lista de
  proibições. Não volte a empilhar regras negativas: meça com o modelo real antes.
- **Memória:** a individual do agente aparece como "Memoria sua (... nao sao fatos sobre a pessoa)", e a reflexão
  guarda o contexto de cada gosto.
- **Integrantes no V4:** o prompt do agente leva `integrantes_block` (composição real), nas duas rotas.
- **Sondagem em conversa pura** conta os termos da mensagem ORIGINAL da pessoa, não da reescrita da compreensão.

## Desde 4.0.0-rc5
- **Perfil `conversa`** (`Settings.perfil("conversa")`, `modelos.conversa` no config.yaml; decisão da pessoa, 10/12): a
  compreensão segue no rápido (4b) e a RESPOSTA da rota de conversa é escrita pelo `qwen3.5:9b` sem raciocínio. Sendo o
  mesmo modelo do especialista, usa a janela e o keep_alive dele (sem recarregar) e a MESMA trava (`service.trava
  ("conversa")` = `gpu_lock`): com `OLLAMA_NUM_PARALLEL=1` uma conversa espera a geração em curso do especialista e a
  interface mostra "Aguardando o modelo terminar outra resposta...". Vazio = o próprio rápido.
- **Exemplos de fala** (`personas.exemplos`, campo editável): o Qwen copia forma mais do que segue adjetivos. Nada de
  cumprimento nos exemplos (o 9b repetia a frase palavra por palavra). A migração preenche só a Morgana e o Todd e só
  quando a coluna é criada.
- **Atualidade** inclui continuação de assunto atual e "consegue achar..." (prompt da compreensão); `ESTRATEGIA_TXT
  ["atualidade"]` dá a forma de mensagem às notícias. A rota de conversa com internet recebe "Nesta resposta nao houve
  busca" (fato, não proibição).
- **Grupo com um só falante:** falas recentes de outro agente ganham nota de autoria (`MotorV4._nota_outros`; sem ela o
  9b devolveu a fala do Todd como da Morgana). Debate com um único chamado é "a vez dele" (`habitantes.selecionar`).
- **Temperatura da conversa 0,4** (medida): a 0,6 o 9b voltou a inventar céu e "novidades".

## Eficiência de trabalho (tokens) — sem reduzir a qualidade
- **Contexto:**
  - recupere só o contexto relevante (grep e trechos, não arquivos inteiros);
  - não releia o que já foi lido nem refaça investigações concluídas;
  - use os documentos persistentes (PROGRESS, catálogo, ARCHITECTURE_REVIEW) como memória de desenvolvimento.
- **Implementação e testes:**
  - agrupe implementações relacionadas;
  - rode testes direcionados durante o trabalho e as suítes completas nos checkpoints;
  - prefira scripts determinísticos.
- **Comunicação:**
  - evite relatórios intermediários longos e benchmarks redundantes;
  - não pare só para mostrar progresso;
  - pergunte só em bloqueio real ou autorização necessária.
- **Compactação:** preserve o essencial (estado, decisões, caminhos) e retome do último checkpoint commitado.
- Economia de tokens não justifica reduzir a qualidade.

## Antes de começar
Leia `DEVELOPMENT_PROGRESS.md` (estado e próxima tarefa), `ARCHITECTURE_REVIEW.md` (seções 13–23) e, conforme o trabalho, `ARCHITECTURE.md` (Brain Lab),
`VALIDATION_PROTOCOL.md`, `DEVELOPMENT_ROADMAP.md`, `TECHNOLOGY_MAP.md`. Atualize o PROGRESS ao final de cada sessão.

## Onde está o quê
- `src/campanario/` — **produto**: servidor FastAPI (`main.py`), integração com o núcleo (`nucleo_integracao.py`,
  `produto_api.py`), mapa, utilidades, voz, celular, lançadores (`app/iniciar.py`, `app/desktop.py`).
  - `web/app/` — **interface oficial**: `ds/tokens.css` + `ds/components.css` (design system; use os tokens, nunca
    cores soltas), `app.css` (layout), `js/ui.js` (ícones, sigilo, toasts, menus, folhas), `js/chat.js`
    (Conversas), `js/views.js` (Biblioteca, Memória, Ferramentas, Ajustes), `js/main.js` (navegação).
    Sem CDN, fontes remotas ou build. `static/` guarda só os scripts do mapa (`navigation-v2.js`, `gps-map.js`).
- `brainlab/campanario_nucleo/` — **inteligência**: laço (`agent.py`), backends (`llm.py`), ferramentas
  (`tools.py`), serviço, contexto e títulos automáticos (`service.py`), rotas (`web.py`: `create_router`), internet
  opcional (`web_acesso.py`), base de conhecimento (`conhecimento/store.py`), sandbox (`sandbox/`, processos
  `spawn`: todo lançador precisa da guarda `if __name__ == "__main__"`).
  Sessão 11: `memoria.py` (memória com tipos, FTS5), `percepcao.py` (visão/áudio), `documentos_saida.py`
  (docx/pdf), `sandbox/arquivos.py` (gráficos e planilhas do sandbox), `personas.py` (personas opcionais);
  interface `js/voz.js` (conversa por voz contínua). Decisões: ARCHITECTURE_REVIEW §16.
  Sessão 12: `fala.py` (motor de fala), `dependencias.py` (instalação automática), `usuarios.py` (perfis/autoria),
  `coletivo.py` (participantes e coordenador), `reflexao.py` (evolução dos agentes); voz própria em `voice25.py`.
  Sessão 14: `coletivo.situacao`/`preencher_padrao`, `service.SemInterlocutor`, rota `/api/interlocutor`, Reconhecimento.
  Sessão 15: `tempo.py`, `atualidades.py`, `rotinas.py`, `tarefas.py`, `sistema.py`; interface `js/atividades.js`
  (Tarefas, Rotinas, Novidades, Central do Sistema); `CHANGELOG.json` + `VERSAO.json` na raiz.
  M16: `cognicao.py` (projetos, relações, planos, investigações), `metacognicao.py` (decisão, consolidação,
  diagnóstico, autoconhecimento), `conhecimento/formatos.py` (HTML/EPUB/JSON); interface Configurações › Cognição e
  Tarefas › Planos/Projetos/Investigações (`js/atividades.js`); catálogo `docs/COMPETENCIAS_COGNITIVAS.json`.
  M16.6: `conhecimento/estudo.py` (estudo de documento; roteiro `brainlab/M166_ESTUDO.bat`).
- `brainlab/campanario_lab/` — Brain Lab (referência). `brainlab/viability/` — kit da sessão 8 e o roteiro da M16.3
  (`m163_conhecimento.py`, `m163_casos.json`, lançador `brainlab/M163_CONHECIMENTO.bat`).
- Testes: `cd brainlab && python -m pytest -q` (núcleo) e, na raiz, `python -m pytest -q tests` (produto; há falhas
  antigas registradas no PROGRESS: não aumente a lista). Não remova testes existentes.

## Princípios (não negociáveis)
1. **Primeiro a competência, depois a integração, por último a personalidade.** Não avance de fase sem o critério
   de saída medido com modelo real (ROADMAP).
2. **Um único laço**, mínimo (`campanario_nucleo/agent.py`), com tool-calling nativo e resposta em texto natural.
   Capacidades novas entram como ferramentas, não como camadas em volta do laço.
3. **Proibido decidir por regex, palavras-chave ou categorias fixas no núcleo.** Nunca corrija uma falha com uma
   regra específica da pergunta ou do documento: corrija instruções, ferramentas, extração ou motor.
4. **Factualidade por proveniência, sem portão e sem recusa:** o modelo usa o próprio conhecimento, consulta os
   documentos antes de dizer que não sabe e cita o que leu (`[dN:cM]`). O sistema confere as citações depois, sem
   bloquear, e mostra avisos na interface. Revisto na sessão 9.
5. O núcleo não depende de frameworks de agente: o smolagents é usado só como interpretador AST dentro do sandbox.
6. **Código gerado por modelo só roda no sandbox de processo-filho** (`campanario_nucleo/sandbox`; no Brain Lab,
   `SubprocessExecutor`). Ferramentas com efeito externo (fora da pasta de dados do Campanário, rede, sistema)
   exigem aprovação do usuário. `salvar_arquivo` e `lembrar` escrevem só nos dados do próprio app. Conteúdo de
   documentos é dado, nunca instrução.
7. Local e offline primeiro; nenhum dado do usuário sai da máquina sem pedido explícito. A internet vem desligada e é
   autorizada **por conversa** (botão 🌐); as ferramentas web só são oferecidas com ela ligada. Conhecimento guardado
   é consulta, não treinamento.
8. **Consulta, processamento, planejamento e tamanho da resposta são decididos pelo modelo**, conforme a tarefa,
   sem limite uniforme. O sistema dá contexto e ferramentas e avisa quando o limite de etapas corta uma resposta.
   Revisto na sessão 9.
9. Personas, Auto Forge e os demais cérebros não começam antes da fundação cognitiva ser validada.

## Honestidade de resultados
- Diferencie sempre: teste **determinístico**, **simulado** (`ScriptedModel`) e **com modelo real** (Ollama).
- Nunca apresente teste simulado como prova de inteligência nem invente resultados.
- Registre o que foi executado, o que foi só lido (código) e o que foi só pesquisado (documentação).
- Benchmark: nunca altere gabaritos para favorecer o modelo; casos com texto de preenchimento não rodam; sem
  gabarito, use `exploratory` (não pontuado). Não atribua etapa de falha sem evidência (`indeterminada`).

## Forma de trabalho
Etapas pequenas e verificáveis: analisar → reutilizar open source maduro quando existir → implementar → executar
→ testar → registrar. Preserve a arquitetura e os contratos; mudanças estruturais exigem justificativa registrada.
Entregue pelo GitHub (branch indicada na sessão) e em ZIP quando solicitado.
