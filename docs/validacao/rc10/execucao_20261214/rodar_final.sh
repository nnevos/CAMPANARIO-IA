#!/bin/bash
# Execucao final do RC10: uma bateria por vez, checkpoint (linha no CHECKPOINTS_FINAL.txt) depois de cada uma.
cd "$(dirname "$0")/../../../../brainlab"
OUT=../docs/validacao/rc10/execucao_20261214
CK=$OUT/CHECKPOINTS_FINAL.txt
etapa () {  # nome, comando...
  nome=$1; shift
  ini=$(date -Iseconds); t0=$(date +%s)
  echo "INICIO $nome $ini" > $OUT/final_$nome.log
  PYTHONIOENCODING=utf-8 "$@" >> $OUT/final_$nome.log 2>&1; cod=$?
  echo "FIM $nome $(date -Iseconds) codigo $cod" >> $OUT/final_$nome.log
  echo "$nome | $ini | $(( $(date +%s) - t0 )) s | codigo $cod | log final_$nome.log" >> $CK
}
etapa rc10 .venv/Scripts/python viability/rc10_bateria.py --grupos a,d,b,c --reps 3 --saida $OUT
etapa rc9_g1_g4_g3b .venv/Scripts/python viability/rc9_bateria.py --grupos g1,g2,g3,g4,g3b --reps 1 --saida $OUT
etapa indep4_grupo .venv/Scripts/python viability/m169_bateria.py --conversas --conjunto indep4 --so indep4_biblioteca_grupo
etapa indep4_morgana .venv/Scripts/python viability/m169_bateria.py --conversas --conjunto indep4 --so indep4_biblioteca_morgana
etapa m168_C .venv/Scripts/python viability/m17_laboratorio.py --experimento C
etapa rc8_g2_g3 .venv/Scripts/python viability/rc8_bateria.py --grupos g2,g3 --reps 1 --saida $OUT
etapa replay_pec26 .venv/Scripts/python viability/rc8_bateria.py --grupos replay --reps 1 --saida $OUT
echo "TUDO_FIM $(date -Iseconds)" >> $CK
