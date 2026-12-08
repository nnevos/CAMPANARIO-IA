"""Consciencia temporal (sessao 15): relogio real, fuso configuravel, periodo do dia e intervalos legiveis.

Tudo vem do relogio do computador. O fuso e uma configuracao (`Settings.fuso`, nome IANA como America/Sao_Paulo);
vazio = fuso local do sistema. No Windows sem a base `tzdata` um nome IANA pode nao existir: entao usamos o fuso
local e avisamos (`fuso_info`), sem inventar deslocamento.
"""
from __future__ import annotations

import datetime as dt
import time

WEEKDAYS = ["segunda-feira", "terca-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sabado", "domingo"]
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def zona(nome: str | None):
    """tzinfo do nome IANA, ou None (= fuso local do sistema) se vazio ou indisponivel."""
    nome = (nome or "").strip()
    if not nome:
        return None
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(nome)
    except Exception:  # noqa: BLE001 - ZoneInfoNotFoundError, base tzdata ausente, nome invalido
        return None


def fuso_info(nome: str | None) -> dict:
    """Fuso efetivamente em uso, para a interface e o diagnostico."""
    z = zona(nome)
    agora_ = agora(nome)
    off = agora_.utcoffset() or dt.timedelta(0)
    h, m = divmod(int(off.total_seconds()) // 60, 60)
    return {"configurado": (nome or "").strip(), "valido": z is not None or not (nome or "").strip(),
            "em_uso": (nome or "").strip() if z is not None else "local do sistema",
            "utc": f"UTC{'+' if off >= dt.timedelta(0) else '-'}{abs(h):02d}:{abs(m):02d}"}


def agora(nome: str | None = None, ts: float | None = None) -> dt.datetime:
    z = zona(nome)
    t = time.time() if ts is None else ts
    return dt.datetime.fromtimestamp(t, z) if z else dt.datetime.fromtimestamp(t).astimezone()


def periodo(h: int) -> str:
    return "madrugada" if h < 5 else "manha" if h < 12 else "tarde" if h < 18 else "noite"


def data_txt(d: dt.datetime, hora: bool = True) -> str:
    s = f"{WEEKDAYS[d.weekday()]}, {d.day:02d}/{d.month:02d}/{d.year}"
    return s + (f" as {d.strftime('%H:%M')}" if hora else "")


def data_curta(ts: float | None, nome: str | None = None, hora: bool = True) -> str:
    if not ts:
        return ""
    d = agora(nome, ts)
    return d.strftime("%d/%m/%Y %H:%M" if hora else "%d/%m/%Y")


def intervalo(seg: float) -> str:
    """Duracao legivel ('ha 3 dias' sem o 'ha')."""
    seg = max(0, int(seg))
    if seg < 90:
        return "menos de 2 minutos"
    m = seg // 60
    if m < 60:
        return f"{m} minutos"
    h = m // 60
    if h < 36:
        return f"{h} hora{'s' if h > 1 else ''}"
    d = h // 24
    if d < 60:
        return f"{d} dias"
    return f"{d // 30} meses"


def janela_hoje(nome: str | None = None, ts: float | None = None) -> tuple[float, float]:
    """Inicio e fim (epoch) do dia de hoje no fuso configurado."""
    d = agora(nome, ts)
    ini = d.replace(hour=0, minute=0, second=0, microsecond=0)
    return ini.timestamp(), (ini + dt.timedelta(days=1)).timestamp()


def bloco(nome: str | None, ultima: float | None = None, ts: float | None = None) -> str:
    """Bloco do prompt: data, hora, dia da semana, periodo, fuso e tempo desde a ultima interacao da pessoa."""
    d = agora(nome, ts)
    info = fuso_info(nome)
    linhas = [f"Agora: {data_txt(d)} ({periodo(d.hour)}), fuso {info['em_uso']} ({info['utc']}). Use isto para "
              "'hoje', 'ontem', 'amanha' e para saudacoes; datas de memorias, tarefas e fontes vem marcadas."]
    if ultima:
        seg = d.timestamp() - ultima
        if seg > 3600:
            linhas.append(f"A ultima mensagem desta pessoa antes desta foi ha {intervalo(seg)} "
                          f"({data_txt(agora(nome, ultima))}). Voce nao fez nada enquanto ela esteve fora, a nao ser "
                          "o que estiver registrado como rotina ou tarefa executada.")
    return "\n".join(linhas)
