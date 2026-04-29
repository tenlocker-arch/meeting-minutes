from __future__ import annotations
import os
from pathlib import Path
from dataclasses import dataclass
import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    language: str
    title_prefix: str
    stt_model: str
    llm_model: str
    frame_interval_sec: int
    phash_threshold: int
    audio_sample_rate: int
    stt_sample_rate: int
    output_dir: Path
    keep_recordings: bool
    format_path: Path
    example_path: Path
    deepgram_api_key: str
    anthropic_api_key: str


def load_config() -> Config:
    load_dotenv(ROOT / ".env", override=True)
    with (ROOT / "config.yaml").open("r", encoding="utf-8") as f:
        y = yaml.safe_load(f)

    cfg = Config(
        language=y["meeting"]["language"],
        title_prefix=y["meeting"]["default_title_prefix"],
        stt_model=y["models"]["stt"],
        llm_model=y["models"]["llm"],
        frame_interval_sec=int(y["capture"]["frame_interval_sec"]),
        phash_threshold=int(y["capture"]["phash_threshold"]),
        audio_sample_rate=int(y["capture"]["audio_sample_rate"]),
        stt_sample_rate=int(y["capture"]["stt_sample_rate"]),
        output_dir=(ROOT / y["output"]["dir"]).resolve(),
        keep_recordings=bool(y["output"]["keep_recordings"]),
        format_path=(ROOT / y["templates"]["format"]).resolve(),
        example_path=(ROOT / y["templates"]["example"]).resolve(),
        deepgram_api_key=os.getenv("DEEPGRAM_API_KEY", "").strip(),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", "").strip(),
    )
    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    return cfg


def validate_config(cfg: Config) -> list[str]:
    errs = []
    if not cfg.deepgram_api_key:
        errs.append(".env に DEEPGRAM_API_KEY が設定されていません。")
    if not cfg.anthropic_api_key:
        errs.append(".env に ANTHROPIC_API_KEY が設定されていません。")
    if not cfg.format_path.exists():
        errs.append(f"フォーマットファイルがありません: {cfg.format_path}")
    if not cfg.example_path.exists():
        errs.append(f"記入例ファイルがありません: {cfg.example_path}")
    return errs
