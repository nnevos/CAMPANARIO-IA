# M16.12 — Mapa de reutilização

Decisões possíveis: PRESERVAR · ADAPTAR · SUBSTITUIR · RECONSTRUIR · REMOVER · INVESTIGAR.
"Impacto" = efeito esperado nos critérios (confiabilidade, documentos, fidelidade…), **a medir**.

| Componente | Local | Responsabilidade | Problemas | Dependências | Decisão | Justificativa | Impacto |
|---|---|---|---|---|---|---|---|
| Banco SQLite + FTS5 | `campanario_nucleo/db.py` | conversas, mensagens, metadados | nenhum estrutural | todo o núcleo | **PRESERVAR** | migração aditiva basta | manutenção |
| Ingestão | `conhecimento/ingest.py`, `formatos.py` | PDF/TXT/MD/RST/HTML/EPUB/JSON → trechos com caminho de títulos | o PDF real da pessoa nunca foi medido com Docling no Windows | Docling opcional, pypdf | **PRESERVAR** | 20/20 nos caminhos [D] | documentos |
| Busca híbrida | `conhecimento/store.py` | BM25 + embeddings + RRF; modos | sem reranker; k fixo | embeddinggemma | **PRESERVAR** (+INVESTIGAR reranker) | 10/10 no top-6 [D] | documentos |
| Estudo de documento | `conhecimento/estudo.py` | fichas por unidade, conferidas, agregação | só disparado por ferramenta; nunca rodado com modelo real | modelo, store | **ADAPTAR** | disparo pelo sistema (ao anexar livro longo ou a pedido na interface), em segundo plano | compreensão de livro longo |
| Laço de ferramentas | `agent.py` `run_turn` | tool-calling, `_fit`, revisão de citações | o modelo decide se consulta; avisos acumulados | llm, tools | **ADAPTAR** | vira a etapa "ação" do motor v2; avisos reavaliados por A/B | confiabilidade |
| Verificação de citações | `agent.citacoes_sem_leitura`, `citacoes_sem_sustentacao`, `_literal_confere` | fidelidade pós-resposta | só `[dN:cM]` | — | **PRESERVAR** | mecanismo de fidelidade mais forte, determinístico | fidelidade |
| Registro de fontes | `service.registro_de_fontes` | proveniência no histórico | — | db | **PRESERVAR** | base da contestação | fidelidade |
| Prompt de sistema | `service.system_prompt` | ~15 blocos, ~4,9 mil tokens | crescimento sem A/B; conteúdo volátil no início | — | **RECONSTRUIR** | prompt mínimo por rota; volátil no fim; cada regra precisa de evidência | contexto, confiabilidade |
| Catálogo de ferramentas | `tools.py` | 26 ferramentas | todas em toda chamada; ~6,8 mil tokens | — | **ADAPTAR** | ferramentas por rota (3–6); implementações preservadas | contexto, seleção |
| Compactação | `service._maybe_compact` | resumo livre | grava erros como fatos | modelo | **RECONSTRUIR** | resumo estruturado (fatos com fonte, decisões, pendências, premissas da pessoa marcadas como "afirmado pela pessoa") | fidelidade |
| Coordenador | `coletivo.Coordenador` | vez por JSON livre a cada fala | falas extras alucinadas; Todd abre 28/42 | modelo | **SUBSTITUIR** | padrão por configuração (respondente padrão) + classificação estruturada substituindo a chamada atual; debate só se pedido | comunicação, custo |
| Integrantes / participantes | `coletivo.py` (resto), `integrantes_block` | composição da conversa | — | db | **PRESERVAR** | correto e medido [R-CPU] | — |
| Agentes / personas | `personas.py`, `reflexao.py` | identidade, voz, memória própria | reflexão não medida | modelo | **PRESERVAR** personas; **INVESTIGAR** reflexão | a personalidade fica; a reflexão só com evidência de valor | — |
| Memória | `memoria.py` | tipos, escopos, FTS5 | escrita depende do modelo chamar `lembrar` (0 em uso real) | db | **ADAPTAR** | extração pós-turno pelo sistema (padrão Mem0), estado "a confirmar"; armazenamento preservado | memória |
| Cognição: projetos, relações, investigações | `cognicao.py` | CRUD por ferramenta | adoção 0 | db | **ADAPTAR** | mantém os dados e a interface (Tarefas); sai do catálogo do modelo | contexto |
| Cognição: planos | `cognicao.py` | plano aprovado pela pessoa | não é executado por nenhum motor | db | **RECONSTRUIR** | plano estruturado, executado etapa por etapa pelo motor, com evidência por etapa | tarefas longas |
| Metacognição: decidir, autoconhecimento, aprender, aprofundar | `metacognicao.py` | decisão com intervalo, diagnóstico | adoção 0 | db | **ADAPTAR** (decidir) / **REMOVER do catálogo** (aprofundar, autoconhecimento, aprender) | cálculo da decisão é útil como função do sistema; as demais nunca usadas | contexto |
| Rotinas | `rotinas.py` | gatilhos e ações | `detectar` = chamada extra por mensagem; nunca testado com internet real | modelo | **ADAPTAR** | detectar só se houver rotina de frase ativa; incorporar à classificação estruturada | custo |
| Tarefas, tempo, atualidades, sistema | `tarefas.py`, `tempo.py`, `atualidades.py`, `sistema.py` | utilidades | atualidades sem uso real | — | **PRESERVAR** | pequenos e isolados | — |
| Sandbox | `sandbox/` | execução isolada | — | smolagents (AST) | **PRESERVAR** | princípio 6 | execução |
| Percepção / fala | `percepcao.py`, `fala.py`, `voice25.py` | visão, STT, TTS | sem evidência com modelo real; disputa de VRAM | faster-whisper, piper/xtts | **PRESERVAR** + **INVESTIGAR** VRAM | não é causa das falhas atuais | recursos |
| Backends | `llm.py` | Ollama/OpenAI-compat | não usa `format` (JSON Schema) | Ollama | **ADAPTAR** | saída estruturada para chamadas auxiliares; raciocínio por tipo de chamada | confiabilidade |
| Rotas do núcleo | `web.py` | API | — | service | **PRESERVAR** (subir `API_VERSION` ao mudar) | contrato | — |
| Interface oficial | `src/campanario/web/app/` | UI | — | rotas | **PRESERVAR** | sem build, design system | — |
| Legado de chat | `src/campanario/chat/`, `gateway/` | chat antigo; celular | duas inteligências | — | **SUBSTITUIR** (celular → núcleo) e depois **REMOVER** do servidor | manutenção, clareza | manutenção |
| Legado diverso | `brains/`, `runtime/`, `renpy_factory/`, `response/`, `agents/`, `utilities/`, `e2e/` | outra arquitetura | montado e testado sem uso pela UI oficial | — | **INVESTIGAR** uso (`/api/app/*`, voz) → **REMOVER** da montagem; código arquivado, não apagado | 20+ mil linhas de manutenção | manutenção |
| Interface clássica | `web/index.html`, `static/` | reversão | — | — | **PRESERVAR** até o fim da migração | rollback | — |
| Brain Lab | `brainlab/campanario_lab/` | referência | — | — | **PRESERVAR** congelado | regra existente | — |
| Baterias | `brainlab/viability/m168`, `m169`, `m163_*` | medição real | rodadas raras | modelo real | **PRESERVAR** + ampliar com `indep4` e conjunto fixo de produto | único instrumento de competência | método |
| Testes simulados | `brainlab/tests`, `tests` | regressão | vistos como prova | — | **PRESERVAR** (sem remover) | regressão de encanamento; nunca critério de saída | método |
