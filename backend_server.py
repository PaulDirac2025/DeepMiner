"""
DeepMiner Backend API Server
FastAPI backend for the financial report Q&A assistant.
"""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

os.environ["HF_HUB_DISABLE_SYMLINKS"] = "1"

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

app = FastAPI(
    title="DeepMiner API",
    description="上市公司财报智能问数助手后端 API",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PROJECT_ROOT = Path(__file__).resolve().parent
RUNTIME_STORE_PATH = PROJECT_ROOT / "artifacts" / "runtime_conversations.json"

task2_config = None
task3_config = None
task2_assistant = None
task3_assistant = None
llm_client = None
backend_data_context: dict[str, Any] | None = None


class TurnRequest(BaseModel):
    question: str = Field(..., alias="Q")

    def to_turn(self) -> dict[str, str]:
        return {"Q": self.question}


class AskRequest(BaseModel):
    question: str
    question_id: str | None = None
    task: int = 3
    turns: list[dict[str, Any]] = Field(default_factory=list)


class AskResponse(BaseModel):
    question_id: str
    task: int
    sql: str | None
    question_type: str
    turns: list[dict[str, Any]]


class ConversationItem(BaseModel):
    question_id: str
    task: int
    sql: str | None
    question_type: str
    turns: list[dict[str, Any]]


def _build_llm_client():
    global llm_client
    if llm_client is None:
        from task2_assistant.llm_client import LLMClient, LLMConfig

        config = LLMConfig.from_env()
        llm_client = LLMClient(config)
    return llm_client


def _resolve_data_backend() -> dict[str, Any]:
    global backend_data_context, task2_config
    if backend_data_context is not None:
        return backend_data_context

    from task2_assistant import Task2Config
    from task2_assistant.database import MySQLCLIExecutor, MySQLConnectionConfig

    task2_config = Task2Config.autodetect(PROJECT_ROOT)
    db_mode = os.getenv("TASK_DB_MODE", "sqlite").lower()
    context: dict[str, Any] = {
        "mode": db_mode,
        "sqlite_db_path": None,
        "executor": None,
        "source": "dry_run",
    }

    real_db_path = task2_config.task1_sqlite_path
    
    if db_mode == "mysql":
        mysql_user = os.getenv("TASK_DB_USER")
        if mysql_user:
            context["executor"] = MySQLCLIExecutor(
                MySQLConnectionConfig(
                    host=os.getenv("TASK_DB_HOST", "localhost"),
                    port=int(os.getenv("TASK_DB_PORT", "3306")),
                    user=mysql_user,
                    password=os.getenv("TASK_DB_PASSWORD"),
                    database=os.getenv("TASK_DB_NAME", "financial_report"),
                )
            )
            context["source"] = "mysql"
            backend_data_context = context
            return context

    if real_db_path.exists():
        context["sqlite_db_path"] = str(real_db_path)
        context["source"] = "task1_real_sqlite"
        print(f"[INFO] Using real database: {real_db_path}")
    else:
        from task2_assistant import MockDatabaseBuilder, Task1ArtifactBridge
        
        bridge = Task1ArtifactBridge(task2_config)
        if bridge.is_available():
            sqlite_db_path = bridge.build_sqlite(task2_config.imported_db_path)
            context["sqlite_db_path"] = str(sqlite_db_path)
            context["source"] = "task1_sqlite"
            print(f"[INFO] Using Task1 bridge database")
        else:
            allow_mock = os.getenv("ALLOW_MOCK_DB", "0") == "1"
            if allow_mock:
                sqlite_db_path = MockDatabaseBuilder(task2_config).build()
                context["sqlite_db_path"] = str(sqlite_db_path)
                context["source"] = "mock_sqlite"
                print("[WARNING] Using MOCK database (no real data found)")
            else:
                raise RuntimeError(
                    "No real task1 database found. Provide task1 full artifact or set ALLOW_MOCK_DB=1."
                )

    backend_data_context = context
    return context


def get_task2_assistant():
    global task2_assistant, task2_config
    if task2_assistant is None:
        from task2_assistant import Task2Assistant, Task2Config

        if task2_config is None:
            task2_config = Task2Config.autodetect(PROJECT_ROOT)
        context = _resolve_data_backend()
        task2_assistant = Task2Assistant(
            task2_config,
            sqlite_db_path=context.get("sqlite_db_path"),
            executor=context.get("executor"),
            llm=_build_llm_client(),
        )
    return task2_assistant


def get_task3_assistant():
    global task3_assistant, task3_config
    if task3_assistant is None:
        from task3_assistant import Task3Assistant, Task3Config

        task3_config = Task3Config.autodetect(PROJECT_ROOT)
        context = _resolve_data_backend()
        task3_assistant = Task3Assistant(
            task3_config,
            sqlite_db_path=context.get("sqlite_db_path"),
            executor=context.get("executor"),
            llm=_build_llm_client(),
        )
    return task3_assistant


def _warm_task3_index() -> None:
    try:
        get_task3_assistant().ensure_report_index_ready()
    except Exception as exc:
        print(f"Task3 report index warmup failed: {exc}")


def _load_runtime_conversations() -> list[dict[str, Any]]:
    if not RUNTIME_STORE_PATH.exists():
        return []
    try:
        return json.loads(RUNTIME_STORE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def _save_runtime_conversations(items: list[dict[str, Any]]) -> None:
    RUNTIME_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    RUNTIME_STORE_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _upsert_runtime_conversation(item: dict[str, Any]) -> None:
    existing = _load_runtime_conversations()
    replaced = False
    for index, current in enumerate(existing):
        if current.get("question_id") == item["question_id"]:
            existing[index] = item
            replaced = True
            break
    if not replaced:
        existing.insert(0, item)
    _save_runtime_conversations(existing)


def _result_to_conversation_item(result, task: int, original_question: str) -> dict[str, Any]:
    turns = []
    for index, turn in enumerate(result.answer_payload):
        turns.append(
            {
                "turn_index": index + 1,
                "question": turn.get("Q", ""),
                "answer": turn.get("A", {}),
            }
        )
    return {
        "question_id": result.question_id,
        "task": task,
        "sql": result.sql if result.sql and result.sql != "无" else None,
        "question_type": _detect_question_type(original_question),
        "turns": turns,
    }


def _merge_conversations() -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()

    for item in _load_runtime_conversations():
        question_id = str(item.get("question_id", ""))
        if not question_id or question_id in seen:
            continue
        seen.add(question_id)
        merged.append(item)

    result_2_path = PROJECT_ROOT / "result_2.xlsx"
    if result_2_path.exists():
        for item in _load_excel_conversations(result_2_path, task=2):
            if item["question_id"] not in seen:
                seen.add(item["question_id"])
                merged.append(item)

    result_3_path = PROJECT_ROOT / "result_3.xlsx"
    if result_3_path.exists():
        for item in _load_excel_conversations(result_3_path, task=3):
            if item["question_id"] not in seen:
                seen.add(item["question_id"])
                merged.append(item)

    return merged


@app.on_event("startup")
async def startup_event() -> None:
    if os.getenv("PRELOAD_TASK3_INDEX", "1") == "1":
        thread = threading.Thread(target=_warm_task3_index, daemon=True)
        thread.start()


@app.get("/")
async def root():
    return {"message": "DeepMiner API is running", "version": "1.1.0"}


@app.get("/api/health")
async def health_check():
    context = _resolve_data_backend()
    llm = _build_llm_client()
    return {
        "status": "healthy",
        "db_source": context.get("source"),
        "db_mode": context.get("mode"),
        "llm_available": bool(llm and llm.available),
        "runtime_store": str(RUNTIME_STORE_PATH),
    }


@app.get("/api/conversations", response_model=list[ConversationItem])
async def get_conversations():
    return _merge_conversations()


@app.get("/api/conversations/{question_id}", response_model=ConversationItem)
async def get_conversation(question_id: str):
    for conv in _merge_conversations():
        if conv["question_id"] == question_id:
            return conv
    raise HTTPException(status_code=404, detail="Conversation not found")


@app.post("/api/ask", response_model=AskResponse)
async def ask_question(request: AskRequest):
    try:
        normalized_question = (request.question or "").strip()
        history_turns: list[dict[str, str]] = []
        for item in request.turns:
            if isinstance(item, dict):
                question = (item.get("question") or item.get("Q") or "").strip()
                if question:
                    history_turns.append({"Q": question})

        if normalized_question:
            history_turns.append({"Q": normalized_question})

        if not history_turns:
            raise HTTPException(status_code=400, detail="Question is required")

        question_id = request.question_id or f"USER{threading.get_native_id()}"
        if request.task == 2:
            assistant = get_task2_assistant()
        else:
            assistant = get_task3_assistant()

        result = assistant.answer_conversation(question_id, history_turns)
        response_item = _result_to_conversation_item(result, request.task, history_turns[-1]["Q"])
        _upsert_runtime_conversation(response_item)
        return AskResponse(**response_item)
    except HTTPException:
        raise
    except Exception as exc:
        import traceback

        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/images/{filename}")
async def get_image(filename: str):
    image_path = PROJECT_ROOT / "result" / filename
    if not image_path.exists():
        image_path = PROJECT_ROOT / "frontend_mock" / "images" / filename
    if not image_path.exists():
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(image_path)


def _load_excel_conversations(file_path: Path, task: int) -> list[dict[str, Any]]:
    import openpyxl

    conversations = []
    try:
        wb = openpyxl.load_workbook(file_path)
        ws = wb.active
        headers = [cell.value for cell in ws[1]]

        for row in ws.iter_rows(min_row=2, values_only=True):
            if not row[0]:
                continue

            row_dict = dict(zip(headers, row))
            question_id = str(row_dict.get("编号", ""))
            sql = row_dict.get("SQL 查询语法", "")
            answer_payload = row_dict.get("回答", "[]")

            if isinstance(answer_payload, str):
                try:
                    answer_payload = json.loads(answer_payload)
                except json.JSONDecodeError:
                    answer_payload = []

            turns = []
            for index, turn in enumerate(answer_payload):
                turns.append(
                    {
                        "turn_index": index + 1,
                        "question": turn.get("Q", ""),
                        "answer": turn.get("A", {}),
                    }
                )

            conversations.append(
                {
                    "question_id": question_id,
                    "task": task,
                    "sql": sql if sql and sql != "无" else None,
                    "question_type": _detect_question_type(turns[0]["question"] if turns else ""),
                    "turns": turns,
                }
            )
    except Exception as exc:
        print(f"Error loading Excel: {exc}")

    return conversations


def _detect_question_type(question: str) -> str:
    if not question:
        return "unknown"

    lowered = question.lower()
    if any(kw in lowered for kw in ["top", "排名", "最高", "最低", "前几"]):
        if "同比" in lowered or "增长" in lowered:
            return "multi_intent"
        return "ranking"
    if any(kw in lowered for kw in ["原因", "为什么", "归因", "驱动"]):
        return "attribution"
    if any(kw in lowered for kw in ["医保", "目录", "政策", "行业"]):
        return "research_lookup"
    if any(kw in lowered for kw in ["趋势", "变化", "近三年", "近五年", "绘图", "可视化"]):
        return "trend"
    if any(kw in lowered for kw in ["同比", "环比", "增长"]):
        return "yoy_qoq"
    if any(kw in lowered for kw in ["对比", "比较", "差异"]):
        return "comparison"
    return "structured"


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
