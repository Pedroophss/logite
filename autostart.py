"""Start logite with Windows, hidden in the tray. Also usable alone: python autostart.py on|off"""
import os
import sys
import winreg

from paths import INSTALLED

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "logite"


def command():
    if INSTALLED:
        return f'"{sys.executable}" --hidden'
    here = os.path.dirname(os.path.abspath(__file__))
    python = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return f'"{python}" "{os.path.join(here, "logite.py")}" --hidden'


def enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return bool(winreg.QueryValueEx(key, NAME)[0])
    except FileNotFoundError:
        return False


def enable(on):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        if on:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command())
        elif enabled():
            winreg.DeleteValue(key, NAME)


if __name__ == "__main__":
    if sys.argv[1:] in (["on"], ["off"]):
        enable(sys.argv[1] == "on")
    print("logite starts with Windows:", enabled())
