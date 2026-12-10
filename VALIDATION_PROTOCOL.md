# VALIDATION_PROTOCOL — Campanário

## 0. M17 (V4): como validar o motor novo
- **Determinístico e simulado:**
  - `brainlab/tests/test_m17_v4.py`;
  - `python viability/m17_laboratorio.py --componentes`.
- **Modelo real:** `brainlab\M17_LABORATORIO.bat`. O lançador roda os experimentos:
  - A (v3);
  - B (evidência de gabarito: teto do modelo);
  - C (v4);
  - D (v4 com `--modelo`);
  - `--conversas v3|v4`;
  - `--hardware`.

  Tudo roda em pasta temporária.
- **Leitura:** B ≫ A indica erro de procedimento; C ≈ B indica que o v4 resolve; B baixo indica limite do modelo.
- **Ordem obrigatória:**
  1. dev e val;
  2. correções só orientadas pelo dev;
  3. `--final` uma única vez.

  Conjunto que orientou correção não mede (o indep3 já orientou).
- **Migração:** `python -m campanario_nucleo.v4.migracao ensaio` sobre uma cópia dos dados reais. A perda deve ser
  zero.

## 1. Três níveis de teste (nunca confundir)

| Nível | O que prova | O que NÃO prova | Onde |
|---|---|---|---|
| **Determinístico** | ingestão, busca, ferramentas, sandbox, escopo, verificação, API web | inteligência | `brainlab/tests/` (`pytest`) |
| **Simulado** (modelo roteirizado `ScriptedModel`) | mecânica do laço: ferramentas reais chamadas, rejeição e correção, eventos | que um modelo real tomaria essas decisões | `test_cognition.py::test_laco...`, `test_web.py` |
| **Modelo real** (Ollama) | competência cognitiva | — | `brainlab/evals/run_eval.py`, botão "Rodar avaliação" na interface |

Estado em 02/12/2026 (sessão 5): determinístico + simulado = **73/73 aprovados**. Modelo real: 1ª rodada feita pelo
usuário (qwen3.5:9b, sessão 4 → análise na sessão 5); as mudanças da sessão 5 **ainda não foram medidas** com
modelo real. Os testes automáticos fixam `BRAINLAB_PDF_ENGINE=pdfplumber` e `BRAINLAB_EMBED_MODEL=off`
(`tests/conftest.py`): o resultado não depende do Docling nem do Ollama instalados.

## 2. Suíte controlada (documentos inéditos gerados, com resultados conhecidos)

`brainlab/evals/make_fixtures.py` gera PDF, DOCX, XLSX e MD fictícios. `brainlab/evals/cases.json` traz 14 casos:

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
| planejamento_risco | estimativa com premissas **e** riscos (requisito independente) |
| multiplos_requisitos | várias partes numa pergunta (qual + quanto pesa + custo) |
| comparacao_abrangente | comparação que exige TODOS os candidatos com seus valores |

Correção de erros e seleção autônoma de ferramentas são medidas em **todos** os casos pelo registro (passos com
erro seguidos de correção; ferramentas escolhidas).

### Suíte geral (sessão 5, domínios variados — nada de jogo)

`make_fixtures.main_geral` + `evals/cases_geral.json` (14 casos; 2 exploratórios). Os gabaritos são conferidos por
cálculo independente em `tests/test_session5_bench.py` (não por leitura humana do caso).

| Caso | Competência |
|---|---|
| sigla_definida | sigla definida no documento (não expandir por conta própria) |
| calculo_tabela_criterio | cálculo sobre tabela com critério definido no texto |
| regra_dependente_de_calculo | regra de outra página aplicada ao resultado calculado |
| investigacao_entre_documentos | incidente → local → sensor → medição → regra |
| planejamento_restricoes | dependências entre tarefas (caminho crítico = 18; a soma ingênua dá 26) |
| otimizacao_orcamento | orçamento: ótimo único 17 pontos; a escolha gulosa dá 14 |
| premissa_matematica | média ponderada (a média simples erra) |
| recuperacao_dados_sujos | "1.234,50", "n/d": converter, tratar erro e excluir faltantes |
| ausencia_geral | não inventar |
| multiplos_requisitos_geral | várias partes numa pergunta |
| comparacao_completa_sensores | todos os candidatos + ação recomendada |
| entregavel_extenso | entregável longo com várias seções e valores |
| explicacao_conceito, riscos_cronograma | exploratórios (sem gabarito, não pontuados) |

**Antiajuste ao benchmark:** os documentos são fictícios e o sistema não tem nenhuma regra ligada a eles. Antes de
declarar uma melhoria, troque nomes e valores das fixtures (ou crie casos novos) e confirme que o ganho se mantém.

## 3. Suíte real

1. Copie `brainlab/evals/real_cases.template.json` para `real_cases.json` e preencha `must_include` com o que a
   resposta correta deve conter (segundo você, conhecedor do livro). **Enquanto houver "PREENCHA" o caso não roda**
   (CLI, API e interface recusam). Pergunta sem gabarito: `"exploratory": true` — roda e registra tudo, mas não é
   pontuada quanto à correção factual (aparece como "—").
2. Rode:

```bash
python evals\run_eval.py --cases evals\real_cases.json --docs C:\caminho\pasta_do_livro --models qwen3:14b,qwen2.5-coder:14b
```

Antes, confira com `brainlab docs` se as tabelas do livro foram extraídas (Docling recomendado).

