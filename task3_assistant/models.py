from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class ReferenceItem:
    paper_name: str
    title: str
    paper_path: str
    text: str
    paper_image: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if not self.paper_image:
            data.pop("paper_image", None)
        return data


@dataclass(frozen=True)
class ResearchChunk:
    document_id: str
    title: str
    paper_path: str
    text: str
    stock_name: str | None = None
    stock_code: str | None = None
    industry_name: str | None = None
    publish_date: str | None = None
    org_name: str | None = None
    paper_image: str | None = None
    score: float = 0.0
    lexical_score: float = 0.0
    vector_score: float = 0.0
    rule_score: float = 0.0


@dataclass
class Task3Plan:
    question_type: str
    company_name: str | None = None
    stock_code: str | None = None
    metric_name: str | None = None
    need_chart: bool = False
    use_structured_data: bool = False
    use_reports: bool = False
    sub_tasks: list[str] = field(default_factory=list)
    trace_notes: list[str] = field(default_factory=list)


@dataclass
class Task3State:
    company_name: str | None = None
    stock_code: str | None = None
    metric_name: str | None = None
    last_sql: str | None = None
    last_answer: str | None = None


@dataclass
class Task3ConversationRun:
    question_id: str
    question_payload: list[dict[str, Any]]
    sql: str
    answer_payload: list[dict[str, Any]]
