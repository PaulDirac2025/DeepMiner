from __future__ import annotations

import json
from pathlib import Path

from openpyxl import Workbook

from .models import Task3ConversationRun


class Task3ResultExporter:
    def export(self, results: list[Task3ConversationRun], export_path: str | Path) -> None:
        path = Path(export_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "result_3"
        sheet.append(["编号", "问题", "SQL 查询语法", "回答"])

        for result in results:
            sheet.append(
                [
                    result.question_id,
                    json.dumps(result.question_payload, ensure_ascii=False),
                    result.sql,
                    json.dumps(result.answer_payload, ensure_ascii=False),
                ]
            )

        workbook.save(path)
