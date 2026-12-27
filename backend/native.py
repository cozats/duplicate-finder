"""Small C interface to the signed, bundled AppKit / AVFoundation bridge."""

import ctypes as c
import os
import sys
from pathlib import Path

lib = c.CDLL(str(Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "FinderKit.dylib"))
lib.dfRun.argtypes = lib.dfAlert.argtypes = [c.c_char_p]
lib.dfRun.restype = lib.dfAlert.restype = None
lib.dfPreview.argtypes = [c.c_char_p, c.c_bool, c.c_int, c.POINTER(c.c_void_p)]
lib.dfPreview.restype = c.c_size_t
lib.dfFree.argtypes = [c.c_void_p]
lib.dfFree.restype = None


def run_window(address: str):
    lib.dfRun(address.encode("utf-8"))


def alert(message: str):
    lib.dfAlert(message.encode("utf-8"))


def poster(path: Path, video: bool, side: int) -> bytes:
    data = c.c_void_p()
    length = lib.dfPreview(os.fsencode(path), video, side, c.byref(data))
    if not length:
        return b""
    try:
        return c.string_at(data, length)
    finally:
        lib.dfFree(data)
