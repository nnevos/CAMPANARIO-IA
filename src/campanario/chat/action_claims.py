"""R3.16 — afirmações de ação executada que nenhuma ferramenta do turno sustenta.

Detector determinístico (sem LLM). Só sinaliza: "calculei", "consultei o documento",
"salvei", "pesquisei na web", "executei"... em primeira pessoa e no passado. Se o turno
NÃO executou ferramenta/cérebro/busca, a frase descreve uma ação que não aconteceu.
"""
from __future__ import annotations

import re
import unicodedata

_CLAIM = re.compile(
    r'\b(?:eu\s+)?(?:acabei\s+de\s+)?(?:'
    r'calcul(?:ei|amos)|execut(?:ei|amos)|rod(?:ei|amos)\s+(?:a\s+|o\s+)?(?:an[aá]lise|consulta|script|c[oó]digo)|'
    r'consult(?:ei|amos)|pesquis(?:ei|amos)|busqu(?:ei|emos)|verific(?:ei|amos)|conferi|li\s+(?:o|a|os|as)\s+(?:arquivo|documento|livro|planilha|pdf)|'
    r'analis(?:ei|amos)\s+(?:o|a|os|as)\s+(?:arquivo|documento|livro|planilha|dados|tabela)|'
    r'salv(?:ei|amos)|criei\s+(?:o|a)\s+(?:arquivo|nota|tarefa|lembrete)|apaguei|exclu[ií]|enviei|agendei|abri\s+(?:o|a)\s+(?:arquivo|documento)'
    r')\b', re.I)


def _fold(text: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c))


def find_action_claims(text: str) -> list[str]:
    folded = _fold(text)
    out = []
    for match in _CLAIM.finditer(folded):
        start = max(0, match.start() - 20)
        out.append(folded[start:match.end() + 40].strip())
    return out[:5]


def unverified_claims(text: str, *, tool_executed: bool) -> list[str]:
    """Afirmações de ação quando o turno não executou nenhuma ferramenta."""
    return [] if tool_executed else find_action_claims(text)
