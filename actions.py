"""What a button, key or ring option can do."""
import ctypes
import os
import subprocess
from ctypes import wintypes

from pynput import keyboard, mouse

K = keyboard.Key
# id: (name, icon in the window, group, glyph in the ring, keys to press or None)
ACTIONS = {
    "ring": ("Abrir anel", "ring", "Do logite", "\uea3a", None),
    "gest": ("Gestos", "move", "Do logite", "\ue7c2", None),
    "shift": ("Modo da roda", "wheel", "Do logite", "\uec8f", None),
    "pc0": ("Mandar pro PC 1", "pc1", "Trocar de PC", "\ue7f41", None),
    "pc1": ("Mandar pro PC 2", "pc2", "Trocar de PC", "\ue7f42", None),
    "pc2": ("Mandar pro PC 3", "pc3", "Trocar de PC", "\ue7f43", None),
    "mid": ("Botão do meio", "mouse", "Mouse", "\ue962", None),
    "back": ("Voltar", "left", "Mouse", "\ue72b", None),
    "fwd": ("Avançar", "right", "Mouse", "\ue72a", None),
    "tabs": ("Trocar de aba", "tabs", "Rolagem", "", None),
    "horiz": ("Rolar pros lados", "horiz", "Rolagem", "", None),
    "vol": ("Volume", "vup", "Rolagem", "", None),
    "zoom": ("Zoom", "zoom", "Rolagem", "", None),
    "view": ("Janelas", "win", "Windows", "\ue7c4", (K.cmd, K.tab)),
    "dn": ("Próximo desktop", "right", "Windows", "\ue72a", (K.ctrl, K.cmd, K.right)),
    "dp": ("Desktop anterior", "left", "Windows", "\ue72b", (K.ctrl, K.cmd, K.left)),
    "desk": ("Mostrar desktop", "desk", "Windows", "\ue7f4", (K.cmd, "d")),
    "start": ("Menu Iniciar", "grid", "Windows", "\ue80a", (K.cmd,)),
    "print": ("Print", "crop", "Windows", "\ue7a8", (K.cmd, K.shift, "s")),
    "lock": ("Bloquear PC", "lock", "Windows", "\ue72e", None),
    "calc": ("Calculadora", "calc", "Windows", "\ue8ef", None),
    "ctx": ("Menu de contexto", "menu", "Windows", "\ue700", (K.menu,)),
    "copy": ("Copiar", "copy", "Edição", "\ue8c8", (K.ctrl, "c")),
    "paste": ("Colar", "paste", "Edição", "\ue77f", (K.ctrl, "v")),
    "undo": ("Desfazer", "undo", "Edição", "\ue7a7", (K.ctrl, "z")),
    "ntab": ("Nova aba", "plus", "Navegador", "\ue710", (K.ctrl, "t")),
    "ctab": ("Fechar aba", "close", "Navegador", "\ue711", (K.ctrl, "w")),
    "rel": ("Recarregar", "reload", "Navegador", "\ue72c", (K.f5,)),
    "play": ("Tocar / pausar", "play", "Mídia", "\ue768", (K.media_play_pause,)),
    "prev": ("Faixa anterior", "prev", "Mídia", "\ue892", (K.media_previous,)),
    "next": ("Próxima faixa", "next", "Mídia", "\ue893", (K.media_next,)),
    "mute": ("Silenciar", "mute", "Mídia", "\ue74f", (K.media_volume_mute,)),
    "vdn": ("Volume menos", "vdn", "Mídia", "\ue993", (K.media_volume_down,)),
    "vup": ("Volume mais", "vup", "Mídia", "\ue995", (K.media_volume_up,)),
    "bdn": ("Brilho da tela menos", "dim", "Brilho", "\uec8a", None),
    "bup": ("Brilho da tela mais", "sun", "Brilho", "\ue706", None),
    "ldn": ("Luz do teclado menos", "ldn", "Brilho", "", None),   # only its own key can do these
    "lup": ("Luz do teclado mais", "lup", "Brilho", "", None),
    "none": ("Não fazer nada", "none", "Outros", "\ue711", None),
}

