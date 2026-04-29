"""
src/tray.py  ―  システムトレイアプリ
右クリックメニューから会議の録音開始・停止・議事録生成を行う。
既存の cli.py / capture / stt / generate モジュールをそのまま呼び出す。
"""
from __future__ import annotations

import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

# ── プロジェクトルートを sys.path に追加 ──────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import load_config, validate_config
from src.session import new_session_dir, write_meta, load_transcript, list_frames
from src.capture.audio import AudioCapture
from src.capture.video import VideoCapture
from src.stt.deepgram_stream import DeepgramStreamer
from src.generate.docx_reader import read_docx_text
from src.generate.claude_client import generate_minutes
from src.generate.docx_writer import write_minutes


# ─────────────────────────────────────────────────────────────────────────────
# アイコン生成（PNG 不要・プログラムで描画）
# ─────────────────────────────────────────────────────────────────────────────

def _make_icon(recording: bool) -> Image.Image:
    """録音中は赤丸、待機中は青丸のアイコンを生成する。"""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    color = (220, 50, 50, 255) if recording else (50, 120, 220, 255)
    margin = 6
    draw.ellipse([margin, margin, size - margin, size - margin], fill=color)
    # 録音中はマイク風の縦棒を白で描く
    if recording:
        cx = size // 2
        draw.rectangle([cx - 5, 14, cx + 5, 34], fill=(255, 255, 255, 230))
        draw.arc([cx - 10, 28, cx + 10, 48], 0, 180, fill=(255, 255, 255, 230), width=3)
        draw.line([cx, 48, cx, 54], fill=(255, 255, 255, 230), width=3)
    else:
        # 待機中は「M」を白で
        draw.rectangle([18, 20, 22, 44], fill=(255, 255, 255, 230))
        draw.rectangle([42, 20, 46, 44], fill=(255, 255, 255, 230))
        draw.polygon([(22, 20), (32, 34), (42, 20)], fill=(255, 255, 255, 230))
    return img


# ─────────────────────────────────────────────────────────────────────────────
# トレイアプリ本体
# ─────────────────────────────────────────────────────────────────────────────

class MeetingTray:
    def __init__(self):
        self._recording = False
        self._lock = threading.Lock()

        # キャプチャ関連オブジェクト（録音中だけ存在）
        self._audio: AudioCapture | None = None
        self._video: VideoCapture | None = None
        self._stt: DeepgramStreamer | None = None
        self._session_dir: Path | None = None
        self._start_time: float = 0.0

        self._icon = pystray.Icon(
            name="meeting-minutes",
            icon=_make_icon(False),
            title="議事録ツール（待機中）",
            menu=self._build_menu(),
        )

    # ── メニュー構築 ─────────────────────────────────────────────────────────

    def _build_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(
                "🎙 録音開始",
                self._on_start,
                enabled=lambda item: not self._recording,
                default=True,
            ),
            pystray.MenuItem(
                "⏹ 録音停止 → 議事録生成",
                self._on_stop,
                enabled=lambda item: self._recording,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("📂 outputフォルダを開く", self._on_open_output),
            pystray.MenuItem("🔍 環境チェック", self._on_doctor),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("❌ 終了", self._on_quit),
        )

    # ── ヘルパー ──────────────────────────────────────────────────────────────

    def _notify(self, title: str, message: str):
        """Windows トースト通知（pystray 経由）。"""
        try:
            self._icon.notify(message, title)
        except Exception:
            pass  # 通知非対応環境では無視

    def _set_recording(self, flag: bool):
        self._recording = flag
        self._icon.icon = _make_icon(flag)
        if flag:
            self._icon.title = "議事録ツール 🔴 録音中"
        else:
            self._icon.title = "議事録ツール（待機中）"

    # ── 録音開始 ─────────────────────────────────────────────────────────────

    def _on_start(self, icon, item):
        with self._lock:
            if self._recording:
                return
        threading.Thread(target=self._start_recording, daemon=True).start()

    def _start_recording(self):
        # ── 設定ロード & バリデーション ──
        try:
            cfg = load_config()
        except Exception as e:
            self._notify("⚠ 設定エラー", f"config.yaml の読み込みに失敗しました:\n{e}")
            return

        errs = validate_config(cfg)
        if errs:
            self._notify("⚠ 設定エラー", "\n".join(errs))
            return

        # ── ウィンドウ選択（GUI ダイアログ）──
        window = _pick_window_dialog()
        if not window:
            self._notify("キャンセル", "ウィンドウが選択されませんでした。")
            return

        # ── セッション準備 ──
        session_dir = new_session_dir(cfg)
        write_meta(session_dir, window)

        # ── キャプチャ開始 ──
        try:
            audio = AudioCapture(session_dir, cfg.audio_sample_rate, cfg.stt_sample_rate)
            audio.start()

            video = VideoCapture(
                window, session_dir / "frames",
                cfg.frame_interval_sec, cfg.phash_threshold
            )
            video.start()

            stt = DeepgramStreamer(
                api_key=cfg.deepgram_api_key,
                stt_sr=cfg.stt_sample_rate,
                session_dir=session_dir,
                model=cfg.stt_model,
                language=cfg.language,
                on_utterance=lambda ts, text: None,  # トレイ版はターミナル不要
            )
            stt.start(audio.stt_queue)
        except Exception as e:
            self._notify("⚠ 起動エラー", str(e))
            return

        with self._lock:
            self._audio = audio
            self._video = video
            self._stt = stt
            self._session_dir = session_dir
            self._start_time = time.time()
            self._set_recording(True)

        self._notify(
            "🔴 録音開始",
            f"対象: {window}\nトレイアイコンを右クリック → 停止",
        )

    # ── 録音停止 & 議事録生成 ─────────────────────────────────────────────────

    def _on_stop(self, icon, item):
        with self._lock:
            if not self._recording:
                return
        threading.Thread(target=self._stop_and_generate, daemon=True).start()

    def _stop_and_generate(self):
        with self._lock:
            audio = self._audio
            video = self._video
            stt = self._stt
            session_dir = self._session_dir
            self._set_recording(False)
            self._audio = self._video = self._stt = self._session_dir = None

        self._notify("⏹ 録音停止", "議事録を生成しています…\n（完了時に通知します）")

        try:
            stt.stop()
            audio.stop_and_save()
            video.stop()
        except Exception:
            pass

        transcript = load_transcript(session_dir)
        if not transcript.strip():
            self._notify("⚠ 生成スキップ", "文字起こしが空でした。")
            return

        try:
            cfg = load_config()
            format_text = read_docx_text(cfg.format_path)
            example_text = read_docx_text(cfg.example_path)
            frames = list_frames(session_dir)

            data = generate_minutes(
                api_key=cfg.anthropic_api_key,
                model=cfg.llm_model,
                transcript=transcript,
                format_text=format_text,
                example_text=example_text,
                frame_paths=frames,
            )

            title = str(data.get("meeting_title", "会議")).replace("/", "_").replace(" ", "_")
            date = datetime.now().strftime("%Y-%m-%d")
            out = cfg.output_dir / f"{cfg.title_prefix}_{date}_{title}.docx"
            write_minutes(data, cfg.format_path, out)

            self._notify("📄 議事録完成", f"{out.name}\n（outputフォルダに保存しました）")
            # エクスプローラーで開く
            subprocess.Popen(["explorer", "/select,", str(out)])

        except Exception as e:
            self._notify("⚠ 生成エラー", str(e))

    # ── その他メニュー ────────────────────────────────────────────────────────

    def _on_open_output(self, icon, item):
        try:
            cfg = load_config()
            subprocess.Popen(["explorer", str(cfg.output_dir)])
        except Exception as e:
            self._notify("⚠ エラー", str(e))

    def _on_doctor(self, icon, item):
        try:
            cfg = load_config()
            errs = validate_config(cfg)
            if errs:
                self._notify("⚠ 環境チェック NG", "\n".join(errs))
            else:
                self._notify("✅ 環境チェック OK", "APIキー・テンプレートすべて正常です。")
        except Exception as e:
            self._notify("⚠ エラー", str(e))

    def _on_quit(self, icon, item):
        if self._recording:
            self._notify("⚠ 録音中", "録音を停止してから終了してください。")
            return
        icon.stop()

    # ── 起動 ─────────────────────────────────────────────────────────────────

    def run(self):
        self._icon.run()


