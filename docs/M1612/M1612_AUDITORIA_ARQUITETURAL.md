# M16.12 — Auditoria arquitetural (documentado × implementado)

Base: `e206c2e` (3.2.11). Contagens por `wc -l` e leitura de código nesta auditoria.

## 1. Inventário real
| Bloco | Linhas | Papel real |
|---|---|---|
| `brainlab/campanario_nucleo/` | 12,2 mil | inteligência do produto (laço, ferramentas, serviço, conhecimento, memória, coletivo…) |
| — `tools.py` | 1.530 | 26 ferramentas + caixa de ferramentas + cache |
| — `service.py` | 1.271 | prompt de sistema, histórico, compactação, envio, rodada coletiva, títulos, reflexão |
| — `web.py` | 963 | rotas do núcleo (`create_router`) |
| — `conhecimento/ingest.py` + `store.py` + `estudo.py` + `formatos.py` | 2,1 mil | ingestão, busca, estudo |
| — `cognicao.py` + `metacognicao.py` | 1.031 | 8 ferramentas cognitivas (persistência em DB) |
| — `agent.py` | 466 | laço `run_turn`, `_fit`, verificação de citações |
| `src/campanario/` | 35 mil | servidor FastAPI + **legado** de outra arquitetura |
| — `chat/` | 7,5 mil | mecanismo de chat antigo (ainda atende o celular) |
| — `utilities/`, `runtime/`, `brains/`, `renpy_factory/`, `e2e/`, `agents/`, `response/` | ~20 mil | legado; roteadores ainda montados em `main.py` |
| `src/campanario/web/app/` | 4,1 mil | interface oficial (JS/CSS puros) |
| `brainlab/campanario_lab/` | 5,4 mil | Brain Lab (referência) |
| Testes | 40 arquivos no núcleo, 152 no produto | ~360 no núcleo, ~1.410 no produto (25 falhas antigas) |

**Divergência 1:** o CLAUDE.md descreve o produto como "Campanário original com a inteligência substituída pelo
núcleo". Na prática, `main.py` monta **12 roteadores**: o núcleo, o `produto_api` e dez do legado
(`utilities`, `brains`, `casework`, `api`, `v1`, `realtime`, `devices`, `call`, `voice25`, `app`). A interface
oficial chama do legado só `/api/v1/voice/vozes|speak` e `/api/app/status|devices|pairing`. O resto está
carregado, testado (boa parte das 1.410 provas do produto) e não é usado pelo produto oficial.

## 2. Fluxo real de uma mensagem (código)
```
POST /api/conversas/{id}/mensagens → service.send
  ├─ rotinas.detectar (chamada extra ao modelo quando há rotinas candidatas)
  ├─ ≥2 agentes ou `para` → rodada coletiva:
  │    loop até coletivo_falas(3) / discussao(8) / seguranca(6):
  │      Coordenador.proximo  (chamada ao modelo, JSON, ~1.020 tokens de prompt)
  │      _turno(agente)
  └─ _turno:
       _maybe_compact  (se histórico > 55% do útil → resumo com raciocínio baixo, grava em conversations.summary)
       system_prompt   (SYSTEM + usuários + prefs + resumo + projeto + documentos anexados até 40% + mídia +
                        web + tempo + reconhecimento + persona + memória [40+8+30] + MEMORY_GUIDE + COGNICAO +
                        integrantes)            ≈ 4,9 mil tokens sem documentos
       _history        (+ registro_de_fontes nas respostas recentes)
       agent.run_turn  (até 24 passos; 26 esquemas ≈ 6,8 mil tokens; _fit corta o meio do turno)
         └─ ao terminar: citacoes_sem_leitura → 1 volta de reescrita; citacoes_sem_sustentacao → aviso
       grava mensagem (author agente:<slug>, meta: fontes, vez, avisos)
       títulos automáticos (chamada extra na 1ª troca)
       reflexao.refletir (chamada extra periódica)
```
Chamadas ao modelo por mensagem de grupo: 1 (rotinas, condicional) + até 3 coordenações + até 3 falas × (1–24
passos) + resumo eventual + título eventual + reflexão eventual. **Tudo na mesma GPU e no mesmo modelo.**

## 3. Arquitetura documentada × implementada
| Documento diz | Código faz | Divergência |
|---|---|---|
| "Quatro cérebros como conjuntos de competências" | Não há módulo nem fronteira por cérebro; são rótulos de documentação sobre arquivos | nominal; inofensiva, mas cria a expectativa de 4 subsistemas maduros |
| "Cognição = competências que todos os agentes usam" | 8 ferramentas de CRUD sobre tabelas (projetos, planos, relações, investigações, decisões) que o modelo **pode** chamar | não há raciocínio novo; é armazenamento. Adoção real: 0 |
| "Esforço adaptativo pelo modelo (`aprofundar`)" | ferramenta que muda `think` para "alto" uma vez | nunca chamada em registro real |
| "Estudo de documento longo" (M16.6) | `estudo.py` completo, disparado só por ferramenta | nunca executado com modelo real; zero chamadas |
| "Memória com tipos" | memória rica no DB; gravação só por `lembrar` (modelo) e reflexão | gravação por iniciativa do modelo: zero em uso real |
| "Laço único mínimo" | laço + 6 mecanismos de aviso/reescrita + corte `_fit` + cache + passos extras | não é mais mínimo; ainda é único |
| "Validação = uso normal" | validação real esparsa; ~1.770 testes simulados/determinísticos | falsa sensação de progresso (retrospectiva §12) |
| ARQUITETURA_COGNITIVA.md (pesquisa de arquiteturas cognitivas, CoALA etc.) | nenhuma memória de trabalho explícita, nenhum ciclo de decisão; só ferramentas | o documento descreve uma intenção, não o sistema |

