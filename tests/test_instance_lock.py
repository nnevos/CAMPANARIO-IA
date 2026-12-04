"""Trava de instancia (sessao 12): segunda instancia recebe erro claro, release nunca levanta, trava liberada
quando o processo termina. Teste DETERMINISTICO com processos reais (no Linux usa flock; o caminho Windows usa
msvcrt.locking e e coberto pela mesma logica de fluxo)."""
import subprocess
import sys
import textwrap

import pytest

from campanario.app.instance import InstanceLock, InstanceLockError

HOLD = textwrap.dedent("""
    import sys, time
    from campanario.app.instance import InstanceLock
    lock = InstanceLock(sys.argv[1]).acquire()
    print("ok", flush=True)
    time.sleep(30)
""")


def test_segunda_instancia_recebe_erro_claro_e_release_e_seguro(tmp_path):
    path = tmp_path / "perfil" / "desktop.lock"
    proc = subprocess.Popen([sys.executable, "-c", HOLD, str(path)], stdout=subprocess.PIPE, text=True,
                            env={**__import__("os").environ, "PYTHONPATH": "src"})
    try:
        assert proc.stdout.readline().strip() == "ok"
        other = InstanceLock(path)
        with pytest.raises(InstanceLockError, match="ja esta aberto"):
            other.acquire()
        other.release()                    # nunca obteve a trava: nao pode levantar
        other.release()
    finally:
        proc.kill()
        proc.wait()
    with InstanceLock(path) as lock:       # o SO soltou a trava do processo morto: arquivo parado nao bloqueia
        assert lock.locked
    assert not lock.locked and lock.handle is None


def test_reaquisicao_no_mesmo_processo(tmp_path):
    lock = InstanceLock(tmp_path / "x.lock")
    assert lock.acquire() is lock.acquire()
    lock.release()
    lock.acquire().release()
