from __future__ import annotations

import json
from pathlib import Path
from typing import Any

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
            case_id = str(case["id"])
            result = self.assistant.answer_conversation(case_id, case["turns"])
            trace = self._load_trace(case_id)
            ok, messages = self._validate_case(case, result, trace)
            if ok:
                passed += 1
            details.append({"id": case_id, "passed": ok, "messages": messages})

        return {"total": len(cases), "passed": passed, "details": details}

    def _load_trace(self, question_id: str) -> dict[str, Any]:
        path = self.config.trace_dir / f"{question_id}.json"
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _validate_case(self, case: dict, result, trace: dict[str, Any]) -> tuple[bool, list[str]]:
        ok = True
        messages: list[str] = []
        answer_text = json.dumps(result.answer_payload, ensure_ascii=False)
        last_answer = self._last_answer_content(result.answer_payload)
        references = self._collect_references(result.answer_payload)

        for expected in case.get("expected_sql_contains", []):
            if expected not in (result.sql or ""):
                ok = False
                messages.append(f"missing_sql_fragment:{expected}")

        for expected in case.get("expected_answer_contains", []):
            if expected not in answer_text:
                ok = False
                messages.append(f"missing_answer_fragment:{expected}")

        expected_any = case.get("expected_answer_contains_any", [])
        if expected_any and not any(token in answer_text for token in expected_any):
            ok = False
            messages.append(f"missing_answer_any:{expected_any}")

        for forbidden in case.get("expected_answer_not_contains", []):
            if forbidden in answer_text:
                ok = False
                messages.append(f"forbidden_answer_fragment:{forbidden}")

        if case.get("require_sql_nonempty", False):
            sql = (result.sql or "").strip()
            if sql in ("", "无", "鏃?"):
                ok = False
                messages.append("sql_should_not_be_empty")

        if case.get("require_reference", False) and not references:
            ok = False
            messages.append("references_required")

        min_reference_count = int(case.get("min_reference_count", 0) or 0)
        if min_reference_count > 0 and len(references) < min_reference_count:
            ok = False
            messages.append(f"reference_count<{min_reference_count}")

        if case.get("require_citation_tag", False) and "[R" not in last_answer:
            ok = False
            messages.append("citation_tag_required")

        min_answer_len = int(case.get("min_answer_len", 0) or 0)
        if min_answer_len > 0 and len(last_answer.strip()) < min_answer_len:
            ok = False
            messages.append(f"answer_too_short<{min_answer_len}")

        expected_trace_modes = case.get("expected_trace_modes", [])
        if expected_trace_modes:
            actual_modes = self._extract_trace_modes(trace)
            if not any(mode in actual_modes for mode in expected_trace_modes):
                ok = False
                messages.append(f"trace_mode_mismatch:{actual_modes}")

        if case.get("require_quality_trace", False):
            if not self._has_quality_trace(trace):
                ok = False
                messages.append("quality_trace_required")

        return ok, messages

    @staticmethod
    def _collect_references(answer_payload: list[dict[str, Any]]) -> list[dict[str, Any]]:
        refs: list[dict[str, Any]] = []
        for turn in answer_payload:
            if not isinstance(turn, dict):
                continue
            answer = turn.get("A", {})
            if not isinstance(answer, dict):
                continue
            values = answer.get("references", [])
            if isinstance(values, list):
                refs.extend(item for item in values if isinstance(item, dict))
        return refs

    @staticmethod
    def _last_answer_content(answer_payload: list[dict[str, Any]]) -> str:
        for turn in reversed(answer_payload):
            if not isinstance(turn, dict):
                continue
            answer = turn.get("A", {})
            if isinstance(answer, dict):
                return str(answer.get("content", ""))
        return ""

    @staticmethod
    def _extract_trace_modes(trace: dict[str, Any]) -> set[str]:
        modes: set[str] = set()
        turns = trace.get("turns", [])
        if not isinstance(turns, list):
            return modes
        for turn in turns:
            if not isinstance(turn, dict):
                continue
            trace_node = turn.get("trace", {})
            if isinstance(trace_node, dict):
                mode = trace_node.get("mode")
                if mode:
                    modes.add(str(mode))
        return modes

    @staticmethod
    def _has_quality_trace(trace: dict[str, Any]) -> bool:
        turns = trace.get("turns", [])
        if not isinstance(turns, list):
            return False
        for turn in turns:
            if not isinstance(turn, dict):
                continue
            trace_node = turn.get("trace", {})
            if isinstance(trace_node, dict) and "quality" in trace_node:
                return True
        return False
