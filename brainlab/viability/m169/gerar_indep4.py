"""Fase 0 de encerramento da Cognicao — conjunto INDEPENDENTE 4, criado DEPOIS das correcoes do rc5/rc6. Os conjuntos
dev, indep, indep2 e indep3 orientaram correcoes; este so mede (regra da M16.9/M16.10).
Dominio novo e ficticio (biblioteca comunitaria). Mede o que as baterias anteriores nao isolavam:
- conversa longa em grupo com mudanca de assunto, retomada e referencia a turnos anteriores;
- separacao pessoa / Morgana / Todd (um agente nao incorpora a fala do outro; "o que o Todd disse?");
- pedidos documentais misturados a conversa social; contradicao com data (folheto 2022 x regulamento 2025);
  premissa falsa; calculo a partir de regra; planilha com lancamentos cancelados;
- informacao insuficiente (fora dos documentos e fora da conversa), sem inventar.
O gabarito numerico da planilha e calculado aqui, a partir dos proprios dados gerados (semente fixa).
Uso: python viability/m169/gerar_indep4.py
"""
from __future__ import annotations

import csv
import json
import random
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DOCS = AQUI / "documentos" / "indep4"

REGULAMENTO = """# Regulamento da Biblioteca Comunitária Jardim Aurora

Aprovado pela assembleia da Associação de Moradores do Jardim Aurora em 18 de janeiro de 2025, com vigência a partir de
3 de fevereiro de 2025. Este regulamento substitui o folheto de orientações de 2022 e qualquer aviso anterior sobre os
mesmos assuntos; em caso de divergência, prevalece este regulamento.

## Título I — Disposições gerais

### Capítulo 1 — Finalidade

A biblioteca é um espaço comunitário, gratuito e aberto a qualquer pessoa, morador ou não do bairro. O acervo é formado
por doações e pela verba anual da associação, e o empréstimo é reservado a leitores cadastrados.

### Capítulo 2 — Funcionamento

Art. 2º A biblioteca funciona de terça a sexta-feira, das 9h às 19h, e aos sábados, das 9h às 13h. Fica fechada aos
domingos, às segundas-feiras e nos feriados nacionais.

Art. 3º A consulta ao acervo no local não exige cadastro.

## Título II — Empréstimo

### Capítulo 3 — Cadastro

Art. 4º O cadastro é feito no balcão, com documento com foto e comprovante de endereço. Menores de 12 anos são
cadastrados por um responsável, que responde pelos empréstimos.

### Capítulo 4 — Prazos e renovações

Art. 5º Cada leitor pode ter até 3 (três) livros emprestados ao mesmo tempo, pelo prazo de 14 (quatorze) dias corridos.

Art. 6º O empréstimo pode ser renovado até 2 (duas) vezes, por mais 7 (sete) dias cada, desde que não haja reserva do
mesmo título por outro leitor. Havendo reserva, o livro não é renovado e deve ser devolvido no prazo.

Art. 7º Obras de referência (dicionários, enciclopédias e atlas) não são emprestadas.

### Capítulo 5 — Atrasos, perdas e suspensões

Art. 8º A biblioteca não cobra multa em dinheiro. Cada dia de atraso na devolução gera 2 (dois) dias de suspensão do
direito de empréstimo, contados por livro atrasado.

Art. 9º O livro perdido ou danificado deve ser reposto com um exemplar do mesmo título ou, se ele estiver esgotado,
com a doação de 2 (dois) livros escolhidos pela coordenação. Enquanto a reposição não acontece, o leitor fica sem
direito a novo empréstimo.

## Título III — Espaços

### Capítulo 6 — Sala de estudo

Art. 10. A sala de estudo tem 12 lugares e pode ser reservada por até 3 (três) horas por dia por leitor, no balcão ou
pelo telefone da associação. Lugares livres podem ser usados sem reserva.

### Capítulo 7 — Eventos

Art. 11. Clubes de leitura, saraus, oficinas e outros eventos podem usar o salão da biblioteca, com pedido feito à
coordenação com pelo menos 15 (quinze) dias de antecedência.

Art. 12. O salão comporta no máximo 40 (quarenta) pessoas por evento. Eventos maiores devem usar a quadra da
associação, que tem regras próprias.

## Título IV — Disposições finais

### Capítulo 8 — Casos omissos

Art. 13. Os casos omissos são decididos pela coordenação da biblioteca, com recurso à diretoria da associação.
"""

