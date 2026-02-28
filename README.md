# Python Project Setup

## 1) Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

## 2) Install dependencies

```powershell
pip install -r requirements.txt
```

## 3) Run the project

```powershell
python main.py
```

## Files

- `fs_tools.py`: file-system helper utilities
- `llm_file_assistant.py`: assistant wrapper for file operations
- `main.py`: local entrypoint for development
