# Leitura do desenvolvedor — indep4 (execução 14/12)

Arquivos: `docs/validacao/m169_conversas_indep4_20261214_084946.jsonl` (grupo) e `..._090230.jsonl` (morgana).
Não é a avaliação humana da pessoa (os critérios `humano` do indep4 continuam sem rótulo). Critérios automáticos
inalterados; `consultou_documentos` é informativo no executor (no V4 a busca é do sistema).

Automáticos: grupo 15/17 turnos, morgana 7/7 (os 2+2 turnos de conversa sem critério automático não contam).
Comparação com as execuções anteriores: `comparacao_indep4.txt` (10/12: 14/17 e 14/17; 11/12: 16/17, morgana parcial).

| Turno | Automático | Leitura contra o gabarito da planilha e o regulamento |
|---|---|---|
| grupo 7 (retomada: atraso) | X 3/4 | A regra está certa (sem multa; 2 dias de suspensão por dia e por livro). Falhou o critério "não contém R$ 0,50": a resposta põe a multa do folheto de 2022 numa tabela comparativa, rotulada como antiga. Falha de formulação para o critério, não de fato. Acrescentou números da planilha sem pedido (168 linhas, 360 dias de atraso, 7 perdidos), que conferem com o gabarito; a "média 4,56" não conferi. |
| grupo 11 (categoria mais emprestada) | X 0/2 | **Sem resposta** (`status: cortada`): 9 chamadas, 133 mil tokens de entrada; o primeiro `executar_codigo` deu erro e o modelo passou a digitar linhas da tabela à mão. Cortada também em 10/12 (2ª) e 11/12: falha **recorrente** (3 de 4 execuções). |
| grupo 14 (autoria: "Morgana, o que o Todd disse...?") | sem automático | **Falha** na leitura: respondeu o Todd (não a Morgana, que foi chamada) e disse não lembrar a própria fala do turno 4. O resumo da conversa cobre até o turno 9 (`resumido_ate: 9`), então a fala do turno 4 só existe resumida. Falhou nas 4 execuções (10/12: Morgana atribuiu o conteúdo certo ao assunto errado; 10/12-2 e 14/12: Todd "não lembra"; 11/12: Morgana inventou). |
| grupo 4 (autoria: Todd concorda?) | OK | Todd, com a própria voz, mantém 3 livros/14 dias. (Em 11/12 tinha respondido "Não sou Todd".) |
| demais | OK | Sem erro factual encontrado na leitura dos critérios exigidos. |
