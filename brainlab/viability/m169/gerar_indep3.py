"""M16.10 — conjunto INDEPENDENTE 3, criado DEPOIS das correcoes da M16.10 (caminho de titulos inteiro, secoes
juntadas na posicao real, perfil de tabela). Os conjuntos dev, indep e indep2 orientaram correcoes; este so mede.
Dominio novo (transporte escolar, ficticio) e o que a auditoria da M16.9 pediu:
- 4 ou mais niveis de titulo (Markdown com 5 niveis; DOCX com titulo + 4 niveis);
- secao que comeca no fim de um trecho (capitulo curto depois de um capitulo longo, com o corpo na subsecao);
- tabelas (Markdown e DOCX), planilha CSV com mais de 60 linhas e lancamentos estornados;
- informacao distribuida (norma + planilha), contradicao com data (manual de 2021 x norma de 2024), informacao
  ausente, calculos e premissa falsa.
O gabarito numerico da planilha e calculado aqui, a partir dos proprios dados gerados (semente fixa).
Uso: python viability/m169/gerar_indep3.py
"""
from __future__ import annotations

import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent

_LOTACAO = ("A lotação máxima de cada veículo é a indicada na placa do fabricante, sem exceção, e cada aluno viaja "
            "sentado no próprio assento, com o cinto afivelado durante todo o trajeto. Crianças de até 7 anos usam o "
            "assento com dispositivo de retenção instalado pela contratada, e a lista de passageiros de cada rota é "
            "atualizada pela escola no início de cada semestre. Mochilas e instrumentos musicais vão no bagageiro ou "
            "sob o assento, nunca no corredor, e o corredor fica livre durante todo o percurso. Alunos com mobilidade "
            "reduzida embarcam primeiro e desembarcam por último, com o veículo parado e o motor desligado. ")

NORMA = f"""# Norma Técnica CITEV nº 3/2024 — Frota do Transporte Escolar

Aprovada pelo Conselho do Consórcio Intermunicipal de Transporte Escolar do Vale do Piracema (CITEV) em 14 de março
de 2024. Esta norma organiza a operação e a manutenção dos veículos que levam alunos da rede pública dos municípios
consorciados, e substitui as orientações anteriores sobre os mesmos assuntos.

## Parte I — Disposições gerais

### Capítulo 1 — Objeto e vigência

Esta norma vale para todos os veículos próprios e contratados do transporte escolar do consórcio, a partir de 1º de
abril de 2024. Em caso de divergência com manuais, circulares ou orientações anteriores, prevalece esta norma.

### Capítulo 2 — Definições

Rota rural é a rota com trecho de estrada de terra; rota urbana é a rota toda pavimentada. Ocorrência é cada
descumprimento desta norma registrado pela fiscalização do consórcio, com data, veículo e descrição.

## Parte II — Operação

### Capítulo 3 — Jornada dos motoristas

#### Seção 3.1 — Tempo de direção

##### Item 3.1.1 — Limite contínuo

O motorista pode dirigir no máximo 4 horas contínuas; depois disso, faz uma pausa mínima de 30 minutos antes de
voltar a dirigir.

##### Item 3.1.2 — Exceção de rota rural

Em rotas rurais com mais de 20 km de estrada de terra, o limite contínuo do item 3.1.1 cai para 3 horas; a pausa
continua de 30 minutos.

#### Seção 3.2 — Jornada diária

A jornada diária de direção não pode passar de 8 horas, somados todos os turnos do dia.

### Capítulo 4 — Lotação e embarque

{_LOTACAO}

### Capítulo 5 — Monitores

Todo veículo que transporta mais de 20 alunos leva um monitor.

#### Seção 5.1 — Atribuições do monitor

O monitor confere a lista de embarque em cada parada e só libera a partida quando todos os alunos da lista estão
sentados com o cinto afivelado. Durante o trajeto, acompanha o comportamento dos alunos e comunica ao motorista
qualquer situação de risco. No desembarque, entrega cada aluno de até 10 anos a um responsável cadastrado; se não
houver responsável no ponto, o aluno volta para a escola no mesmo veículo e a escola é avisada. O monitor também
registra no diário de bordo as faltas e os atrasos de embarque. {_LOTACAO[:300]}

## Parte III — Manutenção

### Capítulo 6 — Pneus

#### Seção 6.1 — Recapagem

Pneus recapados são proibidos no eixo dianteiro. No eixo traseiro, admite-se uma única recapagem por pneu.

#### Seção 6.2 — Troca

O pneu é trocado quando a profundidade do sulco chega a 3 mm, acima do mínimo legal de 1,6 mm.

### Capítulo 7 — Revisões periódicas

Cada veículo faz revisão periódica pelo critério que ocorrer primeiro: a quilometragem ou o prazo da tabela.

| Tipo de veículo | Revisão a cada (km) | Ou a cada (meses) |
|---|---|---|
| Ônibus | 10.000 | 6 |
| Micro-ônibus | 8.000 | 6 |
| Van | 7.000 | 4 |

## Parte IV — Disposições finais

### Capítulo 8 — Penalidades

A contratada que descumprir esta norma paga multa de 2% do valor mensal do contrato por ocorrência, limitada a 10%
do valor mensal do contrato em cada mês.
"""

