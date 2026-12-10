# M16.12 — Diagnóstico de causa-raiz

Data: 2026-12-08. Base: branch `claude/youthful-bardeen-rf9517` em `e206c2e` (versão 3.2.11).
Esta etapa é só análise: nenhum código, banco, teste ou configuração do produto foi alterado.

Classes de evidência usadas neste documento:
- **[R]** registro real com modelo real (jsonl exportado do PC de referência ou conversa real da pessoa);
- **[D]** teste ou medição determinística executada nesta auditoria;
- **[C]** leitura de código;
- **[L]** literatura ou documentação externa;
- **[I]** inferência sem medição direta, sempre marcada.

## 0. Observação prévia: a versão 3.2.12 / M16.11 não existe no repositório
O pedido cita as versões 3.2.9, 3.2.10/3.2.11 e 3.2.12 (M16.11). Procurei em todos os lugares do repositório:
- branches `main`, `claude/focused-ride-cac98g`, `experimental/contexto-recusas` e `claude/youthful-bardeen-rf9517`;
- tags `campanário_0.2` e `campanáro_0.3`;
- o PR aberto;
- `CHANGELOG.json`, `VERSAO.json` e os ZIPs na raiz.

**Nenhum commit, branch, tag ou arquivo menciona 3.2.12 ou M16.11.** A versão mais recente rastreável é a
3.2.11 (`e206c2e`). Se a 3.2.12 existe, está só no PC da pessoa: não foi auditada e nada aqui se apoia nela.
Comparar 3.2.9 com 3.2.10/11 foi possível, e está em `M1612_AUDITORIA_ARQUITETURAL.md` §6.

## 1. O que está errado, em uma frase
O Campanário entrega **toda decisão de procedimento** a um único modelo de 20B, dentro de um laço livre e com cerca de
10 mil tokens fixos e 26 ferramentas por chamada. Essas decisões são:
- consultar ou não;
- o que ler;
- quando parar;
- se deve estudar;
- qual competência cognitiva usar;
- quem fala e quantas vezes.

O modelo erra justamente na **iniciativa procedimental** (decidir *agir* antes de responder). Cada falha real
foi tratada com mais texto de prompt, mais uma ferramenta ou mais um aviso. Isso aumentou a carga sobre o mesmo
ponto fraco, em vez de tirar dele as decisões que não precisavam ser do modelo.

## 2. Evidência central
| Fato | Fonte |
|---|---|
| M16.9: 109 turnos reais → 52 corretos, 21 parciais, 33 errados, 3 sem resposta; **26 dos 33 erros em turnos sem nenhuma consulta** | [R] `docs/M1610_RELATORIO.md` |
| Depois das correções da 3.2.10 (mesmos 56 turnos, indep+indep2): errados 19 → 12, corretos 26 → 29; **porém turnos sem consulta 29 → 34** | [R] §12 do relatório |
| indep3 (3.2.10): 7 corretos, 2 parciais, 5 errados; **todos os 5 erros sem consulta**; até 6 falas por mensagem | [R] |
| 179 turnos m169: ler_documento 64, executar_codigo 64, buscar_documentos 54, abrir_tabela 22, listar_documentos 20; **zero** chamadas às 8 ferramentas cognitivas, às de memória e a `estudar_documento`, mesmo com "Podem estudar o manual?" | [R] |
| M16.1: adoção das ferramentas cognitivas 1/5 | [R] retrospectiva §7 |
| Estrutura determinística: caminhos de título 20/20, recuperação no top-6 10/10 nos conjuntos da bateria | [D] componentes indep2/indep3 |
| Prompt de sistema ~4,9 mil tokens estimados sem documentos + esquemas de 26 ferramentas ~6,8 mil → primeira chamada real 8–10 mil de 32.768 | [D] `medir.py` + [R] `tokens_in` |
| SYSTEM cresceu de 1.592 para 7.508 caracteres e as ferramentas de 7 para 26+ entre a sessão 9 e a M16.5 | [C] histórico git |
| 94 commits; as sessões 9 → M16.2 aconteceram em cerca de um dia (46 commits em 2026-12-03) | [C] |
| Em uso real da pessoa: resumo de livro longo com estrutura inventada (2 tentativas); ficha de personagem de livro de regras nunca correta; notícias só com internet | [R] conversas exportadas |

Leitura: **a extração e a recuperação deixaram de ser o gargalo principal nos conjuntos medidos.** O gargalo é o
modelo *não chamar* a recuperação, e o sistema não ter outro caminho até a evidência. A melhoria de 19 para 12
erros veio de estrutura e coordenação (avisos, ordem de fala), não de mais consulta: consultar ficou mais raro.