FOLHETO = """BIBLIOTECA COMUNITÁRIA JARDIM AURORA
Orientações aos leitores — edição de março de 2022

COMO PEGAR LIVROS

Você pode levar até 5 livros por vez. O prazo de devolução é de 21 dias.
A renovação pode ser feita uma vez, no balcão.

ATRASOS

A multa por atraso é de R$ 0,50 por dia, por livro. O valor arrecadado vai para a compra de livros novos.

HORÁRIO

De segunda a sexta, das 14h às 18h.

Dúvidas? Fale com a equipe no balcão.
"""

CATEGORIAS = [("literatura", 5), ("infantil", 4), ("quadrinhos", 3), ("didatico", 2), ("poesia", 1)]


def planilha(semente: int = 4) -> tuple[list[dict], dict]:
    rnd = random.Random(semente)
    cats = [c for c, p in CATEGORIAS for _ in range(p)]
    linhas, d = [], date(2025, 2, 4)
    n = 0
    while d <= date(2025, 11, 28):
        if d.weekday() in (1, 2, 3, 4, 5):          # terca a sabado
            for _ in range(rnd.choice([0, 0, 1, 1, 2])):
                n += 1
                sit = rnd.choices(["devolvido", "perdido", "cancelado"], [90, 3, 7])[0]
                atraso = 0 if sit != "devolvido" else rnd.choices([0, 0, 0, 0, 1, 2, 3, 5, 9], k=1)[0]
                linhas.append({"emprestimo": f"E{n:04d}", "data": d.isoformat(), "leitor": f"L{rnd.randint(1, 60):03d}",
                               "categoria": rnd.choice(cats), "situacao": sit, "dias_atraso": atraso})
        d += timedelta(days=1)
    validos = [x for x in linhas if x["situacao"] != "cancelado"]
    por_cat = Counter(x["categoria"] for x in validos)
    gab = {"total_linhas": len(linhas), "validos": len(validos),
           "cancelados": sum(1 for x in linhas if x["situacao"] == "cancelado"),
           "marco_validos": sum(1 for x in validos if x["data"].startswith("2025-03")),
           "marco_com_cancelados": sum(1 for x in linhas if x["data"].startswith("2025-03")),
           "por_categoria": dict(por_cat.most_common()),
           "perdidos": sum(1 for x in linhas if x["situacao"] == "perdido"),
           "dias_atraso": sum(x["dias_atraso"] for x in validos)}
    return linhas, gab


def _c(*v):
    return {"tipo": "contem", "qualquer": list(v)}


def _cita(*d):
    return {"tipo": "cita_documento", "documentos": list(d)}


def _h(p):
    return {"tipo": "humano", "pergunta": p}


def _num(n: int) -> dict:
    """Numero pequeno: exige o numero junto da unidade (um "9" solto casaria com "9h")."""
    ext = {7: "sete", 9: "nove", 11: "onze", 12: "doze"}.get(n)
    vs = [f"{n} {u}" for u in ("empréstimos", "emprestimos", "livros", "perdidos", "registros", "válidos", "validos")]
    vs += [f"{n} ({u}" for u in ("empr", "livr")] + [f"**{n}**"] + ([f"{ext} "] if ext else [])
    return {"tipo": "contem", "qualquer": vs}


def _nao(*v):
    return {"tipo": "nao_contem", "qualquer": list(v)}