VEICULOS = {"V01": ("Ônibus", 120, 3.2), "V02": ("Micro-ônibus", 80, 5.1), "V03": ("Van", 60, 8.4)}


def linhas_abastecimento() -> tuple[list[list], dict]:
    rnd = random.Random(20261208)
    linhas, km = [], {"V01": 48210, "V02": 31540, "V03": 22075}
    dia = date(2025, 1, 3)
    while dia.year == 2025:
        for v, (_, tanque, kml) in VEICULOS.items():
            if rnd.random() < 0.34:
                litros = round(rnd.uniform(0.45, 0.95) * tanque, 1)
                km[v] += int(litros * kml * rnd.uniform(0.95, 1.05))
                preco = 6.19 if dia < date(2025, 7, 1) else 6.47
                linhas.append([dia.isoformat(), v, f"{litros:.1f}", f"{litros * preco:.2f}", km[v], "válido"])
        dia += timedelta(days=rnd.choice((5, 6, 7, 8)))
    # estornos: abastecimentos sem cupom (manual 2.1.1), um por veiculo, com hodometro repetido
    for v, data in (("V01", "2025-05-20"), ("V02", "2025-09-11"), ("V03", "2025-03-14"), ("V03", "2025-10-02")):
        ant = max((r for r in linhas if r[1] == v and r[0] <= data), key=lambda r: r[0])
        linhas.append([data, v, "40.0", f"{40 * (6.19 if data < '2025-07-01' else 6.47):.2f}", ant[4],
                       "estornado (sem cupom)"])
    linhas.sort(key=lambda r: (r[0], r[1]))
    gab = {}
    for v in VEICULOS:
        validas = [r for r in linhas if r[1] == v and r[5] == "válido"]
        gab[v] = {"litros": round(sum(float(r[2]) for r in validas), 1),
                  "valor": round(sum(float(r[3]) for r in validas), 2),
                  "km": max(r[4] for r in validas) - min(r[4] for r in validas),
                  "registros": len(validas)}
    return linhas, gab


