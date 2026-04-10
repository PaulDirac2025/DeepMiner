import sys, io, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
os.environ['HF_HUB_DISABLE_SYMLINKS'] = '1'
sys.path.insert(0, '.')
from task3_assistant import Task3Config, Task3Assistant
from task2_assistant import LLMClient, LLMConfig

config = Task3Config.autodetect('.')

llm = LLMClient(LLMConfig(
    base_url="https://llmapi.paratera.com/v1",
    api_key="sk-XhuYJnyjvDHwnltBSU7CQQ",
    model="GLM-4-Plus",
    temperature=0.1,
    max_tokens=2048,
    timeout=30.0,
))

print(f"LLM: {llm.config.model} @ {llm.config.base_url} (available={llm.available})")
print("Running full Task3 export...")
assistant = Task3Assistant(config, llm=llm)
results = assistant.run_task3_file()
print(f"\nExport complete! {len(results)} conversations processed.")
print(f"Output: {config.export_path}")
if config.export_path.exists():
    print(f"File size: {config.export_path.stat().st_size / 1024:.1f} KB")
