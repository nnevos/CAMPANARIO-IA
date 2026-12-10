# M17 — Estado atual

**Data:** 2026-12-08
**Branch:** `rearchitecture/campanario-v4`, somente com commits locais. Nada foi enviado ao GitHub (a missão proíbe
push sem autorização).
**Versão:** 4.0.0-rc1 (candidata). API do núcleo: 18.

## Situação de cada etapa

| Etapa | Estado | O que falta |
|---|---|---|
| E0 Laboratório e diagnóstico | **Componentes medidos** (determinístico). Experimentos A/B/C/D e hardware prontos no lançador, **não executados** (não há modelo aqui). | Rodar `brainlab\M17_LABORATORIO.bat` no PC de referência. |
| E1 Núcleo e cognição | **Implementado** (motor v4) e testado com modelo roteirizado e componentes. | Medir com o modelo real. |
| E2 Conhecimento | **Implementado:** estado documental, metadados, fórmulas, estudo sob demanda. | Medir a busca com embeddings no PC de referência. |
| E3 Memória e execução | **Implementado:** estado estruturado, extração "a confirmar", execução de planos. | Uso real. |
| E4 Integração e migração | **Implementado:** interface, rotas, backup, ensaio e restauração. Testado em dados de teste e no navegador com modelo roteirizado. | Ensaio sobre os dados reais do usuário (no PC dele). |
| E5 Validação final | **Documentação e testes determinísticos/simulados concluídos.** | Validação com modelo real: critérios §44 que dependem do modelo **não comprovados**. |

## Como retomar
1. No PC de referência, rode `brainlab\M17_LABORATORIO.bat` e envie os `docs\validacao\m17_*.jsonl`.
2. Antes de usar com os dados reais, rode o ensaio de migração:
   `python -m campanario_nucleo.v4.migracao ensaio`.
3. Com os resultados, decida entre promover a 4.0.0 e corrigir orientado pelo conjunto **dev**:
   - nunca pelo `final`;
   - o indep3 já orientou correções; para medir, use um conjunto novo.
