from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Task3Config:
    project_root: Path
    question_file_path: Path
    stock_report_meta_path: Path
    industry_report_meta_path: Path
    stock_report_dir: Path
    industry_report_dir: Path
    result_dir: Path = field(default_factory=lambda: Path("result"))
    export_path: Path = field(default_factory=lambda: Path("result_3.xlsx"))
    trace_dir: Path = field(default_factory=lambda: Path("artifacts") / "task3_traces")

    @classmethod
    def autodetect(cls, project_root: str | Path) -> "Task3Config":
        root = Path(project_root)
        data_dir = root / "示例数据"
        research_dir = data_dir / "附件5：研报数据"
        return cls(
            project_root=root,
            question_file_path=data_dir / "附件6：问题汇总.xlsx",
            stock_report_meta_path=research_dir / "个股_研报信息.xlsx",
            industry_report_meta_path=research_dir / "行业_研报信息.xlsx",
            stock_report_dir=research_dir / "个股研报",
            industry_report_dir=research_dir / "行业研报",
            result_dir=root / "result",
            export_path=root / "result_3.xlsx",
            trace_dir=root / "artifacts" / "task3_traces",
        )
