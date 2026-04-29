from __future__ import annotations
import json
from pathlib import Path
from datetime import datetime
from src.config import Config


def new_session_dir(cfg: Config) -> Path:
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    root = (Path(__file__).resolve().parent.parent / "recordings" / stamp)
    root.mkdir(parents=True, exist_ok=True)
    (root / "frames").mkdir(exist_ok=True)
    return root


def write_meta(session_dir: Path, window_name: str):
    meta = {
        "window": window_name,
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    (session_dir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def load_transcript(session_dir: Path) -> str:
    path = session_dir / "transcript.jsonl"
    if not path.exists():
        return ""
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            obj = json.loads(line)
            lines.append(f"[{obj['time']}] {obj['text']}")
        except Exception:
            continue
    return "\n".join(lines)


def list_frames(session_dir: Path) -> list[Path]:
    return sorted((session_dir / "frames").glob("frame_*.png"))
