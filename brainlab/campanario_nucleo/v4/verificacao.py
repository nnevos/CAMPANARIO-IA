"""Verificacao deterministica da resposta (M17).

Reaproveita as conferencias de proveniencia do laco (citacao sem leitura, citacao que nao sustenta a frase, aspas
palavra por palavra) e acrescenta o que faltava:
- numeros sem origem: numero da resposta que nao aparece na evidencia, nas saidas das ferramentas nem nas mensagens
  da pessoa (calculo feito no sandbox conta como origem, porque a saida da ferramenta e registrada);
- resposta documental sem nenhuma citacao, havendo evidencia;
- evidencia vazia numa pergunta documental (o contexto diz "nao encontrado"; aqui fica registrado).

Ids reconhecidos sao so os que o proprio sistema gera ([dN:cM]); nenhum padrao de conteudo e usado para decidir.
Uma segunda resposta do mesmo modelo nao e prova: a correcao unica e conferida de novo pelas mesmas regras.
"""
from __future__ import annotations

import re

from ..agent import citacoes_sem_leitura, citacoes_sem_sustentacao

_ID = re.compile(r"\bd\d+:c\d+\b")
_NUMERO = re.compile(r"(?<![\w:])\d[\d.,]*\d|(?<![\w:])\d(?![\w:])")


def _digitos(n: str) -> str:
    return re.sub(r"\D", "", n)


def numeros(texto: str) -> list[str]:
    """Numeros relevantes (dois digitos ou mais; ids do sistema e anos de citacao ficam de fora pela forma)."""
    limpo = _ID.sub(" ", texto or "")
    limpo = re.sub(r"\[m\d+\]", " ", limpo)
    return [n for n in _NUMERO.findall(limpo) if len(_digitos(n)) >= 2]


def numeros_sem_origem(resposta: str, fontes: str) -> list[str]:
    base = {_digitos(n) for n in _NUMERO.findall(_ID.sub(" ", fontes or ""))}
    base |= {_digitos(n).lstrip("0") for n in _NUMERO.findall(fontes or "")}
    fora = []
    for n in numeros(resposta):
        d = _digitos(n)
        if d not in base and d.lstrip("0") not in base and n not in fora:
            fora.append(n)
    return fora


def verificar(resposta: str, *, seen: set, texto_de, evidencia_ids: list[str], fontes_texto: str,
              conversa: str, documental: bool) -> dict:
    citados = sorted(set(_ID.findall(resposta or "")))
    sem_leitura = citacoes_sem_leitura(resposta, seen)
    sem_apoio = [x for x in citacoes_sem_sustentacao(resposta, texto_de, seen, conversa)
                 if not set(x["ids"]) & set(sem_leitura)]
    sem_origem = numeros_sem_origem(resposta, fontes_texto + "\n" + conversa)
    problemas = []
    if sem_leitura:
        problemas.append({"tipo": "citacao_sem_leitura", "ids": sem_leitura})
    if sem_apoio:
        problemas.append({"tipo": "sem_sustentacao", "itens": sem_apoio})
    if sem_origem:
        problemas.append({"tipo": "numero_sem_origem", "numeros": sem_origem})
    if documental and evidencia_ids and not citados and (resposta or "").strip():
        problemas.append({"tipo": "documental_sem_citacao"})
    if documental and not evidencia_ids:
        problemas.append({"tipo": "evidencia_vazia"})
    return {"citados": citados, "problemas": problemas,
            "status": "ok" if not problemas else "avisos"}


def corrigiveis(v: dict, consultou: bool = True) -> list[dict]:
    """O que justifica a unica volta de correcao do motor (evidencia vazia nao: nao ha o que reler).
    rc4: numero sem origem so pede correcao quando a resposta dependia de consulta (documentos, dados, atualidade
    ou ferramentas usadas). Em conversa o modelo usa o proprio conhecimento (Principio 4): o numero continua
    registrado na verificacao, mas nao forca uma reescrita."""
    tipos = ("numero_sem_origem", "documental_sem_citacao", "sem_sustentacao") if consultou else \
        ("documental_sem_citacao", "sem_sustentacao")
    return [p for p in v["problemas"] if p["tipo"] in tipos]


def mensagem_de_correcao(probs: list[dict]) -> str:
    """Retorno concreto da conferencia (o que falhou e onde), nao uma instrucao generica de 'nao alucinar'."""
    linhas = ["(conferencia do sistema sobre a resposta acima, antes de ela ser entregue)"]
    for p in probs:
        if p["tipo"] == "numero_sem_origem":
            linhas.append("- Numeros que nao aparecem na evidencia, nas saidas das ferramentas nem nas mensagens da "
                          f"pessoa: {', '.join(p['numeros'][:12])}. Se vieram de um calculo, faca o calculo com "
                          "executar_codigo; se nao tem origem, retire-os.")
        elif p["tipo"] == "documental_sem_citacao":
            linhas.append("- A resposta trata do conteudo dos documentos, mas nao indica de qual trecho veio cada "
                          "afirmacao. Cite [dN:cM] dos trechos da evidencia que sustentam cada uma.")
        elif p["tipo"] == "sem_sustentacao":
            for it in p["itens"][:6]:
                linhas.append(f"- A frase «{it.get('afirmacao', '')[:200]}» cita {', '.join(it.get('ids', []))}, mas "
                              "esse trecho nao contem o que ela afirma." +
                              (f" O trecho {', '.join(it['sugestao'])} parece conter." if it.get("sugestao") else ""))
    linhas.append("Reescreva a resposta inteira corrigindo so esses pontos; o que estiver certo continua igual. "
                  "Se a evidencia nao basta, diga isso claramente. A pessoa so vera a versao nova e nao ve esta "
                  "conferencia: escreva a resposta como se fosse a primeira, sem notas de correcao.")
    return "\n".join(linhas)
