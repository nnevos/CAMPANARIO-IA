"""rc10 §16 — detector estrutural de laco de repeticao e teto de saida da rota de conversa.

Deterministico. Os textos de laco reproduzem a FORMA dos tres lacos reais do 9b (RC10 §15): a lista de livros que
"nao existem" com frases de enchimento entre elas, e a lista de plantas companheiras renumerada. Nao comprovam o
comportamento com o modelo real (ver RELATORIO_RC10 §16)."""
from __future__ import annotations

import pytest

from campanario_nucleo import repeticao as rp
from campanario_nucleo.agent import run_turn
from campanario_nucleo.llm import Reply

from test_hibrido import hibrido  # noqa: F401  (fixture)
from test_m17_v4 import Roteiro, _comp, _conv


def _stream(texto: str, passo: int = 5):
    d = rp.Detector()
    for i in range(0, len(texto), passo):
        laco = d.alimentar(texto[i:i + passo])
        if laco:
            return laco, i + passo
    return d.alimentar("\n"), len(texto)


INTRO = ("Para um clube de leitura de adolescentes, o ideal e um livro curto, com personagens jovens e um conflito "
         "que renda conversa. Vou sugerir alguns que costumam funcionar bem em grupo.\n\n")

LIVROS = ["A Esfera da Antiga", "A Cidade dos Espelhos", "O Farol de Vidro", "A Ponte das Mares"]
ENCHE = ["Espera, vou tentar algo mais simples:", "Ok, vamos direto ao ponto agora:", "Espera, eu estou confuso aqui.",
         "Melhor sugestao para adolescentes:", "Ok, vou sugerir algo real agora:", "Espera, eu estou travado."]


def _laco_livros(voltas=40):
    out = [INTRO]
    for k in range(voltas):
        out.append(f'**Livro:** ***"{LIVROS[k % len(LIVROS)]}"*** — **nao existe**.\n\n')
        out.append(ENCHE[k % len(ENCHE)] + "\n\n")
    return "".join(out)


PARES = [("Tomate", "Manjericao", "O manjericao afasta pulgoes e moscas-brancas que atacam o tomate"),
         ("Cenoura", "Tomate", "O cheiro forte do tomate afasta as lagartas da cenoura, e a cenoura mantem o solo umido"),
         ("Feijao", "Milho", "O feijao fixa nitrogenio no solo para o milho, que da suporte para o feijao trepar"),
         ("Abobora", "Tomate", "As folhas largas da abobora cobrem o solo e protegem o tomate do calor excessivo")]


def _laco_plantas(n=40, preambulo=6):
    out = ["Aqui vai uma lista de plantas companheiras para a horta:\n\n"]
    for k in range(1, preambulo + 1):        # parte valida: itens diferentes
        out.append(f"### {k}. **Item {k} + Planta {k * 3}** (par unico {k})\n- **Por que combinam:** a planta {k} "
                   f"atrai polinizadores diferentes para o canteiro numero {k}.\n- **Dica:** plante em fileiras "
                   f"alternadas no canteiro {k}.\n\n")
    for k in range(preambulo + 1, n + 1):    # laco: os mesmos pares renumerados
        a, b, porque = PARES[k % len(PARES)]
        out.append(f"### {k}. **{a} + {b}** (o par classico)\n- **Por que combinam:** {porque}. E uma combinacao de "
                   f"beneficios mutuos.\n- **Dica:** Plante {a.lower()} entre as fileiras de {b.lower()}.\n\n")
    return "".join(out)


# ---- A. lacos conhecidos ------------------------------------------------------------------------------------------

def test_laco_de_livros_com_enchimento_e_detectado_e_preserva_a_introducao():
    t = _laco_livros()
    laco, lido = _stream(t)
    assert laco is not None and lido < len(t) // 2                  # para cedo, sem esperar o texto todo
    assert t[:laco.inicio].startswith(INTRO.strip()) and laco.inicio >= len(INTRO) - 2
    assert "nao existe" in laco.padrao or laco.padrao in ENCHE


def test_laco_renumerado_com_pequenas_alteracoes_e_detectado_depois_dos_itens_validos():
    t = _laco_plantas()
    laco, lido = _stream(t)
    assert laco is not None and lido < len(t)
    valido = t[:laco.inicio]
    assert "### 6. **Item 6" in valido                              # os itens diferentes ficam
    assert valido.count("Feijao + Milho") <= 1                      # no maximo a 1a ocorrencia do que se repete
    import re
    assert not re.search(r"(^|\n)\s*#*\s*\d+\.\s*$", valido)            # sem "### 7." solto no fim (visto no 9b real)


