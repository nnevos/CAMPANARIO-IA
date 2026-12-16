# DEVELOPMENT_ROADMAP — Campanário

Regra: **não se avança de fase sem cumprir o critério de saída medido com modelo real.**

## Roteiro em macrossessões (desde a macrossessão 16)
As sessões 01–15 formaram a **Fundação** (versão 3.1.0). Daqui em diante o desenvolvimento segue por cérebro
(conjunto de competências do mesmo sistema, não agentes nem processos separados). Subdivisões (16.1, 16.2, …) são
permitidas; **avançar depende de maturidade medida, não de número de sessões.**

| Macro | Foco | Estado |
|---|---|---|
| Fundação (01–15) | laço único, núcleo, produto, memória, agentes, rotinas, tarefas | ✔ concluída (3.1.0) |
| **M16 — Cognição** | compreensão, conhecimento, memória, raciocínio, planejamento, decisão, investigação, criatividade, aprendizado, metacognição | ◐ **em fechamento (4.0.0-rc6, Fase 0)**: V4 é o único motor de fala; m168 dev+val 24/25 e indep4 com modelo real; **não encerrada**: fidelidade de inferência e julgamento humano pendentes (ver `docs/RELATORIO_ENCERRAMENTO_COGNICAO.md` §12) |
| Execução (planejada como M17) | agir com segurança: arquivos, aplicativos, automações, sandbox de SO, fila de aprovação | ⏳ não iniciar antes de fechar M16. Nota: o rótulo "M17" foi usado para o motor V4 (dentro da Cognição); a Execução fica como próxima macro. Proposta: `docs/RELATORIO_TRANSICAO_EXECUCAO.md` |
| M18 — Percepção | visão, áudio, eventos, documentos visuais, sensores | ⏳ |
| M19 — Comunicação | voz natural, STT com VAD neural, tom, multimodalidade de saída | ⏳ |
| M20 — Integração | os quatro cérebros em tarefas completas de ponta a ponta | ⏳ |
| Expansões posteriores | Auto Forge avançado, Mobile, Modo Patrulha, integração ambiental | ⏳ não antecipar |

### M17 — Reconstrução arquitetural V4 (Opção E): entregue como candidata (4.0.0-rc1)
**Nome:** a missão da pessoa usou o rótulo "M17" para a reconstrução do motor. As macros por cérebro da tabela acima
(Execução, Percepção, Comunicação, Integração) continuam pendentes, na mesma ordem. A renumeração fica a cargo da
pessoa.

**Entregue:** motor V4, com testes determinísticos e simulados.

**Critério de saída:** os critérios §44 da missão, medidos com o modelo real pelo `brainlab\M17_LABORATORIO.bat`:
1. dev e val da m168;
2. depois o `final`, uma única vez;
3. conversas longas num conjunto novo (indep4), porque o indep3 já orientou correções.

Estado e pendências: `docs/m17/M17_ESTADO_ATUAL.md`, `docs/m17/M17_PENDENCIAS.md`.

### Fase 0 de encerramento (4.0.0-rc6, 10/12/2026) — estado medido
Relatório: `docs/RELATORIO_ENCERRAMENTO_COGNICAO.md`. Resumo [R = modelo real]:
- [R] Experimento C da m168 (dev+val): 24/25, nenhuma categoria abaixo da 141338 (rc5 tinha caído para 22/25; causa:
  busca restrita ao documento errado — corrigida).
- [R] `indep4` (27 turnos): 0 sem resposta; 13 sem consulta; 2 errados sem consulta (assistente). Correções orientadas
  por ele exigem `indep5`.
- [R] Final da m168 rodado uma vez: final 12/12 automáticos (dev+val 24/25 na mesma rodada); 4 itens humanos pendentes.
- **Pendente para encerrar:** julgamento humano dos 14 itens (leitura do assistente: falha crítica no item 7);
  inferência apresentada como fato (25–50% num caso, no rc4 e no rc6); invenção de céu/clima na conversa; `indep5`;
  aviso de busca degradada; uso normal no Windows com o rc6. Os critérios antigos abaixo (gpt-oss:20b) referem-se à
  configuração anterior; a referência atual é o 9b/4b da arquitetura híbrida.

