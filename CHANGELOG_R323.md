# CHANGELOG R3.23

## R3.23 — De "recusa" para ANÁLISE (corrige excesso de restrição da R3.22)

**Causa-raiz confirmada** (repro com tabela sintética de armas): a comparação da R3.16 só entendia item = seção com "RÓTULO número" (ex.: "VD 350"). Tabelas (dano em dados `1d8`, crítico `19/x3`, alcance "Longo") davam "0 itens comparáveis" e a pergunta virava recusa. O requisito "frase pronta na fonte" não existia no desenho, mas a falta de capacidade analítica produzia o mesmo efeito.

**Mudança:** `utilities/table_analysis.py` (extração de tabelas Markdown/DOCX/XLSX/PDF, junção de tabelas continuadas, tipagem de valores: número/moeda/%/dados NdM/crítico/escala ordinal; critério pela coluna citada ou pelo adjetivo; cálculo determinístico; conclusão com FATO DA FONTE / CÁLCULO / PREMISSAS / LIMITES) e `utilities/investigation.py` (até 6 tentativas: tabelas nos documentos escolhidos → toda a biblioteca → categoria relaxada → itens por seção; se falhar, explica o que leu, que tabelas/colunas existem, o que faltou e como seguir). Conceito inexistente na tabela (ex.: "mais barata" sem coluna de preço) é dito, nunca respondido com outro critério. Consulta de célula por nome+coluna ("dano da Espada Longa"). PDF de colunas mantém também a visão em linhas (tabelas não são desmontadas).

**Limitações:** decomposição de perguntas em várias etapas ainda é por estratégias fixas (não há planejador LLM); relação entre tabelas de documentos diferentes e cruzamento tabela×descrição em outra página não foram implementados; critérios por adjetivo cobrem força/preço/velocidade/peso/defesa/alcance/tamanho; crítico assume teste de 20 faces (declarado como premissa); sem OCR real, sem Ollama, sem o livro real.
