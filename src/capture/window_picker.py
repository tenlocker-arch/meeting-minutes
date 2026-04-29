from __future__ import annotations
import sys
import pygetwindow as gw


def list_windows() -> list[str]:
    titles = []
    seen = set()
    for w in gw.getAllWindows():
        t = w.title.strip()
        if t and w.visible and t not in seen:
            seen.add(t)
            titles.append(t)
    return titles


def choose_window() -> str:
    titles = list_windows()
    if not titles:
        print("⚠ 起動中のウィンドウが見つかりません。")
        sys.exit(1)
    print("\n=== 起動中のウィンドウ一覧 ===")
    for i, t in enumerate(titles, 1):
        disp = t if len(t) <= 80 else t[:77] + "..."
        print(f"  [{i:2d}] {disp}")
    print()
    while True:
        s = input(f"キャプチャ対象の番号を選択 [1-{len(titles)}]: ").strip()
        if s.isdigit() and 1 <= int(s) <= len(titles):
            return titles[int(s) - 1]
        print("無効な番号です。")