### Evolução pós-Fase 0 (4.0.0-rc7, 10/12/2026) — estado medido
Relatório: `docs/RELATORIO_COGNICAO_RC7.md`. Demonstrado com modelo real: busca executada quando pedida (12/12),
continuidade de operação pendente (10/10), falhas de ferramenta comunicadas (7/7, falha simulada), links das respostas
batendo com as fontes (25/32 errados → 0); m168 dev+val 24/25 e 23/25 (a falha extra acertou 4/4 repetida). **Não demonstrado:** resumo sem fatos acrescentados, matéria antiga
reconhecida como antiga, inferência marcada. A Cognição continua **não encerrada**.

### M16 — critérios para encerrar a Cognição
Catálogo `docs/COMPETENCIAS_COGNITIVAS.json` (nível 0–5 por evidência). Encerrar M16 exige, no mínimo:
- competências estruturais (contexto, recuperação, memória, esforço adaptativo, integração) em **nível 4**
  (validadas com o gpt-oss:20b em uso normal no Windows);
- planejamento, decisão, investigação e aprendizado experiencial em nível 4 em pelo menos um cenário real cada;
- nenhuma regressão nas suítes; latência de pergunta simples sem aumento perceptível.

### M16.2 — entregue (3.2.1): confiabilidade do conhecimento
Proveniência no histórico, uma revisão para citação sem leitura, recuperação de falhas de ferramenta, convergência de
consultas, paginação e rótulos impressos, contexto que desconta os esquemas, memória parecida marcada
(`ARCHITECTURE_REVIEW.md` §23). **A regressão da ficha não está resolvida**: o gpt-oss passou a consultar o livro, mas
não houve resposta correta comprovada (ver PROGRESS).

### M16.3 / M16.3.1 / M16.4 — entregues (3.2.2–3.2.4): leitura, seções, sustentação, compreensão documental
Ver `ARCHITECTURE_REVIEW.md` §24–26. M16.4 encontrou e corrigiu uma regressão da 3.2.3 (trechos de uma palavra
vencendo a busca) e mostrou que o texto do livro fornecido **não contém** os valores iniciais do Combatente e do
Ocultista: nenhuma instrução resolve isso; é extração (verificar o PDF no Windows).

### M16.10 — entregue PARCIAL (3.2.10): auditoria das conversas reais da M16.9 e correções
Ver `ARCHITECTURE_REVIEW.md` §32 e `docs/M1610_RELATORIO.md`.
- 109 turnos reais auditados: 52 corretos, 21 parciais, 33 errados, 3 sem resposta.
- 26 dos 33 erros aconteceram sem consulta no turno.
- **Correções:** resposta garantida à pessoa, iniciativa dos exemplos, registro "citou sem reler", hierarquia
  inteira e sumário fiel (F1–F4), perfil de tabela e avaliador.
- **Conjunto novo:** `indep3`.

**Rodada real (3.2.10, sem o `dev`):**
- erros 19 → 12 e sem resposta 2 → 0 nos mesmos 56 turnos;
- turnos sem consulta subiram (29 → 34);
- Todd ainda abre 70% dos turnos em grupo;
- indep3: 5 de 14 errados.

A 3.2.11 corrige a coordenação e a instrução de `executar_codigo`, e ainda precisa da rodada real (relatório §12).

**Critério de saída pendente (modelo real):** `M169_BATERIA.bat` completo (dev, indep, indep2, indep3; 123 turnos),
com:
- turnos sem consulta e erros sem consulta abaixo dos da M16.9 (58 e 26 de 109);
- nenhum turno sem resposta;
- no `indep3`, nenhuma falha crítica de fidelidade.

Não avançar para a M17 antes disso.

### M16.9 — entregue PARCIAL (3.2.9): compreensão de documentos em conversas longas
Ver `ARCHITECTURE_REVIEW.md` §31 e `docs/M169_RELATORIO.md`.
- Bateria `brainlab/viability/m169/`: dev congelado antes; indep e indep2 criados depois das correções; 7
  conversas, 109 turnos.
- Correções: estrutura de RST e Setext, código, PDF, seções curtas no sumário e proveniência em conversas longas.

**Critério de saída pendente (modelo real):** `M169_BATERIA.bat` completo no PC de referência, com:
- os itens `humano` julgados nas 15 dimensões do pedido;
- nenhuma falha crítica de fidelidade (contradição resolvida sem data, informação ausente inventada, premissa falsa
  aceita) nos conjuntos independentes.

Não avançar para a M17 antes disso.