## 3. Causas-raiz (ordenadas por peso)
### CR1. O laço único foi tratado como "o modelo decide tudo" [C][R]
O princípio correto era "não decidir *conteúdo* por regex". Ele foi lido como "o sistema não decide nenhum
*procedimento*". O resultado é que nada garante que uma pergunta sobre a biblioteca passe pela biblioteca.
Recuperar evidência é uma etapa de engenharia que pode ser decidida por sinais não lexicais, sem regex:
- documentos anexados;
- escore da própria busca;
- uma classificação estruturada do modelo.

Hoje essa etapa depende do raciocínio do modelo em cada turno, e o registro real mostra que ele a pula, sobretudo
em conversas longas, quando o histórico já parece responder.

### CR2. Superfície de prompt e de ferramentas desproporcional ao modelo [D][L]
- 26 ferramentas, cerca de 6,8 mil tokens de esquema, oferecidas em toda chamada.
- Blocos de regras acumulados sessão após sessão, sem A/B.

A literatura mostra queda de acerto na escolha de ferramenta quando o catálogo cresce ([L] RAG-MCP, arXiv
2505.03275: 13,6% → 43,1% ao recuperar só as ferramentas relevantes). As ferramentas cognitivas têm adoção zero e
mesmo assim custam contexto e competem pela atenção em todas as chamadas.

### CR3. Uso do hardware não medido; a configuração padrão pode transbordar a VRAM [C][L][I]
- `num_ctx` padrão de 32.768 com gpt-oss:20b (cerca de 13 GB) numa GPU de 16 GB.
- Na mesma GPU disputam: embeddings, whisper, TTS, visão, coordenador, títulos e reflexão.
- Guias públicos sugerem cerca de 8k de contexto em 16 GB para caber inteiro na GPU ([L] ver pesquisa §1).

Se o KV cache transborda para a CPU, cada experimento fica lento e o raciocínio "médio" fica caro. Pode ser por
isso que a validação real chega tarde e escassa. **Não medido** (é a medição E0 do plano).

### CR4. Método de desenvolvimento: largura antes de profundidade, validação simulada como fechamento [C][R]
- Cerca de 1.700 testes determinísticos ou simulados contra dezenas de chamadas reais por etapa.
- Etapas fechadas com "tudo verde" simulado.
- Agentes, voz, rotinas, cognição, atualidades e Reconhecimento entraram antes de "ler e aplicar um documento"
  funcionar.

A própria retrospectiva da M16.2 (`docs/RETROSPECTIVA_S9_M16_2.md` §14–15) recomendou **congelar capacidades** e
medir num conjunto fixo. Depois dela vieram mais nove subetapas (M16.3 → M16.11), quase todas de correção pontual.

### CR5. Coordenação coletiva por chamada de modelo a cada mensagem [C][R]
- O coordenador (prompt de cerca de 1.020 tokens) decide a vez por JSON. Até 3 falas são permitidas, 8 em
  discussão.
- Isso gera falas extras com perguntas inventadas e concordância vazia.
- Todd abriu 28 de 42 turnos de grupo, contra a meta da pessoa: "Morgana responde por padrão".

Essa meta é uma **configuração**, não uma decisão semântica. Ela não precisa de uma chamada de modelo por
mensagem.

### CR6. Memória e cognição como ferramentas opcionais em vez de processos do sistema [C][R]
- A memória depende do modelo chamar `lembrar` (zero chamadas reais).
- Projetos, planos, decisões e investigações dependem de o modelo escolher a ferramenta (zero chamadas reais).
- O resumo da conversa (`_maybe_compact`) grava os erros do modelo como fatos [R], e eles voltam como contexto.

Sistemas maduros de memória para agentes fazem **extração pós-turno pelo sistema** e não por iniciativa do modelo
durante a resposta ([L] Mem0, Zep/Graphiti).

### CR7. Peso morto do produto legado [C]
- `src/campanario` tem cerca de 35 mil linhas.
- O servidor ainda monta os roteadores antigos: `brains`, `casework`, `api`/`v1`, `gateway`.
- Os pacotes `chat` (7,5 mil), `runtime` (4,1 mil), `renpy_factory` (2,7 mil), `brains` (3,8 mil) e `response`
  (1,4 mil) são de outra arquitetura.
