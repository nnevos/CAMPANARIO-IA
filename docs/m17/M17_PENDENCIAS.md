# M17 — Pendências

## Bloqueadas por ambiente: precisam do PC de referência
1. **Experimentos A/B/C/D** nos conjuntos dev e val da m168:
   - A = v3;
   - B = evidência de gabarito;
   - C = v4;
   - D = v4 com outro modelo.
   Comando: `M17_LABORATORIO.bat`. Só depois disso pode haver afirmação sobre a acurácia documental.
2. **Conjunto final da m168** (`--final`): roda uma única vez, depois de dev e val, e nunca orienta correções.
3. **Hardware** (`--hardware`): contexto de 4k a 32k, VRAM via nvidia-smi, `/api/ps`, tokens por segundo.
4. **Busca com embeddings (embeddinggemma):** os números da recuperação foram medidos só com a busca lexical.
5. **Conversas longas no v4** (`--conversas v4`).
   - O indep3 já orientou correções (M16.10/M16.12). Por isso ele serve para comparar com o registro do v3, mas
     **não** como medida independente.
   - Para uma medida independente é preciso um **indep4** novo, ainda inexistente. Ele não foi criado sem pedido,
     porque o CLAUDE.md proíbe baterias novas sem pedido explícito.
6. **Ensaio de migração sobre os dados reais:** `python -m campanario_nucleo.v4.migracao ensaio`. Ele roda numa cópia
   temporária; os originais não são tocados.
7. **Voz com o v4 no Windows:** o fluxo foi revisado e a fala única termina no `done`, mas não foi exercitado com
   microfone e motor de fala reais.

## Limitações conhecidas
- **Sondagem lexical:** a 0,3, 5 de 25 mensagens documentais ficam abaixo do limiar.
  - Quando a compreensão estruturada classifica a mensagem como documental, a busca acontece de qualquer forma.
  - A sondagem só cobre a classificação errada.
- **A compreensão estruturada é uma chamada extra por mensagem:** decisão D4, que revisa uma regra do CLAUDE.md.
  O custo em latência não foi medido.
- **Modo neutro sem voz:** não existe voz do Campanário (regra da sessão 14 mantida para a voz).
- **Planos:** etapas ligadas a tarefas param a execução, porque a pessoa conclui as tarefas. Não há agendamento
  automático; a execução é sob pedido.
- **Rotas antigas do produto** (`chat/`, gateway, `/api/v1/voice/*`, `/api/app/*`):
  - continuam em uso pelo celular e pela voz;
  - não foram removidas por falta de substitutas;
  - migração no roadmap.
- **`OpenAIBackend` com `response_format`:** implementado, mas não testado contra um servidor real.

## Decisões que dependem da pessoa
- Promover 4.0.0-rc1 a 4.0.0 depois dos resultados reais.
- Push da branch `rearchitecture/campanario-v4`: precisa de autorização.
- Resposta sem consulta em conversa longa (pendência da M16.10). O v4 responde a ela por desenho, com a busca
  conduzida pelo sistema, mas isso só é confirmado com o modelo real.
