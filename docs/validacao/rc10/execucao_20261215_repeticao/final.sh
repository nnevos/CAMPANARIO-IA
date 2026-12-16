#!/bin/bash
# RC10 §16, etapa 6: confirmacao com o codigo final (corte no inicio da linha)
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
etapa final_hist_1512 .venv/Scripts/python viability/rc10_repro_laco.py --origem ../docs/validacao/m169_conversas_indep4_20261215_140554.jsonl --turno 5 --tentativas 16 --saida $OUT/final_hist_1512.jsonl
etapa final_rc10_b .venv/Scripts/python viability/rc10_bateria.py --grupos b --reps 1 --saida $OUT
etapa final_indep4_grupo .venv/Scripts/python viability/m169_bateria.py --conversas --conjunto indep4 --so indep4_biblioteca_grupo
echo "FINAL_FIM $(date -Iseconds)" >> $CK
