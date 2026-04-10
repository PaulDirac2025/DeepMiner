from __future__ import annotations

import json
from pathlib import Path

from .assistant import Task2Assistant
from .config import Task2Config
from .mock_db_builder import MockDatabaseBuilder


class Task2RegressionRunner:
    def __init__(
        self,
        config: Task2Config,
        sqlite_db_path: str | None = None,
        executor=None,
        llm=None,
    ) -> None:
        self.config = config
        if sqlite_db_path is None and executor is None:
            sqlite_db_path = str(MockDatabaseBuilder(config).build())
        self.assistant = Task2Assistant(config=config, sqlite_db_path=sqlite_db_path, executor=executor, llm=llm)

    def run(self, example_library_path: str | Path | None = None) -> dict[str, object]:
        path = Path(example_library_path) if example_library_path else self.config.example_library_path
        cases = json.loads(path.read_text(encoding="utf-8"))
        details: list[dict[str, object]] = []
        passed = 0

        for case in cases:
            result = self.assistant.answer_conversation(case["id"], case["turns"])
            ok, messages = self._validate_case(case, result)
            if ok:
                passed += 1
            details.append({"id": case["id"], "passed": ok, "messages": messages})

        return {"total": len(cases), "passed": passed, "details": details}

    @staticmethod
    def _validate_case(case: dict, result) -> tuple[bool, list[str]]:
        ok = True
        messages: list[str] = []
        answer_text = json.dumps(result.answer_payload, ensure_ascii=False)

        for expected in case.get("expected_sql_contains", []):
            if expected not in result.sql:
                ok = False
                messages.append(f"SQL 未包含: {expected}")

        expected_chart = case.get("expected_chart_format")
        if expected_chart and result.chart_format != expected_chart:
            ok = False
            messages.append(f"图形格式不符: {result.chart_format} != {expected_chart}")

        for expected in case.get("expected_answer_contains", []):
            if expected not in answer_text:
                ok = False
                messages.append(f"回答未包含: {expected}")

        return ok, messages