### M16.8 — entregue PARCIAL (3.2.8): bateria geral de conhecimento e correções estruturais
Ver `ARCHITECTURE_REVIEW.md` §30 e `docs/M168_RELATORIO.md`. Bateria congelada antes das correções
(`brainlab/viability/m168/`: 8 documentos inéditos, 37 cenários de conhecimento nas categorias A–E, 10 de
coordenação, 12 de rotinas; conjuntos dev, val e final; 12 sementes). Caminho de títulos em Markdown, HTML e DOCX, e
esquema do coordenador sem `"null"`. **Critério de saída pendente (modelo real):** `M168_BATERIA.bat` completo no
PC de referência. Critérios automáticos dos conjuntos val e final, avaliação humana dos 18 itens interpretativos,
coordenação e rotinas por semente comparadas à S15. Não avançar para a M17 antes disso.

### M16.7 — entregue (3.2.7): mecanismos de projetos de referência para leitura e retenção
Ver `ARCHITECTURE_REVIEW.md` §29 e `docs/PESQUISA_M167_REFERENCIAS.md`. Mapa do documento inteiro sem amostragem
(ReadAgent), unidades de estudo em documentos planos (Unstructured), evidência literal localizada em cada item da ficha
(RAGFlow) e fichas na mesma busca dos trechos (RAPTOR/LlamaIndex). **Critério de saída pendente (modelo real):** o
mesmo da M16.6, mais `1b_estrutura`, `11_fonte_e_externo`, `12_precisao_citacoes` e os cenários genéricos num segundo
documento; medir quantas fichas trazem evidência localizada e se o agente usa as linhas de ficha da busca. Só então
decidir sobre síntese por capítulo (rejeitada por ora).

### M16.6 — entregue (3.2.6): estudo de documento (leitura integral, fichas conferidas, retenção)
Ver `ARCHITECTURE_REVIEW.md` §28. Um turno lê ~2% de um livro e nada lido sobrevivia à resposta; o estudo lê o documento
inteiro uma vez, guarda fichas por parte vinculadas aos trechos e as serve a qualquer conversa. **Critério de saída
pendente (modelo real):** com O Capital estudado, os cenários de `viability/m166_casos.json` cobrem a obra inteira,
usam as fichas e mantêm a rastreabilidade (avaliação humana); medir horas de estudo, itens conferidos e tokens por
resposta antes/depois.

### M16.5 — entregue (3.2.5): fidelidade do raciocínio e coordenação do grupo
Ver `ARCHITECTURE_REVIEW.md` §27 (caso O Capital). Citação literal conferida palavra por palavra; texto copiado não
sustenta outra frase; instruções gerais de fonte (documento × conhecimento geral), conceitos próximos e sustentação por
elo; coordenador amarrado ao pedido da pessoa; última fala da rodada sabe que a palavra volta à pessoa. **Critério de
saída pendente:** medir com o modelo real (uso normal) se as falas extras caem e se as explicações separam fonte e
inferência. Se a conferência lexical se mostrar insuficiente, o experimento proposto está no §27.4.

### Pendências anteriores à M16.4 (mantidas)
| Item | Observação |
|---|---|
| Confirmar a regressão da ficha no Windows | PDF original + gpt-oss na GPU: pedido explícito ("20% de NEX") e original ("20% de morte"), contestação e "página 319" |
| Compreensão do pedido com vocabulário do documento | medir se o modelo procura os termos e declara a interpretação; sem regras de domínio |
| Extração de quadros laterais/infográficos | M16.4: no TXT só existe o quadro do Especialista; faltam Combatente, Ocultista e as tabelas 1.3/1.4. Verificar no PDF com Docling/OCR; detectar seção com cabeçalho e sem valores |
| Fontes fora do formato `[dN:cM]` | "§5", "pág. 319": hoje não verificadas; avaliar pedir ids sempre que citar documento |
| Apresentação seletiva de ferramentas | medido: 3,8 mil tokens (25 esquemas; cognitivas ~1,9 mil). Carregar sob demanda foi adiado: quebra o reaproveitamento do prefixo e acrescenta uma etapa; decidir com A/B na GPU |
| Item | Observação |
|---|---|
| Validação real no Windows (M16.1) | uso normal com gpt-oss:20b na GPU: aprofundar, projetos, planos, decidir, investigação, aprender |
| Seleção de ferramentas pelo modelo | medir se o modelo usa as novas ferramentas quando cabe e **não** as usa em perguntas simples; ajustar descrições, nunca regras por frase |
| Edição de itens de projeto na interface | hoje só leitura + estado do projeto |
| Paráfrases na consolidação | usar embeddings (quando ligados) além do Jaccard, mantendo só arquivamento |
| Extração relacional opcional na ingestão | só com ganho medido; custo de inferência na máquina de referência |
| Calibração de confiança | medir respostas sob incerteza; sem porcentagens inventadas |
| Aprendizado paramétrico | só investigado; nenhum ajuste de pesos em produção sem pedido explícito e dados autorizados |

