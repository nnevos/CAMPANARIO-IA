"""Configuracao comum dos testes do produto: o nucleo usa uma pasta temporaria (nunca os dados reais do usuario)
e nao inicia tarefas de segundo plano (titulos automaticos), para que os testes sejam deterministicos."""
import os
import tempfile

os.environ.setdefault("CAMPANARIO_NUCLEO_DADOS", tempfile.mkdtemp(prefix="campanario_nucleo_testes_"))
os.environ.setdefault("CAMPANARIO_NUCLEO_SEGUNDO_PLANO", "0")
# M17: os roteiros simulados existentes descrevem o motor v3 (reversao). Os testes do v4 ligam motor="v4"
# explicitamente (brainlab/tests/test_m17_v4.py).
os.environ.setdefault("CAMPANARIO_MOTOR", "v3")
# celular: os testes antigos do companion exercitam o pipeline legado; test_celular_nucleo liga o nucleo explicitamente
os.environ.setdefault("CAMPANARIO_CELULAR_NUCLEO", "0")
