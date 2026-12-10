# M17 — Decisões

Cada decisão traz a evidência que a sustenta e a classe da evidência:
- **[D]** determinístico, medido nesta sessão;
- **[S]** simulado (modelo roteirizado);
- **[R]** registro real com modelo real;
- **[L]** literatura;
- **[I]** inferência.

## D1. Base da reconstrução: 3.2.11 (`e206c2e`)
- **Evidência:**
  - 3.2.12/M16.11 não existe em nenhuma branch, tag ou commit [D].
  - 3.2.10 e 3.2.11 estão contidas em `e206c2e`.
  - A 3.2.11 tem as correções estruturais medidas (estrutura 20/20, recuperação 10/10) [D].
  - O que a 3.2.11 mudou em relação à 3.2.10 (ordem do coordenador, descrição de `executar_codigo`) é compatível
    com o v4.
- **Branch:** `rearchitecture/campanario-v4`, criada a partir de `claude/youthful-bardeen-rf9517`, com a auditoria
  M16.12 commitada nela. Nenhuma branch foi alterada ou apagada.

## D2. Motor v4 ao lado do v3, selecionável (`Settings.motor`)
- **Padrão:** `v4`. O `v3` continua inteiro para comparação e reversão.
- **Alternativa rejeitada:** reescrever o `agent.py`. O laço de ferramentas em si funciona [R: consultas certas
  quando chamadas]; o defeito é quem decide o procedimento. Por isso o v4 **reaproveita** `run_turn` como etapa de
  geração e ação, e muda tudo o que vem antes e depois.
- **Testes antigos:** os roteiros simulados descrevem o v3; os conftests fixam `CAMPANARIO_MOTOR=v3` para eles.
  O v4 tem testes próprios.

## D3. Busca conduzida pelo sistema
- **Evidência:**
  - 26 de 33 erros da M16.9 vieram de turnos sem consulta [R].
  - A busca do sistema com o texto da mensagem acha a evidência de gabarito da m168 (dev+val) em 16 de 16 itens [D].
  - Fatos esperados da m169 no top-8 (lexical, sem embeddings):
    - dev 47/51;
    - indep 37/54;
    - indep2 13/17;
    - indep3 16/25 [D].
- **Consultas:** a mensagem original da pessoa **sempre** entra na busca. Visto em teste: a reescrita do modelo
  trocou "isentos" por "isenção" e a busca lexical não achou nada [S].

## D4. Compreensão estruturada substitui o coordenador por fala
- Uma chamada de raciocínio baixo, com JSON Schema, por mensagem.
- No v3 havia uma chamada de coordenação **por fala** (até 3, ou 8 em discussão) [C].
- **Revisa a regra do CLAUDE.md** "sem inferência extra obrigatória por mensagem". A missão M17 pede
  explicitamente compreensão de intenção e roteamento com saída estruturada (§16–17).
  - Conversa com um habitante: +1 chamada curta.
  - Grupo: menos chamadas que no v3.
- **Falha da chamada:** caminho determinístico. Pergunta original + sondagem com limiar menor.

## D5. Sondagem (rede de segurança) com limiares medidos
- `SONDAGEM_MINIMA = 0,3`: documentais 20/25, conversa geral 0/15.
- `SONDAGEM_FALHA = 0,2`: documentais 25/25, conversa geral 3/15.
- Fonte: `docs/validacao/m17_componentes_*.jsonl` [D].
- É sobreposição de termos (como o BM25), não lista de palavras.
- **Limite:** medido só com a busca lexical; com embeddings (PC de referência) não foi medido.

## D6. Ferramentas por estratégia
- Antes: 30 esquemas, ~7,6 mil tokens, com sistema de ~5 mil tokens (v3) [D].
- Agora: 3–5 ferramentas e ~0,9–1,4 mil tokens nas estratégias documentais; tarefa ~4,2 mil [D].
- Sistema base v4: ~520 tokens [D].
- Literatura: RAG-MCP [L].

## D7. Verificação com uma única correção
- Reaproveita a verificação do laço (citação sem leitura, sustentação, aspas).
- Acrescenta duas conferências:
  - números sem origem;
  - resposta documental sem citação.
- Se o laço já revisou, o v4 **não** soma outra revisão [S: `test_revisao_do_laco_nao_ganha_segunda_correcao`].
- A correção só é adotada se não piorar a conferência.

## D8. Habitantes por configuração
- Respondente padrão: `morgana`.
- Chamados: interface, @menção ou compreensão.
- Debate só quando pedido, com limite de falas.
- **Modo neutro** sem habitantes:
  - autor `sistema`;
  - **revisa a sessão 14** ("sem conversa neutra") por pedido explícito da missão M17 (§5.1, §31).
- "Todos silenciados" continua sem resposta: é escolha da pessoa.

## D9. Memória escrita pelo sistema, "a confirmar"
- **Extração pós-turno:** só grava com citação literal da mensagem da pessoa. Autor `extraido`, que não entra sozinho
  no prompt (mesma regra das memórias importadas).
- **Compactação estruturada (`v4_estado`):** "fato com fonte" só permanece com ids realmente lidos; senão vira
  hipótese. O que a pessoa afirmou fica "não verificado".
- O resumo renderizado também vai para `conversations.summary`, para o v3 ler.

## D10. Sem modelo local neste ambiente
- Não há GPU nem Ollama.
- A instalação de um runtime local foi negada antes, e a regra é não contornar isso.
- Toda medição com modelo real fica no lançador `brainlab\M17_LABORATORIO.bat` (experimentos A/B/C/D, conversas e
  hardware), para o PC de referência.
- Nenhum resultado com modelo real é afirmado nesta entrega.
