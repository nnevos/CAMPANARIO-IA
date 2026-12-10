# M17 — Resultados

## Classes de evidência
Cada resultado traz a classe da evidência:
- **[D]** determinístico, executado aqui;
- **[S]** simulado, com modelo roteirizado: prova o procedimento, **não** a inteligência;
- **[R]** modelo real: **nenhum nesta entrega**.

## 1. Componentes [D]
Arquivo bruto: `docs/validacao/m17_componentes_20261208_155716.jsonl`.

| Medida | Resultado |
|---|---|
| Evidência de gabarito da m168 recuperada pela busca do sistema (dev) | 10/10 itens, 13 casos |
| Evidência de gabarito da m168 recuperada pela busca do sistema (val) | 6/6 itens, 12 casos |
| Tokens da evidência por caso (m168) | média 1.158, máximo 1.413 |
| Fatos esperados da m169 no top-8, só lexical (sem embeddings) | dev 47/51 · indep 37/54 · indep2 13/17 · indep3 16/25 (total 113/147 = 77%) |
| Sondagem a 0,3: mensagens documentais detectadas | 20/25 |
| Sondagem a 0,3: falso positivo em conversa geral | 0/15 |
| Sondagem a 0,2 (quando a compreensão falha) | documentais 25/25; conversa geral 3/15 |

O conjunto `final` da m168 **não foi usado**.

### Orçamento fixo de contexto por chamada

| Motor | Sistema | Esquemas de ferramentas | Ferramentas |
|---|---|---|---|
| v3 | 4.962 | 7.588 | 30 |
| v4 conversa | 518 | 1.024 | 5 |
| v4 documento | 518 | 1.016 | 4 |
| v4 estudo | 518 | 891 | 3 |
| v4 investigação | 518 | 1.388 | 5 |
| v4 dados | 518 | 1.222 | 5 |
| v4 tarefa | 518 | 4.166 | 15 |

Redução de ~12,5 mil para ~1,5 mil tokens fixos nas estratégias documentais [D].

## 2. Testes

| Suíte | Resultado |
|---|---|
| `brainlab/tests/test_m17_v4.py` | 27 testes [S/D], todos passam |
| Núcleo completo (`cd brainlab && python -m pytest -q`) | 388 passaram, 1 ignorado, 0 falhas |
| Produto (`python -m pytest -q tests`) | 1.410 passaram, 25 falharam. São as mesmas 25 falhas antigas registradas no PROGRESS, nenhuma nova. Um teste fixava a versão em "3."; agora compara com o `VERSAO.json` (a verificação continua a mesma). |

**Cobertos pelos testes v4:**
- busca conduzida pelo sistema;
- caminho determinístico quando a compreensão falha;
- ferramentas por estratégia;
- evidência vazia;
- correção única, adotada só se não piorar;
- seleção de habitantes, debate só sob pedido;
- modo neutro e todos silenciados;
- extração "a confirmar" e estado estruturado;
- planos (só aprovados, evidência, bloqueio);
- backup, verificação, ensaio e restauração, incluindo backup corrompido;
- rotas;
- `turn_start` por fala.

## 3. Interface [S]
O produto completo rodou com um modelo roteirizado e foi conduzido no Chromium (Playwright):
- conversa nova: só Morgana responde, uma vez, e o procedimento aparece;
- conversa sem integrantes: "Campanário · sistema · modo neutro", com o campo de mensagem liberado;
- Configurações › Geral › Motor de conversa: troca v4 ↔ v3 e salva;
- nenhum erro de JavaScript.

## 4. Modelo real [R]
**Não executado.** Este ambiente não tem GPU nem Ollama, e a instalação de um runtime local foi negada antes (D10).
Por isso não há resultados de:
- acerto;
- sustentação;
- detecção de ausência;
- cálculo;
- latência;
- RAM/VRAM.
