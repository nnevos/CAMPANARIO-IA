"""Experimento de viabilidade (reavaliacao estrutural, ARCHITECTURE_REVIEW.md).

Nao e o sistema novo: e o MENOR conjunto de codigo capaz de responder, com modelos reais, as perguntas que
decidem a arquitetura:
  1. quanto do resultado vem do MODELO e quanto do ARCABOUCO (mesmos casos, varios modelos);
  2. se um laco minimo de tool-calling nativo supera o Brain Lab atual (mesmo modelo, mesmos casos);
  3. se o sistema funciona como generalista (casos sem documento) e nao so como leitor de documentos.
Braços: bare (so o modelo), contexto (documentos inteiros no prompt), nucleo (laco minimo com ferramentas),
brainlab (CognitionBrain atual). Testes automatizados deste pacote validam a INFRAESTRUTURA, nunca a inteligencia.
"""
