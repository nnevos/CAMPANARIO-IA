"""Camada do Windows do executor (M17): janelas, teclado, mouse e a ponte com o PowerShell.

Tudo vem do proprio Windows ou de dependencias ja instaladas (pywin32, psutil):
- janelas, foco, fechar: win32gui (EnumWindows, SetForegroundWindow, WM_CLOSE);
- teclado e mouse: SendInput (ctypes), com texto Unicode;
- sessoes de midia (o que toca, pausar, proxima, posicao), volume, dispositivos de audio, apps do menu Iniciar e
  elementos de interface (UI Automation): `win_helper.ps1`, um processo do PowerShell 5.1 que fica aberto e recebe um
  comando JSON por linha. Ele morre junto com o Campanario (atexit) e e reiniciado se travar.
Fora do Windows tudo levanta `SemWindows` (os testes usam dublês).
"""
from __future__ import annotations

import atexit
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

WINDOWS = sys.platform == "win32"
HELPER = Path(__file__).with_name("win_helper.ps1")


class SemWindows(RuntimeError):
    pass


class PonteFalhou(RuntimeError):
    pass


def _exigir():
    if not WINDOWS:
        raise SemWindows("controle do computador so existe no Windows nesta versao")


# --------------------------------------------------------------------------- ponte com o PowerShell
class Ponte:
    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.lock = threading.Lock()

    def _iniciar(self):
        _exigir()
        self.proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(HELPER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def fechar(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            try:
                p.kill()
            except OSError:
                pass

    def chamar(self, cmd: str, tempo: float = 20.0, **args):
        with self.lock:
            if self.proc is None or self.proc.poll() is not None:
                self._iniciar()
            linha = (json.dumps({"cmd": cmd, **args}, ensure_ascii=False) + "\n").encode("utf-8")
            resposta: list[bytes] = []

            def ler():
                try:
                    resposta.append(self.proc.stdout.readline())
                except Exception:  # noqa: BLE001
                    resposta.append(b"")
            try:
                self.proc.stdin.write(linha)
                self.proc.stdin.flush()
            except OSError as exc:
                self.fechar()
                raise PonteFalhou(f"a ponte com o Windows caiu: {exc}") from None
            t = threading.Thread(target=ler, daemon=True)
            t.start()
            t.join(tempo)
            if t.is_alive() or not resposta or not resposta[0]:
                self.fechar()            # travou: o proximo comando comeca um processo novo
                raise PonteFalhou(f"o Windows nao respondeu a '{cmd}' em {tempo:.0f} s")
        d = json.loads(resposta[0].decode("utf-8", "replace"))
        if not d.get("ok"):
            raise PonteFalhou(d.get("erro") or "erro sem mensagem")
        return d.get("r")


PONTE = Ponte()
atexit.register(PONTE.fechar)


def lista(v) -> list:
    """O ConvertTo-Json do PowerShell 5.1 desembrulha listas de um item."""
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


# --------------------------------------------------------------------------- janelas
def janelas(todas: bool = False) -> list[dict]:
    """Janelas visiveis com titulo: hwnd, titulo, processo, pid, em_primeiro_plano."""
    _exigir()
    import psutil
    import win32gui
    import win32process
    frente = win32gui.GetForegroundWindow()
    out = []

    def cb(h, _):
        if not win32gui.IsWindowVisible(h):
            return True
        t = win32gui.GetWindowText(h)
        if not t and not todas:
            return True
        try:
            _, pid = win32process.GetWindowThreadProcessId(h)
            nome = psutil.Process(pid).name()
        except Exception:  # noqa: BLE001
            pid, nome = 0, ""
        if not todas and (win32gui.GetWindow(h, 4) or nome.lower() in ("textinputhost.exe",)):  # GW_OWNER: dialogos donos
            pass
        out.append({"hwnd": int(h), "titulo": t, "processo": nome, "pid": pid, "frente": h == frente,
                    "minimizada": bool(win32gui.IsIconic(h))})
        return True
    win32gui.EnumWindows(cb, None)
    return out


def achar_janela(ref) -> dict:
    """`ref`: hwnd, parte do titulo ou nome do processo. Mais de uma correspondencia -> erro com as opcoes."""
    js = janelas()
    if isinstance(ref, int) or (isinstance(ref, str) and ref.isdigit()):
        for j in js:
            if j["hwnd"] == int(ref):
                return j
        raise LookupError(f"janela {ref} nao existe mais")
    r = str(ref or "").lower().strip()
    if not r:
        raise LookupError("diga qual janela (titulo ou programa)")
    exatas = [j for j in js if j["processo"].lower() in (r, r + ".exe")]
    parciais = [j for j in js if r in j["titulo"].lower()]
    cands = exatas or parciais
    if not cands:
        raise LookupError(f"nenhuma janela aberta com '{ref}'. Abertas: " +
                          "; ".join(f"{j['titulo'][:50]} ({j['processo']})" for j in js[:15]))
    if len(cands) > 1:
        frente = [j for j in cands if j["frente"]]
        if frente:
            return frente[0]
        principais = [j for j in cands if not j["minimizada"]] or cands
        if len({j["pid"] for j in principais}) == 1:
            return principais[0]
        raise LookupError("mais de uma janela corresponde: " +
                          "; ".join(f"[{j['hwnd']}] {j['titulo'][:60]} ({j['processo']})" for j in cands[:8]))
    return cands[0]


def focar(hwnd: int) -> bool:
    _exigir()
    import win32con
    import win32gui
    h = int(hwnd)
    if win32gui.IsIconic(h):
        win32gui.ShowWindow(h, win32con.SW_RESTORE)
    if win32gui.GetForegroundWindow() == h:
        return True
    # O Windows so deixa trocar o foco depois de uma entrada de teclado deste processo. Antes era um ALT solto, que
    # ATIVA AS TECLAS DE ACESSO DO MENU (uso real, 16/12: no Bloco de Notas as letras digitadas viraram atalhos e
    # "Teste do Campanario" chegou como "do aaaaanario"; no Opera o ctrl+w foi para o menu). F24 nao existe nos
    # teclados comuns e os programas a ignoram.
    _tecla(0x87, True)
    _tecla(0x87, False)
    try:
        win32gui.SetForegroundWindow(h)
    except Exception:  # noqa: BLE001
        pass
    for _ in range(10):
        if win32gui.GetForegroundWindow() == h:
            time.sleep(0.15)          # a janela termina de receber o foco antes das teclas
            return True
        time.sleep(0.05)
    return win32gui.GetForegroundWindow() == h


def fechar_janela(hwnd: int) -> None:
    _exigir()
    import win32con
    import win32gui
    win32gui.PostMessage(int(hwnd), win32con.WM_CLOSE, 0, 0)


def existe(hwnd: int) -> bool:
    _exigir()
    import win32gui
    return bool(win32gui.IsWindow(int(hwnd)))


def titulo(hwnd: int) -> str:
    _exigir()
    import win32gui
    return win32gui.GetWindowText(int(hwnd))


# --------------------------------------------------------------------------- teclado e mouse (SendInput)
if WINDOWS:
    _ULONG_PTR = ctypes.c_size_t

    class _KI(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", _ULONG_PTR)]

    class _MI(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", _ULONG_PTR)]

    class _HI(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _U(ctypes.Union):
        _fields_ = [("ki", _KI), ("mi", _MI), ("hi", _HI)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    _SendInput = ctypes.windll.user32.SendInput


def _enviar(*entradas):
    arr = (_INPUT * len(entradas))(*entradas)
    _SendInput(len(entradas), arr, ctypes.sizeof(_INPUT))


def _tecla(vk: int, desce: bool, ext: bool = False):
    # com o codigo de varredura: o Bloco de Notas novo (WinUI) ignora ctrl+s sem ele (medido, 16/12)
    sc = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
    _enviar(_INPUT(1, _U(ki=_KI(vk, sc, (0 if desce else 2) | (1 if ext else 0), 0, 0))))


TECLAS = {
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "enter": 0x0D, "tab": 0x09, "esc": 0x1B,
    "escape": 0x1B, "espaco": 0x20, "space": 0x20, "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "home": 0x24,
    "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "cima": 0x26, "baixo": 0x28, "esquerda": 0x25, "direita": 0x27, "f5": 0x74, "f11": 0x7A,
    "play_pause": 0xB3, "proxima": 0xB0, "anterior": 0xB1, "parar": 0xB2,
    "volume_mais": 0xAF, "volume_menos": 0xAE, "volume_mudo": 0xAD,
}
_EXTENDIDAS = {0x2E, 0x24, 0x23, 0x21, 0x22, 0x26, 0x28, 0x25, 0x27, 0xB3, 0xB0, 0xB1, 0xB2, 0xAF, 0xAE, 0xAD}


def vk_de(nome: str) -> int:
    n = nome.strip().lower()
    if n in TECLAS:
        return TECLAS[n]
    if len(n) == 1:
        r = ctypes.windll.user32.VkKeyScanW(ord(n))
        if r == -1:
            raise ValueError(f"tecla desconhecida: {nome}")
        return r & 0xFF
    if n.startswith("f") and n[1:].isdigit():
        return 0x6F + int(n[1:])
    raise ValueError(f"tecla desconhecida: {nome}")


def combinacao(texto: str) -> None:
    """'ctrl+w', 'alt+left', 'f', 'shift+n', 'play_pause'."""
    _exigir()
    vks = [vk_de(p) for p in texto.replace(" ", "").split("+") if p]
    for vk in vks:
        _tecla(vk, True, vk in _EXTENDIDAS)
        time.sleep(0.02)
    for vk in reversed(vks):
        _tecla(vk, False, vk in _EXTENDIDAS)
        time.sleep(0.02)


def digitar(texto: str) -> None:
    """Texto Unicode (acentos, emoji) como digitacao, sem depender do layout do teclado."""
    _exigir()
    # Tecla real (com Shift e codigo de varredura) quando o caractere existe no layout; Unicode so para o resto
    # (acentos, emoji). Medido no Bloco de Notas novo: so com Unicode, letras eram perdidas ou trocadas.
    for ch in texto:
        if ch == "\n":
            combinacao("enter")
            continue
        r = ctypes.windll.user32.VkKeyScanW(ord(ch)) if len(_utf16(ch)) == 1 else -1
        mods = (r >> 8) & 0xFF if r != -1 else 0xFF
        if r != -1 and mods in (0, 1):
            vk = r & 0xFF
            if mods:
                _tecla(0x10, True)
                time.sleep(0.01)          # sem a pausa o Shift chegou depois da letra ("M17" -> "m17")
            _tecla(vk, True)
            _tecla(vk, False)
            if mods:
                time.sleep(0.01)
                _tecla(0x10, False)
        else:
            for unid in _utf16(ch):
                _enviar(_INPUT(1, _U(ki=_KI(0, unid, 4, 0, 0))), _INPUT(1, _U(ki=_KI(0, unid, 4 | 2, 0, 0))))
        time.sleep(0.012)


def _utf16(ch: str):
    b = ch.encode("utf-16-le")
    return [int.from_bytes(b[i:i + 2], "little") for i in range(0, len(b), 2)]


def clicar(x: int, y: int, botao: str = "esquerdo", duplo: bool = False) -> None:
    _exigir()
    ctypes.windll.user32.SetCursorPos(int(x), int(y))
    desce, sobe = (0x0008, 0x0010) if botao == "direito" else (0x0002, 0x0004)
    for _ in range(2 if duplo else 1):
        _enviar(_INPUT(0, _U(mi=_MI(0, 0, 0, desce, 0, 0))), _INPUT(0, _U(mi=_MI(0, 0, 0, sobe, 0, 0))))
        time.sleep(0.05)


def abrir(alvo: str) -> None:
    """Abre um arquivo, pasta, endereco ou URI (spotify:, shell:AppsFolder\\...) com o programa padrao."""
    _exigir()
    if alvo.startswith("shell:AppsFolder"):
        subprocess.Popen(["explorer.exe", alvo], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        os.startfile(alvo)  # noqa: S606 - acao pedida pela pessoa, nivel conferido pelo executor
