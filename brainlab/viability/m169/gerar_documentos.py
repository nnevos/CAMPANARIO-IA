"""M16.9 — gera os documentos ORIGINAIS da bateria (o texto esta aqui, legivel e auditavel; os arquivos gerados sao
congelados com hash em m169/hashes.txt). Os documentos publicos (python_sqlite3.rst, linux_coding_style.rst) foram
baixados como estao; origem e licenca em m169/INVENTARIO.md.

Uso: python viability/m169/gerar_documentos.py dev|indep
"""
from __future__ import annotations

import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent

# --------------------------------------------------------------------------------------------- dev: relatorio PDF
RELATORIO = {
    "titulo": "Consórcio Intermunicipal de Águas do Alto Serrado — Relatório Técnico Anual 2025",
    "cabecalho": "CIAAS · Relatório Técnico Anual 2025",
    "secoes": [
        ("1", "Apresentação", [
            "Este relatório descreve a operação do Consórcio Intermunicipal de Águas do Alto Serrado (CIAAS) no ano "
            "de 2025. O consórcio reúne os municípios de Vargem Funda, Lajeado Branco e Santo Aleixo e opera duas "
            "estações de tratamento de água (ETA Norte e ETA Sul) e uma estação de tratamento de esgoto (ETE Ribeirão).",
            "O documento é sintético: foi criado para a bateria de validação M16.9 do Campanário. Municípios, valores "
            "e pessoas são fictícios.",
            "As seções 3 e 4 tratam de água; a seção 5 trata de esgoto; a seção 6 traz investimentos; a seção 7 reúne "
            "as correções a edições anteriores e a este próprio relatório (errata). Valores monetários estão em reais "
            "correntes de 2025.",
        ], []),
        ("2", "Definições usadas neste relatório", [
            "Capacidade nominal: vazão máxima para a qual uma estação foi projetada, em litros por segundo (L/s). "
            "É um valor de projeto e não muda com a operação.",
            "Capacidade efetiva: vazão máxima que a estação consegue tratar hoje respeitando o padrão de potabilidade, "
            "considerando equipamentos fora de serviço e a qualidade da água bruta. Pode ser menor que a nominal.",
            "Vazão média operada: média anual da vazão efetivamente tratada.",
            "Perda na distribuição: diferença entre o volume produzido e o volume micromedido nos hidrômetros, em "
            "percentual do volume produzido. Inclui vazamentos e ligações irregulares. Não inclui a água usada na "
            "lavagem dos filtros, que é contada como consumo interno da estação.",
            "Índice de atendimento: percentual da população urbana com ligação ativa à rede.",
        ], []),
        ("3", "Produção de água", [
            "Em 2025 a ETA Norte operou com vazão média de 182 L/s e a ETA Sul com 96 L/s. A ETA Norte tem "
            "capacidade nominal de 250 L/s, mas sua capacidade efetiva caiu para 205 L/s desde março, quando um dos "
            "quatro filtros foi interditado por falha no fundo falso. A ETA Sul manteve a capacidade efetiva igual à "
            "nominal durante todo o ano.",
            "A Tabela 1 resume as duas estações.",
        ], [("Tabela 1 — Estações de tratamento de água em 2025",
             [["Estação", "Capacidade nominal (L/s)", "Capacidade efetiva (L/s)", "Vazão média (L/s)",
               "Volume produzido (mil m³)"],
              ["ETA Norte", "250", "205", "182", "5.740"],
              ["ETA Sul", "120", "120", "96", "3.027"],
              ["Total", "370", "325", "278", "8.767"]])]),
        ("3.1", "Qualidade da água tratada", [
            "Foram realizadas 4.380 análises de turbidez, cloro residual e coliformes na saída das estações. "
            "Houve 11 resultados fora do padrão, todos de turbidez e todos na ETA Norte, concentrados entre abril e "
            "junho, período em que a estação operou acima de 90% da capacidade efetiva com um filtro a menos.",
            "Nenhuma amostra apresentou coliformes. A ETA Sul não teve resultados fora do padrão.",
        ], []),
        ("3.2", "Água bruta e estiagem", [
            "O manancial da ETA Sul é o Ribeirão das Pedras; o da ETA Norte é a represa de Três Barras. Em setembro, "
            "a represa chegou a 31% do volume útil, o menor nível desde 2014. Por isso, entre 10 e 30 de setembro, a "
            "ETA Norte operou com vazão limitada a 150 L/s e houve rodízio de abastecimento em Lajeado Branco.",
            "O relatório não dispõe de medições de vazão do Ribeirão das Pedras em 2025: a estação fluviométrica "
            "esteve desativada durante todo o ano.",
        ], []),
        ("4", "Distribuição", [
            "O volume micromedido total foi de 5.613 mil m³. A perda na distribuição consolidada do consórcio foi, "
            "portanto, de 36,0%, acima da meta de 30% fixada no plano de 2022. Por município, a perda foi de 41% em "
            "Lajeado Branco, 33% em Vargem Funda e 31% em Santo Aleixo (ver Tabela 2).",
            "A substituição de 9,4 km de redes de cimento-amianto em Lajeado Branco, prevista para 2025, foi adiada "
            "para 2026 por falta de recursos (seção 6).",
        ], [("Tabela 2 — Distribuição por município em 2025",
             [["Município", "População urbana", "Índice de atendimento", "Ligações ativas", "Perda na distribuição"],
              ["Vargem Funda", "48.200", "99%", "17.950", "33%"],
              ["Lajeado Branco", "21.700", "94%", "7.410", "41%"],
              ["Santo Aleixo", "12.900", "97%", "4.620", "31%"]])]),
        ("4.1", "Tarifas", [
            "A tarifa residencial básica foi de R$ 4,12 por m³ até 10 m³ por mês e de R$ 7,85 por m³ no volume que "
            "excede 10 m³. A tarifa social, para famílias inscritas no cadastro municipal, corresponde a 50% da "
            "tarifa residencial básica e vale apenas para os primeiros 10 m³; o excedente é cobrado pela tarifa "
            "normal.",
            "O reajuste de 2025 foi de 4,8%, aplicado em 1º de fevereiro.",
        ], []),
        ("5", "Esgotamento sanitário", [
            "A ETE Ribeirão tem capacidade nominal de 140 L/s e tratou em média 88 L/s em 2025. A estação atende "
            "apenas Vargem Funda e Lajeado Branco; Santo Aleixo usa fossas e não tem rede coletora.",
            "A eficiência média de remoção de DBO foi de 87%, acima do mínimo de 80% exigido pela licença de "
            "operação. Em dois meses de chuva intensa (janeiro e dezembro) a eficiência ficou abaixo de 80% porque "
            "parte do esgoto foi extravasada antes do tratamento; esses extravasamentos foram comunicados ao órgão "
            "ambiental.",
            "O índice de coleta de esgoto, isto é, a parcela da população urbana ligada à rede coletora, foi de 71% "
            "em Vargem Funda e 58% em Lajeado Branco.",
        ], []),
        ("6", "Investimentos", [
            "O orçamento de investimentos de 2025 foi de R$ 18,6 milhões; foram executados R$ 12,1 milhões. A Tabela 3 "
            "lista as obras. A diferença decorre principalmente do adiamento da troca de redes em Lajeado Branco e do "
            "atraso na licitação do novo filtro da ETA Norte.",
            "O recurso não executado não é transferido automaticamente para 2026: depende de nova aprovação da "
            "assembleia do consórcio.",
        ], [("Tabela 3 — Obras e investimentos (R$ milhões)",
             [["Obra", "Previsto", "Executado", "Situação"],
              ["Reforma do filtro 3 da ETA Norte", "2,8", "0,4", "licitação concluída em novembro"],
              ["Troca de redes em Lajeado Branco", "6,5", "0,0", "adiada para 2026"],
              ["Ampliação da ETE Ribeirão (fase 1)", "5,2", "7,6", "concluída"],
              ["Hidrometração e combate a perdas", "2,4", "2,4", "concluída"],
              ["Adutora Três Barras–Santo Aleixo", "1,7", "1,7", "em operação desde agosto"]])]),
        ("7", "Errata e correções", [
            "No Relatório Técnico de 2024, a capacidade nominal da ETA Sul foi informada como 150 L/s. O valor "
            "correto, conforme o projeto original, é 120 L/s, como aparece neste relatório.",
            "Errata deste relatório: na seção 4, a perda na distribuição consolidada deve ser lida como 36,0% do "
            "volume produzido, calculada como (8.767 − 5.613) ÷ 8.767. A versão preliminar distribuída em janeiro de "
            "2026 trazia 34%, valor que considerava indevidamente a água de lavagem dos filtros como volume "
            "micromedido.",
            "Na Tabela 3, o valor executado da ampliação da ETE Ribeirão (R$ 7,6 milhões) supera o previsto porque "
            "incorporou um aditivo contratual aprovado em junho; a soma dos valores executados da tabela é de "
            "R$ 12,1 milhões, igual ao total informado na seção 6.",
        ], []),
        ("8", "Perspectivas para 2026", [
            "Para 2026, o consórcio prevê concluir a reforma do filtro 3, o que deve devolver à ETA Norte a capacidade "
            "efetiva de 250 L/s, e iniciar a troca de redes em Lajeado Branco. A meta de perda na distribuição "
            "continua sendo 30%.",
            "O relatório não apresenta previsão de tarifas para 2026.",
        ], []),
    ],
}


