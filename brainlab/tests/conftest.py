"""Testes de INFRAESTRUTURA (deterministicos/simulados): nao dependem de modelos externos.

O caminho de PDF e fixado em pdfplumber: com o Docling instalado (Windows do usuario, sessao 5) os roteiros
simulados quebravam porque os metadados das tabelas mudavam com o extrator. A politica de OCR do Docling e
testada com um Docling simulado (test_session4.py). Testes com modelo real ficam em evals/ (nao no pytest).
"""
import os

os.environ.setdefault("BRAINLAB_PDF_ENGINE", "pdfplumber")
os.environ.setdefault("BRAINLAB_EMBED_MODEL", "off")   # nunca chamar um Ollama real nos testes
os.environ.setdefault("BRAINLAB_AUTO_CONTINUE", "0")  # roteiros simulados fixos; testada explicitamente
