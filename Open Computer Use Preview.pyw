"""Double-click to try the limited Windows engine without a terminal."""
from pathlib import Path
import ctypes
import os
import sys

sys.dont_write_bytecode = True
folder = Path(__file__).resolve().parent
os.chdir(folder)
sys.path.insert(0, str(folder))
from skyfall.desktop_bar import launch

kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
kernel.CreateMutexW.restype = ctypes.c_void_p
instance = kernel.CreateMutexW(None, 0, r"Local\OpenComputerUseWindowsPreview")
if instance and ctypes.get_last_error() != 183:
    try:
        launch(preview=True)
    finally:
        kernel.CloseHandle(ctypes.c_void_p(instance))
