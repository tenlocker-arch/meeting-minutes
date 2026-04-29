from __future__ import annotations
import json
import base64
from pathlib import Path
from anthropic import Anthropic

SYSTEM_PROMPT = """あなたは日本語の議事録作成の専門家です。
提供されたフォーマットの構造に従い、記入例のトーン・粒度を模倣して議事録を作成してください。
・文字起こしに無い内容を創作してはいけません
・スライド画像は議題の補足として参照してください
・決定事項とToDoは明確に区別してください
・ToDoには可能な限り「担当者・内容・期限」を特定してください
出力は必ず指定されたJSONスキーマに従い、それ以外の文字は一切含めないでください。"""

OUTPUT_SCHEMA = """{
  "meeting_title": "会議名（文字起こしから自動抽出）",
  "date": "YYYY-MM-DD HH:MM〜HH:MM",
  "attendees": ["参加者1", "参加者2"],
  "agenda": ["議題1", "議題2"],
  "decisions": ["決定事項1"],
  "todos": [{"who": "担当者", "what": "内容", "due": "期限"}]
}"""


def _load_image_block(path: Path) -> dict:
    data = base64.standard_b64encode(path.read_bytes()).decode("ascii")
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": "image/png",
            "data": data,
        },
    }


def generate_minutes(
    api_key: str,
    model: str,
    transcript: str,
    format_text: str,
    example_text: str,
    frame_paths: list[Path],
    max_frames: int = 20,
) -> dict:
    if len(frame_paths) > max_frames:
        step = len(frame_paths) / max_frames
        frame_paths = [frame_paths[int(i * step)] for i in range(max_frames)]

    client = Anthropic(api_key=api_key)

    content: list = [
        {"type": "text", "text": f"【フォーマット構造】\n{format_text}"},
        {"type": "text", "text": f"【記入例】\n{example_text}"},
        {"type": "text", "text": f"【文字起こし】\n{transcript}"},
    ]
    if frame_paths:
        content.append({"type": "text", "text": "【共有スライド】"})
        for p in frame_paths:
            content.append(_load_image_block(p))
    content.append({
        "type": "text",
        "text": f"上記から議事録を作成し、以下のJSON形式のみで出力：\n{OUTPUT_SCHEMA}",
    })

    response = client.messages.create(
        model=model,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content}],
    )
    text = response.content[0].text.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    return json.loads(text)
