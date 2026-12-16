"""Testes de INFRAESTRUTURA (deterministicos/simulados): nao dependem de modelos externos.

O caminho de PDF e fixado em pdfplumber: com o Docling instalado (Windows do usuario, sessao 5) os roteiros
simulados quebravam porque os metadados das tabelas mudavam com o extrator. A politica de OCR do Docling e
testada com um Docling simulado (test_session4.py). Testes com modelo real ficam em evals/ (nao no pytest).
"""
import os

os.environ.setdefault("BRAINLAB_PDF_ENGINE", "pdfplumber")
os.environ.setdefault("BRAINLAB_EMBED_MODEL", "off")   # nunca chamar um Ollama real nos testes
os.environ.setdefault("BRAINLAB_AUTO_CONTINUE", "0")  # roteiros simulados fixos; testada explicitamente
# M17: os roteiros simulados existentes descrevem o motor v3 (reversao). Os testes do v4 ligam motor="v4"
# explicitamente (brainlab/tests/test_m17_v4.py).
os.environ.setdefault("CAMPANARIO_MOTOR", "v3")
# Arquitetura hibrida: os roteiros existentes descrevem um modelo unico (gpt-oss:20b, 32k) sem roteamento. Os testes
# isolam-se do config.yaml do repositorio e fixam esse cenario; o roteamento e testado explicitamente
# (brainlab/tests/test_hibrido.py).
os.environ.setdefault("CAMPANARIO_CONFIG", os.path.join(os.path.dirname(__file__), "_sem_config.yaml"))
os.environ.setdefault("CAMPANARIO_MODEL", "gpt-oss:20b")
os.environ.setdefault("CAMPANARIO_NUM_CTX", "32768")
os.environ.setdefault("CAMPANARIO_ROTEAMENTO", "false")
os.environ.setdefault("CAMPANARIO_EMBED_MODEL", "auto")   # padrao anterior: sem Ollama nos testes, sem embeddings
os.environ.setdefault("CAMPANARIO_REINDEXAR_AUTO", "0")
os.environ.setdefault("CAMPANARIO_APRENDIZADO", "false")   # M16.11: os roteiros antigos nao esperam a chamada de captura
