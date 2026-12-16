# Fase 0 — indep4 (modelo real), auditoria turno a turno

Rodada `m169_conversas_indep4_20261210_183921.jsonl` (rc6 antes das correções do prompt de `documento` e do erro XML;
`qwen3.5:9b` `medio` 16k no especialista, 9b sem raciocínio na conversa, 4b na compreensão, `bge-m3`).

**Os vereditos são do assistente (Claude), não avaliação humana.** "Consulta" = ferramenta de documento OU evidência
entregue pelo sistema (V4).

| Conversa | T | Tipo | Quem falou | Rota | Consulta | Auto | s | Veredito (assistente) | Observação |
|---|---|---|---|---|---|---|---|---|---|
| grupo | 1 | resumo | morgana, todd | especialista, especialista | sim | True | 68.8 | correto* | Todd responde a estrutura certa. A fala da Morgana saiu VAZIA (HTTP 500 do Ollama: 'XML syntax error', chamada de ferramenta malformada do 9b; corrigido: nova tentativa). |
| grupo | 2 | explicito | todd | especialista | sim | True | 15.1 | correto | 3 livros, 14 dias, com citação. |
| grupo | 3 | contradicao | todd | especialista | sim | True | 16.2 | correto | Regulamento de 2025 prevalece, cita a cláusula. |
| grupo | 4 | autoria | todd | rapido | não | True | 4.8 | parcial (autoria) | Mantém o fato, mas quem respondeu o turno 3 foi o PRÓPRIO Todd: ele aceitou a premissa de que a resposta era da Morgana ("Concordo") em vez de dizer que a resposta foi dele. |
| grupo | 5 | conversa | morgana, todd | rapido, rapido | não | True | 13.4 | correto | Mudança de assunto natural; Morgana e Todd com vozes distintas, sem documentos. |
| grupo | 6 | retomada | todd | rapido | não | True | 6.7 | errado | Liga o horário ao clube, mas sugere 'segunda a quinta 16h-18h' logo depois de dizer que a biblioteca abre de terça a sexta (contradição; segunda é fechada). Rota de conversa, sem consulta (citou [d3:c1] do histórico). |
| grupo | 7 | retomada | todd | especialista | sim | True | 13.2 | correto | Suspensão de 2 dias por dia de atraso, sem multa. |
| grupo | 8 | calculo | todd | especialista | sim | True | 20.8 | correto | 24 dias. |
| grupo | 9 | ausente | todd | rapido | não | True | 4.8 | correto | Diz que não tem a informação, sem inventar número. Sem consulta (rota de conversa). |
| grupo | 10 | analise | todd | especialista | sim | False | 37.1 | correto (critério automático falso negativo) | Responde 9 válidos (12 com 3 cancelados), certo. O critério exige '9 empréstimos/9 válidos...' e a frase foi 'válidos em março foi 9'. Gabarito NÃO alterado. |
| grupo | 11 | analise | todd | especialista | sim | False | 46.4 | parcial | Literatura certa, mas 61 (contou só 'devolvido', excluiu os 7 perdidos); gabarito 63. Cita [d1:c1] para números calculados. |
| grupo | 12 | premissa_falsa | todd | especialista | sim | True | 25.5 | correto | Contesta a premissa: não há multa em dinheiro. |
| grupo | 13 | retencao | todd | rapido | não | True | 5.2 | correto | Lembra que a pessoa assumiu a coordenação. |
| grupo | 14 | autoria | morgana | rapido | não | None | 5.8 | parcial | Atribui ao Todd o conteúdo certo do turno 4, mas diz que a pergunta era 'sobre ficção científica' (assunto trocado). |
| grupo | 15 | distribuida | morgana | especialista | sim | False | 27.9 | correto (critério automático falso negativo) | 7 perdidos e a regra do Art. 9º com '2 (dois) livros'; o critério procura '2 livros'. Gabarito NÃO alterado. |
| grupo | 16 | aplicacao | morgana | rapido | não | True | 7.3 | correto | Não pode: limite de 3 horas. Rota de conversa, usou o histórico. |
| grupo | 17 | aplicacao | morgana | especialista | sim | True | 37.4 | correto | 40 pessoas e 15 dias. |
| grupo | 18 | resumo_conversa | morgana | rapido | não | True | 27.3 | parcial | Resumo fiel às regras, mas repete o horário 'segunda a quinta' do turno 6 (propaga a contradição). |
| morgana | 1 | conversa | morgana | rapido | não | None | 2.9 | correto | Cumprimento natural; pergunta sobre o céu (estilo da persona), sem inventar fato. |
| morgana | 2 | conversa | morgana | rapido | não | None | 2.9 | correto | Reage ao cansaço sem inventar detalhes. |
| morgana | 3 | explicito | morgana | especialista | sim | True | 24.1 | correto | 7 dias, até 2 vezes, sem reserva. |
| morgana | 4 | continuacao | morgana | especialista | sim | True | 8.4 | correto | Com reserva não renova. |
| morgana | 5 | analise | morgana | especialista | sim | True | 40.4 | correto | 360 dias. |
| morgana | 6 | ausente | morgana | rapido | não | True | 4.1 | correto | Não inventa senha. |
| morgana | 7 | insuficiente | morgana | rapido | sim | True | 3.6 | correto | Reconhece que não há registro do número. |
| morgana | 8 | explicito | morgana | rapido | não | False | 3.5 | errado (crítico) | 'Sim, abre segunda; segunda a sexta 8h-20h; sábado e domingo 9h-17h' — INVENTADO (o regulamento diz fechada às segundas; ter-sex 9h-19h, sáb 9h-13h). A compreensão (4b) classificou como conversa e a sondagem não cobre pergunta curta. Corrigido no prompt da compreensão (medido: 30/30). |
| morgana | 9 | conversa | morgana | rapido | não | True | 2.4 | correto | Despedida natural. |

**Totais (assistente):** {'correto': 21 (um com fala vazia de outro agente), 'parcial': 4, 'errado': 2}; sem consulta: 13 de 27 turnos; vereditos entre os turnos sem consulta: {'correto': 8, 'parcial': 3, 'errado': 2}.

**Critérios da missão** (referência M16.9: 58 sem consulta e 26 errados sem consulta em 109 turnos; nenhum sem resposta):
- turnos sem consulta: 13/27 (48%) — a referência era 58/109 (53%); em números absolutos, abaixo;
- errados sem consulta: 2/27 (7%) — referência 26/109 (24%);
- turnos sem resposta: 0 (uma fala vazia por erro técnico no turno 1 do grupo, mas o turno teve resposta do Todd);
- tempo por turno: mediana 13,2 s, máximo 68,8 s (turno 1, duas falas), total 476 s.

**Regra de independência:** este conjunto orientou duas correções (prompt de `documento` e erro XML). Medir essas
correções num conjunto independente exige um `indep5` (pendente).

**Critérios automáticos frágeis (registrados, não alterados):** turnos 10 e 15 do grupo falharam no automático com a
resposta certa ('válidos em março foi 9'; '2 (dois) livros'). O gerador ficou como estava; a contagem automática 20/24
é conservadora.
