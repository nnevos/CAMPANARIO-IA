#!/bin/bash
# Reexecucao apos o teto de saida das chamadas estruturadas (compactacao de 15 min): uma bateria por vez, checkpoint depois de cada uma.
cd "$(dirname "$0")/../../../../brainlab"
OUT=../docs/validacao/rc10/execucao_20261214_teto
CK=$OUT/CHECKPOINTS.txt
etapa () {
  nome=$1; shift
  ini=$(date -Iseconds); t0=$(date +%s)
  echo "INICIO $nome $ini" > $OUT/$nome.log
  PYTHONIOENCODING=utf-8 "$@" >> $OUT/$nome.log 2>&1; cod=$?
  echo "FIM $nome $(date -Iseconds) codigo $cod" >> $OUT/$nome.log
  echo "$nome | $ini | $(( $(date +%s) - t0 )) s | codigo $cod | log $nome.log" >> $CK
}
etapa rc10_b .venv/Scripts/python viability/rc10_bateria.py --grupos b --reps 3 --saida $OUT
for i in 1 2 3; do
  etapa indep4_grupo_$i .venv/Scripts/python viability/m169_bateria.py --conversas --conjunto indep4 --so indep4_biblioteca_grupo
done
etapa indep4_morgana .venv/Scripts/python viability/m169_bateria.py --conversas --conjunto indep4 --so indep4_biblioteca_morgana
echo "TUDO_FIM $(date -Iseconds)" >> $CK
