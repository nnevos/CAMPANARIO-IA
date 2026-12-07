# M16.9 — compreensão de documentos em conversas longas: relatório consolidado

Versão **3.2.9**, contrato da API inalterado (**17**). Data: 07/12/2026. Ramo `claude/youthful-bardeen-rf9517`.

## 0. Resultado: PARCIAL

**Nenhuma conversa rodou com o modelo real nesta sessão.** Por isso, este relatório **não** mede compreensão,
raciocínio, retenção nem fidelidade dos agentes. Mede só o que é determinístico, rodado de verdade no código do
núcleo e com documentos reais:
- a extração;
- a estrutura;
- o que o agente enxerga (sumário e busca);
- o orçamento de contexto.

Os critérios de sucesso do pedido que dependem de conversa (as 15 dimensões, os cenários A a F, a comparação de
compreensão antes e depois) ficam **pendentes**. Eles rodam no PC de referência com o comando da §10. A bateria está
pronta e congelada, com 109 turnos em 7 conversas e referências conferidas no texto. Nenhum teste simulado foi
apresentado como validação de IA.

## 1. Auditoria do ambiente

| Item | Valor |
|---|---|
| Versão de partida | 3.2.8 (M16.8 PARCIAL), contrato da API 17 |
| Arquitetura | produto `src/campanario` + núcleo `brainlab/campanario_nucleo` (laço único, ferramentas, base de conhecimento SQLite FTS5 + embeddings opcionais) |
| Modelo do produto | `gpt-oss:20b` via Ollama (backend `ollama`; alternativo `openai`, compatível com llama.cpp server) |
| Máquina desta sessão | contêiner Linux, 4 vCPU, 15 GB de RAM, **sem GPU**, Python 3.13 |
| Ambientes de execução locais | **nenhum**: sem Ollama, sem llama.cpp, sem servidor compatível com a API da OpenAI |
| Pesos | `gpt-oss-20b-MXFP4.gguf` **incompleto** (7,1 de cerca de 12,8 GB, baixado na M16.8). Só o cabeçalho foi útil: tokenizador o200k, 201.088 tokens |
| Tentativa de inferência | compilar o llama.cpp foi **recusado pelo controle de permissões** do ambiente. Não contornei: o mesmo efeito por outro caminho (pacote Python que compila o llama.cpp) seria contornar a recusa |
| Computador do usuário | nenhuma pasta disponível para conexão nesta sessão |
| Avaliações existentes | m163 (casos fixos de conhecimento), m168 (bateria geral: conhecimento, coordenação, rotinas; nunca rodada com modelo real) |

**Orçamento de contexto**, medido no código, com o tokenizador real o200k reconstruído do cabeçalho do GGUF; janela de
32.768 tokens:
- prompt de sistema: 5.020 tokens estimados (3.811 reais);
- esquemas das 26 ferramentas: 6.855 estimados (5.960 reais);
- `_fit` corta mensagens acima de cerca de 19,4 mil tokens estimados;
- a compactação começa acima de cerca de 10,8 mil tokens de histórico;
- na borda, sobram cerca de 3,6 mil tokens para leitura nova, e um resultado típico de busca tem de 0,7 a 1,3 mil
  tokens reais;
- o estimador do núcleo supõe 3,2 caracteres por token, mas o português real dá cerca de 4,3. A estimativa sobra
  em cerca de 34%: compacta e corta **mais cedo** do que precisaria.

Conclusão: numa conversa de dezenas de turnos, a parte antiga **vai** ser resumida, e o turno longo **vai** ser
encurtado. O que se perde nesse caminho é o primeiro suspeito de "perda em conversas longas" (§4, D1 e D2).

## 2. Documentos (detalhe em `brainlab/viability/m169/INVENTARIO.md`, hashes em `hashes.txt`)

| Conjunto | Quando | Documentos | Uso |
|---|---|---|---|
| `dev` | antes das correções | `sqlite3.rst` (CPython, PSF), `coding-style.rst` (Linux, GPL-2.0), relatório técnico PDF gerado (contradição interna, errata, dado corrigido de outro relatório, informação ausente) | diagnóstico e desenvolvimento |
| `indep` | depois das correções da 1ª iteração | manual do cooperado (EPUB), ata da assembleia (DOCX), entregas de 2025 (XLSX com 135 linhas e estornos), boletim técnico (HTML com código em `<pre>`), FAQ antiga (MD com Setext e código cercado) | validação independente; **orientou a 2ª iteração** (§6) |
| `indep2` | depois da 2ª iteração | regimento (TXT puro, títulos tipográficos), despesas (CSV com 74 linhas e nota cancelada), comunicado (DOCX que contradiz o regimento) | validação da 2ª iteração |

