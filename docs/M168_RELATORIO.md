# M16.8: sistema geral de conhecimento (relatório)

**Versão:** 3.2.8 (contrato da API inalterado: 17). **Data:** 04/12/2026.

**Classificação do resultado: PARCIAL.** Nesta sessão nenhum teste rodou com o modelo real. A bateria está
congelada, o executor está pronto e as correções estruturais foram medidas de forma determinística. Os critérios de
sucesso da missão exigem execução com o modelo real em documentos inéditos, e isso falta. O motivo e o caminho estão
na seção 7.

## 1. Auditoria da arquitetura

A auditoria lê o código e os dados reais da sessão 15. Ela percorre o caminho de uma pergunta sobre documentos:
ingestão → índice → busca → laço do agente → conferência das citações → coordenação do grupo → rotinas.

| Etapa | Como funciona (código) | Achado |
|---|---|---|
| Ingestão PDF | Caminho de títulos pelo tamanho da fonte (`_empilha`, `SECAO_NIVEIS=3`); Docling por nível | Adequado (M16.3.1) |
| Ingestão Markdown, HTML, TXT, EPUB, JSON | `_split_markdown`: a seção era **só o último título** | **Falha estrutural.** A subseção "3.2 Exceção dos alarmes" perdia "3. Envio de leituras" e o título do documento. O trecho que responde não tinha o assunto do documento no índice (seção 3) |
| Ingestão DOCX | Estilos Heading/Title: também só o último título | Mesma falha |
| Índice | FTS5 (`text`, `section` com peso 0,5) + embeddings opcionais (RRF) | Sem embeddings, a busca é só lexical. Embeddings exigem um modelo de embedding no Ollama |
| Busca | BM25 com termo exato ou prefixo (`fechou` ~ `fech*`) | A flexão já está coberta. Um texto com as palavras exatas da pergunta ainda vence (limite medido) |
| Documento anexado | Texto inteiro no prompt quando pequeno | A bateria usa o modo biblioteca (sem anexar) por padrão, para medir a recuperação; `--anexar` mede o outro modo |
| Citações | `citacoes_sem_leitura` e `citacoes_sem_sustentacao` (lexical e numérica, uma revisão) | Adequado para origem e números; não julga interpretação (por decisão, §27) |
| Coordenação | `Coordenador.proximo`: JSON; nome sem correspondência vira `None` | O esquema pedia `"<id do agente ou null>"` **entre aspas**. Na S15 o modelo devolveu a string `"null"` e uma vez `"Pessoa"` com foco inventado. O efeito foi correto (o código descarta os dois), mas a saída era ruidosa |
| Rotinas | `rotinas.detectar`: o modelo decide, "na dúvida, não aciona" | S15: 6 de 6 corretos (sementes 7 e 11) |

Dados reais da S15 (`docs/validacao/sessao15_modelo_real.jsonl`: gpt-oss-20b, CPU, 10 chamadas):
- coordenação depois de um fato respondido: parou certo 2/2 (saída bruta ruidosa);
- coordenação depois de uma opinião: Todd entrou 2/2;
- rotinas: 6/6.

## 2. Bateria (congelada antes de qualquer correção)

- Commit 1185efa. Os hashes dos documentos e de `casos.json` estão em `brainlab/viability/m168/hashes.txt`.
- **Documentos:** oito documentos sintéticos e inéditos em seis formatos (MD, TXT, HTML, DOCX):
  - manual técnico com tabelas e exceções;
  - regulamento com artigos e exceções;
  - artigo científico (estudo observacional, com confusão de fatores);
  - conto em capítulos (DOCX);
  - ensaio filosófico;
  - história de uma ferrovia (HTML);
  - memórias que **divergem** da história: 1959 contra 1961, ~300 contra 600 trabalhadores, e a causa como opinião do narrador;
  - especificação de protocolo.
- **Conjuntos:**
  - `dev` (3 documentos) orienta as melhorias;
  - `val` (2) confere as melhorias;
  - `final` (3) é independente e não deve orientar a implementação.
