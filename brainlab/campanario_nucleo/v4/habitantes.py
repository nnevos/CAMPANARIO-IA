"""Quem responde (M17): regra de configuracao + compreensao, sem coordenador por fala.

Metas da pessoa (M16.12): Morgana responde por padrao; outro habitante quando chamado; uma resposta por padrao;
varios so quando pedidos; debate so quando explicitamente pedido; funcionamento neutro sem habitantes.

Sinais, em ordem:
1. `para` explicito da interface (botao/selecao) e @mencao escrita pela pessoa (sintaxe estrutural, como os ids);
2. destinatarios da compreensao (o modelo resolve nomes e enderecamento), validados contra os integrantes reais;
3. continuidade (rc4): quem respondeu a mensagem anterior da pessoa, se continua ativo. Sem isso, uma pergunta
   seguinte sem chamado voltava ao padrao no meio do assunto (uso real: o Todd respondeu, a pergunta seguinte foi
   da Morgana "sem criterio");
4. respondente padrao configurado (Settings.respondente_padrao), se for integrante ativo;
5. o primeiro integrante ativo por iniciativa.
Debate: so com `debate` na compreensao, entre os chamados (ou todos os ativos) e com limite de falas.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_MENCAO = re.compile(r"@([\w-]+)", re.UNICODE)


@dataclass
class Selecao:
    falantes: list[str] = field(default_factory=list)   # slugs na ordem; vazio + neutro = o sistema responde
    neutro: bool = False
    debate: bool = False
    motivo: str = ""
    max_falas: int = 1

    def para_meta(self) -> dict:
        return {"falantes": self.falantes, "neutro": self.neutro, "debate": self.debate, "motivo": self.motivo}


def mencoes(texto: str, habitantes: list[dict]) -> list[str]:
    por_chave = {}
    for h in habitantes:
        por_chave[h["agente"].lower()] = h["agente"]
        por_chave[h["nome"].lower()] = h["agente"]
    out = []
    for m in _MENCAO.findall(texto or ""):
        s = por_chave.get(m.lower())
        if s and s not in out:
            out.append(s)
    return out


def selecionar(texto: str, ativos: list[dict], *, para: list[str] | None, destinatarios: list[str],
               debate: bool, padrao: str, debate_falas: int = 4, anterior: str | None = None) -> Selecao:
    if not ativos:
        return Selecao(neutro=True, motivo="nenhum habitante disponivel: o sistema responde sem persona")
    slugs = [h["agente"] for h in ativos]
    chamados = [s for s in (para or []) if s in slugs]
    motivo = "selecao da interface" if chamados else ""
    if not chamados:
        chamados = [s for s in mencoes(texto, ativos) if s in slugs]
        motivo = "@mencao" if chamados else ""
    if not chamados:
        chamados = [s for s in destinatarios if s in slugs]
        motivo = "chamado na mensagem (compreensao)" if chamados else ""
    # rc5: um unico chamado e "a vez dele", nao debate. Medido com o 4b: "todd, o que acha disso?" e "e voce, morgana?"
    # vinham com debate=true e os dois falavam. Coerencia entre campos da propria compreensao, sem ler o texto.
    if debate and len(chamados) != 1:
        grupo = chamados if len(chamados) >= 2 else slugs
        if len(grupo) >= 2:
            return Selecao(falantes=grupo, debate=True, motivo="debate pedido", max_falas=max(2, debate_falas))
    if chamados:
        return Selecao(falantes=chamados, motivo=motivo, max_falas=len(chamados))
    if anterior in slugs:
        return Selecao(falantes=[anterior], motivo="continua quem estava conversando")
    if padrao in slugs:
        return Selecao(falantes=[padrao], motivo="respondente padrao")
    primeiro = sorted(ativos, key=lambda h: -(h.get("iniciativa") or 0))[0]["agente"]
    return Selecao(falantes=[primeiro], motivo="maior iniciativa (padrao ausente)")
