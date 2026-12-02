# CHANGELOG R3.16

**Causas-raiz CONFIRMADAS por teste (fixture sintética, `tests/test_r316_document_qa.py`):**
1. A dica de documento ("ordem paranormal") só casava com o NOME do arquivo; sem casar, a busca lia 0 documentos e devolvia `not_found` (era exatamente o 1º turno do caso real). Agora a seleção é por nome, depois por CONTEÚDO, e nunca descarta a biblioteca em silêncio (`selection`/`selection_note`).
2. Palavras de comando (procure, relacionado, mais...) e a dica contavam na cobertura; flexão (criaturas/criatura) não casava; trechos corretos eram descartados. Agora: stemming plural/gênero mínimo, termos de conteúdo separados da dica, BM25 sobre trechos, pré-filtro FTS5 por prefixo.
3. Pergunta superlativa devolvia o primeiro trecho lexical (na fixture: "Ceifador Pálido", VD 80, errado). Agora enumera a categoria, extrai o rótulo numérico comum (VD/NEX/...), ordena e declara o critério; com vários critérios ou nenhum, diz isso em vez de escolher.
4. Falha de indexação, biblioteca vazia e ausência de informação eram indistinguíveis (`None`). Agora `DocumentLookupFailure` carrega o motivo (`no_documents | not_indexed | not_found | no_comparison | error`) e a resposta é SEMPRE determinística (o modelo não é chamado).
5. PDF de duas colunas (livros de RPG) intercalava linhas: "VD 80 / VD 350" de criaturas diferentes. Agora leitura por colunas (posição X) com fallback para o modo anterior.
6. Foco documental dependia de janela de 4 mensagens e de palavras fixas. Agora regras explícitas: nasce de referência do USUÁRIO, dura 12 mensagens, é substituído por nova dica, encerra com "esqueça o arquivo"/"mudando de assunto"/pesquisa web; pergunta não precisa de "?".

**Hipóteses NÃO reproduzidas:** a resposta inventada com "Anjos/Arcanix/Gorgona" no 2º turno do caso real não pôde ser reproduzida sem o chat/modelo real do usuário; o caminho que a permitiria (consulta documental sem evidência chegando ao LLM) foi fechado por invariante em `ChatService` (guard `DocumentLookupFailure` → texto fixo).

**Contratos alterados:** `library.retrieve` (campos novos: `status` ∈ found/not_found/no_documents/not_indexed, `selection`, `documents_detail`, `comparison`, `topic_only`, `diagnosis`; `section` continua sendo o título folha); nova coluna aditiva `document_sections.trail` (migração `ALTER TABLE`, nada é apagado); nova operação `library.catalog` (somente leitura); `search_document` devolve `LocalFactSheet | DocumentLookupFailure` (nunca `None`); `LocalFactSheet.answer` opcional; upload retorna `ready_for_query` e `message`; novos formatos HTML e imagem (OCR local opcional).

**Limitações:** sem sinônimos nem semântica (Ollama/embeddings não foram alterados nem homologados); comparação exige rótulo numérico textual e itens segmentados por título/ficha; OCR depende de Tesseract/pdftoppm locais; "mais forte" só usa rótulos genéricos de força (VD, ND, CR, NEX, nível, poder, desafio) quando um único é comum aos itens.

**Rollback:** reverter os arquivos listados no ZIP incremental; a coluna `trail` é inofensiva se ficar. Nenhum banco pessoal foi tocado.

**Pendências reais:** homologar no Windows do usuário; testar com o documento REAL de Ordem Paranormal (o teste usa só fixture sintética rotulada); Ollama real (modelos, métricas lexical×semântica×híbrida) não executado; resposta do LLM em personalidade não medida.
