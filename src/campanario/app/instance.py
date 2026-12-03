"""Trava de instancia mantida pelo sistema operacional (sessao 12: robusta no Windows).

Arquivo de trava parado nao significa processo em execucao: o SO solta a trava quando o processo morre, entao nao
ha PID nem limpeza manual. Problemas corrigidos:
- no Windows, `msvcrt.locking` bloqueia a LEITURA do byte travado por outros processos; a versao anterior lia o
  arquivo antes de tentar travar, e a segunda instancia recebia `PermissionError` fora do `try`;
- o `release` tentava destravar uma trava que nunca foi obtida e levantava `OSError` no `finally` da saida;
- nenhum erro de destravar pode impedir o encerramento.
"""
from __future__ import annotations

import os
from pathlib import Path


class InstanceLockError(RuntimeError):
    pass


class InstanceLock:
    def __init__(self, path: Path):
        self.path, self.handle, self.locked = Path(path), None, False

    def _lock(self) -> None:
        fd = self.handle.fileno()
        if os.name == "nt":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)      # trava o byte 0 (pode ficar alem do fim do arquivo)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(self) -> None:
        fd = self.handle.fileno()
        if os.name == "nt":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_UN)

    def acquire(self):
        if self.locked:
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.handle = open(self.path, "a+b", buffering=0)   # sem buffer: nada de leitura implicita
        except OSError as exc:
            self.handle = None
            raise InstanceLockError(f"nao foi possivel abrir a trava {self.path}: {exc}") from exc
        try:
            self._lock()
        except OSError:
            self._close()
            raise InstanceLockError("Campanario ja esta aberto neste perfil. Verifique a janela existente.") from None
        self.locked = True
        try:                                                    # registro informativo (nao e usado para decidir nada)
            os.ftruncate(self.handle.fileno(), 0)
            os.write(self.handle.fileno(), str(os.getpid()).encode())
        except OSError:
            pass
        return self

    def _close(self) -> None:
        try:
            if self.handle is not None:
                self.handle.close()
        except OSError:
            pass
        self.handle = None

    def release(self) -> None:
        if self.handle is None:
            return
        if self.locked:
            try:
                self._unlock()
            except OSError:
                pass                                            # o SO solta a trava ao fechar/encerrar de qualquer forma
        self.locked = False
        self._close()

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *exc):
        self.release()
