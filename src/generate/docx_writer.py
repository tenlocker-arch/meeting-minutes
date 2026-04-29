from __future__ import annotations
import shutil
from pathlib import Path
from docx import Document


def write_minutes(data: dict, format_path: Path, output_path: Path):
    """format.docxを複製し、末尾に生成された議事録を追記する。"""
    shutil.copy(format_path, output_path)
    doc = Document(str(output_path))

    doc.add_paragraph()
    doc.add_paragraph("━━━━━━ 生成された議事録 ━━━━━━")
    doc.add_paragraph(f"会議名：{data.get('meeting_title', '')}")
    doc.add_paragraph(f"日時：{data.get('date', '')}")
    doc.add_paragraph(f"参加者:{'、'.join(data.get('attendees', []))}")

    doc.add_paragraph()
    doc.add_paragraph("■ 議題")
    for item in data.get("agenda", []):
        doc.add_paragraph(f"・{item}")

    doc.add_paragraph()
    doc.add_paragraph("■ 決定事項")
    for item in data.get("decisions", []):
        doc.add_paragraph(f"・{item}")

    doc.add_paragraph()
    doc.add_paragraph("■ ToDo")
    for t in data.get("todos", []):
        doc.add_paragraph(f"・{t.get('who','')} / {t.get('what','')} / {t.get('due','')}")

    doc.save(str(output_path))
