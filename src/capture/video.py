from __future__ import annotations
import threading
import time
from pathlib import Path
from windows_capture import WindowsCapture, Frame, InternalCaptureControl
import imagehash
from PIL import Image


class VideoCapture:
    """対象ウィンドウをキャプチャし、定期的にフレームをPNG保存する。"""

    def __init__(self, window_name: str, frames_dir: Path, interval_sec: int, phash_threshold: int):
        self.window_name = window_name
        self.frames_dir = frames_dir
        self.frames_dir.mkdir(parents=True, exist_ok=True)
        self.interval_sec = interval_sec
        self.phash_threshold = phash_threshold

        self._last_save = 0.0
        self._last_hash = None
        self._count = 0
        self._thread = None
        self._stop = threading.Event()

    def start(self):
        def _run():
            capture = WindowsCapture(
                cursor_capture=False,
                draw_border=False,
                window_name=self.window_name,
            )

            @capture.event
            def on_frame_arrived(frame: Frame, ctrl: InternalCaptureControl):
                if self._stop.is_set():
                    ctrl.stop()
                    return
                now = time.time()
                if now - self._last_save < self.interval_sec:
                    return
                self._last_save = now
                try:
                    tmp = self.frames_dir / "_tmp.png"
                    frame.save_as_image(str(tmp))
                    img = Image.open(tmp)
                    h = imagehash.phash(img)
                    if self._last_hash is not None and (h - self._last_hash) <= self.phash_threshold:
                        tmp.close() if hasattr(tmp, "close") else None
                        try:
                            (self.frames_dir / "_tmp.png").unlink(missing_ok=True)
                        except Exception:
                            pass
                        return
                    self._last_hash = h
                    self._count += 1
                    out = self.frames_dir / f"frame_{self._count:04d}.png"
                    try:
                        (self.frames_dir / "_tmp.png").rename(out)
                    except Exception:
                        pass
                except Exception as e:
                    print(f"[video] 保存エラー: {e}")

            @capture.event
            def on_closed():
                pass

            try:
                capture.start()
            except Exception as e:
                print(f"[video] 停止: {e}")

        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    @property
    def saved_count(self) -> int:
        return self._count