- A interface oficial usa do legado só `/api/v1/voice/*` (`voice25.py`) e `/api/app/*` (status e dispositivos).
- Há duas "inteligências" no mesmo processo; o celular ainda passa pela antiga.

Não causa as falhas de conversa, mas aumenta o custo de manutenção e a confusão sobre o que é o produto.

## 4. Causa no modelo × causa na arquitetura
| Falha | Modelo | Arquitetura | Veredito |
|---|---|---|---|
| Responder sem consultar | baixa iniciativa de ferramenta no gpt-oss:20b [R] | nada obriga a evidência; histórico longo parece suficiente | **arquitetura** (corrigível sem mudar o modelo) |
| Citação de lei ou trecho inventado | preferência pelo plausível | só `[dN:cM]` é conferido; o resto passa | ambos; a verificação já existe e é aproveitável |
| Falas extras alucinadas | modelo segue o papel | coordenador por modelo + limite de 3 falas | **arquitetura** |
| Adotar premissa falsa da pessoa | complacência | resumo grava a premissa como fato | ambos |
| Resumo de livro com estrutura inventada | não lê o livro inteiro | um turno lê cerca de 2%; o estudo nunca é disparado | **arquitetura** |
| Tentar ler arquivo no sandbox | erro de modelo | descrição da ferramenta corrigida na 3.2.11 | resolvido em parte |
| Recusas | **modelo** (pesos do gpt-oss) [R] branch experimental | — | modelo |
| Lentidão / pouca validação real | — | contexto de 32k numa GPU disputada (não medido) | **indeterminado** |

**Conclusão:** a maior parte das falhas medidas é arquitetural no sentido estrito: o sistema pede ao modelo uma
decisão que ele toma mal e que não precisava ser dele. O modelo limita a qualidade da escrita e do raciocínio
sobre a evidência, mas os dados não mostram esse limite como o gargalo atual. Faltam medições com outro modelo
local (por exemplo, a família Qwen3 de 14B ou 30B-A3B) para separar com segurança. **Evidência insuficiente:**
não houve nenhuma comparação de modelos no mesmo conjunto.

## 5. Por que as tentativas anteriores falharam
1. **Correção no ponto errado.** Cada falha de "não consultou" virou uma instrução nova ("consulte antes…",
   "registro de fontes", "nota de vez"). Instrução é uma sugestão ao mesmo mecanismo que falha. O registro
   mostra a consulta caindo (29 → 34 turnos sem consulta) mesmo depois disso.
2. **Medição tardia e simulada.** O `ScriptedModel` prova encanamento, não competência. As rodadas reais vêm
   depois, da pessoa, sobre versões já superadas.
3. **Subetapas sem critério de saída.** M16.3 → M16.11 avançaram por número; nenhuma atingiu um critério real
   registrado no ROADMAP.
4. **Crescimento monotônico.** Nada foi removido; a superfície só cresceu, e cada camada (avisos de convergência,
   formato, vazio, proveniência, recuperação, contestação) torna o comportamento menos previsível.
5. **Restrições de princípio aplicadas além do escopo.** "Sem regex" e "laço único" são bons princípios; usados
   para vetar *qualquer* etapa determinística, impediram a correção mais direta.

## 6. O que está certo e deve ficar
- Ingestão e estrutura de documentos (caminho de títulos, colunas, tabelas, sumário `_mapa`), medidas em 20/20 e
  10/10 [D].
- Busca híbrida BM25 + embeddings com RRF (padrão da indústria) [L].
- Sandbox de processo-filho, `abrir_tabela`, documentos de saída.
- Verificação de citações (`citacoes_sem_leitura`, `citacoes_sem_sustentacao`, `_literal_confere`) e o
  `registro_de_fontes`: é o mecanismo de fidelidade mais forte do projeto.
- SQLite único com FTS5; memória tipada com escopos e privacidade; perfis e autoria.
- Interface oficial (cerca de 4,1 mil linhas, sem build), contrato versionado, CHANGELOG manual.
- Baterias congeladas (`viability/m168`, `m169`) com gabaritos e a regra de conjuntos independentes.

## 7. Limites desta auditoria
- Sem GPU, sem Windows, sem o PC de referência: nenhuma medição nova de VRAM, latência ou qualidade com modelo
  real foi feita aqui.
- A 3.2.12 não foi encontrada (§0).
- As conversas reais da pessoa foram lidas, mas não fazem parte de nenhum conjunto pontuado.
- A pesquisa externa usou buscas e referências conhecidas; os números de terceiros estão marcados com a fonte e
  não foram reproduzidos.