## 4. Componentes mal projetados
1. **`service.system_prompt`**: montagem monolítica de cerca de 15 blocos, sem orçamento por bloco nem A/B.
   O bloco de tempo muda a cada minuto e fica no início, o que tende a impedir o reaproveitamento do prefixo
   ([I], não medido).
2. **`tools.py`**: 26 ferramentas sempre oferecidas (exceto as condicionadas à internet e aos documentos).
   A seleção depende do modelo e o custo é fixo.
3. **`coletivo.Coordenador`**: decisão de vez por modelo a cada fala, quando a meta da pessoa é uma regra de
   configuração (Morgana por padrão, os outros quando chamados, debate sob pedido).
4. **`_maybe_compact`**: o resumo livre por modelo vira verdade da conversa. Não guarda o estado verificado
   (fontes, decisões), só texto. O M16.9 acrescentou ids lidos, mas o conteúdo continua não verificado.
5. **`cognicao.py`/`metacognicao.py`**: uma interface de ferramentas para algo que deveria ser
   processo (planejar uma tarefa longa, decidir comparando opções). Como ferramenta opcional, não é usada.
6. **Montagem do servidor**: o produto e o legado no mesmo processo, com duas pilhas de chat.

## 5. Uso dos modelos locais
- **gpt-oss:20b com `think="medio"` em toda chamada**, inclusive no coordenador (JSON) e nos títulos. O
  coordenador já usa `_coord_chat`; o raciocínio do resumo é "baixo". A política por tipo de chamada é ad hoc.
- **Saída estruturada:** o Ollama aceita `format` com JSON Schema ([L] structured outputs). O coordenador analisa
  JSON livre, com fallback.
- **Embeddings:** embeddinggemma, bom para o tamanho. Não há reranker (cross-encoder), que é a melhoria de
  recuperação mais documentada ([L] contextual retrieval: 49% → 67% menos falhas com reranking).
- **Contexto:** 32k pedidos; 8–10 mil já ocupados antes do conteúdo; documentos anexados podem ocupar até 40%.
  Os efeitos de "lost in the middle" ([L] arXiv 2307.03172) penalizam evidência enterrada no meio de prompts
  longos.
- **Concorrência na GPU:** visão, whisper, TTS e embeddings disputam com o modelo principal. Nunca medido
  (`ollama ps`, tokens/s).

Veredito: **os modelos não são usados de forma adequada ao tamanho deles.** O desenho pede a um 20B o que
pipelines de produção dão ao sistema: rotear, recuperar e manter o estado. Ao mesmo tempo, não usa o que o
runtime oferece de graça: saída estruturada, raciocínio por tipo de chamada, prefixo estável e reranker local.

## 6. Comparação de versões
| Versão | Mudanças (código) | Efeito real medido |
|---|---|---|
| 3.2.9 (M16.9) | títulos sublinhados, código, molduras de PDF, tabelas intercaladas, `chunk_secoes`, ids no resumo e no `_fit`, bateria m169 | baseline: 52/21/33/3 em 109 turnos [R] |
| 3.2.10 (M16.10) | mensagem nova sempre respondida; registro de fontes marca ids sem releitura; seções juntadas com posição real; reavaliação em arquivo novo | indep+indep2: errados 19 → 12, mas sem consulta 29 → 34 [R]; indep3: 5 erros, todos sem consulta |
| 3.2.11 | coordenador recebe os agentes por iniciativa e "reservado não abre a resposta"; `executar_codigo` orienta `abrir_tabela`; bateria grava `vez` | **sem rodada real depois** (nenhum registro encontrado) |
| 3.2.12 (M16.11) | **não encontrada no repositório** | — |

Tendência: as correções reduzem erros de estrutura e de coordenação, mas **não** atacam a falta de consulta.
A 3.2.11 é mais uma instrução ao coordenador (prompt), não uma garantia.

## 7. A divisão em quatro cérebros faz sentido?
Como **vocabulário de produto e roteiro**, sim: comunica áreas de capacidade. Como **arquitetura**, não:
- não existe fronteira de código, contrato ou estado por cérebro;
- a ordem do roteiro (Cognição → Execução → Percepção → Comunicação) não bate com o que o produto já tem:
  comunicação, voz e execução já existem, e a "Cognição" é a parte menos funcional;
- a capacidade que mais importa para a pessoa (compreender documentos com fidelidade) cruza os quatro.

Proposta: manter os quatro nomes como **catálogo de capacidades** (documentação e Configurações) e organizar o
código por **etapas do turno** (entender → recuperar → raciocinar → verificar → responder → registrar), que é onde
as falhas acontecem.

## 8. Testes
- ~360 no núcleo, majoritariamente `ScriptedModel`, ou seja, de encanamento. Úteis contra regressão; não
  provam competência.
- ~1.410 no produto, a maioria sobre o legado; 25 falhas antigas aceitas.
- Baterias reais (`m163`, `m168`, `m169`): o único instrumento que mede competência, rodado poucas vezes e só pela
  pessoa.
