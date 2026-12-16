"""Cerebro Executor (M17): executor central com sete capacidades (arquivos, codigo, computador, web, dados, tarefas,
midia), autorizacao por nivel e tarefas persistentes. Ver nucleo.py."""
from .autorizacao import PrecisaAprovacao  # noqa: F401
from .nucleo import Executor  # noqa: F401
from .registro import NIVEIS, REGISTRO, Falha  # noqa: F401