### Experimento de fluxo (sessão 7)
`run_eval.py --variants completo,simples` (ou `EXPERIMENTO_FLUXO.bat`): cada caso roda nas duas variantes com o mesmo
modelo; as linhas da variante simples aparecem como `<modelo> [simples]`. Compare aprovados, pontuação, verificadas,
passos e tempo **entre as variantes da mesma rodada**, nunca com sessões anteriores.

**Mudança de critério (sessão 7):** a avaliação da entrega deixou de exigir no texto os números usados só para
fundamentar, e restrições não marcadas deixaram de reprovar. Os gabaritos dos casos não mudaram. As taxas da sessão 6
estavam deprimidas por falsos negativos e por um bug de contrato (restrições lidas letra por letra): não compare.

**Sessão 7b:** a verificação de evidência tabular passou a aceitar formas que antes eram rejeitadas:
- linha localizada pelo conteúdo;
- referência contada a partir de 1;
- linha copiada do `print(df)`;
- id com prefixo do documento;
- resumo de tabela visto pelo modelo.

O critério de valor continua o mesmo: todo valor afirmado precisa estar na mesma linha que nomeia o item. As taxas
de "verificadas" posteriores ao código `sessao-7b` **não são comparáveis** às da medição real da sessão 7.

Em todo experimento, registre também **quantas execuções usaram o plano**. Se a variante completa quase não
planejou, o experimento não testou o mecanismo de acompanhamento e não sustenta a decisão de mantê-lo ou removê-lo.

## 4. Métricas registradas por caso e por modelo

- **Acerto por requisito (sessão 6)**: a pontuação usa **a resposta entregue** (texto natural + seções), não as
  afirmações nem as lacunas. Palavra presente em outro lugar não conta. Partes avaliadas de forma independente: cada
  `requirements` (grupo de termos alternativos), cada grupo de `must_include`, cada `expected_values` (número com
  tolerância, aceitando "1.234,50"), ausência de `must_not_include` (afirmação contraditória ou inventada), status
  verificado e tipo epistêmico. `score` = fração das partes; `ok` = todas. Relatório: pontuação média, taxa de
  parciais, taxa de planos e requisitos que faltaram.
  Tipos de teste cobertos: fato curto, múltiplos requisitos, entregável longo, planejamento com restrições, comparação
  abrangente, cálculo verificável, resposta interrompida, correta mas incompleta, correta com afirmação extra errada
  (os três últimos nos testes determinísticos de `tests/test_session6.py`).
  Gabaritos só podem ficar mais exigentes, nunca ajustados ao modelo.
- **Factualidade**: status `ok` (verificação aprovada), tipo epistêmico adequado e, com crítico ligado, número de
  afirmações "unsupported".
- **Autonomia**: passos, chamadas de ferramenta e correções após erro (no registro JSON).
- **Custo**: segundos, tokens de entrada e saída, VRAM e RAM de pico (`/api/ps`).
- **Abstenção**: `ausencia_real` deve terminar em `unknown`; os casos com resposta não podem terminar em `unknown`.
- **Contexto e finalização** (sessão 5): pico de tokens por chamada × janela, tokens acumulados, compactações,
  chamadas truncadas, e se a resposta foi sintetizada pelo motor (`finalization`).
- **Consistência** (`--repeat N`): por modelo e caso, concordância de acerto, concordância de verificação e
  similaridade textual média entre as respostas (difflib — estabilidade, não equivalência semântica).
- **Configuração** (`status.json` → `config`): versão do código (`release`, `code_hash`, git e alterações locais), variantes, continuação autônoma, suíte, modelos (tamanho/quantização), crítico, repetições, num_ctx,
  temperatura, passos + extras, motor de PDF, modelo de embedding, versões (Python, pacotes, Ollama), commit.
- **Respostas completas** no `report.md` e no `report.json`, com erro, diagnóstico, ferramentas e fontes citadas.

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
.venv\Scripts\python.exe evals\run_eval.py --models MODELO_A,MODELO_B --suite geral --repeat 2
```

Comparação de modelos já instalados (nenhum é baixado; ausentes são pulados), suítes controlada e geral:

```bash
COMPARAR_MODELOS.bat qwen3.5:9b,qwen3:14b,qwen2.5-coder:14b 2
```

Os resultados ficam em `lab_data\evals\<data>\` (`report.md`, `report.json`, `status.json`, `runs\*.json`) e são
gravados **a cada caso**: uma avaliação cancelada, com erro ou interrompida (servidor fechado) mantém os resultados
parciais. Na interface: "Avaliações anteriores" lista todas, com botões **Markdown**, **JSON** e **ZIP** (relatório
+ registros + ambiente). A importação de documentos mostra etapa, progresso e tempo; perguntas só são aceitas com
os documentos disponíveis; toda operação longa tem botão **cancelar**.

### Classificação de falhas (diagnóstico)
Cada execução recebe a **etapa provável da falha**, em ordem: `modelo` (indisponível ou fora do formato) →
`contexto` (janela cheia, geração cortada) → `ferramentas` (não investigou) → `planejamento` (estagnou ou repetiu
ações sem evidência nova; se a estagnação veio de erros de código, vira alerta e a causa é `execucao`) →
`execucao` (erros de código/sandbox sem recuperação) →
`extracao` (o esperado não existe na base) → `recuperacao` (existe, mas não foi lido) → `compreensao` (foi lido,
mas não foi usado) → `verificacao` (conteúdo certo, resposta reprovada) → `completude` (status `partial` ou pendências da entrega, sessão 6) → `finalizacao` (o modelo não concluiu
sozinho; a síntese do motor não veio verificável). Sem sinal suficiente, a etapa é **`indeterminada`** — nunca um
palpite (ex.: sem acesso à base não se separa extração de recuperação). Extração, recuperação e compreensão só são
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
