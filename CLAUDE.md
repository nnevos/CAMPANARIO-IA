# CLAUDE.md — diretrizes permanentes do Campanário

## Estado (sessão 10)
O ponto de decisão da sessão 8 foi resolvido (`ARCHITECTURE_REVIEW.md`, seção 13). O produto agora é o **núcleo mínimo**
em `brainlab/campanario_nucleo/`, aberto pelo `START.bat`, com o gpt-oss:20b como modelo inicial. O Brain Lab
(`brainlab/campanario_lab/`) é **referência**: não evolua, não o torne dependência do núcleo e não reconstrua as
camadas dele (plano obrigatório, monitor, portão de verificação, ledger, resposta em código).
A validação agora é o **uso normal** pelo usuário. Sessão 10: pesquisa na internet como ferramentas opcionais e
base de conhecimento com procedência (`ARCHITECTURE_REVIEW.md`, seção 14). Não crie novos kits de benchmark sem pedido explícito.

## Antes de começar
Leia `DEVELOPMENT_PROGRESS.md` (estado e próxima tarefa), `ARCHITECTURE_REVIEW.md` (seção 13) e, conforme o trabalho, `ARCHITECTURE.md` (Brain Lab),
`VALIDATION_PROTOCOL.md`, `DEVELOPMENT_ROADMAP.md`, `TECHNOLOGY_MAP.md`. Atualize o PROGRESS ao final de cada sessão.

## Onde está o quê
- `brainlab/campanario_nucleo/` — **sistema atual**: laço (`agent.py`), backends (`llm.py`), ferramentas (`tools.py`),
  serviço e contexto (`service.py`), internet opcional (`web_acesso.py`: busca ddgs/SearXNG, leitura trafilatura, bloqueio
  de endereços privados), base de conhecimento com tipo/URL/data (`conhecimento/store.py`), web e interface (`web.py`, `static/`), documentos (`conhecimento/`), sandbox (`sandbox/`).
- `brainlab/campanario_lab/` — Brain Lab (referência). `brainlab/viability/` — kit da sessão 8.
  `src/campanario/` — legado R3.23: **referência, não alterar**.
- Testes: `cd brainlab && python -m pytest -q` (devem passar sempre; não remova testes existentes).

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
