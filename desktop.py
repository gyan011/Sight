"""Windows input adapters. Caller verifies focus and screen before dispatch."""
import ctypes as c
from ctypes import wintypes as w


class Keyboard(c.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", c.c_size_t)]


class Mouse(c.Structure):
    _fields_ = [("x", w.LONG), ("y", w.LONG), ("data", w.DWORD),
                ("flags", w.DWORD), ("time", w.DWORD), ("extra", c.c_size_t)]


class Data(c.Union):
    _fields_ = [("keyboard", Keyboard), ("mouse", Mouse)]


class Input(c.Structure):
    _fields_ = [("kind", w.DWORD), ("data", Data)]


def keys(cmd):
    if cmd.kind == "press":
        codes = [({"tab":9, "space":32, "backspace":8}[cmd.value], 0, 0)]
    else:
        raw = cmd.value.encode("utf-16-le")
        codes = [(0, int.from_bytes(raw[i:i+2], "little"), 4) for i in range(0,len(raw),2)]
    return [Input(1, Data(keyboard=Keyboard(vk, scan, flags | up)))
            for vk, scan, flags in codes for up in (0, 2)]


def pointer(cmd):
    if cmd.kind == "scroll":
        return [Input(0, Data(mouse=Mouse(0, 0, 360 if cmd.value=="up" else -360, 0x800)))]
    flags = [2, 4] * (2 if cmd.kind == "double click" else 1)
    return [Input(0, Data(mouse=Mouse(0, 0, 0, flag))) for flag in flags]


def send(events):
    batch = (Input * len(events))(*events)
    count = c.windll.user32.SendInput(len(batch), batch, c.sizeof(Input))
    return "Dispatched" if count == len(batch) else "Input failed or partial"
