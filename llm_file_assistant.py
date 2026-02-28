"""LLM tool-calling assistant over local file-system tools."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fs_tools import list_files, read_file, search_in_file, write_file

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

DEFAULT_SYSTEM_PROMPT = """You are a resume file assistant operating on local files via tools.
Always use tools when file data is needed. Do not guess file contents.
Return ONLY valid JSON (no markdown, no extra text) in this exact shape:
{
  "status": "success" | "error",
  "answer": "final user-facing summary",
  "files_processed": ["path1", "path2"],
  "matches_found": [{"file": "path", "count": 0, "snippets": ["..."]}],
  "output_file": "path or null",
  "errors": ["error message 1"]
}
Rules:
- If something is missing/unreadable, set status to "error" and explain in errors.
- For keyword queries, include evidence snippets in matches_found.
- For summary creation, write the file and include output_file.
- Keep answer concise and factual based only on tool results."""


class LLMFileAssistant:
    """Connect to Gemini and allow tool-calling over fs_tools."""

    def __init__(
        self,
        model: Optional[str] = None,
        workspace: str | Path = ".",
        api_key: Optional[str] = None,
        system_prompt: Optional[str] = None,
    ) -> None:
        if load_dotenv is not None:
            load_dotenv()

        self.workspace = Path(workspace).resolve()
        self.system_prompt = system_prompt or DEFAULT_SYSTEM_PROMPT

        self.model = model or "gemini-2.5-flash"
        self.client = self._init_client(api_key)

    def _init_client(self, api_key: Optional[str]) -> Any:
        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise ValueError("Missing GEMINI_API_KEY")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ImportError("Install openai package to use Gemini via OpenAI-compatible API") from exc
        return OpenAI(
            api_key=key,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        )

    def _safe_path(self, candidate: str | Path) -> Path:
        raw = Path(candidate)
        resolved = raw.resolve() if raw.is_absolute() else (self.workspace / raw).resolve()

        workspace_str = str(self.workspace)
        resolved_str = str(resolved)
        if resolved_str != workspace_str and not resolved_str.startswith(workspace_str + os.sep):
            raise ValueError(f"Path is outside workspace: {candidate}")

        return resolved

    def _tool_schemas_openai(self) -> List[Dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": "read_file",
                    "description": "Read a PDF, TXT, or DOCX file and return content with metadata.",
                    "parameters": {
                        "type": "object",
                        "properties": {"filepath": {"type": "string"}},
                        "required": ["filepath"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "list_files",
                    "description": "List files in a directory with optional extension filter.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "directory": {"type": "string"},
                            "extension": {"type": ["string", "null"]},
                        },
                        "required": ["directory"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "write_file",
                    "description": "Write content to a file, creating directories when needed.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "filepath": {"type": "string"},
                            "content": {"type": "string"},
                        },
                        "required": ["filepath", "content"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "search_in_file",
                    "description": "Search keyword in file content (case-insensitive) with context snippets.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "filepath": {"type": "string"},
                            "keyword": {"type": "string"},
                        },
                        "required": ["filepath", "keyword"],
                    },
                },
            },
        ]

    def _execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any] | List[Dict[str, Any]]:
        try:
            if tool_name == "read_file":
                filepath = str(self._safe_path(arguments["filepath"]))
                return read_file(filepath)

            if tool_name == "list_files":
                directory = str(self._safe_path(arguments["directory"]))
                extension = arguments.get("extension")
                return list_files(directory, extension)

            if tool_name == "write_file":
                filepath = str(self._safe_path(arguments["filepath"]))
                content = arguments["content"]
                return write_file(filepath, content)

            if tool_name == "search_in_file":
                filepath = str(self._safe_path(arguments["filepath"]))
                keyword = arguments["keyword"]
                return search_in_file(filepath, keyword)

            return {"status": "error", "message": f"Unknown tool: {tool_name}"}
        except Exception as exc:
            return {"status": "error", "message": f"Tool execution failed: {exc}"}

    def run(self, query: str, max_steps: int = 8) -> str:
        return self._run_openai(query, max_steps=max_steps)

    def _run_openai(self, query: str, max_steps: int = 8) -> str:
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": query},
        ]
        tools = self._tool_schemas_openai()

        for _ in range(max_steps):
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=tools,
                tool_choice="auto",
            )
            message = response.choices[0].message
            tool_calls = message.tool_calls or []

            assistant_msg: Dict[str, Any] = {
                "role": "assistant",
                "content": message.content or "",
            }
            if tool_calls:
                assistant_msg["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in tool_calls
                ]
            messages.append(assistant_msg)

            if not tool_calls:
                return message.content or "No response generated."

            for tool_call in tool_calls:
                tool_name = tool_call.function.name
                raw_args = tool_call.function.arguments or "{}"
                try:
                    args = json.loads(raw_args)
                except json.JSONDecodeError:
                    args = {}

                result = self._execute_tool(tool_name, args)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )

        return "Stopped after max tool-calling steps."

    def ask(self, query: str) -> str:
        return self.run(query)

    def read_all_resumes(self, resumes_folder: str = "resumes") -> str:
        return self.run(f"Read all resumes in the {resumes_folder} folder.")

    def find_resumes_with_keyword(self, keyword: str, resumes_folder: str = "resumes") -> str:
        return self.run(
            f"Find resumes in '{resumes_folder}' mentioning '{keyword}' experience."
        )

    def create_summary_file(self, resume_filepath: str) -> str:
        resume_name = Path(resume_filepath).stem
        output_path = f"summaries/{resume_name}_summary.txt"
        return self.run(
            "Create a concise summary from this resume and save it to a file. "
            f"Read '{resume_filepath}' and write the summary to '{output_path}'."
        )

    # Backward-compatible convenience wrappers
    def find(self, pattern: str = "*") -> List[Path]:
        return [p for p in self.workspace.rglob(pattern) if p.is_file()]

    def read(self, relative_path: str | Path) -> Dict[str, Any]:
        return read_file(str(self._safe_path(relative_path)))

    def write(self, relative_path: str | Path, content: str) -> Dict[str, Any]:
        return write_file(str(self._safe_path(relative_path)), content)
