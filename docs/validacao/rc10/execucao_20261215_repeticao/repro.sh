#!/bin/bash
# RC10 §16, etapa 2: reproducao dirigida — historico gravado das duas execucoes do indep4 que entraram em laco no t5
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
etapa repro_hist_1412 .venv/Scripts/python viability/rc10_repro_laco.py --origem ../docs/validacao/m169_conversas_indep4_20261214_160649.jsonl --turno 5 --tentativas 12 --saida $OUT/repro_hist_1412.jsonl
etapa repro_hist_1512 .venv/Scripts/python viability/rc10_repro_laco.py --origem ../docs/validacao/m169_conversas_indep4_20261215_140554.jsonl --turno 5 --tentativas 12 --saida $OUT/repro_hist_1512.jsonl
echo "REPRO_FIM $(date -Iseconds)" >> $CK
# etapa 3 (A/B do b_historico_x_regra da rep1, onde a Morgana afirmou "regra da escola"): com e sem o teto de saida
B=$OUT/bateria_b_20261215_152106.jsonl
etapa ab_bhist_com_teto .venv/Scripts/python viability/rc10_repro_laco.py --origem $B --rep 1 --id b_historico_x_regra --tentativas 6 --saida $OUT/ab_bhist_com_teto.jsonl
etapa ab_bhist_sem_teto .venv/Scripts/python viability/rc10_repro_laco.py --origem $B --rep 1 --id b_historico_x_regra --tentativas 6 --sem-teto --saida $OUT/ab_bhist_sem_teto.jsonl
echo "AB_FIM $(date -Iseconds)" >> $CK
# etapa 4: mecanismo com o modelo real (repeticao pedida; numeros por extenso ate o teto)
etapa limite_real .venv/Scripts/python viability/rc10_limite_real.py --saida $OUT/limite_real.jsonl
echo "LIMITE_FIM $(date -Iseconds)" >> $CK