# Key names as the window records them (KeyboardEvent.key).
NAMED = {
    "Ctrl": K.ctrl, "Win": K.cmd, "Alt": K.alt, "Shift": K.shift, "Espaço": K.space,
    "Enter": K.enter, "Backspace": K.backspace, "Delete": K.delete, "Insert": K.insert,
    "Home": K.home, "End": K.end, "PageUp": K.page_up, "PageDown": K.page_down,
    "ArrowLeft": K.left, "ArrowRight": K.right, "ArrowUp": K.up, "ArrowDown": K.down,
    "PrintScreen": K.print_screen, "Pause": K.pause, "ContextMenu": K.menu,
}
NAMED.update({f"F{i}": getattr(K, f"f{i}") for i in range(1, 21)})

keys = keyboard.Controller()
pointer = mouse.Controller()
clicking = False     # True while we simulate a click, so our own hook lets it through


def parse_shortcut(text):
    """'Ctrl + Shift + K' -> keys to press, in order. None if a name is unknown."""
    out = []
    for name in text.split(" + "):
        if name in NAMED:
            out.append(NAMED[name])
        elif len(name) == 1:
            out.append(name.lower())
        else:
            return None
    return tuple(out)


def press(combo):
    done = []
    try:
        for k in combo:
            keys.press(k)
            done.append(k)
    finally:       # a key left down would leave the whole keyboard stuck
        for k in reversed(done):
            keys.release(k)


def brightness(step):
    """Laptop panels answer to WMI, external monitors to DDC/CI."""
    class Monitor(ctypes.Structure):
        _fields_ = [("handle", wintypes.HANDLE), ("name", wintypes.WCHAR * 128)]

    done = False
    dxva = ctypes.WinDLL("dxva2")

    def visit(hmon, _dc, _rect, _data):
        nonlocal done
        n = wintypes.DWORD()
        hmon = wintypes.HMONITOR(hmon)
        if dxva.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(n)) and n.value:
            found = (Monitor * n.value)()
            if dxva.GetPhysicalMonitorsFromHMONITOR(hmon, n, found):
                for m in found:
                    lo, now, hi = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
                    h = wintypes.HANDLE(m.handle)
                    if dxva.GetMonitorBrightness(h, ctypes.byref(lo), ctypes.byref(now), ctypes.byref(hi)):
                        value = max(lo.value, min(hi.value, now.value + step))
                        done = bool(dxva.SetMonitorBrightness(h, value)) or done
                dxva.DestroyPhysicalMonitors(n, found)
        return 1

    kind = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC,
                              ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    ctypes.windll.user32.EnumDisplayMonitors(None, None, kind(visit), 0)
    if not done:
        script = ("$b=(Get-CimInstance -Namespace root/WMI WmiMonitorBrightness).CurrentBrightness;"
                  "$v=[Math]::Max(0,[Math]::Min(100,$b+(%d)));"
                  "Get-CimInstance -Namespace root/WMI WmiMonitorBrightnessMethods|"
                  "Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Timeout=0;Brightness=$v}" % step)
        subprocess.Popen(["powershell", "-NoProfile", "-Command", script],
                         creationflags=subprocess.CREATE_NO_WINDOW,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run(action):
    """Do a simple action. The ring, gestures and wheel mode belong to the app itself."""
    if action.startswith("key:"):
        combo = parse_shortcut(action[4:])
        if combo:
            press(combo)
    elif action.startswith("app:"):
        try:
            os.startfile(action[4:])
        except OSError:
            subprocess.Popen(action[4:], shell=True)
    elif action in ("mid", "back", "fwd"):
        global clicking
        clicking = True
        try:
            pointer.click({"mid": mouse.Button.middle, "back": mouse.Button.x1, "fwd": mouse.Button.x2}[action])
        finally:
            clicking = False
    elif action == "lock":
        ctypes.windll.user32.LockWorkStation()
    elif action == "calc":
        os.startfile("calc.exe")
    elif action in ("bdn", "bup"):
        brightness(10 if action == "bup" else -10)
    elif action in ACTIONS and ACTIONS[action][4]:
        press(ACTIONS[action][4])


def turn(action, direction):
    """One step of the thumb wheel; direction is 1 or -1."""
    if action == "tabs":
        press((K.ctrl, K.tab) if direction > 0 else (K.ctrl, K.shift, K.tab))
    elif action == "vol":
        press((K.media_volume_up if direction > 0 else K.media_volume_down,))
    elif action == "zoom":
        keys.press(K.ctrl)
        try:
            pointer.scroll(0, direction)
        finally:
            keys.release(K.ctrl)