As contradições foram construídas para exigir datas e hierarquia de fontes. Alguns exemplos:
- a FAQ de 2021 contra o manual de 2023;
- a ata, que declara aprovado um item sem os 2/3 exigidos pelo manual;
- o boletim, que muda a regra das visitas sem passar pela assembleia;
- o comunicado, que muda o regimento contra o art. 13.

Também há informação ausente: preço do café, chuva de 2025, data da reforma da piscina, registro da ata. As contas
exigem a tabela inteira: o estorno e a nota cancelada ficam depois das 60 linhas que o trecho mostra.

## 3. Cenários e referências

| Conversa | Turnos | Agentes | Cenários do pedido |
|---|---|---|---|
| `dev_sqlite_analise_tecnica` | 18 | Morgana, Todd | B análise técnica, E incerteza, D retenção |
| `dev_linux_estilo_regras` | 16 | Morgana | aplicação de regras com exceções, D |
| `dev_relatorio_agua_contradicoes` | 19 | Morgana, Todd | C contradições, E, F análise profunda |
| `indep_manual_estudo` | 15 | Morgana, Todd | A estudo de livro, D, E |
| `indep_ata_contradicoes` | 14 | Morgana, Todd | C, F, D |
| `indep_planilha_boletim` | 14 | Morgana | B, E, C entre documentos |
| `indep2_condominio` | 13 | Morgana, Todd | C, E, B, D |

Cada turno traz:
- tipo: estudo, explícito, inferência, ausente, premissa falsa, relação, resumo, análise, retomada, contestação,
  instrução, externo ou social;
- esperado, verificado no original ou calculado pelo gerador;
- critérios automáticos (`contem`, `cita_documento`, `consultou_documentos`): necessários, mas não suficientes;
- itens `humano` para julgar com o documento aberto;
- `recuperacao`: a frase literal que contém a resposta. Todas as 62 frases foram conferidas no texto extraído.

Com o modelo real, as 15 dimensões do pedido são avaliadas pelos itens `humano`. Cada falha recebe uma severidade
(crítica, alta, moderada, baixa) e uma etapa: extração, recuperação, uso de ferramentas, raciocínio, citação,
retenção ou coordenação. Sem evidência, a etapa fica `indeterminada`.

## 4. Relatório de erros e diagnóstico (determinístico; cada item foi medido no código real)

| # | Sintoma | Evidência | Componente | Causa | Severidade | Situação |
|---|---|---|---|---|---|---|
| E1 | sumário do `sqlite3.rst` com 1 seção; agente sem navegação | títulos 0/30 e 0/32 (linha de base) | `ingest._split_markdown` | títulos sublinhados (RST e Setext) não eram reconhecidos | **crítica** para documentação técnica | corrigido |
| E2 | 10 seções falsas ("# Create a table", etc.) | `secoes_falsas` da linha de base | `ingest` | comentário `#` dentro de código lido como título ATX | alta (citação aponta para seção inexistente) | corrigido (código cercado e indentado; HTML `<pre>` cercado) |
| E3 | `.txt` com `#include` perdia todos os títulos tipográficos | teste reproduz | `_titulos_texto_puro` | qualquer `#` desligava a detecção | moderada | corrigido |
| E4 | `.rst` recusado na Biblioteca | `ALLOWED_EXT` e `accept` da interface | serviço e interface | formato não listado | baixa | corrigido |
| E5 | cabeçalho e rodapé repetidos dentro dos trechos do PDF | 2 linhas de moldura em páginas diferentes | `_plumber_pages` | margem não tratada | moderada (polui a busca e a citação) | corrigido (`_tirar_moldura`) |
| E6 | tabela do PDF no fim da página, fora da sua seção | 2 tabelas fora da seção vizinha | `_plumber_pages` | tabelas anexadas depois do texto | alta (número na seção errada) | corrigido (intercaladas pela posição vertical) |
| E7 | subtítulo "4.1 Tarifas" perdido | 11/12 | `_plumber_pages` | limiar de fonte sem tolerância; negrito do tamanho do corpo ignorado | moderada | corrigido |
| E8 | **seções curtas somem do sumário** (FAQ 1/9, boletim 3/7) | conjunto `indep` | `store._juntar_blocos` + `outline` | a junção de seções minúsculas (M16.4, boa para a busca) apagava os títulos do sumário e do filtro `secao` | **alta**: as seções escondidas eram as da contradição ("4. Assistência técnica em 2026") e dos limites ("5. Limitações") | corrigido (`chunk_secoes`) |
| E9 | resumo da conversa perde quais trechos foram lidos | código de `service._maybe_compact` | serviço | `SUMMARY_PROMPT` e o bloco do resumo sem proveniência | alta (hipótese para D: o agente "lembra" sem fonte) | corrigido (registro dos trechos da parte resumida); efeito pendente de modelo real |
| E10 | `_fit` encurtava resultados sem deixar os ids | código | `agent._fit` | corte textual | moderada | corrigido (os ids ficam, com "releia com ler_documento") |
| E11 | tabela longa: o trecho mostra 60 linhas e "N omitidas" sem dizer onde está o resto | código e conjuntos indep | `df_to_markdown` | aviso incompleto | alta (hipótese: total errado ao somar só o visível) | aviso aponta `abrir_tabela` + `executar_codigo`; efeito pendente de modelo real |
| E12 | pergunta em português, documento em inglês: 4/36 fora do top-6 | dev, recuperação | busca lexical | BM25 não traduz | moderada | descrição da ferramenta orienta usar os termos e o idioma do documento; resolver de fato pede embeddings (opcionais) |
| E13 | reserva de compactação ignora os esquemas das ferramentas | orçamento da §1 | `service._maybe_compact` | — | baixa | **não alterado**: o ajuste troca histórico por leitura e precisa do modelo real para medir |
| E14 | estimador de tokens com sobra de cerca de 34% | o200k real | `CHARS_PER_TOKEN` | — | baixa | **não alterado**, pelo mesmo motivo |