- **Cenários de conhecimento (37):**
  - por conjunto: dev 13, val 12, final 12;
  - por categoria: A compreensão 7, B recuperação e retenção 8, C raciocínio 8, D vários documentos 5,
    E confiabilidade 9.
- **Campos de cada cenário:** objetivo, material, mensagens, esperado e critérios, mais o trecho de referência
  (`recuperacao`) quando há um.
- **Tipos de critério:**
  - `contem`: fato objetivo;
  - `cita_documento`: origem certa, ou seja, as citações `[dN:cM]` mapeadas ao documento;
  - `consultou_documentos`, avaliado automaticamente;
  - `humano`: 18 itens de interpretação, julgados com o documento aberto.
- Os critérios automáticos são **necessários, não suficientes**.
- **Coordenação (F):** 10 cenários. Dois são os da S15; os outros cobrem cumprimento, pergunta entre agentes,
  repetição, correção, pedido nominal e mais.
- **Rotinas (G):** 12 cenários: 5 acionam, 6 não acionam e 1 é ambíguo (não pontuado).
- **Sementes:** 7 e 11 (as da S15) e mais 10: 1, 2, 3, 5, 13, 17, 19, 23, 29, 31.
- **Executor:** `brainlab/viability/m168_bateria.py`, lançado por `brainlab/M168_BATERIA.bat`.
  - Cada parte roda num Campanário **novo, em pasta temporária**: os dados do usuário não são lidos nem alterados.
  - Cada cenário reabre o Campanário (conversa nova sobre o que está no disco).
  - Um cenário com vários agentes é uma conversa em grupo.
  - Cada registro grava modelo, URL, contexto, raciocínio, temperatura, semente e a cobertura de embeddings.
  - A semente é um atributo opcional do backend; o produto não a define.

## 3. Execução, diagnóstico e correções

### 3.1 Componentes (determinístico, executado aqui, sem modelo e sem embeddings)

A pergunta vai crua para a busca do núcleo, com a biblioteca inteira (8 documentos, 42 trechos). O teste verifica se o
trecho de referência fica entre os 6 primeiros resultados.

| | top-1 | top-3 | top-6 | dev | val | final |
|---|---|---|---|---|---|---|
| Antes (`m168_componentes_20261204_194457.jsonl`) | 18/25 | 24/25 | 24/25 | 10/10 | 6/6 | 8/9 |
| Depois (`m168_componentes_20261204_194724.jsonl`) | 18/25 | 24/25 | 25/25 | 10/10 | 6/6 | 9/9 |

- **Ingestão antes:** profundidade de seção 1 em **todos** os documentos, inclusive nos que tinham subseções.
- **Ingestão depois:** caminhos como "Protocolo SensorNet v2 — especificação > 3. Envio de leituras > 3.2 Exceção dos
  alarmes".

**Diagnóstico da falha** (`fin_divergencia_data`, "Em que ano a ferrovia do Vale do Rio Claro fechou?"):
- só o trecho do título tinha "Vale do Rio Claro";
- o trecho "4. Fechamento" tinha só "ferrovia" e `fech*`;
- o relato das memórias ("A ferrovia fechou em 1959") e os trechos com o nome venciam.

**Classificação:** extração e estrutura (o caminho de títulos se perdia na ingestão), não modelo nem prompt.

**Correção:**
- `_split_markdown` e `_docx` empilham os títulos pelo nível, com o mesmo `_empilha` do PDF;
- o caminho entra na coluna `section` do índice;
- `TRECHOS_VERSAO` passou a 3: documentos antigos melhoram com "reprocessar";
- o título Markdown segue a sintaxe CommonMark (`#` seguido de espaço; `#tag` não é título).

**Resultado depois:** o trecho correto chega à **posição 6**, no limite. Os demais casos não mudaram de posição.

**Ressalva de independência:** a falha apareceu no conjunto `final`, que foi medido na mesma rodada que dev e val. A
correção é geral (formato, não pergunta) e não mexe em cenário nem gabarito. Ainda assim, para a **recuperação
determinística** o conjunto final deixou de ser totalmente independente. Os cenários com modelo real do conjunto final
continuam nunca executados.

