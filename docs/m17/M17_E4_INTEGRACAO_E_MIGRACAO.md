# M17 E4 — Integração e migração

## Integração
- **Seleção do motor:**
  - `Settings.motor` (`v4` padrão, `v3` disponível);
  - `Campanario.send` delega ao `MotorV4`;
  - a variável `CAMPANARIO_MOTOR` sobrepõe a configuração (usada pelos testes antigos do v3).
- **API 18** (`web.py`, `js/main.js`):
  - `GET /api/documentos/{id}/estado`;
  - `PUT /api/documentos/{id}/metadados`;
  - `POST /api/planos/{id}/executar`;
  - `GET /api/v4/turnos/{msg_id}`;
  - `POST /api/v4/backup`;
  - `motor` em `/api/estado`.
- **Interface** (`chat.js`, `views.js`, `voz.js`, `app.css`):
  - cada fala é aberta por `turn_start`, que o motor v4 emite também em fala única e no modo neutro;
  - modo neutro: "Campanário · sistema · modo neutro", texto normal, sem voz;
  - linha de procedimento: estratégia, trechos buscados pelo sistema e conferência (revisada ou não);
  - aviso de números sem origem e de resposta documental sem citação;
  - aviso de lembranças propostas;
  - Configurações › Geral › Motor de conversa: motor, respondente padrão, falas de debate, lembranças, estudo e
    backup;
  - campo de mensagem liberado sem agentes, no v4; "todos silenciados" continua bloqueando.
- **Voz:** com o v4, uma fala única termina no `done`, porque o `turn_start` informa `de`. No v3 nada mudou.
- **Falhas reais encontradas e corrigidas na integração:**
  - o v4 não emitia `turn_start`, então em grupo e no modo neutro a interface descartaria a resposta;
  - a voz esperaria um `round_end` que nunca chega numa fala única;
  - `integridade` lançava exceção em arquivo corrompido, em vez de relatar.

## Migração (`v4/migracao.py`)
O v4 é **aditivo**:
- tabelas novas `v4_estado` e `v4_turnos`;
- nenhuma coluna removida ou reescrita;
- o v3 continua lendo tudo.

| Operação | Comportamento | Evidência |
|---|---|---|
| Backup automático | Na primeira abertura com o v4 (`backup_v4`), pasta `<dados>_backups/v4_<data>`. Cópia consistente pela API de backup do SQLite (funciona com WAL e com o app aberto). Manifesto com sha256, bytes, contagem por tabela e integridade. **Nunca sobrescreve.** | [D] |
| `verificar` | Confere hash e `integrity_check`. Arquivo corrompido vira falha relatada. | [D] |
| `ensaio` | Abre o v4 numa **cópia** temporária e compara as contagens de todas as tabelas antigas. Perda = 0 esperada. | [D] em dados de teste |
| `restaurar` | Só de backup verificado. A pasta atual vai para `_antes_da_restauracao_<data>`, preservada, e os arquivos que o backup não cobre voltam dela. | [D] |
| Reversão de motor | `motor = v3` nas Configurações | [D] |

Linha de comando: `python -m campanario_nucleo.v4.migracao backup|verificar|ensaio|restaurar`.

**Pendente:** ensaio sobre os dados reais da pessoa, que só existem no PC dela.

## Não migrado (mantido)
- Rotas antigas do produto:
  - `chat/` e gateway (celular);
  - `/api/v1/voice/*` e `/api/app/*` (voz e app).
- Interface `/classico`.

Continuam em uso e não têm substitutas ainda.