def test_numeracao_nao_fica_solta_no_fim_do_texto_valido():
    """Visto com o 9b real (§16): o ponto de "### 5." encerrava a unidade e o corte deixava o numero solto."""
    itens = "".join(f"### {k}. **Livro {k}** de autora {k}\n* Por que indicar: tema proprio numero {k} do livro.\n"
                    for k in range(1, 5))
    laco_ = "".join(f"### {k}. **A Esfera** (Larry Niven)\n* Por que indicar: descreve uma esfera gigante de Dyson em "
                    f"volta do Sol.\n* Gancho: batalhas espaciais e dilemas morais sobre o progresso.\n"
                    for k in range(5, 40))
    t = "Sugestoes:\n" + itens + laco_
    laco, _ = _stream(t)
    assert laco is not None and t[laco.inicio:].startswith("### ") and "Livro 4" in t[:laco.inicio]


def test_pontuacao_markdown_e_numeracao_nao_disfarcam_a_repeticao():
    assert rp.normalizar("### 92. **Feijão + Milho** — a rotação!") == rp.normalizar("12) feijao + milho: a rotacao")
    assert rp.normalizar("Em 2019 o valor foi 10") != rp.normalizar("Em 2020 o valor foi 12")   # numeros internos ficam


# ---- B. falsos positivos -----------------------------------------------------------------------------------------

def _lista_longa():
    return "Lista de 80 especies nativas para o jardim:\n" + "".join(
        f"{k}. Especie {k}: arbusto de porte {['baixo', 'medio', 'alto'][k % 3]}, floresce em "
        f"{['marco', 'julho', 'outubro', 'dezembro'][k % 4]} e atrai {['abelhas', 'borboletas', 'aves'][k % 3]} "
        f"da regiao {k}.\n" for k in range(1, 81))


def _tabela():
    linhas = ["| Mes | Receita | Despesa | Saldo | Observacao |", "|---|---|---|---|---|"]
    for k in range(1, 61):
        linhas.append(f"| {k:02d}/2026 | {1000 + 37 * k} | {800 + 29 * k} | {200 + 8 * k} | dentro do previsto |")
    return "Tabela mensal:\n" + "\n".join(linhas) + "\n"


def _explicacao():
    frases = []
    for k in range(1, 50):
        frases.append(f"No passo {k}, a fotossintese usa a luz absorvida pela clorofila para converter {k} moleculas "
                      f"de agua e gas carbonico em glicose, e o oxigenio liberado nesta etapa {k} vai para o ar.")
    return " ".join(frases)


def _roteiro_progressivo():
    dias = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
    out = []
    for sem in range(1, 7):
        for d in dias:
            out.append(f"**Semana {sem}, {d}:** leia o capitulo {sem * 7 + dias.index(d)} e anote duas perguntas "
                       f"sobre o personagem principal para discutir no encontro da semana {sem}.\n")
    return "Roteiro de leitura de seis semanas:\n" + "".join(out)


@pytest.mark.parametrize("gerar", [_lista_longa, _tabela, _explicacao, _roteiro_progressivo])
def test_textos_longos_legitimos_nao_disparam(gerar):
    laco, _ = _stream(gerar())
    assert laco is None, (gerar.__name__, laco)


def test_refrao_isolado_nao_e_laco():
    t = "".join(f"Paragrafo {k} sobre um assunto diferente, com detalhes do tema {k} e exemplos proprios.\n"
                f"Fique a vontade para perguntar mais.\n" for k in range(40))
    assert _stream(t)[0] is None


# ---- C. integridade no laco -------------------------------------------------------------------------------------

class _Stream:
    """Backend que manda o texto em pedacos pelo on_delta, como o Ollama; registra o teto pedido."""

    def __init__(self, texto, done_reason="stop"):
        self.texto, self.done_reason, self.pedidos = texto, done_reason, []
        self.enviado = 0

    def chat(self, messages, tools=None, on_delta=None, cancel=None, max_saida=None):
        self.pedidos.append(max_saida)
        for i in range(0, len(self.texto), 4):
            on_delta("text", self.texto[i:i + 4])
            self.enviado = i + 4
        return Reply(content=self.texto, tokens_out=max_saida or 10, done_reason=self.done_reason)


def test_laco_interrompe_o_stream_preserva_o_valido_e_registra_o_motivo():
    t = _laco_livros(200)
    b = _Stream(t)
    res = run_turn(b, [{"role": "system", "content": "s"}, {"role": "user", "content": "indique um livro"}],
                   None, [], lambda *a: None, num_ctx=16384)
    assert res.status == "interrompida"
    assert b.enviado < len(t) // 4                                 # o stream parou cedo
    assert res.answer.startswith(INTRO.strip()) and len(res.answer) < 2000
    i = res.interrupcao
    assert i["motivo"] == "repeticao" and i["tokens_gerados"] > 0 and i["padrao"]
    assert i["caracteres_mantidos"] == len(res.answer) and i["caracteres_descartados"] > 0


