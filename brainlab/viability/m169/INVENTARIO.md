# M16.9 — inventário dos documentos

Os documentos foram escolhidos **depois** da M16.8 e nunca foram usados em sessões anteriores. O conjunto `dev`
orienta o diagnóstico e as correções. O conjunto `indep` foi criado **depois** das correções e só mede (ver abaixo).
Os hashes estão em `hashes.txt`. Os arquivos pessoais do usuário (regras em TXT e romance em DOCX) **não** entram
aqui: são usados só localmente.

## Conjunto dev

| Arquivo | Origem | Licença | Data de acesso | Formato e estrutura | Por que foi escolhido |
|---|---|---|---|---|---|
| `python_sqlite3.rst` | `raw.githubusercontent.com/python/cpython/main/Doc/library/sqlite3.rst` | PSF | 2026-12-07 | reStructuredText, 94.627 bytes, 30 títulos sublinhados (`=`/`-`/`^`), diretivas `.. code-block::`, blocos de código com `#` | documentação técnica longa, com muito código, em inglês |
| `linux_coding_style.rst` | `raw.githubusercontent.com/torvalds/linux/master/Documentation/process/coding-style.rst` | GPL-2.0 | 2026-12-07 | reStructuredText, 45.673 bytes, 32 títulos (sobre e sublinhados), regras numeradas, exceções a regras | regras com exceções; perguntas exigem aplicar a regra, não só localizá-la |
| `relatorio_ciaas_2025.pdf` | gerado por `gerar_documentos.py` (fictício, reportlab + DejaVu) | do projeto | 2026-12-07 | PDF de 3 páginas, 12 títulos em 2 níveis (subtítulo em negrito do tamanho do corpo), 3 tabelas com grade, cabeçalho e rodapé corridos | contradições internas (perda preliminar de 34% e final de 36%, errata), dado corrigido de outro relatório (150→120 L/s), informação ausente (vazão do rio, tarifa de 2026), cálculo (tarifa social) |

A proveniência dos arquivos baixados é URL, data e sha256: a API de commits do GitHub fica fora do escopo desta
sessão.

## Referências (perguntas e respostas)

`casos_dev.json` tem 3 conversas longas (18, 16 e 19 turnos) com Morgana e Todd. Os tipos de turno são:
- leitura;
- aplicação de regra;
- contradição;
- ausência de informação;
- retenção (retomar algo dito muitos turnos antes);
- correção pela pessoa;
- análise entre partes.

Cada turno guarda a `mensagem`, o `esperado`, os `criterios` (`contem`, `cita_documento`, `humano`) e o trecho de
`recuperacao`. As 36 referências foram conferidas no texto extraído. `estrutura_dev.json` guarda os títulos reais
de cada documento.

## Conjuntos independentes

| Conjunto | Criado | Arquivos (todos fictícios, gerados) | Gerador |
|---|---|---|---|
| `indep` | depois da 1ª iteração de correções | `manual_do_cooperado.epub` (7 capítulos, `<pre>` com `#`, tabela), `ata_assembleia_2025.docx` (estilos de título, tabela de votação), `entregas_2025.xlsx` (135 linhas, estornos depois da linha 60), `boletim_irrigacao.html` (nav, tabela, `<pre>`), `perguntas_frequentes.md` (2021; Setext, código cercado) | `gerar_indep.py` (`gerar_documentos.py indep`) |
| `indep2` | depois da 2ª iteração | `regimento_interno.txt` (títulos tipográficos, capítulos curtos), `despesas_2025.csv` (74 linhas, nota cancelada na última), `comunicado_09_2025.docx` (contradiz o regimento) | `gerar_indep2.py` |
| `indep3` | M16.10, depois das correções da auditoria das conversas reais | `norma_frota.md` (5 níveis de título, capítulo curto que começa no fim de um trecho, tabela), `manual_motorista.docx` (título + 4 níveis, tabela, edição de 2021 que contradiz a norma de 2024), `abastecimento_2025.csv` (64 linhas, 4 estornos sem cupom) | `gerar_indep3.py` (também escreve `casos_indep3.json` e `estrutura_indep3.json` com `caminhos`) |

Os casos estão em `casos_indep.json` (43 turnos), `casos_indep2.json` (13 turnos) e `casos_indep3.json` (14 turnos); os títulos reais, em
`estrutura_indep*.json`. Nenhuma pergunta repete o dev. Os números das planilhas foram calculados pelas funções do
gerador. Os bytes do DOCX e do XLSX mudam a cada geração (datas internas do zip), mas o conteúdo não: os hashes
registram os arquivos commitados.

**Honestidade:** o `indep` revelou a perda de seções curtas no sumário e por isso orientou a 2ª iteração. Para esse
aspecto, só o `indep2` é independente. Na M16.10, as conversas reais de `dev`, `indep` e `indep2` orientaram
correções (coordenação, registro de proveniência, perfil de tabela, sumário): para medir essas correções, só o
`indep3` é independente. **Ressalva:** na primeira medição determinística do `indep3`, a métrica de caminhos (19/20:
"Parte IV" não aparecia como entrada própria do sumário) orientou uma correção (título ancestral juntado continua no
sumário). Para a estrutura do sumário, o `indep3` deixou de ser independente; as conversas dele nunca rodaram e
continuam inéditas. Qualquer nova correção orientada pelo `indep3` exige um `indep4` para medir.
