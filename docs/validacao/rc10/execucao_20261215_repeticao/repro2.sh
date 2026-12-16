#!/bin/bash
# RC10 §16, etapa 5: o detector so observa (nao corta) no historico de 15/12, para ler o texto inteiro depois do ponto
# de corte e decidir se era laco (falso positivo?). A geracao vai ate o teto de 4096 da conversa.
cd "$(dirname "$0")/../../../../brainlab"
OUT=../docs/validacao/rc10/execucao_20261215_repeticao
CK=$OUT/CHECKPOINTS.txt
etapa () {
  nome=$1; shift
  ini=$(date -Iseconds); t0=$(date +%s)
  echo "INICIO $nome $ini" > $OUT/$nome.log
  PYTHONIOENCODING=utf-8 "$@" >> $OUT/$nome.log 2>&1; cod=$?
  echo "FIM $nome $(date -Iseconds) codigo $cod" >> $OUT/$nome.log
  echo "$nome | $ini | $(( $(date +%s) - t0 )) s | codigo $cod | log $nome.log" >> $CK
}
etapa obs_hist_1512 .venv/Scripts/python viability/rc10_repro_laco.py --origem ../docs/validacao/m169_conversas_indep4_20261215_140554.jsonl --turno 5 --tentativas 16 --observar --saida $OUT/obs_hist_1512.jsonl
echo "OBS_FIM $(date -Iseconds)" >> $CK
