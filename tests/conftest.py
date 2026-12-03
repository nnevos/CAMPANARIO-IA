"""Configuracao comum dos testes do produto: o nucleo usa uma pasta temporaria (nunca os dados reais do usuario)
e nao inicia tarefas de segundo plano (titulos automaticos), para que os testes sejam deterministicos."""
import os
import tempfile

os.environ.setdefault("CAMPANARIO_NUCLEO_DADOS", tempfile.mkdtemp(prefix="campanario_nucleo_testes_"))
os.environ.setdefault("CAMPANARIO_NUCLEO_SEGUNDO_PLANO", "0")
