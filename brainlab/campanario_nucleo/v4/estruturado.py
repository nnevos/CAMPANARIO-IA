"""Chamadas auxiliares com saida estruturada.

O Ollama restringe a geracao a um JSON Schema (`format`). Servidores ou modelos que nao aceitam o parametro (ou
dubles de teste) recebem a mesma mensagem sem ele e o JSON e extraido do texto. Uma saida que nao vira JSON valido
devolve o `padrao` com `ok=False`: o motor sempre tem um caminho deterministico de recuperacao (nunca trava).
"""
from __future__ import annotations

import json
import time


def _extrai_json(texto: str):
    texto = (texto or "").strip()
    if not texto:
        return None
    try:
        return json.loads(texto)
    except ValueError:
        pass
    a, b = texto.find("{"), texto.rfind("}")       # cercas de codigo ou texto em volta
    if a >= 0 and b > a:
        try:
            return json.loads(texto[a:b + 1])
        except ValueError:
            return None
    return None


def _ajusta(valor, schema: dict):
    """Coerção minima ao esquema: tipos errados viram o vazio do tipo; enum fora da lista e descartado."""
    t = schema.get("type")
    if t == "object":
        valor = valor if isinstance(valor, dict) else {}
        props = schema.get("properties") or {}
        return {k: _ajusta(valor.get(k), sub) for k, sub in props.items()}
    if t == "array":
        itens = schema.get("items") or {}
        lista = valor if isinstance(valor, list) else []
        out = [_ajusta(v, itens) for v in lista]
        if "enum" in itens:
            out = [v for v in out if v in itens["enum"]]
        out = [v for v in out if v not in ("", None)]
        lim = schema.get("maxItems")
        return out[:lim] if lim else out
    if t == "string":
        v = valor if isinstance(valor, str) else ("" if valor is None else str(valor))
        if "enum" in schema and v not in schema["enum"]:
            return schema.get("default", "")
        return v.strip()
    if t == "boolean":
        if valor is None and "default" in schema:          # campo ausente: o padrao declarado no esquema
            return bool(schema["default"])
        return bool(valor) if isinstance(valor, bool) else str(valor).lower() in ("true", "sim", "1")
    if t == "integer":
        try:
            return int(valor)
        except (TypeError, ValueError):
            return None
    return valor


MAX_SAIDA = 4096      # teto de tokens de uma chamada estruturada (medido: sem teto, o 4b repetiu o JSON por 15 min)


def chamar(backend, sistema: str, usuario: str, schema: dict, cancel=None,
           ajuste: dict | None = None, max_saida: int | None = None) -> tuple[dict, dict]:
    """Devolve (dados ajustados ao esquema, info). info: ok, segundos, tokens_in, tokens_out, erro.
    `ajuste`: esquema da coercao, quando o enviado ao modelo e mais restrito (rc10: enum dos habitantes so na
    decodificacao; backend sem decodificacao restrita ainda pode devolver o nome, que quem chama valida)."""
    final = ajuste or schema
    msgs = [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}]
    t0 = time.monotonic()
    info = {"ok": False, "segundos": 0.0, "tokens_in": 0, "tokens_out": 0, "erro": ""}
    try:
        try:
            rep = backend.chat(msgs, cancel=cancel, formato=schema, max_saida=max_saida or MAX_SAIDA)
        except TypeError:                              # backend sem `max_saida`/`formato` (dubles, adaptadores antigos)
            try:
                rep = backend.chat(msgs, cancel=cancel, formato=schema)
            except TypeError:
                rep = backend.chat(msgs, cancel=cancel)
    except Exception as exc:  # noqa: BLE001 - quem chama decide o caminho de recuperacao
        info["erro"] = f"{type(exc).__name__}: {exc}"
        info["segundos"] = round(time.monotonic() - t0, 2)
        return _ajusta({}, final), info
    bruto = _extrai_json(getattr(rep, "content", "") or "")
    info.update(segundos=round(time.monotonic() - t0, 2), tokens_in=getattr(rep, "tokens_in", 0) or 0,
                tokens_out=getattr(rep, "tokens_out", 0) or 0)
    if getattr(rep, "done_reason", "") == "length":    # parou no teto: JSON incompleto ou repetitivo nao vale
        info["erro"] = "saida cortada pelo teto"
        return _ajusta({}, final), info
    if not isinstance(bruto, dict):
        info["erro"] = "saida nao estruturada"
        return _ajusta({}, final), info
    info["ok"] = True
    return _ajusta(bruto, final), info
