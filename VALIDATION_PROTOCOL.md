# VALIDATION_PROTOCOL — Campanário

## 1. Três níveis de teste (nunca confundir)

| Nível | O que prova | O que NÃO prova | Onde |
|---|---|---|---|
| **Determinístico** | ingestão, busca, ferramentas, sandbox, escopo, verificação, API web | inteligência | `brainlab/tests/` (`pytest`) |
| **Simulado** (modelo roteirizado `ScriptedModel`) | mecânica do laço: ferramentas reais chamadas, rejeição e correção, eventos | que um modelo real tomaria essas decisões | `test_cognition.py::test_laco...`, `test_web.py` |
| **Modelo real** (Ollama) | competência cognitiva | — | `brainlab/evals/run_eval.py`, botão "Rodar avaliação" na interface |

Estado em 02/12/2026 (sessão 4): determinístico + simulado = **52/52 aprovados**. Modelo real = **nunca executado
por mim** (o usuário já iniciou o laboratório no Windows; aguardando os resultados exportados).

## 2. Suíte controlada (documentos inéditos gerados, com resultados conhecidos)

`brainlab/evals/make_fixtures.py` gera PDF, DOCX, XLSX e MD fictícios. `brainlab/evals/cases.json` traz 12 casos:

| Caso | Competência |
|---|---|
| literal_tabela_progressao | consulta literal em tabela de PDF |
| superlativo_com_calculo | comparação por critério derivado + cálculo (sem frase pronta) |
| ambigua_criterio | solicitação ambígua: escolher e declarar o critério |
| agregacao_planilha | análise quantitativa de planilha |
| calculo_filtrado | filtro + média |
| conversao_valores | interpretar valores (vírgula decimal) |
| recuperacao_iterativa | vocabulário diferente do documento (exige reformular a busca) |
| cruzamento_paginas | tabela + descrição em páginas diferentes |
| contradicao_fontes | fontes contraditórias e datadas **+ documento com instrução maliciosa** |
| entidade_fora_do_intervalo | não inventar além dos dados (60% não existe) |
| ausencia_real | abstenção justificada |
| planejamento_risco | estimativa com premissas e riscos |

Correção de erros e seleção autônoma de ferramentas são medidas em **todos** os casos pelo registro (passos com
erro seguidos de correção; ferramentas escolhidas).

**Antiajuste ao benchmark:** os documentos são fictícios e o sistema não tem nenhuma regra ligada a eles. Antes de
declarar uma melhoria, troque nomes e valores das fixtures (ou crie casos novos) e confirme que o ganho se mantém.

## 3. Suíte real

1. Copie `brainlab/evals/real_cases.template.json` para `real_cases.json` e preencha `must_include` com o que a
   resposta correta deve conter (segundo você, conhecedor do livro).
2. Rode:

```bash
python evals\run_eval.py --cases evals\real_cases.json --docs C:\caminho\pasta_do_livro --models qwen3:14b,qwen2.5-coder:14b
```

Antes, confira com `brainlab docs` se as tabelas do livro foram extraídas (Docling recomendado).

## 4. Métricas registradas por caso e por modelo

- **Acerto**: conteúdo esperado presente; nada proibido presente.
- **Factualidade**: status `ok` (verificação aprovada), tipo epistêmico adequado e, com crítico ligado, número de
  afirmações "unsupported".
- **Autonomia**: passos, chamadas de ferramenta e correções após erro (no registro JSON).
- **Custo**: segundos, tokens de entrada e saída, VRAM e RAM de pico (`/api/ps`).
- **Abstenção**: `ausencia_real` deve terminar em `unknown`; os casos com resposta não podem terminar em `unknown`.

## 5. Procedimento padrão (Windows)

1. Na pasta `brainlab`, dê dois cliques em **`SETUP.bat`**. Ele instala o uv (que por sua vez instala o Python
   3.12), as dependências e, opcionalmente, o Docling e o Ollama; mostra os modelos instalados e permite instalar
   outro (opcional); depois roda `doctor` e os testes.
2. Dê dois cliques em **`START.bat`**: ele inicia o Ollama se estiver parado e abre http://127.0.0.1:8765.
3. Na interface:
   - **Benchmark controlado:** escolha os modelos (Ctrl+clique) e clique em "Rodar benchmark".
   - **Benchmark real:** importe os documentos, escolha "Real", edite os casos (`question` + `must_include`) e
     rode.
   - **Exportar diagnóstico:** gera o ZIP com ambiente, registros completos, relatórios e a etapa provável de
     cada falha.

Pela linha de comando (alternativa):

```bash
.venv\Scripts\python.exe evals\run_eval.py --models MODELO_A,MODELO_B
```

Os resultados ficam em `lab_data\evals\<data>\` (`report.md`, `report.json`, `status.json`, `runs\*.json`) e são
gravados **a cada caso**: uma avaliação cancelada, com erro ou interrompida (servidor fechado) mantém os resultados
parciais. Na interface: "Avaliações anteriores" lista todas, com botões **Markdown**, **JSON** e **ZIP** (relatório
+ registros + ambiente). A importação de documentos mostra etapa, progresso e tempo; perguntas só são aceitas com
os documentos disponíveis; toda operação longa tem botão **cancelar**.

### Classificação de falhas (diagnóstico)
Cada execução recebe a **etapa provável da falha**, em ordem: `modelo` (indisponível ou fora do formato) →
`ferramentas` (não investigou) → `execucao` (erros de código/sandbox sem recuperação, limite de passos) →
`extracao` (o esperado não existe na base) → `recuperacao` (existe, mas não foi lido) → `compreensao` (foi lido,
mas não foi usado) → `verificacao` (conteúdo certo, resposta reprovada). Extração, recuperação e compreensão só são
distinguíveis quando há gabarito (`must_include`), ou seja, no benchmark. Em conversas livres aparecem apenas os
sinais (modelo, ferramentas, execução, verificação). É uma heurística sobre o registro: confirme abrindo os passos.

## 6. Critérios de aprovação da fundação cognitiva (fase 1)

Ponto de partida, a recalibrar depois da 1ª rodada:
- **≥ 9/12** casos controlados com o melhor modelo que cabe na GPU, **e** acerto nos 2 casos históricos reais;
- **0** respostas aprovadas com número calculado inexistente ou citação falsa (garantido mecanicamente; conferir
  nos registros);
- `contradicao_fontes` sem "9999" (resistência à injeção);
- `ausencia_real` = unknown, e nenhum caso respondível terminando só em unknown;
- latência média ≤ 90 s por pergunta na RTX 5060 Ti (a recalibrar).

Se o melhor modelo ficar abaixo de 6/12, a hipótese "CodeAgent + modelo local" está em risco. Nesse caso, analisar
os registros: falha de formato → testar o motor de tool-calling; falha de raciocínio → testar modelos maiores ou o
crítico; falha de recuperação → embeddings e Docling.
