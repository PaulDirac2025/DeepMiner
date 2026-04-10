from __future__ import annotations

import json
from pathlib import Path

from openpyxl import Workbook

from .models import ConversationRun


class ResultExporter:
    def export_task2(self, results: list[ConversationRun], export_path: str | Path) -> None:
        path = Path(export_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "result_2"
        sheet.append(["编号", "问题", "SQL 查询语句", "图形格式", "回答"])

        for result in results:
            answer_payload_formatted = self._format_answer_payload(result.answer_payload)
            sheet.append(
                [
                    result.question_id,
                    json.dumps(result.question_payload, ensure_ascii=False),
                    result.sql,
                    result.chart_format,
                    answer_payload_formatted,
                ]
            )

        workbook.save(path)

    @staticmethod
    def _format_answer_payload(answer_payload: list[dict]) -> str:
        formatted = []
        for turn in answer_payload:
            q = turn.get("Q", "")
            a = turn.get("A", {})
            content = a.get("content", "") if isinstance(a, dict) else str(a)
            images = a.get("image", []) if isinstance(a, dict) else []
            image_str = ""
            if images:
                if isinstance(images, list):
                    image_str = json.dumps(images, ensure_ascii=False)
                else:
                    image_str = str(images)

            turn_entry = {"Q": q, "A": {"content": content}}
            if image_str:
                turn_entry["A"]["image"] = json.loads(image_str) if image_str.startswith("[") else [image_str]
            formatted.append(turn_entry)
        return json.dumps(formatted, ensure_ascii=False)