| Fase | Objetivo | Entregas | Critério de saída | Estado |
|---|---|---|---|---|
| **1. Fundação cognitiva** | o laço compreende, investiga, analisa e conclui sobre documentos e dados | Brain Lab, contratos, verificação, sandbox de processo, avaliação | VALIDATION_PROTOCOL §6 | ◐ mecânica pronta; **falta a avaliação real** |
| 1b. Robustez cognitiva | contexto e pesquisa | subtarefas com contexto próprio; resumo de passos; Docling validado; embeddings medidos; ferramenta de pesquisa web/offline (SearXNG/Kiwix/GPT Researcher) com ledger | ganho medido nos casos de recuperação/pesquisa sem regressão | ⏳ |
| **2. Execução** | operar de forma real e segura | sandbox de SO (Docker/WSL2 ou Job Objects), ferramentas WRITE (gerar arquivos, planilhas), fila de aprovação, registro auditável | testes de fuga do sandbox; tarefas "gere a planilha X" verificáveis; zero escrita sem aprovação | ◐ S11: gráficos, xlsx, docx e pdf gerados com segurança; falta aprovação, agendamento e sandbox de SO |
| 3. Integração Cognição+Execução | tarefas completas | planos com várias etapas, artefatos verificáveis | suíte de tarefas ponta a ponta | ⏳ |
| **4. Memória** | aprender com a experiência | armazenamento com proveniência, consolidação (ADD/UPDATE/INVALIDATE), `recall`, fila de revisão, biblioteca de estratégias | casos de memória: lembrar, atualizar, detectar contradição, não promover hipótese a fato | ◐ S11: tipos, correção com histórico, duplicatas, recuperação por relevância e episódica; falta medir com modelo real |
| 5. Percepção e Comunicação | multimodal e voz | OCR/visão como ferramentas; STT/TTS (faster-whisper/Piper); Wyoming | latência de voz; observações com origem | ◐ S12: motor de fala único com GPU→CPU, WER medido, dependências automáticas, voz coletiva com filtro de eco. S11: `ver_imagem`, `transcrever_audio`, voz contínua com barge-in; falta medir latência real, VAD neural, eventos sonoros, vídeo e sensores |
| 6. Agentes (antes: personas) | habitantes opcionais do Campanário | identidade profunda, modo orgânico, memória individual e relacional, evolução por reflexão com evidência, conversa coletiva coordenada, voz própria | os agentes passam nos testes factuais (S14: não há mais modo neutro; os agentes são o interlocutor); coordenação sem laços nem falas vazias no uso real | ◐ S12: implementado e testado em simulação. S14: agentes obrigatórios para conversar, Reconhecimento, tratamento da pessoa; falta medir coordenação, reflexão e Reconhecimento no uso real |
| 7. Remoto e dispositivos | celular, RPi, ESP32 | VPN, autenticação por dispositivo, MQTT | permissões por dispositivo; modo degradado | ⏳ |
| 8. Auto Forge | autoevolução controlada | ferramentas de engenharia + worktree em container + comparação de avaliações + aprovação | só depois de 1–4 aprovadas; nenhuma mudança sem testes, avaliação e aprovação | ⏳ desenhado em ARCHITECTURE_REVIEW §16 |

## Próximos passos imediatos (em ordem)
1. **Rodar a avaliação controlada no Windows** com 3 modelos (qwen3:14b, qwen2.5-coder:14b, qwen3:8b) e enviar o
   `report.md` e o diagnóstico em ZIP.
2. Ingerir o livro real com Docling e rodar os 2 casos históricos.
3. Analisar as falhas pelos registros e classificar cada uma: formato, recuperação, raciocínio, verificação
   excessiva ou extração.
4. Corrigir na camada certa: instruções, ferramenta, extração ou motor. Nunca com regra específica da pergunta.
5. Repetir até cumprir o critério da fase 1. Só então começar a 1b.

