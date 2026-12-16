"""rc10: gera as planilhas da Frente C (conjunto novo; nada aqui orientou correcao) e o gabarito calculado.
Deterministico (semente fixa). Uso: python viability/rc10/gerar_planilhas.py"""
from __future__ import annotations

import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

AQUI = Path(__file__).parent
DOCS = AQUI / "documentos"


def feira():
    rnd = random.Random(1014)
    barracas = ["Banca da Rosa", "Sitio Boa Vista", "Horta do Ze", "Quitanda Lima", "Familia Okada"]
    produtos = {"folhas": ["alface", "couve", "rucula"], "frutas": ["banana", "laranja", "mamao", "goiaba"],
                "legumes": ["abobora", "cenoura", "beterraba"], "temperos": ["cheiro-verde", "manjericao"],
                "ovos": ["ovos caipira"]}
    linhas = []
    for i in range(1, 241):
        cat = rnd.choices(list(produtos), weights=[24, 30, 22, 14, 10])[0]
        mes = rnd.randint(1, 12)
        dia = rnd.randint(1, 28)
        q = rnd.randint(1, 12)
        preco = {"folhas": 3.5, "frutas": 6.0, "legumes": 5.0, "temperos": 2.5, "ovos": 18.0}[cat]
        valor = round(q * preco * rnd.uniform(0.9, 1.2), 2)
        sit = "estornada" if rnd.random() < 0.06 else "paga"
        linhas.append({"venda": i, "data": f"2026-{mes:02d}-{dia:02d}", "barraca": rnd.choice(barracas),
                       "produto": rnd.choice(produtos[cat]), "categoria": cat, "quantidade": q,
                       "valor": f"{valor:.2f}", "situacao": sit})
    with (DOCS / "vendas_feira_2026.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)
    pagas = [r for r in linhas if r["situacao"] == "paga"]
    qcat = Counter()
    for r in pagas:
        qcat[r["categoria"]] += r["quantidade"]
    julho = round(sum(float(r["valor"]) for r in pagas if r["data"][5:7] == "07"), 2)
    maior = max(pagas, key=lambda r: float(r["valor"]))
    vb = Counter(r["barraca"] for r in pagas)
    return {"linhas": len(linhas), "estornadas": len(linhas) - len(pagas),
            "quantidade_por_categoria_pagas": dict(qcat.most_common()),
            "categoria_mais_vendida": qcat.most_common(1)[0][0],
            "valor_julho_pagas": julho, "maior_venda": {"valor": maior["valor"], "barraca": maior["barraca"],
                                                         "venda": maior["venda"]},
            "vendas_por_barraca_pagas": dict(vb.most_common())}


def inventario():
    import openpyxl
    rnd = random.Random(2026)
    setores = ["Cozinha", "Jardinagem", "Marcenaria", "Limpeza"]
    itens = ["pa", "enxada", "serrote", "martelo", "regador", "vassoura", "panela grande", "trena", "furadeira"]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Inventario"
    ws.append(["codigo", "item", "setor", "situacao", "responsavel"])
    linhas = []
    for i in range(1, 121):
        sit = rnd.choices(["disponivel", "emprestada", "em conserto"], weights=[60, 30, 10])[0]
        r = [f"F{i:03d}", rnd.choice(itens), rnd.choice(setores), sit, rnd.choice(["Ana", "Davi", "Rita", "Joel"])]
        ws.append(r)
        linhas.append(r)
    wb.save(DOCS / "inventario_ferramentas.xlsx")
    emp = [r for r in linhas if r[3] == "emprestada"]
    por = defaultdict(int)
    for r in emp:
        por[r[2]] += 1
    return {"linhas": len(linhas), "emprestadas": len(emp),
            "emprestadas_por_setor": dict(sorted(por.items(), key=lambda x: -x[1])),
            "setor_mais_emprestado": max(por, key=por.get)}


if __name__ == "__main__":
    DOCS.mkdir(exist_ok=True)
    g = {"vendas_feira_2026.csv": feira(), "inventario_ferramentas.xlsx": inventario()}
    (AQUI / "gabarito_planilhas.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(g, ensure_ascii=False, indent=1))
