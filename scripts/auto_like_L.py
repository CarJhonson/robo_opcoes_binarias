"""
Auto-like: pressiona a tecla L em loop (ex.: live).

Como usar:
  1. Abra a live e clique na janela dela.
  2. Rode:  python scripts/auto_like_L.py
  3. Espere o countdown e deixe a live em foco.
  4. Pare com F8 (ou ESC / Ctrl+C).

Ajuste o intervalo:
  python scripts/auto_like_L.py --interval 0.15
"""

from __future__ import annotations

import argparse
import ctypes
import msvcrt
import sys
import time

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_L = 0x4C
VK_F8 = 0x77
VK_ESCAPE = 0x1B


class KEYBDINPUT(ctypes.Structure):
    _fields_ = (
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    )


class INPUT(ctypes.Structure):
    class _I(ctypes.Union):
        _fields_ = (("ki", KEYBDINPUT),)

    _anonymous_ = ("i",)
    _fields_ = (
        ("type", ctypes.c_ulong),
        ("i", _I),
    )


user32 = ctypes.windll.user32


def _send_vk(vk: int, *, key_up: bool = False) -> None:
    flags = KEYEVENTF_KEYUP if key_up else 0
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=None)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def tap_l() -> None:
    _send_vk(VK_L, key_up=False)
    time.sleep(0.02)
    _send_vk(VK_L, key_up=True)


def key_pressed(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def main() -> int:
    parser = argparse.ArgumentParser(description="Pressiona L em loop (auto-like). Pare com F8 ou ESC.")
    parser.add_argument(
        "--interval",
        type=float,
        default=0.12,
        help="Intervalo entre cada L em segundos (padrao: 0.12)",
    )
    parser.add_argument(
        "--countdown",
        type=int,
        default=3,
        help="Segundos para focar a live antes de comecar (padrao: 3)",
    )
    args = parser.parse_args()
    interval = max(0.05, float(args.interval))
    countdown = max(0, int(args.countdown))

    print("=" * 50)
    print(" AUTO-LIKE  (tecla L)")
    print("=" * 50)
    print(f" Intervalo: {interval:.2f}s")
    print(" Pare com: F8  ou  ESC  ou  Ctrl+C")
    print("=" * 50)

    for i in range(countdown, 0, -1):
        print(f" Comecando em {i}... foque a live agora")
        time.sleep(1.0)

    print(" Rodando... (F8 / ESC para parar)")
    count = 0
    try:
        while True:
            if key_pressed(VK_F8) or key_pressed(VK_ESCAPE):
                print("\n Atalho de parada detectado.")
                break

            if msvcrt.kbhit():
                ch = msvcrt.getch()
                if ch in (b"\x1b",):
                    print("\n ESC no console.")
                    break

            tap_l()
            count += 1
            if count % 25 == 0:
                print(f"  {count} curtidas enviadas...", end="\r")

            waited = 0.0
            step = 0.03
            while waited < interval:
                if key_pressed(VK_F8) or key_pressed(VK_ESCAPE):
                    print("\n Atalho de parada detectado.")
                    print(f" Total: {count} pressionamentos de L.")
                    return 0
                time.sleep(step)
                waited += step
    except KeyboardInterrupt:
        print("\n Ctrl+C — encerrado.")

    print(f" Total: {count} pressionamentos de L.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
