from __future__ import annotations
import threading
import queue
import numpy as np
import soundcard as sc
import soundfile as sf
from pathlib import Path


class AudioCapture:
    """マイク + システム音声（ループバック）を並行録音。"""

    def __init__(self, session_dir: Path, audio_sr: int = 48000, stt_sr: int = 16000):
        self.session_dir = session_dir
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.audio_sr = audio_sr
        self.stt_sr = stt_sr
        self.block = audio_sr // 10

        self.stt_queue: queue.Queue = queue.Queue()
        self._mic_chunks: list[np.ndarray] = []
        self._sys_chunks: list[np.ndarray] = []
        self._mic_q: queue.Queue = queue.Queue()
        self._sys_q: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._current_level = 0.0

    def _record_mic(self):
        mic = sc.default_microphone()
        with mic.recorder(samplerate=self.audio_sr, channels=1, blocksize=self.block) as rec:
            while not self._stop.is_set():
                data = rec.record(numframes=self.block)
                self._mic_q.put(data.copy())

    def _record_system(self):
        spk = sc.default_speaker()
        loopback = sc.get_microphone(id=str(spk.name), include_loopback=True)
        with loopback.recorder(samplerate=self.audio_sr, channels=2, blocksize=self.block) as rec:
            while not self._stop.is_set():
                data = rec.record(numframes=self.block)
                self._sys_q.put(data.copy())

    def _mix_and_dispatch(self):
        ratio = self.audio_sr // self.stt_sr
        while not self._stop.is_set() or (not self._mic_q.empty() and not self._sys_q.empty()):
            try:
                m = self._mic_q.get(timeout=0.2).reshape(-1)
                s = self._sys_q.get(timeout=0.2).mean(axis=1)
            except queue.Empty:
                continue
            n = min(len(m), len(s))
            m, s = m[:n], s[:n]
            mixed = np.clip(m + s, -1.0, 1.0)

            self._mic_chunks.append(m.astype(np.float32))
            self._sys_chunks.append(s.astype(np.float32))
            self._current_level = float(np.sqrt(np.mean(mixed ** 2)))

            ds = mixed[::ratio]
            pcm = np.clip(ds * 32767, -32768, 32767).astype(np.int16)
            self.stt_queue.put(pcm.tobytes())

    def start(self):
        t1 = threading.Thread(target=self._record_mic, daemon=True)
        t2 = threading.Thread(target=self._record_system, daemon=True)
        t3 = threading.Thread(target=self._mix_and_dispatch, daemon=True)
        self._threads = [t1, t2, t3]
        for t in self._threads:
            t.start()

    def stop_and_save(self):
        self._stop.set()
        for t in self._threads:
            t.join(timeout=3)

        if not self._mic_chunks:
            return

        mic = np.concatenate(self._mic_chunks)
        sysa = np.concatenate(self._sys_chunks)
        n = min(len(mic), len(sysa))
        mic, sysa = mic[:n], sysa[:n]
        mixed = np.clip(mic + sysa, -1.0, 1.0)

        sf.write(self.session_dir / "mic.wav", mic, self.audio_sr)
        sf.write(self.session_dir / "system.wav", sysa, self.audio_sr)
        sf.write(self.session_dir / "mixed.wav", mixed, self.audio_sr)

    @property
    def level(self) -> float:
        return self._current_level
