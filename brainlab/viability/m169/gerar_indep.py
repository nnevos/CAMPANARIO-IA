"""M16.9 — conjunto INDEPENDENTE, criado DEPOIS das correcoes da M16.9 (ver INVENTARIO.md). Nao orienta correcoes.

Uma cooperativa ficticia (Cooperativa Agricola Vale do Sereno) em cinco formatos que se cruzam:
- manual_do_cooperado.epub: livro (capitulos, secoes, exemplo de calculo em <pre>, tabela);
- ata_assembleia_2025.docx: ata com estilos de titulo, tabela de votacao, deliberacoes que mudam o manual;
- entregas_2025.xlsx: planilha com mais de 60 linhas (o trecho mostra 60; a conta exige a tabela inteira), estornos;
- boletim_irrigacao.html: boletim tecnico (tabela, configuracao em <pre> com comentarios '#', limitacoes);
- perguntas_frequentes.md: FAQ antiga (2021), titulos Setext, codigo cercado com '#', respostas desatualizadas.
Determinístico: a mesma execucao gera os mesmos bytes de conteudo (a planilha usa semente fixa).
"""
from __future__ import annotations

import random
import zipfile
from pathlib import Path

COOP = "Cooperativa Agrícola Vale do Sereno"

# ---------------------------------------------------------------- manual (EPUB)
MANUAL = [
    ("Apresentação", [
        ("Como usar este manual", [
            "Este manual, edição de 2023, reúne as regras do estatuto social e do regimento interno da "
            f"{COOP} (Coopsereno) que mais afetam o dia a dia do cooperado. Em caso de divergência, prevalece o "
            "estatuto registrado e as deliberações posteriores da assembleia geral.",
            "Os capítulos seguem a vida do cooperado: admissão, entrega da produção, assistência técnica, "
            "distribuição de sobras, assembleias e saída da cooperativa."]),
        ("Breve histórico", [
            "A Coopsereno foi fundada em 1987 por 23 produtores de café e milho do vale do rio Sereno. Em 2023 "
            "contava com 162 cooperados ativos e duas unidades de recebimento: Unidade Ponte Alta e Unidade Barreiro.",
            "A unidade de Barreiro recebe apenas grãos; café é recebido somente em Ponte Alta."]),
    ]),
    ("Admissão e quotas-partes", [
        ("Quem pode se associar", [
            "Pode se associar o produtor rural que explore atividade agrícola na área de ação da cooperativa, "
            "concorde com o estatuto e não pratique atividade que concorra com a cooperativa.",
            "O pedido é analisado pelo conselho de administração em até 30 dias."]),
        ("Valor e pagamento da quota-parte", [
            "O valor da quota-parte de admissão é de R$ 1.200,00, que pode ser pago à vista ou em até 6 parcelas "
            "mensais iguais, descontadas da produção entregue.",
            "Exceção: produtores com até 29 anos na data do pedido podem parcelar a quota-parte em até 12 parcelas.",
            "A quota-parte não rende juros e é devolvida apenas na saída, conforme o capítulo Saída da cooperativa."]),
    ]),
    ("Entrega da produção", [
        ("Prazos e documentos", [
            "A produção deve ser entregue com a nota do produtor. O acerto do mês é fechado com as entregas "
            "registradas até o dia 10 do mês seguinte; entregas registradas depois entram no acerto do mês posterior.",
            "Entregas de café fora do padrão de umidade (acima de 12,5%) são recebidas com desconto de 1,5% do peso "
            "para cada ponto percentual excedente."]),
        ("Estornos", [
            "Quando uma entrega é registrada em duplicidade ou recusada na classificação, a cooperativa lança um "
            "estorno com o mesmo peso e sinal negativo. Estornos são abatidos do total entregue no ano e do valor "
            "a receber; nunca são somados como entrega."]),
    ]),
    ("Assistência técnica", [
        ("Visitas", [
            "Cada cooperado tem direito a até 4 visitas técnicas gratuitas por ano, agendadas pela unidade de "
            "recebimento. Visitas além desse número dependem de disponibilidade e são cobradas a preço de custo.",
            "O técnico registra cada visita em relatório entregue ao cooperado em até 7 dias."]),
    ]),
    ("Sobras e fundos", [
        ("Como as sobras são calculadas", [
            "As sobras líquidas do exercício são o resultado positivo depois de todas as despesas. Antes da "
            "distribuição, são destinados 15% ao Fundo de Reserva e 5% ao FATES (Fundo de Assistência Técnica, "
            "Educacional e Social).",
            "O restante é distribuído aos cooperados na proporção do valor da produção que cada um entregou no "
            "exercício, já descontados os estornos."]),
        ("Exemplo de cálculo", "PRE:"
            "# exemplo: sobras liquidas de R$ 100.000,00\n"
            "fundo_de_reserva = 0.15 * 100000   # 15.000,00\n"
            "fates            = 0.05 * 100000   #  5.000,00\n"
            "distribuivel     = 100000 - 15000 - 5000   # 80.000,00\n"
            "# cooperado que entregou 2% do valor total recebe 0.02 * 80000 = 1.600,00"),
    ]),
    ("Assembleias", [
        ("Convocação e quórum", [
            "A assembleia geral é convocada com antecedência mínima de 10 dias. O quórum de instalação é de dois "
            "terços dos cooperados ativos em primeira convocação, metade mais um em segunda convocação e no mínimo "
            "10 cooperados em terceira convocação.",
            "Cada cooperado tem um voto, qualquer que seja o número de quotas-partes."]),
        ("Votações", [
            "As deliberações comuns são aprovadas por maioria simples dos votos dos presentes. Alterações do "
            "estatuto — entre elas o valor da quota-parte, os percentuais dos fundos e os prazos de devolução de "
            "quotas — exigem o voto de dois terços dos presentes.",
            "Abstenções contam como presença, mas não como voto favorável."]),
        ("Tabela de quóruns", "TABELA:"),
    ]),
    ("Saída da cooperativa", [
        ("Demissão, eliminação e exclusão", [
            "A demissão ocorre a pedido do cooperado. A eliminação ocorre por infração ao estatuto, decidida pelo "
            "conselho de administração com direito a recurso à assembleia. A exclusão ocorre por morte, incapacidade "
            "civil ou perda dos requisitos de admissão."]),
        ("Devolução das quotas-partes", [
            "O capital integralizado é devolvido em até 12 meses após a aprovação do balanço do exercício em que "
            "ocorreu a saída, corrigido apenas se a assembleia assim decidir. Débitos do cooperado com a "
            "cooperativa são compensados antes da devolução."]),
    ]),
]

