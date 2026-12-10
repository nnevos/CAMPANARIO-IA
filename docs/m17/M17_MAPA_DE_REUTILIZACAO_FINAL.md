# M17 — Mapa de reutilização final

## Reaproveitado sem mudança de comportamento
| Componente | Papel na V4 |
|---|---|
| `agent.run_turn` (laço com tool-calling) | Etapa de geração e ação de cada fala |
| `agent.citacoes_sem_leitura`, `citacoes_sem_sustentacao`, `_literal_confere` | Parte da verificação |
| `tools.Toolbox` e as ferramentas | Expostas por estratégia (subconjuntos) |
| `conhecimento/store.py` (busca híbrida), `ingest.py`, `estudo.py` | Base da recuperação e do estudo |
| `memoria.py`, `usuarios.py`, `personas.py`, `coletivo` (participantes) | Escopos, autoria e habitantes |
| `cognicao.py` (planos, etapas, aprovação) | Estado dos planos executados pelo `v4/planos.py` |
| `sandbox/` | Cálculo e código, inalterados |
| Interface Dark Matter, design system e voz | Estendidos, não substituídos |
| Motor v3 inteiro | Mantido para comparação e reversão (`motor = v3`) |

## Reconstruído (novo, em `brainlab/campanario_nucleo/v4/`)
| Módulo | Substitui |
|---|---|
| `compreensao.py` + `estruturado.py` | Coordenação por fala e decisão implícita de consultar |
| `recuperacao.py` | Busca dependente da iniciativa do modelo |
| `habitantes.py` | Escolha do falante pelo coordenador |
| `verificacao.py` | Acrescenta números e citação documental à verificação existente |
| `memoria.py` (v4) | Resumo livre → estado estruturado com regra de fonte |
| `planos.py` | (não existia execução) |
| `migracao.py` | (não existia backup ou migração) |
| `motor.py` | Fluxo de turno de `service.send` (v3) |

## Pontualmente estendido
- `llm.py`: parâmetro `formato`.
- `config.py`: 6 configurações novas.
- `service.py`:
  - delegação ao motor;
  - `estado_documental`;
  - `executar_plano`;
  - `motor` no estado.
- `store.py`: `set_metadados`.
- `tools.py`: metadados no cabeçalho.
- `ingest.py`: fórmulas.
- `web.py`: rotas, API 18.
- Interface: `chat.js`, `views.js`, `voz.js`, `app.css`, `main.js`.

## Removido
Nada. Nenhum código, teste, dado ou documento foi apagado.
Um teste do produto fixava a versão principal em "3."; agora compara com o `VERSAO.json`.