**Hipóteses que só o modelo real decide** (não atribuídas sem evidência):
- os agentes resolvem contradições por data e hierarquia de fontes?
- reconhecem informação ausente?
- recusam premissas falsas?
- separam conhecimento próprio do conteúdo do documento?
- sustentam uma conclusão quando contestados?

A bateria tem turnos para cada uma.

## 5. Alternativas pesquisadas e o que se aplica

Código lido na M16.7 (`docs/PESQUISA_M167_REFERENCIAS.md`, com commits), confrontado com as falhas acima:

| Projeto | Mecanismo | Relação com a M16.9 | Decisão |
|---|---|---|---|
| Docling | hierarquia de títulos em cada trecho; `contextualize` | o Campanário já guarda o caminho de títulos (M16.8). Faltavam formatos (RST/Setext), código e moldura de PDF | mantido opcional; as correções E1 a E7 são o equivalente no caminho sem Docling |
| Unstructured | `chunk_by_title` junta seções pequenas | é a origem da junção da M16.4; E8 mostrou o custo para a navegação | junção mantida, mas os títulos absorvidos ficam registrados (`chunk_secoes`) |
| LlamaIndex | `HierarchicalNodeParser`, `AutoMergingRetriever`, `SentenceWindow` | contexto contínuo já existe (M16.3: trechos juntam parágrafos) | não adotado: a falha medida não era de janela |
| RAPTOR / GraphRAG / LightRAG / HippoRAG | árvores de resumo, grafos de entidades | nenhuma falha medida aqui pede isso. A M16.7 já decidiu não fazer resumo hierárquico sem medição | não adotado |
| ReadAgent | memória de essência e releitura do original | é o modelo do sumário e do estudo (M16.6/7). E9 e E10 aplicam a mesma ideia à conversa: guardar **onde** reler, não só a essência | aplicado (E9, E10) |
| PaperQA2 / Kotaemon | evidência por trecho e citação localizada | já há conferência de citações (M16.2–16.5) | sem mudança |
| RAGFlow | evidência literal localizada | já existe nas fichas (M16.7) | sem mudança |
| Embeddings (Open WebUI, AnythingLLM) | busca híbrida | resolveria E12 | já suportado e opcional; recomendado no PC de referência |

## 6. Plano executado e histórico de mudanças

1. **Linha de base congelada** antes de qualquer correção (commit `d27527b`): conjunto dev,
   `m169_componentes_dev_20261207_193705.jsonl`.
2. **1ª iteração** (commit `efa6ece`): E1 a E7, E9, E10, E12 (orientação), E4; `LEITURA_PDF = 4`, `LEITURA_TXT = 2`.
3. **Validação independente 1** (`indep`, criado depois): estrutura e recuperação boas, mas revelou E8. **Registro
   de honestidade:** o `indep` orientou a correção de E8 e deixou de ser independente para esse aspecto.
4. **2ª iteração:**
   - E8: tabela `chunk_secoes`, `outline` com as seções absorvidas, `TRECHOS_VERSAO = 4`;
   - E11: aviso de tabela longa;
   - métrica "tabelas fora" refinada: só conta tabela depois de texto, e seção absorvida conta como a mesma. A
     linha de base do dev não muda (0 fora já era 0 com as duas regras).
