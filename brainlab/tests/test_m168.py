"""M16.8 — testes DETERMINISTICOS das correcoes estruturais (nao provam inteligencia; a prova e a bateria com modelo
real: viability/m168_bateria.py)."""
from __future__ import annotations

import json

import httpx

from campanario_nucleo.coletivo import COORD, Coordenador
from campanario_nucleo.conhecimento.ingest import parse_file
from campanario_nucleo.conhecimento.store import KnowledgeStore
from campanario_nucleo.llm import OllamaBackend


MD = """# Protocolo Teste

## 1. Envio

O sensor envia leituras periodicamente.

### 1.1 Repeticao

Sem confirmacao em dois segundos, o quadro e repetido ate tres vezes.

#hashtag nao e titulo

## 2. Fim

Encerramento definitivo em 1961.
"""


def test_markdown_secao_e_caminho_de_titulos(tmp_path):
    p = tmp_path / "proto.md"
    p.write_text(MD, encoding="utf-8")
    secs = [b.section for b in parse_file(p, prefer_docling=False).blocks]
    assert "Protocolo Teste > 1. Envio > 1.1 Repeticao" in secs
    assert "Protocolo Teste > 2. Fim" in secs           # o irmao fecha o nivel de baixo
    assert not any("hashtag" in (s or "") for s in secs)  # '#' sem espaco nao e titulo (CommonMark)


def test_docx_secao_e_caminho_de_titulos(tmp_path):
    import docx
    d = docx.Document()
    d.add_heading("Livro", 0)
    d.add_heading("Parte 1", 1)
    d.add_heading("Capitulo A", 2)
    d.add_paragraph("Texto do capitulo A.")
    d.add_heading("Parte 2", 1)
    d.add_paragraph("Texto da parte 2.")
    p = tmp_path / "livro.docx"
    d.save(p)
    secs = [b.section for b in parse_file(p).blocks]
    assert "Livro > Parte 1 > Capitulo A" in secs and "Livro > Parte 2" in secs


def test_trecho_sem_o_nome_do_assunto_e_achado_pelo_caminho(tmp_path):
    """O trecho que responde nao repete o nome do assunto (so o titulo do documento o tem): o caminho de secao
    entra no indice e o trecho que responde passa a frente do trecho do titulo (antes, so ele tinha esses termos)."""
    st = KnowledgeStore(tmp_path / "kb.sqlite3")
    a = tmp_path / "estrada.md"
    enche = " Os registros desse periodo foram conservados em livros de bordo, mapas e correspondencia." * 4
    a.write_text("# Estrada de Ferro Serra Azul\n\n"
                 + "".join(f"## {t}\n\n{x}{enche}\n\n" for t, x in (
                     ("Origem", "Fundada por cafeicultores em 1880."),
                     ("Expansao", "Chegou ao porto em 1910."),
                     ("Fechamento", "O ultimo trem circulou em 1961, data oficial do fechamento."))),
                 encoding="utf-8")
    b = tmp_path / "memorias.md"      # relato com as mesmas palavras da pergunta, sem o nome do assunto
    b.write_text("# Memorias\n\n## Fim\n\nA estrada de ferro fechou para mim em 1959." + enche + "\n\n"
                 "## Depois\n\nVirei pedreiro na cidade." + enche + "\n", encoding="utf-8")
    st.add_file(a, prefer_docling=False)
    st.add_file(b, prefer_docling=False)
    for n, tema in enumerate(("receitas de pao", "manual da bomba", "regras do clube", "ensaio sobre o tempo",
                              "guia de aves", "catalogo de pecas")):   # biblioteca com outros assuntos (IDF real)
        f = tmp_path / f"outro{n}.md"
        f.write_text(f"# {tema}\n\n## Parte\n\nTexto sobre {tema}." + enche + "\n", encoding="utf-8")
        st.add_file(f, prefer_docling=False)
    hits = [h.text for h in st.search("Quando a Estrada de Ferro Serra Azul fechou?", k=6)]
    alvo = next(i for i, t in enumerate(hits) if "ultimo trem" in t)
    titulo = next(i for i, t in enumerate(hits) if t.startswith("# Estrada"))
    # antes: o trecho do titulo (so ele tinha o nome) vinha antes do que responde; o relato com as palavras exatas
    # da pergunta ainda pode vir antes (limite lexical medido; os embeddings ajudam no PC de referencia)
    assert alvo < titulo and alvo <= 1


def test_coordenador_null_e_pessoa_nao_sao_agentes():
    assert "A pessoa nunca e \"proximo\"" in COORD and "sem aspas" in COORD
    ativos = [{"agente": "morgana", "nome": "Morgana", "resumo": "", "iniciativa": 50},
              {"agente": "todd", "nome": "Todd", "resumo": "", "iniciativa": 50}]
    for saida in ('{"proximo": "null"}', '{"proximo": null}', '{"proximo": "Pessoa", "foco": "x"}',
                  '{"proximo": "None"}'):
        c = Coordenador(lambda m, s=saida: s)
        assert c.proximo(ativos, ["[Pessoa]: oi", "[Morgana]: ola"], ["morgana"], "morgana", 5, "Pessoa") is None
    c = Coordenador(lambda m: json.dumps({"proximo": "Todd", "foco": "reagir"}))
    assert c.proximo(ativos, ["[Pessoa]: oi", "[Morgana]: ola"], ["morgana"], "morgana", 5, "Pessoa")["proximo"] == "todd"


def test_semente_so_quando_definida(monkeypatch):
    enviados = []

    class _R:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def iter_lines(self):
            yield json.dumps({"message": {"content": "ok"}, "done": True})

    def stream(method, url, json=None, timeout=None):  # noqa: A002
        enviados.append(json)
        return _R()
    monkeypatch.setattr(httpx, "stream", stream)
    b = OllamaBackend("m")
    b._no_think = True
    b.chat([{"role": "user", "content": "x"}])
    b.seed = 7
    b.chat([{"role": "user", "content": "x"}])
    assert "seed" not in enviados[0]["options"] and enviados[1]["options"]["seed"] == 7
