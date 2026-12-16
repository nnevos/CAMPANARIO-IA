"""rc10 §16 — deteccao estrutural de laco de repeticao durante a geracao.

Medido (RC10 §15, 881 respostas reais): nenhuma resposta legitima passou de 2 490 tokens; as 3 acima de 9 900 eram
lacos ("**Livro:** *A Esfera da Antiga* — nao existe. / Espera, vou tentar algo mais simples:" centenas de vezes;
pares de plantas renumerados ate o item 93), com 23-34 frases distintas em 280-460. A penalidade de presenca do
modelo (1,5) so olha os ultimos 64 tokens; o periodo desses lacos e maior.

Como funciona (sem palavras-chave, sem conteudo): o texto ja emitido e cortado em UNIDADES (linhas e frases). Cada
unidade com conteudo suficiente (>= MIN_PALAVRAS palavras com letras) e normalizada: minusculas, sem acentos, sem
marcacao markdown, sem a numeracao do inicio da linha ("### 47.", "12)", "- "), sem pontuacao. Uma unidade e
REPETIDA quando ja apareceu igual ou quase igual (mesmas palavras em >= SIMILAR do conjunto) antes no texto. O laco e
declarado por um dos CRITERIOS (denso ou sustentado) sobre as ultimas unidades, com pelo menos 2 unidades de
origem diferentes e MIN_CHARS caracteres repetidos. Listas, tabelas e explicacoes legitimas
repetem a ESTRUTURA (rotulos curtos, colunas, termos), nao frases inteiras em sequencia: rotulos curtos e linhas de
tabela sem palavras suficientes nao contam.

Quem chama (agent._chat) interrompe o stream e guarda o texto ate o INICIO do laco (a primeira unidade repetida da
sequencia final), descartando so a parte repetida.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

MIN_PALAVRAS = 4          # unidades menores (rotulos, "---", celulas de tabela) nao contam
SIMILAR = 0.9             # Jaccard das palavras para "quase igual" (pequenas alteracoes)
# dois criterios (basta um), sempre sobre as ultimas unidades com conteudo:
#  denso: o laco copia o mesmo bloco (pares de plantas, "Livro: ... — nao existe"): >= 9 repetidas nas ultimas 12;
#  sustentado: o laco intercala frases de enchimento que variam ("Espera, eu estou confuso / travado / repetindo")
#  com as que se repetem: >= 14 repetidas nas ultimas 24.
CRITERIOS = ((12, 9), (24, 14))
MIN_ORIGENS = 2           # unidades de origem diferentes (um refrao isolado nao e laco)
MIN_CHARS = 300           # caracteres repetidos dentro da janela do criterio
FRACAO_INICIO = 0.6        # o laco comeca onde as repetidas passam a ser ao menos esta fracao do resto

# fim de unidade: quebra de linha ou pontuacao final; o ponto da numeracao ("5. ", "### 12. ") nao encerra a unidade,
# senao o corte deixava um "### 5." solto no fim do texto valido (visto com o 9b real, RC10 §16)
_FIM = re.compile(r"(?<=[.!?…])(?<!\d\.)\s+|\n+")
_PALAVRA = re.compile(r"\w+")


def normalizar(t: str) -> str:
    """Minusculas, sem acentos, sem simbolos (markdown, emoji, pontuacao) e sem o numero que abre a linha
    (renumeracao "### 47." / "12)" / "3."). Os demais numeros ficam: linhas de tabela com datas ou valores diferentes
    continuam diferentes."""
    t = unicodedata.normalize("NFKD", t.casefold())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    pal = [p for p in _PALAVRA.findall(t.replace("_", " "))]
    if pal and pal[0].isdigit():
        pal = pal[1:]
    return " ".join(pal)


@dataclass
class _Unidade:
    inicio: int            # posicao no texto
    texto: str
    palavras: frozenset
    norm: str
    repetida: bool = False
    origem: int = -1       # indice da unidade anterior igual/semelhante


@dataclass
class Laco:
    inicio: int            # caracteres validos antes do laco
    padrao: str            # unidade que mais se repetiu (como apareceu pela 1a vez)
    unidades_repetidas: int
    unidades_distintas: int


@dataclass
class Detector:
    """Alimentado com o texto acumulado; `verificar()` devolve um Laco quando o laco e declarado."""
    unidades: list = field(default_factory=list)
    _pos: int = 0          # ate onde o texto ja foi cortado em unidades completas
    _texto: str = ""
    _por_norm: dict = field(default_factory=dict)

    def alimentar(self, delta: str) -> Laco | None:
        self._texto += delta
        # so unidades COMPLETAS (com terminador depois); a ultima, em curso, espera
        resto = self._texto[self._pos:]
        partes = list(_FIM.finditer(resto))
        if not partes:
            return None
        fim_util = partes[-1].end()
        bloco = resto[:fim_util]
        base = self._pos
        ini = 0
        novo = False
        for m in _FIM.finditer(bloco):
            seg = bloco[ini:m.start()]
            if seg.strip():
                novo |= self._unidade(base + ini, seg)
            ini = m.end()
        self._pos = base + fim_util
        return self.verificar() if novo else None

    def _unidade(self, inicio: int, seg: str) -> bool:
        norm = normalizar(seg)
        pal = norm.split()
        if sum(any(c.isalpha() for c in p) for p in pal) < MIN_PALAVRAS:
            return False
        # numeros internos contam na comparacao: itens que so diferem pelo numero ("capitulo 3", "regiao 12") sao
        # progressao legitima, nao repeticao. So o numero que ABRE a linha (enumeracao) sai, em normalizar().
        u = _Unidade(inicio + (len(seg) - len(seg.lstrip())), seg.strip(), frozenset(pal), norm)
        if norm in self._por_norm:
            u.repetida, u.origem = True, self._por_norm[norm]
        else:
            for i in range(len(self.unidades) - 1, -1, -1):
                o = self.unidades[i]
                inter = len(u.palavras & o.palavras)
                if inter and inter / len(u.palavras | o.palavras) >= SIMILAR:
                    u.repetida, u.origem = True, (o.origem if o.repetida else i)
                    break
            self._por_norm[norm] = len(self.unidades)
        if u.repetida and u.origem < 0:
            u.origem = self._por_norm[norm]
        self.unidades.append(u)
        return True

    def verificar(self) -> Laco | None:
        disparou = False
        for janela, minimo in CRITERIOS:
            jan = self.unidades[-janela:]
            if len(jan) < janela:
                continue
            rep = [u for u in jan if u.repetida]
            if (len(rep) >= minimo and len({u.origem for u in rep}) >= MIN_ORIGENS
                    and sum(len(u.texto) for u in rep) >= MIN_CHARS):
                disparou = True
                break
        if not disparou:
            return None
        # inicio do laco: a unidade repetida mais antiga a partir da qual as repetidas ainda sao pelo menos metade do
        # resto do texto. O que vem antes (inclusive a 1a ocorrencia do que depois se repete) e mantido.
        primeira, rep = len(self.unidades) - 1, 0
        for p in range(len(self.unidades) - 1, -1, -1):
            rep += self.unidades[p].repetida
            if self.unidades[p].repetida and rep >= FRACAO_INICIO * (len(self.unidades) - p):
                primeira = p
        # a 1a repetida aponta para a origem: o laco comeca na ORIGEM se ela estiver dentro da sequencia repetitiva;
        # o texto antes da 1a repeticao e mantido (pode ser a resposta valida)
        contagem: dict = {}
        for u in self.unidades[primeira:]:
            if u.repetida:
                contagem[u.origem] = contagem.get(u.origem, 0) + 1
        mais = max(contagem, key=contagem.get)
        return Laco(inicio=self.unidades[primeira].inicio, padrao=self.unidades[mais].texto[:200],
                    unidades_repetidas=sum(contagem.values()),
                    unidades_distintas=len({u.norm for u in self.unidades}))