## Produto unificado (sessão 10b) — pendências registradas, não descartadas
| Item | Depende de | Observação |
|---|---|---|
| Conversa do celular (gateway/Field) usando o núcleo | trabalho de integração | hoje usa o mecanismo antigo; ver Ajustes › Sistema |
| Personas: escolha de voz por persona na interface, expressividade adaptativa; Central de Cérebros e Forja antigas | fase 6 (e 8 para a Forja) | personas já funcionam (S11); voz por persona só pela API de voz |
| Níveis operacionais da Patrulha | fase 2/7 (execução, dispositivos) | sem efeito real no núcleo; não reintegrados |
| Casos e Rotinas na interface nova | fase 3/4 | disponíveis na central completa |
| Ouvir respostas com voz neural neutra (Piper) | fase 5 | conversa por voz usa a TTS local (`campanario`); S14: o botão "Ouvir" usa a voz do agente responsável (vozes do sistema só se a TTS local faltar) |
| Reescrever as utilidades embutidas com os componentes novos | uso real | hoje: embutidas com tokens Dark Matter |
| Categorias de conversas | uso real | busca + arquivo cobrem o uso atual |
| Retirar `/classico` | algumas semanas de uso sem reversão | mantido só para reversão |
| Importar a biblioteca de documentos do legado para o núcleo | uso real | conversas e memórias já são importáveis |

## Sessão 11 — pendências registradas
| Item | Observação |
|---|---|
| Aprovação de ações externas | fila de pedidos na interface (ferramenta → pedido → confirmação → execução), com registro; pré-requisito para ferramentas de sistema, apps e APIs |
| Tarefas agendadas e em segundo plano | reaproveitar a fila de títulos (`queue_title`) como fila genérica; interromper e retomar; logs |
| VAD neural e AudioWorklet | Silero VAD empacotado (sem CDN); `ScriptProcessorNode` → AudioWorklet |
| Eventos sonoros | classificação (ex.: modelo pequeno estilo YAMNet/PANNs) como ferramenta de percepção |
| Vídeo, GPS e sensores | entram como ferramentas de percepção que devolvem observações com origem |
| Isolamento do sandbox no Windows | hoje não há limite de gravação de SO (mesmo risco residual do pandas); Job Objects ou container |
| Validação com modelo real | memória, visão, whisper, TTS, personas: medir no uso normal (Windows + Ollama) |

## Sessão 12 — pendências registradas
| Item | Observação |
|---|---|
| Medir coordenação e reflexão com gpt-oss:20b | uso normal: grupo com 2–3 agentes; observar falas vazias, quem responde a menções, memórias formadas |
| Etapa B: STT em streaming | Silero VAD no servidor (onnxruntime já vem com faster-whisper), parciais durante a fala, AudioWorklet |
| Celular com perfis e grupo | o gateway antigo ainda atende o celular |
| Cache de prefixo entre agentes | o bloco do agente já fica no fim; medir o ganho real no Ollama (`prompt_eval_count`) |
| Vozes Piper extras | só 3 vozes pt-BR; com mais agentes que vozes, há repetição (o ritmo ajuda a diferenciar) |

## Sessão 15 — pendências registradas
| Item | Observação |
|---|---|
| Validar notícias e clima com internet real | o proxy deste ambiente bloqueia Google News, DuckDuckGo e Open-Meteo; testes usam respostas gravadas |
| Medir a dinâmica do grupo no gpt-oss:20b | coordenador com "já respondida": parar após fato, continuar em opinião; observar falas repetidas |
| Rotinas: novas ações | lembrete de tarefa com prazo, resumo de documentos novos, verificação da Central do Sistema (só leitura) |
| Agendador fora do app | hoje só roda com o Campanário aberto; serviço do sistema operacional exige decisão explícita |
| Arquivos e Emergência nativos | ainda vêm da central de utilidades antiga (iframe); migrar para a interface oficial |
| Celular | Tarefas e Rotinas ainda não aparecem no gateway antigo |

## Riscos monitorados
| Risco | Sinal | Resposta |
|---|---|---|
| Modelo local fraco demais para o CodeAgent | erros de formato e código repetidos | motor de tool-calling; modelo maior; subtarefas menores |
| Verificação bloqueia o raciocínio | casos respondíveis terminando em "unverified" | ajustar bloqueio → alerta, com base nos registros |
| Recaída em heurísticas (o problema do legado) | qualquer `if` dependente do texto da pergunta | proibido no núcleo; revisar diffs |
| Extração de PDF real ruim | `brainlab docs` sem as tabelas esperadas | Docling; OCR; Perception |
| Agentes falando demais ou concordando vazio | rodadas sempre no limite; falas sem conteúdo novo | ajustar o prompt do coordenador (nunca regra por frase); baixar `coletivo_falas` |
| Contexto estourando | prompt_eval perto do `num_ctx` (aviso no log) | subtarefas; resumo; janela maior |
