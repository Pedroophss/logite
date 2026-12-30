"""Asks Windows whether a Bluetooth device is connected right now, by the path of its HID interface.
A paired device keeps its path while it is away, so the path alone does not tell."""
import ctypes
from ctypes import wintypes


class Key(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8),
                ("pid", wintypes.ULONG)]


# DEVPKEY_Bluetooth "is connected"; kept by the device node above the HID ones
CONNECTED = Key(0x83DA6326, 0x97A6, 0x4088, (ctypes.c_ubyte * 8)(0x94, 0x53, 0xA1, 0x92, 0x3F, 0x57, 0x3B, 0x29), 15)
cfg = ctypes.WinDLL("cfgmgr32")


def connected(path):
    """True or False, or None when Windows does not say (a cable, a receiver, an unknown path)."""
    text = path.decode("utf-8", "replace") if isinstance(path, bytes) else path
    instance = "\\".join(text.replace("\\\\?\\", "").split("#")[:3])
    node = wintypes.DWORD()
    if cfg.CM_Locate_DevNodeW(ctypes.byref(node), ctypes.c_wchar_p(instance), 0):
        return None
    for _ in range(5):
        kind, value, size = wintypes.ULONG(), (ctypes.c_ubyte * 8)(), wintypes.ULONG(8)
        if not cfg.CM_Get_DevNode_PropertyW(node, ctypes.byref(CONNECTED), ctypes.byref(kind), value,
                                            ctypes.byref(size), 0):
            return bool(value[0])
        if cfg.CM_Get_Parent(ctypes.byref(node), node, 0):
            return None
    return None
