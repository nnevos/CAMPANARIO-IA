"""Backup, verificacao, migracao em copia e restauracao (M17-E4).

A V4 so ACRESCENTA ao banco (tabelas v4_estado e v4_turnos; coluna nenhuma removida ou reescrita) e o motor v3
continua lendo tudo. Mesmo assim, a primeira abertura com a V4 pode guardar um backup consistente, e a reversao e
demonstravel:
- `backup(dados)`: copia consistente de cada SQLite com a API de backup do sqlite3 (funciona com WAL e com o
  aplicativo aberto), mais as configuracoes; manifesto com sha256, tamanho, contagem por tabela e integridade;
  NUNCA sobrescreve um backup existente (pasta nova com data e hora);
- `verificar(pasta)`: confere hashes e `PRAGMA integrity_check` de cada copia;
- `migrar_em_copia(dados)`: copia para uma pasta temporaria, abre a V4 sobre a copia (cria as tabelas v4_*), e
  compara as contagens de todas as tabelas antigas antes e depois (perda de dados = 0 esperado);
- `restaurar(pasta, destino)`: restaura um backup verificado numa pasta (a atual e preservada com sufixo, nunca
  apagada).
Linha de comando: python -m campanario_nucleo.v4.migracao backup|verificar|ensaio|restaurar ...
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

BANCOS = ("campanario.sqlite3", "conhecimento/knowledge.sqlite3")
ARQUIVOS = ("configuracoes.json",)


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def contagens(db: Path) -> dict:
    c = sqlite3.connect(str(db))
    try:
        tabelas = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                           "'sqlite_%' AND name NOT LIKE '%_fts_%' ORDER BY name")]
        out = {}
        for t in tabelas:
            try:
                out[t] = c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            except sqlite3.DatabaseError:
                out[t] = None             # tabela virtual sem modulo carregado: registrada, nao contada
        return out
    finally:
        c.close()


def integridade(db: Path) -> str:
    c = sqlite3.connect(str(db))
    try:
        return c.execute("PRAGMA integrity_check").fetchone()[0]
    except sqlite3.DatabaseError as exc:          # arquivo corrompido ou que nao e SQLite: falha relatada, nao excecao
        return f"erro: {exc}"
    finally:
        c.close()


def backup(dados: Path, destino: Path | None = None, motivo: str = "") -> Path:
    dados = Path(dados)
    raiz = Path(destino) if destino else dados.parent / (dados.name + "_backups")
    pasta = raiz / time.strftime("v4_%Y%m%d_%H%M%S")
    n = 1
    while pasta.exists():                 # nunca sobrescreve um backup
        pasta = raiz / (time.strftime("v4_%Y%m%d_%H%M%S") + f"_{n}")
        n += 1
    pasta.mkdir(parents=True)
    manifesto = {"criado": time.time(), "origem": str(dados), "motivo": motivo, "itens": {}}
    for rel in BANCOS:
        src = dados / rel
        if not src.exists():
            continue
        dst = pasta / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        a, b = sqlite3.connect(str(src)), sqlite3.connect(str(dst))
        try:
            a.backup(b)                    # copia consistente, inclusive com WAL e conexoes abertas
        finally:
            b.close()
            a.close()
        manifesto["itens"][rel] = {"sha256": _sha(dst), "bytes": dst.stat().st_size, "tabelas": contagens(dst),
                                   "integridade": integridade(dst)}
    for rel in ARQUIVOS:
        src = dados / rel
        if src.exists():
            shutil.copy2(src, pasta / rel)
            manifesto["itens"][rel] = {"sha256": _sha(pasta / rel), "bytes": src.stat().st_size}
    (pasta / "MANIFESTO.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=1), encoding="utf-8")
    return pasta


def verificar(pasta: Path) -> dict:
    pasta = Path(pasta)
    m = json.loads((pasta / "MANIFESTO.json").read_text(encoding="utf-8"))
    falhas = []
    for rel, info in m["itens"].items():
        p = pasta / rel
        if not p.exists():
            falhas.append(f"{rel}: ausente")
            continue
        if _sha(p) != info["sha256"]:
            falhas.append(f"{rel}: hash diferente")
        if rel.endswith(".sqlite3") and integridade(p) != "ok":
            falhas.append(f"{rel}: integridade")
    return {"ok": not falhas, "falhas": falhas, "itens": list(m["itens"])}


def migrar_em_copia(dados: Path) -> dict:
    """Ensaio: abre a V4 sobre uma COPIA e compara as contagens das tabelas antigas (perda deve ser zero)."""
    dados = Path(dados)
    tmp = Path(tempfile.mkdtemp(prefix="campanario_v4_ensaio_"))
    try:
        copia = backup(dados, tmp / "b", "ensaio de migracao")
        trabalho = tmp / "dados"
        shutil.copytree(copia, trabalho)
        antes = {rel: contagens(trabalho / rel) for rel in BANCOS if (trabalho / rel).exists()}
        from ..service import Campanario
        camp = Campanario(trabalho)
        camp.motor_v4                       # cria as tabelas v4_* (aditivo)
        camp.close()
        depois = {rel: contagens(trabalho / rel) for rel in antes}
        perdas = {rel: {t: (n, depois[rel].get(t)) for t, n in tabs.items()
                        if n is not None and (depois[rel].get(t) or 0) < n}
                  for rel, tabs in antes.items()}
        perdas = {k: v for k, v in perdas.items() if v}
        novas = {rel: sorted(set(depois[rel]) - set(antes[rel])) for rel in antes}
        return {"ok": not perdas, "perdas": perdas, "tabelas_novas": novas,
                "integridade": {rel: integridade(trabalho / rel) for rel in antes}}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def restaurar(pasta: Path, destino: Path) -> dict:
    """Restaura um backup VERIFICADO em `destino`. O conteudo atual de `destino` e movido para
    `<destino>_antes_da_restauracao_<data>` (preservado, nunca apagado)."""
    pasta, destino = Path(pasta), Path(destino)
    v = verificar(pasta)
    if not v["ok"]:
        raise ValueError(f"backup com problemas, nada foi restaurado: {v['falhas']}")
    guardado = None
    if destino.exists():
        guardado = destino.parent / f"{destino.name}_antes_da_restauracao_{time.strftime('%Y%m%d_%H%M%S')}"
        shutil.move(str(destino), str(guardado))
    destino.mkdir(parents=True)
    for rel in v["itens"]:
        (destino / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pasta / rel, destino / rel)
    if guardado:                         # arquivos que o backup nao cobre (documentos, midias) voltam da pasta guardada
        for p in guardado.rglob("*"):
            rel = p.relative_to(guardado)
            alvo = destino / rel
            if p.is_file() and not alvo.exists() and not str(rel).endswith(("-wal", "-shm")):
                alvo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, alvo)
    return {"restaurado": str(destino), "anterior_preservado": str(guardado) if guardado else None}


def main(argv: list[str]) -> int:
    from ..config import data_dir
    if not argv or argv[0] not in ("backup", "verificar", "ensaio", "restaurar"):
        print(__doc__)
        return 2
    cmd = argv[0]
    if cmd == "backup":
        print(backup(Path(argv[1]) if len(argv) > 1 else data_dir(), motivo="manual"))
    elif cmd == "verificar":
        print(json.dumps(verificar(Path(argv[1])), ensure_ascii=False, indent=1))
    elif cmd == "ensaio":
        print(json.dumps(migrar_em_copia(Path(argv[1]) if len(argv) > 1 else data_dir()), ensure_ascii=False, indent=1))
    else:
        print(json.dumps(restaurar(Path(argv[1]), Path(argv[2]) if len(argv) > 2 else data_dir()), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
