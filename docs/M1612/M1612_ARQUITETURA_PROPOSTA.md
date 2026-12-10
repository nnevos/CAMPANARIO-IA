# M16.12 — Arquitetura proposta (opção E)

**Status: proposta, não adotada.** Nada foi implementado. Depende da aprovação da pessoa e da medição E0.

## Princípio de organização
**O sistema conduz o procedimento; o modelo conduz o conteúdo.**
- Decisões de procedimento: consultar, montar contexto, verificar, registrar e quem fala por padrão. São tomadas
  por código, configuração, escore numérico de recuperação ou uma classificação estruturada do modelo, nunca por
  regex de conteúdo.
- Decisões de conteúdo: entender, raciocinar, escrever, escolher ações abertas. Ficam com o modelo.

## A. Diagrama
```
                          ┌───────────────────────── Interface (preservada) ─────────────────────────┐
                          │ Conversas · Agentes · Conhecimento · Tarefas · Rotinas · Configurações    │
                          └──────────────────────────────┬────────────────────────────────────────────┘
                                                         │ /api (contrato versionado)
┌────────────────────────────────────────── Núcleo ─────┴────────────────────────────────────────────────┐
│  MOTOR DE TURNO (novo, ~400 linhas)                                                                    │
│   1 Receber ─► 2 Endereçar ─► 3 Evidência ─► 4 Contexto ─► 5 Gerar/Agir ─► 6 Verificar ─► 7 Registrar │
│        │           │              │              │              │               │              │       │
│        │   configuração +   busca híbrida    prompt mínimo   laço de         citações      fila pós-   │
│        │   classificação    (store) +        por rota;       ferramentas     (preservado)  turno:      │
│        │   estruturada só   seções;          evidência no    restrito à                    memória,    │
│        │   em grupo         estudo (fichas)  fim; volátil    rota                          resumo      │
│        │                                     no fim                                        estruturado │
├────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│  CAPACIDADES (preservadas/adaptadas)                                                                   │
│   Conhecimento: ingest · store · estudo      Execução: sandbox · arquivos · documentos_saida           │
│   Memória: memoria (armazenamento) + extrator pós-turno     Percepção: percepcao · fala                │
│   Agentes: personas · integrantes · reflexão(investigar)    Atividades: tarefas · planos(motor) · rotinas│
├────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│  Backend de modelo: Ollama (chat + JSON Schema + raciocínio por tipo de chamada) · embeddings          │
│  Persistência: SQLite único (aditivo)                                                                  │
└────────────────────────────────────────────────────────────────────────────────────────────────────────┘
 Legado (src/campanario/chat, brains, runtime…): fora da montagem após migrar voz/celular; código arquivado.
```

## B. Fluxos
**Mensagem.**
- A pessoa envia a mensagem, que é gravada com autor.
- Sem integrante disponível → `SemInterlocutor` (preservado).
- Depois o fluxo segue o diagrama: endereçar → evidência → contexto → gerar → verificar → registrar.

**Entendimento e endereçamento.**
- Conversa com um agente: ele responde, sem chamada extra.
- Grupo:
  - uma chamada estruturada (raciocínio baixo, JSON Schema) **no lugar** da chamada do coordenador atual;
  - devolve `{destinatarios, debate_pedido, espera_biblioteca, consultas}`;
  - sem destinatário explícito, responde o **respondente padrão** configurado (Morgana).
- Debate só com `debate_pedido`, até N falas configuradas.
- Silenciado continua silenciado; "somente" continua valendo.

**Planejamento.**
- Uma tarefa em etapas vira um plano estruturado (JSON Schema), mostrado à pessoa.
- Depois da aprovação, o **motor** executa etapa a etapa: cada etapa é um turno restrito, com evidência anexada
  ao plano.
- Agente nunca conclui tarefa (preservado).

**Consulta a documentos.**
- A busca híbrida roda sobre a mensagem, mais as `consultas` do classificador quando existirem.
- Trechos acima do limiar medido viram evidência. Vários trechos da mesma seção → a seção é lida inteira (teto
  de tokens).
- Pergunta sobre o documento inteiro (resumo, estrutura) → sumário `_mapa` + fichas do estudo.
- Se não houver estudo, o sistema oferece estudar e responde com o sumário, dizendo o limite.

**Raciocínio.**
- A geração usa o modelo com o raciocínio configurado.
- Cálculo vai para `executar_codigo`/`abrir_tabela`, disponíveis na rota.
- `aprofundar` sai do catálogo: o esforço passa a ser configuração por conversa ou por pedido.

**Verificação.**
- Preservada: citação sem leitura → uma reescrita; sem sustentação → aviso; literal palavra por palavra.
- Novo: na rota de documentos, uma resposta sem nenhuma citação quando havia evidência acima do limiar recebe o
  mesmo aviso de interface. Não é portão.

**Resposta.**
- Texto natural com autor `agente:<slug>`, voz pela fila existente, `meta` com rota, evidência e verificação.

**Memória.**
- Na fila pós-turno, em segundo plano, uma chamada estruturada extrai candidatos (preferências, fatos da pessoa,
  pendências).
- Os candidatos entram como "a confirmar", com origem na mensagem.
- Nada entra no prompt sem confirmação (regra preservada). `lembrar` continua existindo para pedido explícito.

**Compactação e retomada.**
- O resumo vira estrutura:
  - `fatos_verificados` (com id de fonte);
  - `afirmado_pela_pessoa`;
  - `decisoes`;
  - `pendencias`;
  - `ids_lidos`.
- Erros do modelo não sobem a fato: só o que tem fonte é verificado.
- Retomar = estrutura + últimas mensagens.

**Execução de ferramentas.**
- Laço atual, com as ferramentas da rota.
- Ferramentas externas continuam exigindo aprovação; internet por conversa.

**Comunicação entre agentes.**
- Só em debate pedido, ou quando a pessoa chama mais de um.
- Cada fala recebe as anteriores como afirmação, não como fonte (preservado).
- A evidência é compartilhada (cache).

## C. Orçamento de contexto alvo (a validar em E0)
| Parte | Hoje | Alvo |
|---|---|---|
| Prompt base | ~4,9 mil | ≤ 1,5 mil |
| Persona | ~1,0 mil | ≤ 0,6 mil |
| Esquemas | ~6,8 mil (26) | ≤ 1,5 mil (3–6 da rota) |
| Evidência | sob demanda | 2–6 mil, no fim |
| `num_ctx` | 32k fixo | escolhido pela medição (16k/24k/32k) |

## D. Relação com os princípios do CLAUDE.md
- **"Um único laço":** preservado como a etapa de geração e ação. As etapas determinísticas em volta (busca,
  montagem de contexto, verificação e registro) **já existem hoje** de forma implícita (anexos injetados,
  verificação pós-resposta). A proposta as torna explícitas e garante a busca.
  **Exige revisão registrada do princípio 2**, a decidir pela pessoa.
- **"Sem regex":** respeitado. Os sinais são escore de recuperação, configuração e saída estruturada do modelo.
- **"Sem inferência extra obrigatória por mensagem":** respeitado. A classificação substitui o coordenador, e
  a extração de memória fica em segundo plano e pode ser desligada.
- **"A Cognição não é um agente":** respeitado.
