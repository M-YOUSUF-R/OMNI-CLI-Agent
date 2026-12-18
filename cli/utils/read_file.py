import os
from pathlib import Path

from langchain_core.tools import tool

PROTECTED_PARTS = {".git", ".venv", "node_modules", "__pycache__", "GTK3-Runtime Win64"}


def _is_protected(relative: Path) -> bool:
  return any(
    part in PROTECTED_PARTS or part == ".env" or part.startswith(".env.")
    for part in relative.parts
  )


@tool
def getFileContent(abs_file_path: str) -> str:
  """Read a UTF-8 text file inside the current working directory.

  Args:
    abs_file_path: str -> path of the file (absolute or relative to the cwd).
  Returns:
    The file content, or an error message.
  """

  root = Path.cwd().resolve()
  try:
    path = Path(abs_file_path).resolve()
  except OSError as exc:
    return f"Error: invalid path '{abs_file_path}': {exc}"

  if not path.is_relative_to(root):
    return f'Error: file access is limited to "{root}".'

  if _is_protected(path.relative_to(root)):
    return "Error: access to this path is restricted."

  if not os.path.exists(path):
    return f'Error: Cannot find "{path}".'

  if not path.is_file():
    return f'Error: File not found or is not a regular file: "{path}"'

  try:
    return path.read_text(encoding="utf-8", errors="replace")
  except Exception as exc:
    return f"Error reading file at: {path}. Exception: {exc}"