### 3.2 Coordenação (correção de esquema; validação pendente com o modelo real)

- **Diagnóstico:** o esquema `{"proximo": "<id do agente ou null>"}` sugere a string `"null"`, e nada dizia que a
  pessoa não é opção.
- **Correção:** "proximo" é o id de um agente listado ou `null`, sem aspas; a pessoa nunca é "proximo".
- O mapeamento seguro do código não mudou: string sem agente correspondente → ninguém fala.
- O teste determinístico `test_coordenador_null_e_pessoa_nao_sao_agentes` cobre as saídas brutas vistas na S15.
- **Não há prova de que o prompt novo reduz o ruído:** isso exige o modelo real (`--coordenacao`).

### 3.3 Testes

Os testes determinísticos ficam em `brainlab/tests/test_m168.py` (5). Sem a correção da ingestão, três deles falham;
isso foi verificado. Um deles mede o limite que permanece: um relato com as palavras exatas da pergunta ainda vem antes.

| Suíte | Resultado |
|---|---|
| Núcleo | 338 passaram, 1 pulado |
| Produto | as mesmas 25 falhas antigas da linha de base, nenhuma nova |

## 4. Alternativas investigadas

| Alternativa | Situação | Motivo |
|---|---|---|
| Caminho de títulos no índice (forma determinística da "contextual retrieval": contexto do documento em cada trecho) | **Adotada** | Sem custo de modelo, reaproveita o mecanismo do PDF, corrige a causa medida |
| Contexto gerado por modelo para cada trecho (contextual retrieval completa) | Rejeitada agora | Uma chamada por trecho na importação; texto de modelo dentro do índice, sem conferência. Só com medição real mostrando que o caminho de títulos não basta |
| Radicalizador de português (RSLP/Snowball) | Desnecessário | O prefixo existente (`fech*`) já casa "fechou"/"fechamento": medido no caso |
| Aumentar o peso da seção no BM25 (0,5 → 1) | Não feito | Títulos dominariam trechos de corpo; sem corpus real de medição para escolher o peso |
| Reranker (cross-encoder) | Não feito | Exige modelo/dependência; regra da §29: sem reranker sem medição real |
| Saída estruturada do Ollama para o coordenador (`format` com esquema JSON e `enum` dos ids + null) | Pesquisada na documentação do Ollama (Context7), não implementada | Eliminaria `"null"`/`"Pessoa"` na origem. Não sei como interage com o raciocínio do gpt-oss nem com o backend OpenAI/llama.cpp; o mapeamento atual já neutraliza o efeito. Próximo passo se o ruído persistir |

## 5. Validação independente

- **Feita aqui:** só a recuperação determinística do conjunto final (9/9 no top-6 depois da correção, com a ressalva
  da seção 3.1).
- **Pendente:** os 12 cenários de conhecimento do conjunto final, 4 de coordenação e 6 de rotinas, todos com o modelo real.

## 6. Limitações que permanecem (medidas)

- Sem embeddings, um texto com as palavras exatas da pergunta vence o trecho que responde. No caso medido, o trecho
  correto ficou na posição 6.
- TXT sem marcação continua plano: todos os títulos reconhecidos pela tipografia ficam no mesmo nível.
- `SECAO_NIVEIS=3` corta o topo (o título do documento) em caminhos com 4 ou mais níveis.
- Os critérios automáticos não julgam interpretação; os 18 itens humanos precisam de avaliação.

## 7. O que faltou e como completar

- **Nesta sessão** (contêiner em nuvem, sem GPU, sem Ollama):
  - montar um servidor local (llama.cpp ou llama-cpp-python) foi recusado pelo controle de permissões, e não tentei
    contornar;
  - o download do GGUF do gpt-oss-20b parou em 7,1 de 12,1 GB;
  - nenhuma pasta do computador do usuário estava disponível para conexão.
- **Para completar no PC de referência:** Ollama aberto com o gpt-oss:20b e, se possível, um modelo de embedding.
  Os comandos estão na próxima tarefa do `DEVELOPMENT_PROGRESS.md`.
