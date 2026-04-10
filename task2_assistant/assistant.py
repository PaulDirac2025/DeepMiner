from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook

from .charts import ChartRenderer
from .config import Task2Config
from .database import DryRunExecutor, SQLiteExecutor
from .dialogue import DialogueManager
from .exporter import ResultExporter
from .formatter import ResponseFormatter
from .llm_sql_generator import LLMSQLGenerator
from .metadata import MetadataRepository
from .models import ConversationRun, DialogueState, ExecutionResult, QueryPlan
from .parser import QuestionParser
from .sql_builder import SQLBuilder
from .sql_repair import SQLRepairEngine


class Task2Assistant:
    def __init__(
        self,
        config: Task2Config,
        sqlite_db_path: str | None = None,
        max_repair_attempts: int = 2,
        executor=None,
        llm=None,
    ) -> None:
        self.config = config
        self.metadata = MetadataRepository(config.stock_info_path, config.schema_info_path)
        self.parser = None
        if sqlite_db_path:
            added = self.metadata.supplement_companies_from_db(sqlite_db_path)
        self.parser = QuestionParser(self.metadata, config, llm=llm)
        self.dialogue = DialogueManager()
        self.sql_builder = SQLBuilder()
        self.repair_engine = SQLRepairEngine(self.metadata, llm=llm)
        self.formatter = ResponseFormatter(self.metadata)
        self.chart_renderer = ChartRenderer(config.result_dir)
        self.exporter = ResultExporter()
        self.executor = executor or (SQLiteExecutor(sqlite_db_path) if sqlite_db_path else DryRunExecutor())
        self.max_repair_attempts = max_repair_attempts
        self.llm_sql_generator = LLMSQLGenerator(self.metadata, llm) if llm else None

    def run_task2_file(self) -> list[ConversationRun]:
        question_rows = self._load_questions(self.config.question_file_path)
        results = [self.answer_conversation(question_id, turns) for question_id, turns in question_rows]
        self.exporter.export_task2(results, self.config.export_path)
        return results

    def answer_conversation(self, question_id: str, turns: list[dict]) -> ConversationRun:
        state = DialogueState()
        answer_payload: list[dict] = []
        final_sql = "无"
        chart_format = "无"

        for turn in turns:
            question = turn["Q"]
            plan = self.parser.parse(question, state=state)
            plan = self.dialogue.resolve(plan, state)
            self.dialogue.update_state(state, plan)

            if plan.clarification_question:
                answer_payload.append({"Q": question, "A": {"content": plan.clarification_question}})
                continue

            sql = self._build_sql(question, plan, state)
            final_sql, result = self._execute_with_repair(sql, plan)
            if plan.need_chart and chart_format == "无":
                chart_format = plan.chart_type
            images = self.chart_renderer.render(question_id, plan, result.rows) if not result.dry_run else []
            content = self.formatter.format_content(plan, result)
            answer = {"content": content}
            if images:
                answer["image"] = images
                chart_format = plan.chart_type
            answer_payload.append({"Q": question, "A": answer})

        return ConversationRun(
            question_id=question_id,
            question_payload=turns,
            sql=final_sql,
            chart_format=chart_format,
            answer_payload=answer_payload,
        )

    @staticmethod
    def _load_questions(question_file_path: str | Path) -> list[tuple[str, list[dict]]]:
        workbook = load_workbook(question_file_path, read_only=True, data_only=True)
        worksheet = workbook[workbook.sheetnames[0]]
        results: list[tuple[str, list[dict]]] = []
        for row in list(worksheet.iter_rows(values_only=True))[1:]:
            if not row or not row[0]:
                continue
            results.append((str(row[0]), json.loads(str(row[2]))))
        return results

    def _build_sql(self, question: str, plan: QueryPlan, state: DialogueState) -> str:
        """Build SQL: prefer template builder, fall back to LLM generation."""
        rule_sql = self.sql_builder.build(plan)
        if rule_sql != "无":
            return rule_sql
        if self.llm_sql_generator:
            llm_sql = self.llm_sql_generator.generate(question, plan, state=state)
            if llm_sql != "无":
                return llm_sql
        return "无"

    def _execute_with_repair(self, sql: str, plan: QueryPlan) -> tuple[str, ExecutionResult]:
        attempted_sqls = [sql]
        result = self.executor.execute(sql)
        for _ in range(self.max_repair_attempts):
            if result.dry_run:
                break

            repaired_sql = None
            if result.error:
                repaired_sql = self.repair_engine.repair_sql(attempted_sqls[-1], plan, result.error)
            elif not result.rows:
                repaired_sql = self.repair_engine.repair_empty_result(attempted_sqls[-1], plan)

            if not repaired_sql or repaired_sql in attempted_sqls:
                break

            attempted_sqls.append(repaired_sql)
            result = self.executor.execute(repaired_sql)

        return attempted_sqls[-1], result