def gerar_pdf(destino: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    fonte, negrito = "Helvetica", "Helvetica-Bold"
    for nome, arq in (("DejaVu", "DejaVuSans.ttf"), ("DejaVu-B", "DejaVuSans-Bold.ttf")):
        for base in ("/usr/share/fonts/truetype/dejavu/",):
            if (Path(base) / arq).exists():
                pdfmetrics.registerFont(TTFont(nome, str(Path(base) / arq)))
                fonte, negrito = ("DejaVu", "DejaVu-B") if nome == "DejaVu-B" else (nome, negrito)
    ss = getSampleStyleSheet()
    corpo = ParagraphStyle("c", parent=ss["Normal"], fontName=fonte, fontSize=10, leading=14, spaceAfter=6)
    h0 = ParagraphStyle("h0", parent=corpo, fontName=negrito, fontSize=17, leading=21, spaceAfter=12)
    h1 = ParagraphStyle("h1", parent=corpo, fontName=negrito, fontSize=13.5, leading=17, spaceBefore=10)
    h2 = ParagraphStyle("h2", parent=corpo, fontName=negrito, fontSize=11.5, leading=15, spaceBefore=6)
    legenda = ParagraphStyle("l", parent=corpo, fontName=negrito, fontSize=9.5)
    cel = ParagraphStyle("t", parent=corpo, fontSize=8.5, leading=10.5, spaceAfter=0)

    def pagina(c, d):
        c.saveState()
        c.setFont(fonte, 8)
        c.drawString(2 * cm, A4[1] - 1.2 * cm, RELATORIO["cabecalho"])
        c.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Página {d.page}")
        c.restoreState()

    hist = [Paragraph(RELATORIO["titulo"], h0)]
    for num, titulo, pars, tabs in RELATORIO["secoes"]:
        hist.append(Paragraph(f"{num} {titulo}", h2 if "." in num else h1))
        hist += [Paragraph(p, corpo) for p in pars]
        for leg, linhas in tabs:
            hist.append(Paragraph(leg, legenda))
            t = Table([[Paragraph(x, cel) for x in ln] for ln in linhas], repeatRows=1)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8e8"))]))
            hist += [t, Spacer(1, 8)]
    SimpleDocTemplate(str(destino), pagesize=A4, title=RELATORIO["titulo"], author="Bateria M16.9 (sintético)",
                      topMargin=2 * cm, bottomMargin=2 * cm).build(hist, onFirstPage=pagina, onLaterPages=pagina)


def main() -> int:
    alvo = sys.argv[1] if len(sys.argv) > 1 else "dev"
    if alvo == "dev":
        gerar_pdf(AQUI / "documentos" / "dev" / "relatorio_ciaas_2025.pdf")
    else:
        from gerar_indep import gerar  # documentos independentes: criados DEPOIS das correcoes (ver INVENTARIO.md)
        gerar(AQUI / "documentos" / "indep")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
