# Checkpoints da execução RC10 de 14/12/2026

Modelos e configuração: `configuracao.json` (iguais ao RC9: qwen3:4b-instruct 8k para a compreensão; qwen3.5:9b 16k,
raciocínio médio para o especialista e sem raciocínio na conversa; bge-m3; Ollama 0.40.22). Sha do código por etapa:
`codigo_sha.txt`. Nenhuma bateria rodou ao mesmo tempo que outra nem que as suítes. Nenhum código foi alterado
DURANTE uma bateria; entre as etapas houve correções (descritas abaixo), sempre com as suítes inteiras antes da etapa
seguinte.

## Etapa 1 — bateria rc10-1 (sha cdcda719cd766cb4), 10:04–10:37, 1 969 s, código 0
`bateria_a_d_b_c_20261214_100448.jsonl`, log `etapa1_rc10.log`. Critérios automáticos: A 14/14, D 4/4, C 9/14,
B não mediu o que devia (nenhuma compactação; escolhas indeterminadas).
Achados que levaram a correções (registrados como falhas desta etapa, não apagados):
1. Destinatário: `destinatarios=[]` em "Todd, escolhe..." e "Morgana, entre segunda...": o campo
   `habitantes_assunto` (1º desenho do RC10) recebia o mesmo habitante e o filtro o tirava. Regressão minha.
2. Planilha: `executar_codigo` não era oferecido quando a compreensão classificava como `documento`; "Fiz o cálculo"
   sem ferramenta (c_julho, valor inventado), contagem de linhas usada como "quantidade" (c_categoria).
3. Harness do B: a conversa não chegava à compactação.

## Correções entre a etapa 1 e a 2 (10:40–10:50)
- `compreensao`: `papeis` (um papel por habitante) no lugar de `habitantes_assunto` — A/B 24/24 e históricos reais
  15/15 (`docs/validacao/rc10/ab_destinatarios_papeis_*.jsonl`).
- `motor`: cálculo disponível quando a evidência entregue traz tabela (`calculo_pela_evidencia`).
- `tools._perfil_categorias`: o cabeçalho diz que os números são contagens de LINHAS, sem somar nem filtrar.
- Harness B (rc10-2): enchimento até a compactação cobrir os turnos 2 e 3.
Suítes: núcleo 539/539; produto 196 + as 19 falhas antigas.

## Etapa 2 — bateria rc10-2 (sha b19bfa4526e0540c), 10:51–11:30, 2 299 s, código 0
`bateria_a_d_b_c_20261214_105144.jsonl`, log `etapa2_rc10_2.log`. Critérios automáticos: A 13/14, D 4/4, C 14/14, B
(com compactação nas 3 repetições): b_planta e b_dia respondidos por quem foi chamado 3/3 (gabarito automático
indeterminado: leitura do desenvolvedor em `avaliacao_desenvolvedor_rc10.md`), b_quem 3/3.
Achados: b_historico ("Morgana, o mutirão na quarta é regra?") com destinatário vazio 3/3; inversões de resultado
(a_resumo rep2, a_destaques rep2, d_todd_continua); ano inventado (a_emater rep3); `[consulta falhou]` não pego;
atribuição do secretário perdida em frase citada ("as primeiras hortas devem ser no bairro São Jorge [w2:p2]").

## Diagnósticos entre a etapa 2 e a final (11:30–12:05)
- `diagnostico/` + `diagnostico_b.log`: com a conversa REAL, o 4b devolveu `papeis=[morgana: assunto]` e
  `destinatarios=[morgana]` para "Morgana, o mutirão na quarta é regra?" (a pergunta é sobre algo que ela sugeriu).
  Regra "assunto só sai se outro for chamado" medida e REJEITADA (A/B 18/24: "A Morgana falou de multas?" passava a
  chamá-la). Adotada uma frase no prompt ("quem é chamado pelo nome continua chamado mesmo quando a pergunta é sobre
  o que ele disse"): caso real reconstruído 0/5 sem a frase, 5/5 com ela; A/B 24/24; históricos reais 15/15.
- `moldura`: cobertura também pelo lado da resposta; reavaliação das 133 respostas gravadas (rc9 + rc10): 8 novas
  marcações, todas fala do secretário/estimativa da prefeitura dada como fato.
- `marca_sem_fonte`: marcas de até 3 palavras (`[consulta falhou]`).
- Harness B (rc10-3): escolha = opção em negrito ou a primeira citada; b_quem confere o autor real do turno 3.
Suítes: núcleo 539/539; produto 196 + as 19 antigas.

## Etapa final (sha a54df855ce11c6ce) — ver `CHECKPOINTS_FINAL.txt`
Bateria rc10-3 completa e as regressões, uma por vez (`rodar_final.sh`).
Concluída 12:05–14:46, as 7 etapas com código 0. Resultados por caso, leitura do desenvolvedor e a regressão do
indep4 t4 (diagnosticada depois, sem alterar código): `docs/RELATORIO_RC10.md` §6–§8.
