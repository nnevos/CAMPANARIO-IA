# M17 E3 — Memória, habitantes e execução

## Memória (`v4/memoria.py`)
- **Estado estruturado da conversa** (tabela `v4_estado`), registrado quando a parte antiga sai do contexto. Campos:
  - objetivo;
  - decisões;
  - fatos com fonte;
  - afirmações da pessoa (não verificadas);
  - hipóteses;
  - pendências.
- **Regra de fonte:** um fato só mantém a fonte se os ids foram realmente lidos (`filtrar_estado`); senão, é
  rebaixado a hipótese [D].
- **Compatibilidade:** o estado renderizado vai também para `conversations.summary`, que o v3 lê.
- **Histórico:** as mensagens originais nunca são apagadas (`ler_conversa_anterior`).
- **Extração pós-turno:**
  - só grava com **citação literal** da mensagem da pessoa;
  - autor `extraido`, que fica em `NAO_CONFIRMADAS`: não entra no prompt até a pessoa confirmar [S];
  - a interface avisa pelo evento `memorias_propostas`;
  - desligável (`memoria_automatica`).
- Resposta do modelo **nunca** vira fato automaticamente.

## Habitantes (`v4/habitantes.py`)
- Morgana responde por padrão (`respondente_padrao`).
- Todd responde quando é chamado:
  - pela interface;
  - por @menção (sintaxe estrutural);
  - pela compreensão validada contra os participantes reais.
- Uma resposta por padrão.
- Debate só quando pedido, até `debate_falas` (2 a 10).
- Sem habitante: **modo neutro**, autor `sistema`, sem voz.
- Todos silenciados: sem resposta (`SemInterlocutor`).
- A coordenação por fala do v3 (uma chamada por fala) foi substituída pela compreensão única.

## Execução de planos (`v4/planos.py`)
- Só plano **aprovado pela pessoa**, ou já em execução.
- A próxima etapa vem das dependências (`cognicao.progresso`), não da escolha livre do modelo.
- Cada etapa é um turno v4 completo. A mensagem de origem tem autor `sistema`, nunca o da pessoa.
- **Etapa concluída** só com resposta entregue e conferência sem problemas graves. A evidência registrada é
  "resposta #id; fontes".
- **Etapa bloqueada**, com o motivo, quando falta isso; a execução para.
- Etapa ligada a tarefa para a execução: quem conclui é a pessoa.
- Limite de etapas por chamada.
- Cancelável pelo mesmo botão de parar.
- Retomável, porque o estado fica no banco.
- Rota: `POST /api/planos/{id}/executar` (SSE).
