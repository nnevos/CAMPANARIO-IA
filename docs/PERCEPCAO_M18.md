# M18 — Cérebro de Percepção (parte visual)

Estado: **em andamento.** A infraestrutura visual funciona de ponta a ponta com o modelo real. Documentos de várias
páginas, áudio novo, vídeo e tempo real ficam para as próximas etapas. Decisão e medições: `ARCHITECTURE_REVIEW.md` §37.

## 1. Arquitetura

```
pessoa ── anexa/cola imagem ──> conv_media (arquivo na pasta da conversa)
                                   │
                                   ▼
                     percepcao_visual.Visao (serviço único)
           modelo de visão local (Ollama, saída por JSON Schema)
                                   │
                                   ▼
          percepcao_obs: tipo · descrição · textos (OCR) · elementos · incertezas · resposta
                                   │
            ┌──────────────────────┴───────────────────────┐
            ▼                                              ▼
  bloco "Imagens anexadas" no prompt              ver_imagem(imagem, pergunta, outras)
  (o que foi observado; igual para todos)         detalhe e comparação, mesmo serviço
            └──────────────────────┬───────────────────────┘
                                   ▼
                      habitante (Morgana, Todd...) → resposta
```

- **Independente** do executor e dos habitantes: `camp.visao` é criado sob demanda, com tabela própria
  (`percepcao_obs`, aditiva) no mesmo SQLite.
- **Um registro para todos:** a observação é gravada uma vez por imagem (e por pergunta, no caso de `ver_imagem`) e
  reaproveitada por qualquer habitante e pelas mensagens seguintes. Morgana e Todd diferem só na interpretação e
  no jeito de falar.
- **Quando observa:** antes da fala, as 3 imagens mais recentes da conversa que ainda não têm observação geral
  (`Visao.preparar`). Imagens mais antigas aparecem no prompt com uma linha. Sem imagem: nada muda, nem custa nada.
- **Saída estruturada:** `SCHEMA` (tipo, descrição, textos, elementos, incertezas, resposta) com `format` do Ollama.
  O texto ilegível vai para `incertezas`, não para `textos`. O habitante recebe o registro como dado ("o que foi
  observado; você não vê a imagem diretamente").
- **Comparação:** `ver_imagem` aceita `outras`; todas as imagens vão juntas ao modelo, na ordem, com os nomes.
- **Falha honesta:** sem modelo de visão ou com o servidor fora do ar, o motivo vai para `meta.v4.percepcao.erros`
  (aviso na interface) e o prompt diz "não foi possível observar". Nada é simulado.
- **Espaço para o futuro:** `percepcao_obs.modalidade` ("imagem" agora). Documento escaneado de várias páginas, áudio,
  vídeo e tempo real entram como outras modalidades do mesmo registro e do mesmo bloco de contexto. O áudio continua,
  por enquanto, na `transcrever_audio` da sessão 11.

## 2. Modelo multimodal

| Candidato | Situação | Capacidades (Ollama `/api/show`) | Tamanho |
|---|---|---|---|
| **qwen3.5:9b** | já instalado (especialista) | completion, **vision**, tools, thinking | 6,6 GB |
| qwen2.5vl:7b | já instalado | completion, vision | 6,0 GB |

**Escolha: `qwen3.5:9b`**, o próprio especialista.
- Não precisa instalar nada, e não há um segundo modelo disputando os 16 GB de VRAM com o 4b e o bge-m3.
- Usa a mesma janela (16k) e o mesmo `keep_alive`, então não há recarga: o modelo que escreve a resposta é o que já
  está na GPU.
- Lê texto em português e tem ferramentas e raciocínio. O qwen2.5vl só tem completion e vision.
- `Percepcao.vision_model()` já preferia o modelo principal quando ele enxerga (`vision_model: auto`). O qwen2.5vl
  fica como alternativa automática se o principal mudar para um modelo sem visão: nesse caso ele roda com
  `keep_alive=0`, para não ocupar a VRAM.

Recursos medidos: ver §37.

## 3. Interface

- Clipe ou arrastar: imagens viram anexo da conversa, com miniatura no chip (já existia).
- **Colar captura de tela (Ctrl+V)** no campo de mensagem vira `captura-AAAAMMDDhhmmss.png` anexada.
- Abaixo da resposta: "percepção: N imagens observadas por qwen3.5:9b" e aviso quando não foi possível observar.

## 4. Limites conhecidos

- O modelo de visão pode errar a leitura de texto pequeno ou borrado. O registro separa o que não foi lido
  (`incertezas`), mas não há conferência independente do OCR (não existe outro leitor local instalado).
- O OCR de documento escaneado de várias páginas (PDF de imagens) ainda não passa por aqui. A ingestão de documentos
  continua com o caminho dela.
- Cada imagem nova custa uma chamada ao 9b antes da fala.