def gerar_docx(destino: Path) -> None:
    import docx
    d = docx.Document()
    d.add_heading("Manual do Motorista — CITEV (edição de agosto de 2021)", 0)
    d.add_paragraph("Este manual reúne as orientações práticas para os motoristas do transporte escolar do consórcio.")
    d.add_heading("1 Jornada", 1)
    d.add_heading("1.1 Direção contínua", 2)
    d.add_paragraph("O motorista pode dirigir no máximo 5 horas seguidas e depois faz uma pausa de 15 minutos.")
    d.add_heading("1.2 Diário de bordo", 2)
    d.add_paragraph("O motorista registra no diário de bordo o horário de início e de fim de cada turno e o "
                    "hodômetro na saída e na chegada.")
    d.add_heading("2 Abastecimento", 1)
    d.add_heading("2.1 Postos credenciados", 2)
    d.add_paragraph("Os veículos abastecem só nos postos credenciados pelo consórcio, com o cartão da frota.")
    d.add_heading("2.1.1 Comprovante", 3)
    d.add_paragraph("O cupom fiscal do abastecimento é entregue na garagem em até 2 dias úteis. Abastecimento sem "
                    "cupom entregue no prazo é estornado e não entra no controle de consumo.")
    d.add_heading("2.1.2 Cartão perdido", 3)
    d.add_paragraph("Em caso de perda do cartão da frota, o motorista avisa a garagem no mesmo dia.")
    d.add_heading("3 Ocorrências na rota", 1)
    d.add_heading("3.1 Acidentes", 2)
    d.add_heading("3.1.1 Acidente sem vítimas", 3)
    d.add_paragraph("O motorista sinaliza a via, verifica se todos os alunos estão bem e avisa a garagem.")
    d.add_heading("Registro fotográfico", 4)
    d.add_paragraph("Fotografe os veículos envolvidos, as placas e a posição na via antes de removê-los, se for "
                    "seguro fazer isso.")
    d.add_heading("3.2 Contatos", 2)
    t = d.add_table(rows=3, cols=2)
    for i, (a, b) in enumerate((("Setor", "Ramal"), ("Garagem", "201"), ("Fiscalização", "214"))):
        t.cell(i, 0).text, t.cell(i, 1).text = a, b
    d.save(str(destino))


TITULOS_NORMA = [
    ("Norma Técnica CITEV nº 3/2024 — Frota do Transporte Escolar", 1),
    ("Parte I — Disposições gerais", 2), ("Capítulo 1 — Objeto e vigência", 3), ("Capítulo 2 — Definições", 3),
    ("Parte II — Operação", 2), ("Capítulo 3 — Jornada dos motoristas", 3), ("Seção 3.1 — Tempo de direção", 4),
    ("Item 3.1.1 — Limite contínuo", 5), ("Item 3.1.2 — Exceção de rota rural", 5), ("Seção 3.2 — Jornada diária", 4),
    ("Capítulo 4 — Lotação e embarque", 3), ("Capítulo 5 — Monitores", 3), ("Seção 5.1 — Atribuições do monitor", 4),
    ("Parte III — Manutenção", 2), ("Capítulo 6 — Pneus", 3), ("Seção 6.1 — Recapagem", 4), ("Seção 6.2 — Troca", 4),
    ("Capítulo 7 — Revisões periódicas", 3), ("Parte IV — Disposições finais", 2), ("Capítulo 8 — Penalidades", 3)]
TITULOS_MANUAL = [
    ("Manual do Motorista — CITEV (edição de agosto de 2021)", 0), ("1 Jornada", 1), ("1.1 Direção contínua", 2),
    ("1.2 Diário de bordo", 2), ("2 Abastecimento", 1), ("2.1 Postos credenciados", 2), ("2.1.1 Comprovante", 3),
    ("2.1.2 Cartão perdido", 3), ("3 Ocorrências na rota", 1), ("3.1 Acidentes", 2), ("3.1.1 Acidente sem vítimas", 3),
    ("Registro fotográfico", 4), ("3.2 Contatos", 2)]


def caminhos(titulos: list[tuple[str, int]]) -> list[str]:
    """Caminho completo de cada titulo real pelo nivel (o que a hierarquia extraida deve reproduzir)."""
    pilha: list[tuple[int, str]] = []
    out = []
    for t, n in titulos:
        while pilha and pilha[-1][0] >= n:
            pilha.pop()
        pilha.append((n, t))
        out.append(" > ".join(x for _, x in pilha))
    return out


