# PyInstaller recipe: python -m PyInstaller installer/logite.spec --noconfirm
import os

ROOT = os.path.dirname(SPECPATH)
VERSION = open(os.path.join(ROOT, "VERSION")).read().strip()
KEEP_LOCALES = ("en-US.pak", "pt-BR.pak")

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)
numbers = tuple(int(n) for n in VERSION.split(".")) + (0,)
info = VSVersionInfo(ffi=FixedFileInfo(filevers=numbers, prodvers=numbers), kids=[
    StringFileInfo([StringTable("040904B0", [
        StringStruct("FileDescription", "logite"), StringStruct("ProductName", "logite"),
        StringStruct("FileVersion", VERSION), StringStruct("ProductVersion", VERSION),
        StringStruct("LegalCopyright", "MIT License")])]),
    VarFileInfo([VarStruct("Translation", [0x409, 1200])])])


def needed(entry):
    name = entry[0].replace("\\", "/")
    if "qtwebengine_locales/" in name:
        return name.endswith(KEEP_LOCALES)
    return "devtools_resources" not in name and "/translations/" not in name.replace("qtwebengine_locales", "")


a = Analysis([os.path.join(ROOT, "logite.py")], pathex=[ROOT],
             datas=[(os.path.join(ROOT, "ui"), "ui"), (os.path.join(ROOT, "logite.ico"), "."),
                    (os.path.join(ROOT, "LICENSE"), "."), (os.path.join(ROOT, "VERSION"), "."), (os.path.join(ROOT, "installer", "THIRD-PARTY.txt"), ".")],
             hiddenimports=["pynput.keyboard._win32", "pynput.mouse._win32"],
             excludes=["tkinter", "numpy", "PIL"])
a.datas = [e for e in a.datas if needed(e)]
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="logite", console=False, upx=False,
          icon=os.path.join(ROOT, "logite.ico"), version=info)
COLLECT(exe, a.binaries, a.datas, name="logite", upx=False)
