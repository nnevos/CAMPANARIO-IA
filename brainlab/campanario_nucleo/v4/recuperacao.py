"""Recuperacao conduzida pelo sistema.

M16.12/M17-E0: nos registros reais, 26 de 33 erros (M16.9) vieram de turnos em que o modelo nao consultou nada,
embora a busca, quando chamada, achasse o trecho certo (16/16 itens de gabarito da m168 no top-4 so com o texto da
mensagem; ~80% dos fatos esperados da m169 no top-8, lexical). Aqui a busca deixa de depender da iniciativa do
modelo: o sistema busca com a pergunta autonoma + as consultas propostas, funde, junta trechos contiguos da mesma
secao e corta pelo orcamento. A pontuacao RRF e ordem, nao probabilidade de verdade: ela so ordena.

Sondagem: a fracao dos termos de conteudo da pergunta presentes no melhor trecho lexical. E sobreposicao de termos
(como o BM25), nao uma lista de palavras: serve de rede de seguranca quando a compreensao nao pediu documentos mas a
biblioteca claramente tem o assunto.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..agent import est_tokens
from ..conhecimento.store import Hit, KnowledgeStore, _terms, fold

SONDAGEM_MINIMA = 0.3        # fracao de termos da pergunta no melhor trecho (>= 2 termos). M17-E0: dev+val m168
                             # documentais 20/25 >= 0.3; conversa geral 0/15 (max 0.25). Lexical, sem embeddings.
# rc3: para mudar uma compreensao VALIDA de conversa pura, alem da fracao exige-se esse numero de termos em comum
# com o melhor trecho. Numa biblioteca com romances (dialogos), "tudo bem com voce?" tem fracao 1.00 com 3 termos e
# "Ola! Como vai?" 0.50 com 1; pergunta documental concreta tem bem mais termos. Estrutural, sem lista de palavras.
SONDAGEM_TERMOS_CONVERSA = 4
SONDAGEM_FALHA = 0.2         # compreensao falhou: buscar e o padrao (documentais 25/25; conversa geral 3/15)


@dataclass
class Evidencia:
    hits: list[Hit] = field(default_factory=list)
    consultas: list[str] = field(default_factory=list)
    descartados: int = 0            # trechos achados que nao couberam no orcamento
    tokens: int = 0
    sondagem: float = 0.0

    @property
    def ids(self) -> list[str]:
        return [h.chunk_id for h in self.hits]

    def vazia(self) -> bool:
        return not self.hits

    def para_meta(self) -> dict:
        return {"ids": self.ids, "consultas": self.consultas, "descartados": self.descartados,
                "tokens": self.tokens, "sondagem": round(self.sondagem, 2)}


class Recuperador:
    def __init__(self, store: KnowledgeStore):
        self.store = store

    def sondagem(self, texto: str, doc_ids: list[int] | None = None) -> float:
        return self.sondagem_termos(texto, doc_ids)[0]

    def sondagem_termos(self, texto: str, doc_ids: list[int] | None = None) -> tuple[float, int]:
        """(fracao dos termos da pergunta no melhor trecho, quantos termos em comum)."""
        termos = set(_terms(texto))
        if len(termos) < 2:
            return 0.0, 0
        melhores = []
        for d in (doc_ids or [None]):
            melhores += self.store._bm25(texto, 1, d)
        if not melhores:
            return 0.0, 0
        alvo = set(_terms(fold(" ".join(h.text + " " + (h.section or "") for h in melhores))))
        comuns = len(termos & alvo)
        return comuns / len(termos), comuns

    def buscar(self, consultas: list[str], doc_ids: list[int] | None = None, k: int = 6,
               orcamento_tokens: int = 5000) -> Evidencia:
        consultas = [c for c in dict.fromkeys(" ".join(c.split()) for c in consultas) if c]
        ev = Evidencia(consultas=consultas)
        if not consultas:
            return ev
        fundidos: dict[str, list] = {}
        for c in consultas:                                   # RRF entre consultas (cada uma ja e hibrida)
            for d in (doc_ids or [None]):
                for rank, h in enumerate(self.store.search(c, k=k, doc_id=d)):
                    atual = fundidos.get(h.chunk_id)
                    s = 1.0 / (60 + rank)
                    fundidos[h.chunk_id] = [(atual[0] if atual else 0.0) + s, h]
        ordem = [h for _, h in sorted(fundidos.values(), key=lambda x: -x[0])]
        # secoes com dois ou mais trechos achados: completa com os vizinhos da mesma secao (leitura contigua)
        por_secao: dict[tuple, int] = {}
        for h in ordem:
            por_secao[(h.doc, h.section)] = por_secao.get((h.doc, h.section), 0) + 1
        final, vistos = [], set()

        def poe(h: Hit) -> bool:
            if h.chunk_id in vistos:
                return True
            custo = est_tokens(h.text) + 30
            if ev.tokens + custo > orcamento_tokens:
                ev.descartados += 1
                return False
            vistos.add(h.chunk_id)
            final.append(h)
            ev.tokens += custo
            return True

        for h in ordem:
            if not poe(h):
                continue
            if h.section and por_secao.get((h.doc, h.section), 0) >= 2:
                for v in self.store.neighbors(h.chunk_id, 1, 1):
                    if v.section == h.section and v.chunk_id not in fundidos:
                        poe(v)
        ev.hits = final
        return ev
