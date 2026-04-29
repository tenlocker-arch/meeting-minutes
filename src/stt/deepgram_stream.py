from __future__ import annotations
import threading
import queue
import json
import time
from pathlib import Path
from datetime import datetime
from typing import Callable

from deepgram import (
    DeepgramClient,
    DeepgramClientOptions,
    LiveTranscriptionEvents,
    LiveOptions,
)


class DeepgramStreamer:
    def __init__(
        self,
        api_key: str,
        stt_sr: int,
        session_dir: Path,
        model: str = "nova-2",
        language: str = "ja",
        on_utterance: Callable[[str, str], None] | None = None,
    ):
        self.api_key = api_key
        self.stt_sr = stt_sr
        self.session_dir = session_dir
        self.model = model
        self.language = language
        self.on_utterance = on_utterance or (lambda ts, text: None)

        self.transcript_path = session_dir / "transcript.jsonl"
        self.transcript_path.write_text("", encoding="utf-8")

        self._connection = None
        self._start_time = 0.0
        self._send_thread: threading.Thread | None = None
        self._stop = threading.Event()

    def _on_message(self, *args, **kwargs):
        result = kwargs.get("result")
        if result is None and len(args) >= 2:
            result = args[1]
        if result is None:
            return
        try:
            sentence = result.channel.alternatives[0].transcript
        except Exception:
            return
        if not sentence:
            return
        if not getattr(result, "is_final", False):
            return
        elapsed = time.time() - self._start_time
        mm, ss = divmod(int(elapsed), 60)
        ts = f"{mm:02d}:{ss:02d}"

        rec = {
            "time": ts,
            "text": sentence,
            "datetime": datetime.now().isoformat(timespec="seconds"),
        }
        with self.transcript_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        try:
            self.on_utterance(ts, sentence)
        except Exception:
            pass

    def start(self, pcm_queue: queue.Queue):
        config = DeepgramClientOptions(options={"keepalive": "true"})
        client = DeepgramClient(self.api_key, config)
        conn = client.listen.websocket.v("1")
        conn.on(LiveTranscriptionEvents.Transcript, self._on_message)

        options = LiveOptions(
            model=self.model,
            language=self.language,
            encoding="linear16",
            sample_rate=self.stt_sr,
            channels=1,
            interim_results=True,
            smart_format=True,
        )
        if not conn.start(options):
            raise RuntimeError("Deepgramに接続できませんでした。APIキーを確認してください。")

        self._connection = conn
        self._start_time = time.time()

        def _send_loop():
            while not self._stop.is_set():
                try:
                    data = pcm_queue.get(timeout=0.2)
                except queue.Empty:
                    continue
                try:
                    conn.send(data)
                except Exception:
                    break

        self._send_thread = threading.Thread(target=_send_loop, daemon=True)
        self._send_thread.start()

    def stop(self):
        self._stop.set()
        if self._send_thread:
            self._send_thread.join(timeout=3)
        try:
            if self._connection:
                self._connection.finish()
        except Exception:
            pass