# ─────────────────────────────────────────────────────────────────────────────
# ウィンドウ選択ダイアログ（tkinter）
# ─────────────────────────────────────────────────────────────────────────────

def _pick_window_dialog() -> str | None:
    """
    起動中のウィンドウ一覧を tkinter のリストボックスで表示し、
    ユーザーが選択した文字列を返す。キャンセル時は None。
    """
    import tkinter as tk
    from tkinter import ttk
    import pygetwindow as gw

    titles = []
    seen: set[str] = set()
    for w in gw.getAllWindows():
        t = w.title.strip()
        if t and w.visible and t not in seen:
            seen.add(t)
            titles.append(t)

    if not titles:
        return None

    result: list[str] = []

    root = tk.Tk()
    root.title("キャプチャ対象ウィンドウを選択")
    root.resizable(False, False)
    root.attributes("-topmost", True)

    # ウィンドウをスクリーン中央に
    root.update_idletasks()
    w_w, w_h = 520, 360
    sx = (root.winfo_screenwidth() - w_w) // 2
    sy = (root.winfo_screenheight() - w_h) // 2
    root.geometry(f"{w_w}x{w_h}+{sx}+{sy}")

    tk.Label(root, text="録音対象のウィンドウを選んで「開始」を押してください",
             pady=10, font=("メイリオ", 10)).pack()

    frame = tk.Frame(root)
    frame.pack(fill="both", expand=True, padx=16, pady=4)

    scrollbar = ttk.Scrollbar(frame, orient="vertical")
    listbox = tk.Listbox(
        frame, yscrollcommand=scrollbar.set,
        font=("メイリオ", 10), selectmode="single",
        activestyle="dotbox", height=12,
    )
    scrollbar.config(command=listbox.yview)
    scrollbar.pack(side="right", fill="y")
    listbox.pack(side="left", fill="both", expand=True)

    for t in titles:
        disp = t if len(t) <= 72 else t[:69] + "..."
        listbox.insert("end", disp)
    listbox.select_set(0)

    btn_frame = tk.Frame(root)
    btn_frame.pack(pady=10)

    def on_ok():
        sel = listbox.curselection()
        if sel:
            result.append(titles[sel[0]])
        root.destroy()

    def on_cancel():
        root.destroy()

    ttk.Button(btn_frame, text="✔ 開始", command=on_ok, width=14).pack(side="left", padx=8)
    ttk.Button(btn_frame, text="キャンセル", command=on_cancel, width=14).pack(side="left", padx=8)

    # ダブルクリックでも確定
    listbox.bind("<Double-Button-1>", lambda e: on_ok())
    root.bind("<Return>", lambda e: on_ok())
    root.bind("<Escape>", lambda e: on_cancel())

    root.mainloop()
    return result[0] if result else None


# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    MeetingTray().run()
