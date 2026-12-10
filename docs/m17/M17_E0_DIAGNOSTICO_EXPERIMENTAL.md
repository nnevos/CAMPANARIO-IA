# M17 E0 — Diagnóstico experimental

## Pergunta
O Campanário V3 erra porque o modelo não sabe responder, ou porque o procedimento não leva a evidência até ele?

## Ponto de partida
Auditoria da M16.12, documentos em `docs/M1612/`:
- 26 de 33 erros da M16.9 aconteceram em turnos **sem consulta** à biblioteca [R, registro real];
- o v3 entrega ~12,5 mil tokens fixos por chamada (sistema mais 30 esquemas de ferramentas) [D];
- quem decide consultar é o modelo, por iniciativa própria.

## Desenho experimental
Script `brainlab/viability/m17_laboratorio.py`, lançador `brainlab\M17_LABORATORIO.bat`. Tudo roda em pasta
temporária, sem tocar nos dados do usuário.

| Experimento | Isola |
|---|---|
| `--componentes` | A busca do sistema acha a evidência sem o modelo? Que limiar de sondagem separa as mensagens? Qual é o orçamento de contexto? |
| A (v3) | Linha de base |
| B (evidência de gabarito) | Capacidade do modelo quando a evidência certa já está no contexto (teto) |
| C (v4) | Procedimento novo |
| D (v4 com `--modelo`) | Efeito do modelo |
| `--conversas v3\|v4` | Conversas longas m169 |
| `--hardware` | Contexto de 4k a 32k, VRAM, tokens/s |

**Leitura:**
- B ≫ A indica que o erro é de procedimento;
- C ≈ B indica que o v4 resolve;
- B baixo indica limite do modelo.

## Executado aqui
Só os componentes [D], descritos em `M17_RESULTADOS.md` §1.
- A busca conduzida pelo sistema, com o texto da pessoa, acha a evidência de gabarito em 16/16 itens (m168 dev+val).
- Nas conversas da m169, só com a busca lexical, acha 113/147 fatos (77%).

## Hipóteses
| Hipótese | Situação |
|---|---|
| H1. A falha principal é de iniciativa de consulta, não de localização da evidência | **Confirmada em parte [D]:** a busca do sistema localiza. Que o modelo responda certo com ela exige o experimento B/C [R]. |
| H2. O contexto fixo do v3 é excessivo | **Confirmada [D]:** ~12,5 mil → ~1,5 mil tokens nas estratégias documentais. O efeito na qualidade não foi medido [R]. |
| H3. A reescrita da pergunta pelo modelo basta como consulta | **Refutada [S]:** "isentos" virou "isenção" e a busca lexical não achou nada. A mensagem original sempre entra na busca. |
| H4. Uma sondagem a 0,6 detecta mensagens documentais | **Refutada [D]:** detectou 5/25. A 0,3: 20/25, com 0/15 falsos positivos. |
| H5. A busca lexical basta para conversas longas | **Não confirmada [D]:** indep 37/54. Depende de embeddings (não medido aqui). |

## Bloqueio
Sem GPU nem Ollama neste ambiente, A, B, C, D e hardware ficam para o PC de referência (decisão D10).
