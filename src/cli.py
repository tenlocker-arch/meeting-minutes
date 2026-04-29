from __future__ import annotations
import time
from datetime import datetime
from pathlib import Path

import typer
from rich.console import Console

from src.config import load_config, validate_config
from src.session import new_session_dir, write_meta, load_transcript, list_frames
from src.capture.window_picker import choose_window
from src.capture.video import VideoCapture
from src.capture.audio import AudioCapture
from src.stt.deepgram_stream import DeepgramStreamer
from src.live.dashboard import Dashboard
from src.generate.docx_reader import read_docx_text
from src.generate.claude_client import generate_minutes
from src.generate.docx_writer import write_minutes

app = typer.Typer(add_completion=False)
console = Console()


@app.command()
def start():
    """会議をキャプチャして議事録を生成する。"""
    cfg = load_config()
    errs = validate_config(cfg)
    if errs:
        for e in errs:
            console.print(f"[red]⚠ {e}[/red]")
        raise typer.Exit(1)

    window = choose_window()
    console.print(f"\n[green]✔[/green] 対象ウィンドウ: {window}")

    session_dir = new_session_dir(cfg)
    write_meta(session_dir, window)
    console.print(f"[green]✔[/green] 録音セッション: {session_dir}")

    audio = AudioCapture(session_dir, cfg.audio_sample_rate, cfg.stt_sample_rate)
    audio.start()
    console.print("[green]✔[/green] 音声キャプチャ開始")

    video = VideoCapture(window, session_dir / "frames",
                         cfg.frame_interval_sec, cfg.phash_threshold)
    video.start()
    console.print("[green]✔[/green] 映像キャプチャ開始")

    dash = Dashboard(window, lambda: audio.level)

    def on_utterance(ts: str, text: str):
        dash.print_utterance(ts, text)

    stt = DeepgramStreamer(
        api_key=cfg.deepgram_api_key,
        stt_sr=cfg.stt_sample_rate,
        session_dir=session_dir,
        model=cfg.stt_model,
        language=cfg.language,
        on_utterance=on_utterance,
    )
    try:
        stt.start(audio.stt_queue)
        console.print("[green]✔[/green] Deepgram接続OK\n")
    except Exception as e:
        console.print(f"[red]⚠ {e}[/red]")
        audio.stop_and_save()
        video.stop()
        raise typer.Exit(1)

    dash.start()

    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass

    dash.stop()
    console.print("\n⏹ 録音停止。議事録を生成しています...")
    stt.stop()
    audio.stop_and_save()
    video.stop()
    console.print("  ├─ 音声/映像保存 ✔")

    transcript = load_transcript(session_dir)
    if not transcript.strip():
        console.print("[red]⚠ 文字起こしが空です。生成をスキップします。[/red]")
        raise typer.Exit(1)

    format_text = read_docx_text(cfg.format_path)
    example_text = read_docx_text(cfg.example_path)
    frames = list_frames(session_dir)
    console.print(f"  ├─ スライド抽出 {len(frames)}枚 ✔")

    console.print("  ├─ Claude生成中...", end="")
    data = generate_minutes(
        api_key=cfg.anthropic_api_key,
        model=cfg.llm_model,
        transcript=transcript,
        format_text=format_text,
        example_text=example_text,
        frame_paths=frames,
    )
    console.print(" ✔")

    title = str(data.get("meeting_title", "会議")).replace("/", "_").replace(" ", "_")
    date = datetime.now().strftime("%Y-%m-%d")
    out = cfg.output_dir / f"{cfg.title_prefix}_{date}_{title}.docx"
    write_minutes(data, cfg.format_path, out)
    console.print(f"  └─ Word書き出し ✔\n")
    console.print(f"📄 [bold cyan]{out}[/bold cyan]")


@app.command()
def regenerate(session: str):
    """既存の録音セッションから議事録だけ再生成する。"""
    cfg = load_config()
    session_dir = Path(session).resolve()
    if not session_dir.exists():
        console.print(f"[red]⚠ セッションが見つかりません: {session_dir}[/red]")
        raise typer.Exit(1)

    transcript = load_transcript(session_dir)
    format_text = read_docx_text(cfg.format_path)
    example_text = read_docx_text(cfg.example_path)
    frames = list_frames(session_dir)

    console.print(f"フレーム{len(frames)}枚で再生成中...")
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
    out = cfg.output_dir / f"{cfg.title_prefix}_{date}_{title}_再生成.docx"
    write_minutes(data, cfg.format_path, out)
    console.print(f"📄 {out}")


@app.command()
def doctor():
    """環境チェック"""
    cfg = load_config()
    errs = validate_config(cfg)
    if errs:
        for e in errs:
            console.print(f"[red]⚠ {e}[/red]")
        raise typer.Exit(1)
    console.print("[green]✔ すべてOK[/green]")


if __name__ == "__main__":
    app()
