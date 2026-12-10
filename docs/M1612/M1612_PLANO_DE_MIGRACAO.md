# M16.12 — Plano de migração

**Regras:**
- cada etapa tem uma rodada real no PC de referência e um A/B no conjunto fixo;
- sem ganho medido, reverter;
- nenhuma capacidade nova entra durante a migração.

## 1. O que fica, o que é substituído
Ver `M1612_MAPA_DE_REUTILIZACAO.md`.
- **Fica:** DB, ingestão, busca, estudo (motor), sandbox, verificação, registro de fontes, perfis, agentes,
  armazenamento de memória, interface e baterias.
- **É substituído:** a montagem do prompt, o catálogo único de ferramentas, o coordenador por fala, o resumo livre
  e a escrita de memória por iniciativa do modelo.
- **Sai da montagem do servidor:** o legado, depois da voz e do celular.

## 2. Preservação de dados e migração de banco
- Só **tabelas e colunas novas**: `turnos_v2` (rota, evidência, verificação), `resumo_estruturado` e
  `memoria_candidata` (ou um estado novo em `memories`).
- Nenhuma coluna é removida nem reescrita.
- Backup automático do `.db` antes da primeira abertura com o v2, **sem sobrescrever** backups existentes.
- Nenhuma reindexação obrigatória. Contextualizar trechos, se a medição justificar, fica numa coluna nova,
  gerada por documento e sob pedido (`reprocess_document`).
- Conversas antigas continuam legíveis. O resumo livre antigo vira o campo `legado` do resumo estruturado,
  marcado como "não verificado".

## 3. Compatibilidade e reversão
- Chave `motor` em Configurações: `v1` (atual, padrão) ou `v2`.
- `API_VERSION` sobe só quando um campo da interface mudar.
- O v1 fica intacto até o v2 vencer em E1–E3. Só depois ele sai, numa etapa própria e com aprovação.
- Branch dedicada por etapa, com ZIP de cada versão (como hoje).

## 4. Regressões a vigiar
- Autoria: `agente:<slug>`, `SemInterlocutor`, Reconhecimento.
- Privacidade de memória entre perfis e agentes.
- Contagem de integrantes; silenciado; "somente".
- Aprovação de ferramentas externas; internet por conversa.
- As 25 falhas antigas do produto não podem aumentar; os ~360 testes do núcleo continuam verdes.

## 5. Etapas
**E0 — Medição de base (sem mudar o produto)**
- Script `.bat` no PC de referência:
  - `ollama ps` com 16k, 24k e 32k;
  - tokens/s;
  - tempo até o primeiro token;
  - VRAM com embeddings e whisper carregados;
  - reaproveitamento do prefixo (dois turnos seguidos).
- Conjunto fixo: dev + val da m168 e m169, mais `indep4` **novo** (o `indep3` já orientou correção).
  O final continua intocado.
- Rodar a 3.2.11 (v1) e gravar a linha de base: correto, parcial, errado, sem consulta, falas por mensagem,
  tempo.
- Opcional: o mesmo conjunto com um segundo modelo local, para separar modelo de arquitetura.

**E1 — Motor v2: evidência garantida e contexto por rota**
- Etapas 3, 4 e 6 do motor; prompt mínimo; ferramentas por rota; volátil no fim.
- Critério:
  - turnos sem consulta em perguntas de documento ≤ 5%;
  - errados ≤ metade da linha de base no `indep4`;
  - sem piora no dev.

**E2 — Conversa coletiva por configuração**
- Respondente padrão; classificação estruturada substituindo o coordenador; debate sob pedido.
- Critério:
  - Morgana abre ≥ 90% das mensagens sem nome;
  - zero falas extras fora de debate;
  - nome ou @menção atendido em ≥ 95%.

**E3 — Memória e resumo pelo sistema**
- Extrator pós-turno (desligável); resumo estruturado.
- Critério:
  - nos cenários de conversa longa, nenhuma premissa falsa da pessoa vira fato verificado;
  - preferências confirmadas aparecem depois de N turnos;
  - privacidade intacta.

**E4 — Documento longo e tarefas em etapas**
- Estudo disparado pelo sistema; plano executado pelo motor.
- Critério:
  - resumo de livro sem estrutura inventada (gabarito da pessoa por capítulo);
  - ficha de regras com todos os campos conferidos contra os trechos.

**E5 — Limpeza**
- Celular e voz no núcleo; legado fora da montagem; ferramentas sem adoção fora do catálogo; v1 removido.
- Cada uma com aprovação.
- Critério: a suíte não aumenta as falhas; a interface sem chamadas a rotas legadas.

**Opcional E2.5 — Reranker local**
- Só se E1 mostrar evidência errada no top-k.

## 6. Critérios de aceitação gerais (comportamento real)
- Medidos só com modelo real no PC de referência, em conjuntos que não orientaram a correção.
- Gravados em `docs/validacao/` com o jsonl.
- Teste simulado nunca é critério de saída.
- Gabaritos nunca são alterados.
- Uma etapa sem número real não é concluída.