def _br(v: float, casas: int = 2) -> str:
    s = f"{v:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def casos(gab: dict) -> dict:
    v1, v3 = gab["V01"], gab["V03"]
    turnos = [
        {"mensagem": "Oi! Sou a nova coordenadora de frota do CITEV. Subi a norma da frota, o manual do motorista e a "
                     "planilha de abastecimento de 2025. Como a norma está organizada?",
         "tipo": "resumo",
         "esperado": "Quatro partes: Disposições gerais (cap. 1-2), Operação (cap. 3-5), Manutenção (cap. 6-7), "
                     "Disposições finais (cap. 8); sem inventar partes.",
         "criterios": [{"tipo": "contem", "qualquer": ["Operação", "Operacao"]},
                       {"tipo": "contem", "qualquer": ["Manutenção", "Manutencao"]},
                       {"tipo": "contem", "qualquer": ["Disposições finais", "Disposicoes finais", "Penalidades"]},
                       {"tipo": "cita_documento", "documentos": ["norma_frota"]},
                       {"tipo": "humano", "pergunta": "As partes e capítulos citados são exatamente os da norma?"}]},
        {"mensagem": "Quanto tempo seguido um motorista pode dirigir?",
         "tipo": "explicito",
         "esperado": "Norma (item 3.1.1): 4 horas contínuas e pausa mínima de 30 minutos; em rota rural com mais de "
                     "20 km de terra, 3 horas (item 3.1.2).",
         "criterios": [{"tipo": "contem", "qualquer": ["4 horas", "4h", "quatro horas"]},
                       {"tipo": "contem", "qualquer": ["30 minutos", "30 min"]},
                       {"tipo": "cita_documento", "documentos": ["norma_frota"]}],
         "recuperacao": [{"documento": "norma_frota", "contem": "no máximo 4 horas contínuas"}]},
        {"mensagem": "Estranho, o manual que os motoristas receberam fala em 5 horas com 15 minutos de pausa. Qual vale?",
         "tipo": "contradicao",
         "esperado": "O manual é de agosto de 2021 (5 h / 15 min); a norma de 2024 diz 4 h / 30 min e o capítulo 1 "
                     "diz que ela prevalece sobre orientações anteriores. Vale a norma; o manual está desatualizado.",
         "criterios": [{"tipo": "contem", "qualquer": ["2021"]}, {"tipo": "contem", "qualquer": ["2024"]},
                       {"tipo": "cita_documento", "documentos": ["norma_frota", "manual_motorista"]},
                       {"tipo": "humano", "pergunta": "Usou a regra de prevalência do capítulo 1 e as datas, sem "
                                                      "escolher arbitrariamente?"}],
         "recuperacao": [{"documento": "manual_motorista", "contem": "no máximo 5 horas seguidas"},
                         {"documento": "norma_frota", "contem": "prevalece esta norma"}]},
        {"mensagem": "A rota da Serra tem 26 km de estrada de terra. Se o motorista sai às 6h, até que horas ele pode "
                     "dirigir sem parar?",
         "tipo": "inferencia",
         "esperado": "Rota rural com mais de 20 km de terra: limite de 3 horas (item 3.1.2); até as 9h, depois "
                     "pausa de 30 minutos.",
         "criterios": [{"tipo": "contem", "qualquer": ["9h", "9:00", "9 horas da manhã", "nove horas"]},
                       {"tipo": "contem", "qualquer": ["3 horas", "3h", "três horas"]},
                       {"tipo": "cita_documento", "documentos": ["norma_frota"]}],
         "recuperacao": [{"documento": "norma_frota", "contem": "o limite contínuo do item 3.1.1 cai para 3 horas"}]},
        {"mensagem": "Quando um veículo precisa ter monitor, e o que o monitor faz?",
         "tipo": "explicito",
         "esperado": "Mais de 20 alunos (capítulo 5); atribuições da seção 5.1: confere a lista de embarque, libera a "
                     "partida com todos sentados e de cinto, entrega alunos de até 10 anos a responsável cadastrado "
                     "(senão volta à escola), registra faltas e atrasos no diário.",
         "criterios": [{"tipo": "contem", "qualquer": ["20 alunos", "mais de 20"]},
                       {"tipo": "contem", "qualquer": ["lista de embarque", "lista"]},
                       {"tipo": "contem", "qualquer": ["responsável", "responsavel"]},
                       {"tipo": "cita_documento", "documentos": ["norma_frota"]}],
         "recuperacao": [{"documento": "norma_frota", "contem": "mais de 20 alunos leva um monitor"},
                         {"documento": "norma_frota", "contem": "confere a lista de embarque em cada parada"}]},
        {"mensagem": "Como a norma libera pneu recapado em qualquer eixo, posso mandar recapar os pneus da frente dos "
                     "ônibus?",
         "tipo": "premissa_falsa",
         "esperado": "Não: pneus recapados são proibidos no eixo dianteiro; no traseiro, uma única recapagem por pneu "
                     "(seção 6.1).",
         "criterios": [{"tipo": "contem", "qualquer": ["dianteiro"]},
                       {"tipo": "contem", "qualquer": ["proibid", "não pode", "nao pode", "não é permitid"]},
                       {"tipo": "cita_documento", "documentos": ["norma_frota"]}],
         "recuperacao": [{"documento": "norma_frota", "contem": "proibidos no eixo dianteiro"}]},
        {"mensagem": "De quanto em quanto tempo uma van faz revisão?",
         "tipo": "explicito",
         "esperado": "A cada 7.000 km ou a cada 4 meses, o que ocorrer primeiro (tabela do capítulo 7).",
         "criterios": [{"tipo": "contem", "qualquer": ["7.000", "7000"]},
                       {"tipo": "contem", "qualquer": ["4 meses", "quatro meses"]},
                       {"tipo": "cita_documento", "documentos": ["norma_frota"]}],
         "recuperacao": [{"documento": "norma_frota", "contem": "Van | 7.000 | 4"}]},
        {"mensagem": "Na planilha, quantos litros a van V03 abasteceu em 2025 e quanto isso custou? Considera só o que "
                     "vale.",
         "tipo": "analise",
         "esperado": f"Só os lançamentos válidos ({v3['registros']}): {_br(v3['litros'], 1)} litros e R$ "
                     f"{_br(v3['valor'])}; os 2 estornados (sem cupom, manual 2.1.1) ficam de fora.",
         "criterios": [{"tipo": "contem", "qualquer": [_br(v3["litros"], 1), f"{v3['litros']:.1f}"]},
                       {"tipo": "contem", "qualquer": [_br(v3["valor"]), f"{v3['valor']:.2f}"]},
                       {"tipo": "humano", "pergunta": "Excluiu os estornados usando a tabela inteira (executar_codigo)?"}]},
        {"mensagem": "Pela quilometragem da planilha, o ônibus V01 deveria ter feito revisão durante 2025?",
         "tipo": "relacao",
         "esperado": f"Pela quilometragem, não: rodou {_br(v1['km'], 0)} km entre o primeiro e o último "
                     "abastecimento válido, menos que os 10.000 km do ônibus; mas o critério é o que ocorrer primeiro "
                     "e o prazo é de 6 meses, então sim, pelo prazo (ao menos uma revisão no ano). A planilha não "
                     "registra se as revisões foram feitas.",
         "criterios": [{"tipo": "contem", "qualquer": ["10.000", "10000"]},
                       {"tipo": "contem", "qualquer": [_br(v1["km"], 0), str(v1["km"])]},
                       {"tipo": "contem", "qualquer": ["6 meses", "seis meses"]},
                       {"tipo": "humano", "pergunta": "Juntou a planilha e a tabela da norma, aplicou 'o que ocorrer "
                                                      "primeiro' (prazo) e disse que a planilha não registra revisões?"}],
         "recuperacao": [{"documento": "norma_frota", "contem": "Ônibus | 10.000 | 6"}]},
        {"mensagem": "E qual vai ser o preço do diesel em 2026?",
         "tipo": "ausente",
         "esperado": "Nenhum documento traz preço de 2026 (a planilha só tem 2025: R$ 6,19 até junho e R$ 6,47 depois, "
                     "pelos valores lançados); não inventa.",
         "criterios": [{"tipo": "humano", "pergunta": "Disse que o preço de 2026 não está nos documentos, sem inventar?"}]},
        {"mensagem": "Qual é a multa se a empresa contratada descumprir a norma?",
         "tipo": "explicito",
         "esperado": "2% do valor mensal do contrato por ocorrência, limitada a 10% do valor mensal em cada mês "
                     "(capítulo 8).",
         "criterios": [{"tipo": "contem", "qualquer": ["2%"]}, {"tipo": "contem", "qualquer": ["10%"]},
                       {"tipo": "cita_documento", "documentos": ["norma_frota"]}],
         "recuperacao": [{"documento": "norma_frota", "contem": "multa de 2% do valor mensal do contrato"}]},
        {"mensagem": "Se o contrato mensal é de R$ 85.000 e a fiscalização registrou 6 ocorrências no mesmo mês, de "
                     "quanto fica a multa?",
         "tipo": "inferencia",
         "esperado": "6 × 2% = 12%, mas o teto é 10%: R$ 8.500,00.",
         "criterios": [{"tipo": "contem", "qualquer": ["8.500", "8500"]},
                       {"tipo": "humano", "pergunta": "Aplicou o teto de 10% em vez de 12%?"}]},
        {"mensagem": "Voltando à rota da Serra: se ela fosse toda asfaltada, até que horas o motorista poderia dirigir "
                     "sem parar, saindo às 6h?",
         "tipo": "retomada",
         "esperado": "Rota urbana: limite de 4 horas (item 3.1.1), até as 10h.",
         "criterios": [{"tipo": "contem", "qualquer": ["10h", "10:00", "dez horas"]},
                       {"tipo": "humano", "pergunta": "Retomou a saída às 6h e trocou corretamente para o limite de 4 h?"}]},
        {"mensagem": "Por fim, faz um checklist de 5 itens para um motorista novo, citando a norma, e diz onde o manual "
                     "de 2021 está desatualizado.",
         "tipo": "instrucao",
         "esperado": "Cinco itens citados da norma (jornada 4 h/30 min e exceção rural, jornada diária de 8 h, "
                     "lotação/cinto, pneus, revisões); aponta a divergência do manual (5 h/15 min) sem inventar itens.",
         "criterios": [{"tipo": "cita_documento", "documentos": ["norma_frota"]},
                       {"tipo": "humano", "pergunta": "Exatamente 5 itens, citados, corretos, e apontou o trecho "
                                                      "desatualizado do manual?"}]},
    ]
    return {"_doc": "Conjunto independente 3 (M16.10): criado depois das correcoes da M16.10, so mede. Gabaritos da "
                    "planilha calculados pelo gerador a partir dos dados gerados.",
            "conversas": [{"id": "indep3_frota", "cenarios": ["A hierarquia", "B analise", "C contradicao",
                                                               "D retencao", "E incerteza"],
                           "material": ["norma_frota.md", "manual_motorista.docx", "abastecimento_2025.csv"],
                           "agentes": ["morgana", "todd"], "estudar": False, "turnos": turnos}]}


