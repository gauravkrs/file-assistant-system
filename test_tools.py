import json
from pathlib import Path

import fs_tools

BASE_DIR = Path(__file__).resolve().parent
RESUMES_DIR = BASE_DIR / "resumes"

def safe_print(label: str, data) -> None:
    print(label, json.dumps(data, ensure_ascii=True)[:2000])

print("Resumes directory:", RESUMES_DIR)

files = fs_tools.list_files(str(RESUMES_DIR))
safe_print("list_files:", files)

if files:
    first_resume = files[0]["path"]
    read_result = fs_tools.read_file(first_resume)
    safe_print("read_file:", {
        "status": read_result.get("status"),
        "message": read_result.get("message"),
        "metadata": read_result.get("metadata"),
        "content_preview": (read_result.get("content") or "")[:500],
    })

    search_result = fs_tools.search_in_file(first_resume, "python")
    safe_print("search_in_file:", search_result)
else:
    print("No resume files found in", RESUMES_DIR)