5. **Validação independente 2** (`indep2`, criado depois da 2ª iteração).

Documentos importados antes da 3.2.9 melhoram ao reprocessar.

## 7. Resultados antes × depois (determinísticos)

**Estrutura** (títulos reais encontrados nos trechos; "no sumário" = títulos que o agente vê em
`listar_documentos`):

| Documento | Antes | Depois |
|---|---|---|
| `python_sqlite3.rst` | 0/30, 10 falsos, sumário 1 | 30/30, 0 falsos, sumário 30 |
| `linux_coding_style.rst` | 0/32, sumário 0 | 30/32, sumário **32** |
| `relatorio_ciaas_2025.pdf` | 11/12, moldura 2, tabelas fora 2 | 12/12, moldura 0, tabelas fora 0 |
| `indep`: ata DOCX / boletim HTML / manual EPUB / FAQ MD (sumário) | 6/7, 3/7, 19/21, 1/9 | **7/7, 7/7, 21/21, 9/9** |
| `indep2`: regimento TXT / comunicado DOCX / CSV (sumário) | — (criado depois) | **8/8, 4/4, 1/1**, 0 falsos |

**Recuperação** (pergunta crua, só lexical, trecho de referência no top-6):

| Conjunto | Global | No documento |
|---|---|---|
| dev, antes e depois | 32/36 | 34/36 |
| indep | 19/20 | 20/20 |
| indep2 | 6/6 | 6/6 |

A recuperação não mudou no dev porque as falhas são de idioma (E12), não de estrutura. A falha do `indep` é a
pergunta "Quanto choveu no vale em 2025?" contra a frase "pluviômetro… quebrado": o top-6 global vai para outros
documentos, e dentro do documento a frase é achada.

Arquivos: `docs/validacao/m169_componentes_{dev,indep,indep2}_*.jsonl`. A linha de base do `indep`
(`…_195740`) foi medida com o código da 1ª iteração restaurado temporariamente. A primeira medição dele foi apagada
por engano junto com execuções intermediárias e refeita.

## 8. Testes
- `brainlab/tests/test_m169.py`: 11 testes determinísticos. Cobrem:
  - RST e Setext;
  - TXT com RST;
  - código não vira título (MD, RST, HTML);
  - `#include`;
  - PDF (tabela na ordem, negrito, moldura);
  - proveniência no resumo;
  - `_fit` com ids;
  - seções absorvidas no sumário e no filtro;
  - aviso de tabela longa.
- Fixações de versão atualizadas de propósito: `test_m1631` (`leitura_pdf == 4`), `test_m164` (`leitura_txt == 2`).
- Núcleo: 349 passaram, 1 pulado. O produto mantém as mesmas 25 falhas antigas registradas no
  PROGRESS: nenhuma nova.
- Correção do executor da M16.8 (`--rotinas` sem a rotina de referência semeada): `semear()` e uma guarda.

## 9. Limitações
- **Sem inferência real:** compreensão, raciocínio, retenção, contradições, incerteza, instruções e as 15 dimensões
  não foram medidos. Os 109 turnos esperam o PC de referência.
- Os conjuntos independentes são gerados (fictícios, em português), com documentos menores que um livro. O dev
  tem dois documentos públicos longos em inglês. Um livro longo inédito com modelo real continua pendente (o estudo
  de O Capital, M16.6/7).
- Tabelas de PDF sem linhas de grade não são detectadas sem Docling.
- Sem embeddings, perguntas em outro idioma dependem de o modelo reescrever a busca.
- Os limiares de compactação e o estimador de tokens não foram ajustados (E13, E14).

## 10. Recomendações e próxima etapa (PC de referência)
1. Atualize o repositório, abra o Ollama com `gpt-oss:20b` (e um modelo de embedding, se houver) e rode:
   `brainlab\M169_BATERIA.bat`. Sem argumentos, ele roda componentes e conversas de `dev`, `indep` e `indep2`. Para
   um teste rápido antes: `brainlab\M169_BATERIA.bat --conversas --conjunto dev --ate 3`.
2. Envie `docs\validacao\m169_*.jsonl`. Na análise:
   - julgue os itens `humano` com o documento aberto;
   - classifique cada falha por dimensão, severidade e etapa;
   - rode `--componentes` antes de culpar o modelo.
3. Se a perda em conversa longa persistir com o registro de trechos (E9), meça E13 e E14 antes de mudar limiares.
4. Reprocesse os documentos já importados (`TRECHOS_VERSAO = 4`).