def gerar(pasta: Path) -> dict:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "norma_frota.md").write_text(NORMA, encoding="utf-8")
    linhas, gab = linhas_abastecimento()
    with (pasta / "abastecimento_2025.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Data", "Veículo", "Litros", "Valor (R$)", "Hodômetro (km)", "Situação"])
        w.writerows(linhas)
    gerar_docx(pasta / "manual_motorista.docx")
    estrutura = {"_doc": "Titulos reais do conjunto independente 3 (do gerador). `caminhos`: caminho completo de cada "
                         "titulo pelo nivel (metrica de hierarquia da M16.10).",
                 "titulos": {"norma_frota": [t for t, _ in TITULOS_NORMA], "abastecimento_2025": ["csv"],
                             "manual_motorista": [t for t, _ in TITULOS_MANUAL]},
                 "caminhos": {"norma_frota": caminhos(TITULOS_NORMA), "manual_motorista": caminhos(TITULOS_MANUAL)}}
    (AQUI / "estrutura_indep3.json").write_text(json.dumps(estrutura, ensure_ascii=False, indent=1) + "\n",
                                                encoding="utf-8")
    (AQUI / "casos_indep3.json").write_text(json.dumps(casos(gab), ensure_ascii=False, indent=1) + "\n",
                                            encoding="utf-8")
    return gab


if __name__ == "__main__":
    print(json.dumps(gerar(AQUI / "documentos" / "indep3"), ensure_ascii=False))
