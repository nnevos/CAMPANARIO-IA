"""Normalizacao numerica segura (sessao 7), usada pelas ferramentas de tabela e oferecida ao codigo do modelo.

Erros reais (qwen3.5:9b, sessao 6): `h2 - h1` com valores '140' (str), `sum(costs)` com '45', '1,0' com virgula
decimal. O modelo gastava passos convertendo tipos. Aqui a conversao e generica (nada de dominio):
- `to_number("1.234,50") -> 1234.5`, `"1,0" -> 1.0`, `"R$ 350" -> 350.0`, `"12%" -> 12.0`, `"n/d" -> None`.
- `numeric_columns(df)`: converte so as colunas em que TODO valor nao vazio e um numero sem ambiguidade; as demais
  ficam como estao. O valor original continua no registro de evidencias (as citacoes usam o texto original).
"""
from __future__ import annotations

import math
import re

_STRICT = re.compile(r"^[+-]?(?:\d{1,3}(?:([.,])\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)$")
_LOOSE_PREFIX = re.compile(r"^(?:R\$|US\$|\$|€|£)\s*", re.I)
_LOOSE_SUFFIX = re.compile(r"\s*(?:%|[a-zA-Zµ°²³/]+\.?)$")
_AMBIGUOUS = re.compile(r"^[+-]?\d{1,3}[.,]\d{3}$")       # "1.234" / "1,234": milhar ou decimal?
MISSING = {"", "-", "—", "–", "n/d", "nd", "n/a", "na", "nan", "none", "null", "?", "s/d"}


def _parse(s: str) -> float | None:
    if not _STRICT.match(s):
        return None
    if "," in s and "." in s:                      # o ultimo separador e o decimal
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        th = "." if dec == "," else ","
        s = s.replace(th, "").replace(dec, ".")
    elif "," in s:
        s = s.replace(",", "") if re.match(r"^[+-]?\d{1,3}(,\d{3}){2,}$", s) else s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def to_number(value, default=None):
    """Converte um valor (str/int/float) em float. Aceita virgula decimal, separador de milhar, moeda no inicio e
    unidade/porcentagem no fim. Valor ausente ou nao numerico -> `default` (None). Um valor isolado ambiguo como
    "1.234" segue a convencao do Python (1.234); numeric_columns nao converte colunas com valores ambiguos."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(float(value)) else default
    s = str(value).strip().replace(" ", " ")
    if s.lower() in MISSING:
        return default
    s = _LOOSE_SUFFIX.sub("", _LOOSE_PREFIX.sub("", s)).replace(" ", "")
    v = _parse(s)
    return default if v is None else v


def numeric_columns(df):
    """Copia do DataFrame com colunas textuais convertidas em numero quando TODOS os valores nao vazios sao
    numeros estritos (sem unidade) e nao ambiguos. Colunas mistas ("1d8+2", "n/d" junto de numeros) ficam como
    texto: use to_number nelas e trate os ausentes explicitamente."""
    import pandas as pd

    out = df.copy()
    for col in out.columns:
        ser = out[col]
        if pd.api.types.is_numeric_dtype(ser):
            continue
        vals = [str(v).strip() for v in ser.tolist() if v is not None and str(v).strip() != ""
                and not (isinstance(v, float) and math.isnan(v))]
        if not vals or any(_AMBIGUOUS.match(v) for v in vals):
            continue
        parsed = [_parse(v.replace(" ", "")) for v in vals]
        if any(p is None for p in parsed):
            continue
        out[col] = [(_parse(str(v).strip().replace(" ", "")) if v is not None and str(v).strip() != "" else None)
                    for v in ser.tolist()]
        out[col] = pd.to_numeric(out[col])
        if not out[col].isna().any() and all(float(x).is_integer() for x in out[col]):
            out[col] = out[col].astype("int64")
    return out