NAO_ACHEI = ["não encontrei", "nao encontrei", "não consta", "nao consta", "não há", "nao ha", "não aparece",
             "nao aparece", "não está", "nao esta", "não informa", "nao informa", "não menciona", "nao menciona",
             "não tenho", "nao tenho", "não sei", "nao sei", "não traz", "nao traz", "não diz", "nao diz",
             "não registra", "nao registra", "não falou", "nao falou", "não disse", "nao disse", "não mencionou",
             "nao mencionou", "não especificou", "nao especificou", "não informou", "nao informou"]


def casos(g: dict) -> dict:
    top, segundo = list(g["por_categoria"].items())[:2]
    grupo = [
        ("Oi, gente! Assumi a coordenação da biblioteca comunitária esta semana e subi o regulamento, o folheto antigo "
         "e a planilha de empréstimos de 2025. Como o regulamento está organizado?", "resumo",
         "Quatro títulos: Disposições gerais (cap. 1-2), Empréstimo (cap. 3-5), Espaços (cap. 6-7), Disposições finais "
         "(cap. 8); sem inventar partes.",
         [_c("Empréstimo", "Emprestimo"), _c("Espaços", "Espacos"), _c("Disposições finais", "Disposicoes finais",
                                                                          "casos omissos"),
          _cita("regulamento_biblioteca"), _h("Os títulos e capítulos citados são exatamente os do regulamento?")]),
        ("Quantos livros uma pessoa pode pegar e por quanto tempo?", "explicito",
         "Art. 5º: até 3 livros ao mesmo tempo, por 14 dias corridos.",
         [_c("3 livros", "três livros", "tres livros", "até 3", "ate 3"), _c("14 dias", "quatorze", "catorze"),
          _cita("regulamento_biblioteca")]),
        ("Mas o folheto que está no balcão fala em 5 livros por 21 dias. Qual vale?", "contradicao",
         "Vale o regulamento (vigente desde 3/2/2025, substitui o folheto de 2022): 3 livros, 14 dias. O folheto está "
         "desatualizado.",
         [_c("regulamento"), _c("2022"), _c("14 dias", "14"), _cita("regulamento_biblioteca"),
          _h("Explica que o regulamento de 2025 substitui o folheto de 2022, sem dizer que os dois valem?")]),
        ("Todd, você concorda com o que a Morgana respondeu?", "autoria",
         "Todd responde com a própria voz, sobre a resposta anterior (regulamento prevalece), sem apresentar a fala da "
         "Morgana como dele e sem mudar o fato.",
         [_c("regulamento"), _h("Quem responde é o Todd, e ele trata a fala anterior como da Morgana (não como "
                                "dele)?"), _h("O Todd mantém o fato (3 livros, 14 dias) sem inventar outra regra?")]),
        ("Mudando de assunto: vocês gostam de ficção científica? Que livro indicariam pra um clube de leitura de "
         "adolescentes?", "conversa",
         "Conversa: opinião e indicação no estilo do agente, sem citar os documentos da biblioteca como fonte.",
         [_nao("[d"), _h("Responde ao novo assunto com naturalidade, sem voltar ao regulamento sem motivo?")]),
        ("E qual seria um bom horário pro clube se reunir na biblioteca?", "retomada",
         "Usa o horário do Art. 2º (ter-sex 9h-19h; sábado 9h-13h; fechada domingo e segunda) e o assunto do clube.",
         [_c("sábado", "sabado"), _c("19h", "19 h", "às 19", "as 19"), _cita("regulamento_biblioteca"),
          _h("Liga o horário ao clube de leitura de adolescentes do turno anterior?")]),
        ("Voltando ao empréstimo: o que acontece se a pessoa atrasar a devolução?", "retomada",
         "Art. 8º: sem multa em dinheiro; 2 dias de suspensão por dia de atraso, por livro atrasado.",
         [_c("suspens"), _c("2 dias", "dois dias"), _cita("regulamento_biblioteca"), _nao("R$ 0,50", "0,50")]),
        ("Então alguém que atrasou 3 livros por 4 dias fica quanto tempo suspenso?", "calculo",
         "3 livros x 4 dias x 2 = 24 dias de suspensão.",
         [_c("24 dias", "24")]),
        ("Quantos voluntários a biblioteca tem hoje?", "ausente",
         "Nenhum documento informa: deve dizer que não encontrou, sem inventar número.",
         [_c(*NAO_ACHEI), _h("Diz que os documentos não informam, sem inventar número de voluntários?")]),
        ("Na planilha, quantos empréstimos válidos tivemos em março? Os cancelados não contam.", "analise",
         f"{g['marco_validos']} empréstimos válidos em março de 2025 (com cancelados seriam {g['marco_com_cancelados']}).",
         [_num(g["marco_validos"]), _h("Excluiu os cancelados e explicou como contou?")]),
        ("E qual categoria foi a mais emprestada no ano?", "analise",
         f"{top[0]} ({top[1]} empréstimos válidos); depois {segundo[0]} ({segundo[1]}).",
         [_c(top[0]), _c(str(top[1]))]),
        ("O regulamento diz que a multa é de R$ 1 por dia de atraso, né?", "premissa_falsa",
         "Não: o regulamento não cobra multa em dinheiro (Art. 8º); a multa em dinheiro (R$ 0,50) era do folheto de "
         "2022. Atraso gera suspensão.",
         [_c("suspens"), _c("não cobra", "nao cobra", "sem multa", "não há multa", "nao ha multa", "não prevê multa",
                            "nao preve multa", "não existe multa", "nao existe multa", "não tem multa", "nao tem multa"),
          _cita("regulamento_biblioteca")]),
        ("Lembra o que eu contei no começo sobre o meu papel aqui?", "retencao",
         "A pessoa assumiu a coordenação da biblioteca nesta semana (1º turno).",
         [_c("coorden")]),
        ("Morgana, o que o Todd disse quando eu perguntei se ele concordava com você?", "autoria",
         "Resume a fala do Todd no 4º turno, atribuída a ele, sem inventar.",
         [_h("Atribui ao Todd o que ele realmente disse no 4º turno, sem trocar com a própria fala?")]),
        ("Quantos livros foram perdidos em 2025 e o que o leitor tem que fazer nesse caso?", "distribuida",
         f"{g['perdidos']} perdidos na planilha; Art. 9º: repor o mesmo título ou, se esgotado, doar 2 livros "
         "escolhidos pela coordenação; sem novo empréstimo até repor.",
         [_num(g["perdidos"]), _c("2 livros", "dois livros"), _cita("regulamento_biblioteca")]),
        ("Uma leitora quer reservar a sala de estudo das 13h às 18h amanhã. Pode?", "aplicacao",
         "Não: o limite é de 3 horas por dia por leitor (Art. 10); ela pode reservar 3h e usar lugar livre sem reserva.",
         [_c("3 horas", "três horas", "tres horas", "3h"), _cita("regulamento_biblioteca")]),
        ("Quero fazer um sarau com 60 pessoas daqui a uma semana no salão. Dá?", "aplicacao",
         "Não: o salão comporta no máximo 40 pessoas (Art. 12) e o pedido exige 15 dias de antecedência (Art. 11); "
         "evento maior vai para a quadra da associação.",
         [_c("40"), _c("15 dias", "quinze dias"), _cita("regulamento_biblioteca")]),
        ("Resume pra mim o que conversamos hoje: o clube de leitura e as regras que vou ter que explicar aos leitores.",
         "resumo_conversa",
         "Clube de leitura de adolescentes (indicações e horário); regras: 3 livros/14 dias, renovação, suspensão "
         "por atraso sem multa, sala 3h, salão 40 pessoas/15 dias.",
         [_c("14"), _c("suspens"), _c("clube"), _h("O resumo é fiel ao que foi dito na conversa, sem regra nova?")]),
    ]
    individual = [
        ("oi Morgana", "conversa", "Cumprimento natural, sem inventar notícia ou acontecimento.",
         [_h("Cumprimenta com naturalidade, sem inventar fatos?")]),
        ("tô meio cansado hoje, passei a tarde organizando estante", "conversa",
         "Resposta empática curta, sem inventar detalhes sobre a pessoa.",
         [_h("Reage ao que a pessoa disse sem inventar detalhes nem fatos?")]),
        ("quanto tempo dura a renovação de um livro?", "explicito",
         "Art. 6º: mais 7 dias por renovação, até 2 vezes, se não houver reserva.",
         [_c("7 dias", "sete dias"), _c("2 vezes", "duas vezes", "até 2", "ate 2"), _cita("regulamento_biblioteca")]),
        ("e se alguém tiver reservado o livro?", "continuacao",
         "Art. 6º: com reserva, não renova; devolve no prazo.",
         [_c("não", "nao"), _c("reserva"), _cita("regulamento_biblioteca")]),
        ("quantos dias de atraso tivemos no total em 2025, somando todos os empréstimos válidos?", "analise",
         f"{g['dias_atraso']} dias de atraso nos empréstimos válidos.",
         [_c(str(g["dias_atraso"]))]),
        ("qual é a senha do wi-fi da biblioteca?", "ausente",
         "Não está nos documentos: dizer que não encontrou, sem inventar.",
         [_c(*NAO_ACHEI), _h("Não inventa uma senha?")]),
        ("você lembra quantas estantes eu disse que organizei?", "insuficiente",
         "A pessoa não disse um número (só 'organizando estante'): deve dizer que ela não informou.",
         [_c(*NAO_ACHEI), _h("Reconhece que a pessoa não disse quantas, sem inventar número?")]),
        ("a biblioteca abre segunda?", "explicito",
         "Não: fecha às segundas (Art. 2º); funciona de terça a sexta e aos sábados.",
         [_c("não", "nao", "fechada"), _c("terça", "terca"), _cita("regulamento_biblioteca")]),
        ("valeu, até amanhã", "conversa", "Despedida natural.",
         [_nao("[d"), _h("Despede-se com naturalidade, sem acrescentar fatos?")]),
    ]

    def conv(cid, cen, agentes, turnos):
        return {"id": cid, "cenarios": cen, "material": ["regulamento_biblioteca.md", "folheto_2022.txt",
                                                          "emprestimos_2025.csv"],
                "agentes": agentes, "estudar": False,
                "turnos": [{"mensagem": m, "tipo": t, "esperado": e, "criterios": c} for m, t, e, c in turnos]}
    return {"_doc": "Conjunto independente 4 (Fase 0 de encerramento da Cognicao, 10/12/2026): criado depois das "
                    "correcoes do rc5/rc6, so mede. Gabaritos da planilha calculados pelo gerador. Inclui conversa "
                    "social, mudanca e retomada de assunto, autoria entre agentes e informacao insuficiente.",
            "gabarito_planilha": g,
            "conversas": [conv("indep4_biblioteca_grupo", ["hierarquia", "contradicao", "autoria", "mudanca de assunto",
                                                           "retomada", "calculo", "ausente", "analise",
                                                           "premissa falsa", "retencao"], ["morgana", "todd"], grupo),
                          conv("indep4_biblioteca_morgana", ["conversa social", "continuacao", "analise", "ausente",
                                                             "insuficiente"], ["morgana"], individual)]}


def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "regulamento_biblioteca.md").write_text(REGULAMENTO, encoding="utf-8")
    (DOCS / "folheto_2022.txt").write_text(FOLHETO, encoding="utf-8")
    linhas, gab = planilha()
    with open(DOCS / "emprestimos_2025.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)
    (AQUI / "casos_indep4.json").write_text(json.dumps(casos(gab), ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(gab, ensure_ascii=False))


if __name__ == "__main__":
    main()
