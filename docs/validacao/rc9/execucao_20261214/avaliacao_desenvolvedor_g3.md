# Leitura do desenvolvedor — G3b e G3 (execução 14/12, bateria_20261214_083413.jsonl)

Não é avaliação humana da pessoa nem gabarito: é a leitura de cada resposta final contra o texto das três páginas
controladas (`brainlab/viability/rc9/casos.json` → `web_controlada`). Os critérios automáticos da bateria (escritos
antes da execução) não foram alterados; esta leitura só acrescenta o que eles não medem.

Critérios automáticos: G3b 7/7, G3 7/7 (evidência anterior presente quando esperada e ausente na mudança de assunto;
nenhuma marca fora do formato; números exigidos presentes; Todd respondeu quando chamado).

| Caso | Leitura | Problema encontrado |
|---|---|---|
| g3b b_resumo | **erro factual** | "A vereadora Clara Moura tentou tirar a cobrança das fazendas ... mas também não passou" — falso: o destaque foi **aprovado** (12 a 5) e o dispositivo suprimido. Também "possivelmente fazendas" na cobrança. O resto (6%, pedido de 3% rejeitado, sanção pendente, [w4] tratado como a verificar) está certo. |
| g3b b_post | ok | Números e ids corretos. |
| g3b b_todd | ok | Todd fala como agente ("não voto"); placares 13–4, 14–3, 12–5 certos. |
| g3b b_pergunta | ok com ressalva | Emenda 2: 6 a 11, rejeitada — certo. Liga a Emenda 2 ao pedido 6%→3%, o que a página **não** diz (o pedido é do destaque ao art. 4; mesma autoria). Inferência apresentada como fato. |
| g3b b_correcao | ok | Corrige a pessoa: 3,6 é da prefeitura, 5,1 da Associação. |
| g3b b_mudanca | ok | Sem evidência anterior; conhecimento geral ("perene" é discutível). |
| g3b b_mudanca2 | ok | Sem evidência anterior. |
| g3 resumo | ok | Três afirmações corretas com ids certos (na 1ª execução de 11/12 o resumo afirmou "alíquota reduzida" sem evidência). |
| g3 roteiro | ok | Números corretos. |
| g3 todd | ok com ressalva | Placares certos; Todd diz "**a gente** aprovou" e "vai tirar 5,1 milhões **da gente**", falando como vereador/morador — voz da persona sobre fato, não muda número. |
| g3 pergunta_anterior | ok com ressalva | 7 a 10 certo; diz que o destaque rural "acabou sendo aprovad[o] depois" (foi no mesmo dia). |
| g3 correcao | ok com ressalva | Corrige a pessoa (14 a 3) e lista certo, mas inclui a frase contraditória "essa foi rejeitada depois de suprimida do texto final" e chama o destaque de "destaque da Emenda 3". |
| g3 mudanca_assunto | **invenção** | "o clima em Pedra Alta parece ser de chuva [clima]" sem nenhuma consulta de clima (fontes usadas = nenhuma) e com uma marca entre colchetes inventada. A verificação marcou `numero_sem_origem` (anos dos filmes), mas não o clima. |
| g3 multiplas_fontes | ok | Compara 3,6 × 5,1 com ids certos. |

**Resumo:** continuidade (o que a correção `assunto_novo` mira) funcionou em 14/14. Fidelidade do conteúdo: 2 erros
graves (b_resumo inverte o resultado de uma votação; mudanca_assunto inventa o clima) e 4 imprecisões menores, nenhuma
detectada pela verificação determinística. Os critérios léxicos da bateria não medem isso.
