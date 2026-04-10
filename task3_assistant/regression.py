from __future__ import annotations

import json
from pathlib import Path

from .assistant import Task3Assistant
from .config import Task3Config


class Task3RegressionRunner:
    def __init__(
        self,
        config: Task3Config,
        sqlite_db_path: str | None = None,
        executor=None,
    ) -> None:
        self.config = config
        self.assistant = Task3Assistant(config=config, sqlite_db_path=sqlite_db_path, executor=executor)

    def run(self, example_library_path: str | Path) -> dict[str, object]:
        cases = json.loads(Path(example_library_path).read_text(encoding="utf-8"))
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

        for expected in case.get("expected_answer_contains", []):
            if expected not in answer_text:
                ok = False
                messages.append(f"回答未包含: {expected}")

        return ok, messages