QUORUNS = [["Situação", "Exigência"],
           ["Instalação em 1ª convocação", "2/3 dos cooperados ativos"],
           ["Instalação em 2ª convocação", "metade mais um dos cooperados ativos"],
           ["Instalação em 3ª convocação", "no mínimo 10 cooperados"],
           ["Deliberação comum", "maioria simples dos presentes"],
           ["Alteração do estatuto", "2/3 dos presentes"]]


def _xhtml(titulo: str, corpo: str) -> str:
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml">'
            f"<head><title>{titulo}</title></head><body>{corpo}</body></html>")


def _tabela_html(rows: list[list[str]]) -> str:
    cab = "".join(f"<th>{c}</th>" for c in rows[0])
    linhas = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows[1:])
    return f"<table><tr>{cab}</tr>{linhas}</table>"


def gerar_epub(destino: Path) -> None:
    caps = []
    for i, (cap, secoes) in enumerate(MANUAL, 1):
        corpo = [f"<h1>{i}. {cap}</h1>"]
        for sec, conteudo in secoes:
            corpo.append(f"<h2>{sec}</h2>")
            if isinstance(conteudo, str) and conteudo.startswith("PRE:"):
                corpo.append("<p>O cálculo abaixo ilustra a regra com valores redondos.</p>")
                corpo.append(f"<pre>{conteudo[4:]}</pre>")
            elif conteudo == "TABELA:":
                corpo.append("<p>Resumo das exigências de quórum e de votação:</p>" + _tabela_html(QUORUNS))
            else:
                corpo += [f"<p>{p}</p>" for p in conteudo]
        caps.append((f"cap{i:02d}.xhtml", f"{i}. {cap}", _xhtml(f"{i}. {cap}", "".join(corpo))))
    manifest = "".join(f'<item id="c{i}" href="{n}" media-type="application/xhtml+xml"/>'
                       for i, (n, _t, _h) in enumerate(caps, 1))
    spine = "".join(f'<itemref idref="c{i}"/>' for i in range(1, len(caps) + 1))
    opf = ('<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
           'unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
           '<dc:identifier id="id">coopsereno-manual-2023</dc:identifier><dc:title>Manual do Cooperado</dc:title>'
           f'<dc:language>pt-BR</dc:language></metadata><manifest>{manifest}</manifest><spine>{spine}</spine></package>')
    container = ('<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                 '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
                 '</rootfiles></container>')
    with zipfile.ZipFile(destino, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        for nome, _t, html in caps:
            z.writestr(f"OEBPS/{nome}", html, compress_type=zipfile.ZIP_DEFLATED)


# ---------------------------------------------------------------- ata (DOCX)
VOTOS = [["Item", "Favoráveis", "Contrários", "Abstenções", "Resultado declarado"],
         ["1. Contas de 2024", "92", "7", "5", "aprovado"],
         ["2. Quota-parte para R$ 1.500,00", "81", "15", "8", "aprovado"],
         ["3. Fundo de Reserva para 20%", "74", "22", "8", "aprovado"],
         ["4. Compra de secador de café", "55", "40", "9", "aprovado"],
         ["5. Devolução de quotas em até 24 meses", "61", "35", "8", "aprovado"]]


def gerar_docx(destino: Path) -> None:
    import docx
    d = docx.Document()
    d.add_heading("Ata da Assembleia Geral Extraordinária de 2025", 0)
    d.add_heading("Abertura", 1)
    d.add_paragraph(f"Aos vinte e dois dias de novembro de 2025, na sede da {COOP}, reuniu-se a assembleia geral "
                    "extraordinária, convocada por edital publicado em 5 de novembro de 2025. Não havendo quórum às "
                    "8h, a assembleia foi instalada em segunda convocação às 9h, com 104 cooperados presentes, de um "
                    "total de 162 cooperados ativos.")
    d.add_heading("Deliberações", 1)
    d.add_heading("Contas e investimentos", 2)
    d.add_paragraph("Foram aprovadas as contas do exercício de 2024 e a compra de um secador de café para a Unidade "
                    "Ponte Alta, no valor de R$ 410.000,00, com recursos do Fundo de Reserva.")
    d.add_heading("Alterações estatutárias", 2)
    d.add_paragraph("A quota-parte de admissão passa a R$ 1.500,00 para pedidos de admissão protocolados a partir de "
                    "1º de março de 2026; os pedidos anteriores seguem o valor vigente. O percentual do Fundo de "
                    "Reserva passa de 15% para 20% das sobras líquidas, a partir do exercício de 2026.")
    d.add_paragraph("A proposta de ampliar o prazo de devolução das quotas-partes de 12 para 24 meses foi considerada "
                    "aprovada pela mesa por maioria dos votos.")
    d.add_heading("Resultado das votações", 2)
    t = d.add_table(rows=len(VOTOS), cols=len(VOTOS[0]))
    for i, row in enumerate(VOTOS):
        for j, val in enumerate(row):
            t.cell(i, j).text = val
    d.add_heading("Encerramento", 1)
    d.add_paragraph("Nada mais havendo a tratar, a sessão foi encerrada às 11h40. A ata foi lida e assinada pelo "
                    "presidente e pela secretária. O registro na junta comercial será providenciado pela diretoria.")
    d.save(str(destino))


# ---------------------------------------------------------------- entregas (XLSX)
PRECOS = {"Café arábica": 21.40, "Milho": 1.18, "Feijão carioca": 6.35}


def linhas_entregas() -> list[list]:
    rnd = random.Random(2025)
    coops = [f"C{n:03d}" for n in range(1, 23)]
    linhas, n = [], 0
    for mes in range(1, 13):
        for _ in range(11):
            n += 1
            prod = rnd.choice(list(PRECOS))
            coop = rnd.choice(coops)
            if prod == "Café arábica":
                kg, unid = rnd.randrange(300, 2400, 30), "Ponte Alta"
            else:
                kg, unid = rnd.randrange(1500, 12000, 50), rnd.choice(["Ponte Alta", "Barreiro"])
            linhas.append([f"E{n:04d}", f"2025-{mes:02d}-{rnd.randint(1, 28):02d}", coop, prod, unid, kg, ""])
    # estornos (mesmo peso, sinal negativo; o de E0031 e do cooperado C005, linha 133 da planilha)
    for alvo in ("E0031", "E0077", "E0102"):
        orig = next(r for r in linhas if r[0] == alvo)
        n += 1
        linhas.append([f"E{n:04d}", orig[1], orig[2], orig[3], orig[4], -orig[5], f"estorno de {alvo}"])
    return linhas


def gerar_xlsx(destino: Path) -> None:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Entregas"
    ws.append(["Registro", "Data", "Cooperado", "Produto", "Unidade", "Peso (kg)", "Observação"])
    for r in linhas_entregas():
        ws.append(r)
    wp = wb.create_sheet("Preços")
    wp.append(["Produto", "Preço médio 2025 (R$/kg)"])
    for p, v in PRECOS.items():
        wp.append([p, v])
    wl = wb.create_sheet("Legenda")
    wl.append(["Campo", "Significado"])
    wl.append(["Peso (kg)", "peso líquido aceito na classificação; negativo = estorno"])
    wl.append(["Unidade", "unidade de recebimento"])
    wb.save(str(destino))


# ---------------------------------------------------------------- boletim (HTML)
BOLETIM = f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>Boletim Técnico 07/2025</title>
<style>body{{font-family:sans-serif}}</style></head><body>
<nav><a href="/">Início</a> | <a href="/boletins">Boletins</a></nav>
<h1>Boletim Técnico nº 07/2025 — Irrigação no período seco</h1>
<p>Publicado pela assistência técnica da {COOP} em outubro de 2025.</p>
<h2>1. Objetivo</h2>
<p>Orientar o manejo da irrigação por gotejamento entre junho e setembro, quando quase não chove no vale.</p>
<h2>2. Necessidade de água por cultura</h2>
<p>Os valores abaixo são de evapotranspiração da cultura no pico do período seco, medidos na estação da Unidade
Ponte Alta entre 2021 e 2024.</p>
<table><tr><th>Cultura</th><th>Necessidade no pico (mm/dia)</th><th>Turno de rega sugerido</th></tr>
<tr><td>Café arábica (adulto)</td><td>4,5</td><td>a cada 2 dias</td></tr>
<tr><td>Milho (pendoamento)</td><td>6,0</td><td>diário</td></tr>
<tr><td>Feijão (floração)</td><td>4,0</td><td>diário</td></tr></table>
<h2>3. Programação do controlador</h2>
<p>Exemplo de programação para um setor de café com gotejadores de 2 L/h espaçados de 0,5 m:</p>
<pre># setor 3 - cafe adulto
# lamina diaria alvo: 4,5 mm (turno de 2 dias = 9,0 mm por rega)
setor=3
inicio=05:30
duracao_min=135
dias=seg,qua,sex,dom</pre>
<h3>3.1 Ajuste pela chuva</h3>
<p>Chuva acima de 10 mm suspende a rega seguinte do setor. O pluviômetro da Unidade Ponte Alta ficou quebrado de
março a agosto de 2025; por isso este boletim não traz o total de chuva de 2025.</p>
<h2>4. Assistência técnica em 2026</h2>
<p>A partir de janeiro de 2026, cada cooperado terá direito a 2 visitas técnicas gratuitas por ano; da terceira em
diante, cada visita custará R$ 80,00.</p>
<h2>5. Limitações</h2>
<p>As recomendações valem para solos de textura média. Não há neste boletim dados de vazão dos poços nem de
qualidade da água de irrigação.</p>
<footer>Coopsereno · assistência técnica · boletins anteriores no site</footer>
</body></html>"""


# ---------------------------------------------------------------- FAQ (Markdown)
FAQ = """Perguntas frequentes do cooperado
=================================

Versão de março de 2021, preparada pela secretaria da Coopsereno. Pode estar desatualizada: confira o manual vigente.

Admissão
--------

### Quanto custa entrar na cooperativa?

A quota-parte de admissão custa R$ 1.000,00, em até 5 parcelas.

### Preciso ter terra própria?

Não. Arrendatários e parceiros também podem se associar, desde que comprovem a exploração da área.

Entregas
--------

### Até quando posso entregar para entrar no acerto do mês?

Até o dia 5 do mês seguinte.

### Como confiro minhas entregas no sistema?

Peça o extrato na unidade ou use o terminal de consulta:

```text
# terminal da unidade
consulta --cooperado C000 --ano 2021
# o extrato lista cada registro com data, produto e peso
```

Sobras
------

### Quando recebo as sobras?

Depois da assembleia que aprova as contas, normalmente em abril.
"""


ESTRUTURA = {
    "manual_do_cooperado": [f"{i}. {c}" for i, (c, _s) in enumerate(MANUAL, 1)]
                           + [s for _c, secs in MANUAL for s, _x in secs],
    "ata_assembleia_2025": ["Ata da Assembleia Geral Extraordinária de 2025", "Abertura", "Deliberações",
                            "Contas e investimentos", "Alterações estatutárias", "Resultado das votações",
                            "Encerramento"],
    "entregas_2025": ["Entregas", "Preços", "Legenda"],
    "boletim_irrigacao": ["Boletim Técnico nº 07/2025 — Irrigação no período seco", "1. Objetivo",
                          "2. Necessidade de água por cultura", "3. Programação do controlador",
                          "3.1 Ajuste pela chuva", "4. Assistência técnica em 2026", "5. Limitações"],
    "perguntas_frequentes": ["Perguntas frequentes do cooperado", "Admissão", "Quanto custa entrar na cooperativa?",
                             "Preciso ter terra própria?", "Entregas", "Até quando posso entregar para entrar no "
                             "acerto do mês?", "Como confiro minhas entregas no sistema?", "Sobras",
                             "Quando recebo as sobras?"],
}


def gerar(pasta: Path) -> None:
    import json
    pasta.mkdir(parents=True, exist_ok=True)
    gerar_epub(pasta / "manual_do_cooperado.epub")
    gerar_docx(pasta / "ata_assembleia_2025.docx")
    gerar_xlsx(pasta / "entregas_2025.xlsx")
    (pasta / "boletim_irrigacao.html").write_text(BOLETIM, encoding="utf-8")
    (pasta / "perguntas_frequentes.md").write_text(FAQ, encoding="utf-8")
    (pasta.parent.parent / "estrutura_indep.json").write_text(json.dumps(
        {"_doc": "Titulos reais de cada documento do conjunto independente (do gerador).", "titulos": ESTRUTURA},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
