# M17 E2 — Conhecimento

## Reaproveitado da V3
- **Ingestão** (`conhecimento/ingest.py`):
  - PDF por colunas e com caminho de títulos;
  - Docling opcional;
  - TXT, MD, RST e HTML/EPUB/JSON.
- **Busca híbrida** BM25 + embeddings com RRF (`store.search`).
- **Estudo** de documento (M16.6/M16.7: fichas conferidas, evidência literal).
- **Sumário** sem amostragem (`tools._mapa`).

Tudo isso foi medido nas M16.x e continua igual.

## Novo
| Item | Onde | Para quê |
|---|---|---|
| Busca conduzida pelo sistema | `v4/recuperacao.py` | A consulta não depende da iniciativa do modelo |
| Estado documental | `service.estado_documental`, `GET /api/documentos/{id}/estado` | Trechos, indexação lexical e semântica, estudo, avisos e metadados de cada documento |
| Metadados de autoridade | `store.set_metadados`, `PUT /api/documentos/{id}/metadados` | Versão, data, autoridade, autor e "substituído por", **informados pela pessoa**. Aparecem no cabeçalho de cada trecho (`tools._origin`). O sistema não inventa hierarquia. |
| Fórmulas em planilhas | `ingest._formulas_xlsx` | Uma célula com fórmula sem valor salvo no arquivo é avisada (título do bloco e `doc.warnings`), não tratada como vazia |
| Estudo sob demanda | `motor.contexto_estudo` (`Settings.estudo_automatico`) | A estratégia "estudo" usa o sumário e inicia o estudo em segundo plano se faltar |

## Medido [D]
- Gabarito m168 (dev+val): 16/16 itens.
- Fatos m169, só lexical: 113/147.

## Pendente [R]
- A busca com embeddings no PC de referência.
- A acurácia documental final (experimentos B e C).
