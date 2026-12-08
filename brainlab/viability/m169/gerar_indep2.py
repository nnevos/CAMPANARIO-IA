"""M16.9, 2a iteracao — conjunto INDEPENDENTE 2, criado DEPOIS da correcao do sumario (chunk_secoes, 3.2.9).
O conjunto 'indep' orientou essa correcao (registrado no relatorio); este mede de novo, com outro dominio e formatos
ainda nao usados: TXT puro com titulos tipograficos (capitulos curtos), CSV com mais de 60 linhas e notas canceladas,
DOCX de comunicado que contradiz o regimento. Condominio ficticio.
Uso: python viability/m169/gerar_indep2.py
"""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path

AQUI = Path(__file__).resolve().parent

REGIMENTO = """REGIMENTO INTERNO DO CONDOMÍNIO RESIDENCIAL JARDIM DAS ACÁCIAS

CAPÍTULO I — DISPOSIÇÕES GERAIS

Art. 1º Este regimento vale para moradores, visitantes, prestadores de serviço e funcionários do condomínio.
Art. 2º Aprovado na assembleia geral de 12 de abril de 2022, entra em vigor na data da aprovação.

CAPÍTULO II — DO SILÊNCIO E DAS OBRAS

Art. 3º O horário de silêncio é das 22h às 7h nos dias úteis e das 23h às 9h aos sábados, domingos e feriados.
Art. 4º Obras e reformas nas unidades só podem ser feitas das 8h às 17h nos dias úteis e das 9h às 13h aos sábados.
Parágrafo único. São proibidas obras aos domingos e feriados, salvo emergência comunicada à administração.

CAPÍTULO III — DAS ÁREAS COMUNS

Art. 5º O salão de festas é reservado com antecedência mínima de 15 dias, mediante taxa de R$ 180,00, para no
máximo 60 pessoas.
Art. 6º A piscina funciona das 8h às 22h. Menores de 12 anos só entram acompanhados de um responsável.
Art. 7º A churrasqueira é reservada mediante taxa de R$ 90,00 e deve ser devolvida limpa até as 23h.

CAPÍTULO IV — DOS ANIMAIS

Art. 8º São permitidos animais domésticos. Nas áreas comuns, circulam no colo ou com guia, e somente pelo
elevador de serviço.

CAPÍTULO V — DA GARAGEM

Art. 9º Cada unidade tem direito a uma vaga. Veículos de visitantes não podem estacionar na garagem.

CAPÍTULO VI — DAS PENALIDADES

Art. 10. A primeira infração gera advertência escrita.
Art. 11. Na reincidência, aplica-se multa de uma taxa condominial; a partir da terceira infração, a multa é dobrada.
Art. 12. O morador pode recorrer ao conselho consultivo em até 10 dias do recebimento da penalidade.

CAPÍTULO VII — DAS ALTERAÇÕES

Art. 13. Este regimento só pode ser alterado por assembleia geral, com o voto de dois terços dos condôminos
presentes. Comunicados da administração não alteram o regimento.
"""

CATEGORIAS = {"Água e esgoto": (3800, 5200), "Energia das áreas comuns": (2100, 3400), "Limpeza": (6200, 6200),
              "Portaria": (18500, 18500), "Manutenção dos elevadores": (1450, 1450), "Jardinagem": (900, 1300)}


def linhas_despesas() -> list[list]:
    rnd = random.Random(2209)
    linhas, nf = [], 4300
    for mes in range(1, 13):
        for cat, (a, b) in CATEGORIAS.items():
            nf += 1
            valor = a if a == b else round(rnd.uniform(a, b), 2)
            linhas.append([f"2025-{mes:02d}", cat, f"NF {nf}", f"{valor:.2f}", "paga"])
        if mes == 3:
            nf += 1
            linhas.append(["2025-03", "Seguro predial", f"NF {nf}", "14820.00", "paga"])
    # nota lancada em duplicidade e cancelada (a mesma conta de energia de agosto, de novo, com outro numero)
    ago = next(r for r in linhas if r[0] == "2025-08" and r[1] == "Energia das áreas comuns")
    nf += 1
    linhas.append(["2025-08", ago[1], f"NF {nf}", ago[3], "cancelada (duplicidade de " + ago[2] + ")"])
    return linhas


def gerar_docx(destino: Path) -> None:
    import docx
    d = docx.Document()
    d.add_heading("Comunicado da Administração nº 09/2025", 0)
    d.add_heading("Obras aos sábados", 1)
    d.add_paragraph("A partir de 1º de outubro de 2025, as obras nas unidades passam a ser permitidas aos sábados "
                    "das 9h às 16h, para atender aos pedidos de moradores que trabalham durante a semana.")
    d.add_heading("Salão de festas", 1)
    d.add_paragraph("A taxa de reserva do salão de festas passa a R$ 220,00 a partir de novembro de 2025, por causa "
                    "do reajuste do contrato de limpeza.")
    d.add_heading("Reforma da piscina", 1)
    d.add_paragraph("A piscina ficará fechada para reforma. A data de início ainda será definida com a empresa "
                    "contratada e será informada em novo comunicado.")
    d.add_paragraph("Atenciosamente, a síndica. Setembro de 2025.")
    d.save(str(destino))


ESTRUTURA = {
    "regimento_interno": ["REGIMENTO INTERNO DO CONDOMÍNIO RESIDENCIAL JARDIM DAS ACÁCIAS",
                          "CAPÍTULO I — DISPOSIÇÕES GERAIS", "CAPÍTULO II — DO SILÊNCIO E DAS OBRAS",
                          "CAPÍTULO III — DAS ÁREAS COMUNS", "CAPÍTULO IV — DOS ANIMAIS", "CAPÍTULO V — DA GARAGEM",
                          "CAPÍTULO VI — DAS PENALIDADES", "CAPÍTULO VII — DAS ALTERAÇÕES"],
    "despesas_2025": ["csv"],
    "comunicado_09_2025": ["Comunicado da Administração nº 09/2025", "Obras aos sábados", "Salão de festas",
                           "Reforma da piscina"],
}


def gerar(pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "regimento_interno.txt").write_text(REGIMENTO, encoding="utf-8")
    with (pasta / "despesas_2025.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Competência", "Categoria", "Nota fiscal", "Valor (R$)", "Situação"])
        w.writerows(linhas_despesas())
    gerar_docx(pasta / "comunicado_09_2025.docx")
    (AQUI / "estrutura_indep2.json").write_text(json.dumps(
        {"_doc": "Titulos reais do conjunto independente 2 (do gerador).", "titulos": ESTRUTURA},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    gerar(AQUI / "documentos" / "indep2")
