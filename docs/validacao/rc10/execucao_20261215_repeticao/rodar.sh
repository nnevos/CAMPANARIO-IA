#!/bin/bash
# RC10 §16: detector de repeticao + teto de 4096 na rota de conversa, com o qwen3.5:9b real.
# 1) reproducao: o indep4 grupo ate o t5 (onde o laco apareceu em 2 de 14 execucoes), 8 vezes;
# 2) confirmacao: as mesmas baterias da §14 (B x3, indep4 grupo x3 inteiro, indep4 morgana).
# Uma etapa por vez; checkpoint por etapa em CHECKPOINTS.txt; codigo congelado em codigo_sha.txt.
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
for i in 1 2 3 4 5 6 7 8; do
  etapa repro_t5_$i .venv/Scripts/python viability/m169_bateria.py --conversas --conjunto indep4 --so indep4_biblioteca_grupo --ate 5
done
etapa rc10_b .venv/Scripts/python viability/rc10_bateria.py --grupos b --reps 3 --saida $OUT
for i in 1 2 3; do
  etapa indep4_grupo_$i .venv/Scripts/python viability/m169_bateria.py --conversas --conjunto indep4 --so indep4_biblioteca_grupo
done
etapa indep4_morgana .venv/Scripts/python viability/m169_bateria.py --conversas --conjunto indep4 --so indep4_biblioteca_morgana
echo "TUDO_FIM $(date -Iseconds)" >> $CK
