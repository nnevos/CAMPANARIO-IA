# M17 E1 — Núcleo e motor cognitivo (v4)

## Fluxo de um turno (`brainlab/campanario_nucleo/v4/motor.py`)
1. **Recebe** a mensagem e grava com autor real (pessoa, ou `sistema` quando vem de um plano).
2. **Compreensão estruturada** (`compreensao.py`): uma chamada curta, raciocínio baixo, JSON Schema (`format` do
   Ollama). Devolve:
   - pergunta autônoma;
   - estratégias;
   - consultas;
   - documentos;
   - destinatários;
   - `somente`;
   - debate.

   O sistema **valida** ids e habitantes contra o estado real. Se a chamada falhar, entra o caminho determinístico.
3. **Sinais determinísticos:**
   - documentos anexados;
   - sondagem da busca (sobreposição de termos com o melhor trecho BM25: 0,3, ou 0,2 sem compreensão).
4. **Seleção de habitantes** (`habitantes.py`), em ordem:
   1. interface;
   2. @menção;
   3. compreensão validada;
   4. `respondente_padrao`;
   5. maior iniciativa.

   Debate só pedido. Sem habitante, modo neutro.
5. **Busca conduzida pelo sistema** (`recuperacao.py`):
   - consultas = mensagem original + pergunta autônoma + consultas do modelo;
   - fusão RRF entre consultas;
   - vizinhos da mesma seção;
   - orçamento `min(7000, 22% num_ctx)`.

   Em investigação, até 2 rodadas extras.
6. **Contexto compacto:**
   - sistema base (~520 tokens);
   - estado estruturado da conversa;
   - estratégia;
   - evidência **no fim** (perto da pergunta);
   - ferramentas da estratégia (3 a 15).
7. **Geração e ação:** `agent.run_turn`, o mesmo laço da v3 (reaproveitado).
8. **Verificação:**
   - citação sem leitura;
   - sustentação;
   - aspas;
   - números sem origem;
   - documental sem citação;
   - evidência vazia.

   No máximo **uma** correção, adotada só se não piorar. Se o laço já revisou, não há segunda.
9. **Registro:** `v4_turnos` (rastro completo) e `meta.v4` (aparece na interface).
10. **Pós-turno:** extração de memória "a confirmar" e compactação estruturada quando a conversa cresce.

## Decisões
D2 a D8 em `M17_DECISOES.md`. Duas revisam regras anteriores, por pedido explícito da missão:
- D4: inferência extra por mensagem;
- D8: modo neutro.

## Testes
`brainlab/tests/test_m17_v4.py` [S/D]. Qualidade com o modelo real: pendente.