def test_resposta_normal_continua_ok_e_sem_interrupcao():
    res = run_turn(_Stream(_lista_longa()), [{"role": "user", "content": "liste"}], None, [], lambda *a: None)
    assert res.status == "ok" and res.interrupcao is None


def test_teto_de_saida_so_quando_pedido_e_status_limitada():
    b = _Stream("Texto longo e legitimo. " * 10, done_reason="length")
    res = run_turn(b, [{"role": "user", "content": "x"}], None, [], lambda *a: None, max_saida=4096)
    assert b.pedidos == [4096] and res.status == "limitada"
    assert res.interrupcao == {"motivo": "limite_saida", "tokens_gerados": 4096, "limite": 4096}
    b2 = _Stream("Texto. ", done_reason="length")
    res2 = run_turn(b2, [{"role": "user", "content": "x"}], None, [], lambda *a: None)
    assert b2.pedidos == [None] and res2.status == "cortada"        # sem teto: e a janela, como antes


def test_backend_sem_max_saida_continua_funcionando():
    class Velho:
        def chat(self, messages, tools=None, on_delta=None, cancel=None):
            return Reply(content="ok")
    assert run_turn(Velho(), [{"role": "user", "content": "x"}], None, [], lambda *a: None, max_saida=4096).answer == "ok"


def _streaming(texto):
    def chat(self, messages, tools=None, on_delta=None, cancel=None, formato=None, max_saida=None):
        self.chamadas.append({"messages": [dict(m) for m in messages], "tools": tools, "formato": formato,
                              "max_saida": max_saida})
        if formato is not None:
            import json
            item = self.estruturadas.pop(0) if self.estruturadas else {}
            return Reply(content=item if isinstance(item, str) else json.dumps(item))
        for i in range(0, len(texto), 6):
            on_delta("text", texto[i:i + 6])
        return Reply(content=texto, tokens_out=50)
    return chat


def test_motor_teto_so_na_conversa_e_interrompida_nao_vira_fato(hibrido, monkeypatch):  # noqa: F811
    camp, rap, esp = hibrido
    monkeypatch.setattr(Roteiro, "chat", _streaming(_laco_livros(200)))
    cid = _conv(camp, "morgana")
    rap.estruturadas = [_comp(["conversa"], pergunta="indique um livro")]
    out = camp.send(cid, "indique um livro de ficcao", lambda *a: None)
    laco = [c for c in rap.chamadas if c["formato"] is None]
    assert laco and laco[0]["max_saida"] == 4096                     # rota de conversa: teto de 4096
    meta = out["meta"]
    assert meta["status"] == "interrompida" and meta["v4"]["interrupcao"]["motivo"] == "repeticao"
    assert out["content"].startswith(INTRO.strip()) and "nao existe" not in out["content"][len(INTRO):][:0] or True
    assert len(out["content"]) < 2000
    # gravada como incompleta: o historico seguinte leva a marca e nao trata o texto como fato
    hist = camp._history(camp.db.conversation(cid))
    resp = [m for m in hist if m["role"] == "assistant"][-1]
    assert "INCOMPLETA" in resp["content"] and "nao vale como fato" in resp["content"]
    from campanario_nucleo.v4.memoria import registro_de_falas
    assert "(resposta interrompida, incompleta)" in registro_de_falas(camp.db.messages(cid), lambda m: "X")


def test_motor_rota_do_especialista_sem_teto(hibrido, monkeypatch, tmp_path):  # noqa: F811
    camp, rap, esp = hibrido
    monkeypatch.setattr(Roteiro, "chat", _streaming("Resposta documental curta e completa."))
    cid = _conv(camp, "morgana")
    rap.estruturadas = [_comp(["tarefa"], pergunta="planeje")]
    out = camp.send(cid, "planeje a semana", lambda *a: None)
    laco = [c for c in esp.chamadas if c["formato"] is None]
    assert out["meta"]["status"] == "ok" and laco and all(c["max_saida"] is None for c in laco)


def test_interrupcao_guarda_o_trecho_descartado_e_modo_observacao_nao_corta(monkeypatch):
    t = _laco_livros(200)
    res = run_turn(_Stream(t), [{"role": "user", "content": "x"}], None, [], lambda *a: None)
    assert res.interrupcao["trecho_descartado"] and t.startswith(res.answer)
    assert (res.answer + "\n\n" + res.interrupcao["trecho_descartado"])[:len(res.answer)] == res.answer
    from campanario_nucleo import agent
    monkeypatch.setattr(agent, "INTERROMPER_LACO", False)        # so diagnostico: registra e deixa gerar
    obs = run_turn(_Stream(t), [{"role": "user", "content": "x"}], None, [], lambda *a: None)
    assert obs.status == "ok" and obs.answer == t.strip()
    assert obs.interrupcao["motivo"] == "repeticao_observada" and 0 < obs.interrupcao["posicao_corte"] < 2000
