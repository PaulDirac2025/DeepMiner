import sys, io, os, json, shutil
from pathlib import Path
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from openpyxl import load_workbook

wb = load_workbook('result_3.xlsx', read_only=True, data_only=True)
ws = wb.active
rows = list(ws.iter_rows(values_only=True))

def _guess_type(turns):
    for t in turns:
        ans = t.get("answer")
        if not ans:
            continue
        refs = ans.get("references") or []
        content = ans.get("content") or ""
        if refs and ("原因" in content or "因素" in content or "驱动" in content):
            return "attribution_enhanced"
        if refs and "研报" not in content[:20]:
            return "research_lookup"
        if ans.get("image"):
            img = ans["image"]
            if isinstance(img, str) and "multi" in img:
                return "multi_intent"
            if isinstance(img, str) and "attrib" in img:
                return "attribution"
            return "structured"
    return "unknown"

mock_data = {"conversations": []}

for row in rows[1:]:
    qid = str(row[0])
    question_payload_json = row[1]
    sql = row[2]
    answer_payload_json = row[3]
    
    questions = []
    if question_payload_json:
        try:
            questions = json.loads(question_payload_json) if isinstance(question_payload_json, str) else (question_payload_json or [])
        except:
            pass
    
    answers = []
    if answer_payload_json:
        try:
            answers = json.loads(answer_payload_json) if isinstance(answer_payload_json, str) else (answer_payload_json or [])
        except:
            pass
    
    turns = []
    for i, q_item in enumerate(questions):
        turn = {
            "turn_index": i + 1,
            "question": q_item.get("Q", ""),
        }
        if i < len(answers):
            a_item = answers[i].get("A", {}) if isinstance(answers[i], dict) else {}
            turn["answer"] = {
                "content": a_item.get("content", ""),
                "image": a_item.get("image"),
                "references": a_item.get("references", []),
            }
        else:
            turn["answer"] = None
        turns.append(turn)
    
    conv = {
        "question_id": qid,
        "sql": sql if sql and sql != "无" else None,
        "question_type": _guess_type(turns),
        "turns": turns,
    }
    mock_data["conversations"].append(conv)

os.makedirs("frontend_mock", exist_ok=True)
with open("frontend_mock/mock_data.json", "w", encoding="utf-8") as f:
    json.dump(mock_data, f, ensure_ascii=False, indent=2)

img_dir = Path("result")
out_dir = Path("frontend_mock/images")
out_dir.mkdir(exist_ok=True)
copied = []
for img_file in ["B2003_1.jpg", "attribution_1.jpg", "multi_intent_1.jpg"]:
    src = img_dir / img_file
    if src.exists():
        dst = out_dir / img_file
        shutil.copy2(src, dst)
        copied.append(img_file)

print(f"Mock数据已生成!")
print(f"  文件: frontend_mock/mock_data.json ({len(mock_data['conversations'])} 个对话)")
print(f"  图片: {len(copied)} 张 → frontend_mock/images/")
for c in copied:
    print(f"    - {c}")
