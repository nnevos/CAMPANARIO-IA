"""Campanario V4 (M17): motor de turno em que o SISTEMA conduz o procedimento e o MODELO conduz o conteudo.

Modulos:
- estruturado.py  chamadas auxiliares com saida estruturada (JSON Schema do Ollama), com recuperacao de falha;
- compreensao.py  entende a mensagem: pergunta autonoma, estrategias, consultas, destinatarios, debate;
- recuperacao.py  busca conduzida pelo sistema (varias consultas, fusao, secoes contiguas, orcamento);
- contexto.py     monta o contexto com orcamento por parte (instrucoes, estado, conversa, evidencia, memoria);
- verificacao.py  confere citacoes, sustentacao, numeros e evidencia (deterministico);
- habitantes.py   quem responde: respondente padrao, chamados, debate so quando pedido, modo neutro;
- memoria.py      resumo estruturado (compactacao) e extracao de memorias "a confirmar" depois da resposta;
- motor.py        o fluxo do turno, com registro das etapas (tabela v4_turnos).

Decisoes e evidencias: docs/m17/M17_DECISOES.md.
"""
