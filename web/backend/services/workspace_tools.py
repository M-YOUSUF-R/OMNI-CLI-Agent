from pathlib import Path

from langchain_core.tools import tool

WORKSPACE_ROOT = Path(__file__).resolve().parents[3]

# Never expose secrets, virtualenvs, VCS data, or vendored code to agent tools.
PROTECTED_PARTS = {
    ".git",
    ".venv",
    ".freebuff",
    "__pycache__",
    "node_modules",
    "GTK3-Runtime Win64",
}


def _is_protected(path: Path) -> bool:
    relative = path.relative_to(WORKSPACE_ROOT)
    return any(
        part in PROTECTED_PARTS or part == ".env" or part.startswith(".env.")
        for part in relative.parts
    )


def _resolve_workspace_path(relative_path: str) -> Path:
    path = Path(relative_path)
    if not relative_path.strip() or path.is_absolute():
        raise ValueError("Provide a non-empty path relative to the workspace root.")

    resolved_path = (WORKSPACE_ROOT / path).resolve()
    if resolved_path == WORKSPACE_ROOT or not resolved_path.is_relative_to(WORKSPACE_ROOT):
        raise ValueError("File access is limited to paths inside the workspace.")
    if _is_protected(resolved_path):
        raise ValueError("Access to this path is restricted.")
    return resolved_path


@tool
def readWorkspaceFile(relative_path: str) -> str:
    """Read a UTF-8 text file inside the workspace.

    Args:
        relative_path: Path relative to the workspace root.
    """
    path = _resolve_workspace_path(relative_path)
    if not path.is_file():
        raise FileNotFoundError(f"Workspace file not found: {relative_path}")
    return path.read_text(encoding="utf-8")


@tool
def createWorkspaceFile(relative_path: str, content: str) -> str:
    """Create a new UTF-8 text file inside the workspace without overwriting existing files.

    Args:
        relative_path: Destination path relative to the workspace root.
        content: Complete text content to write.
    """
    path = _resolve_workspace_path(relative_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="") as output:
        output.write(content)
    return f"Created workspace file: {path.relative_to(WORKSPACE_ROOT)}"


@tool
def saveWorkspaceFile(relative_path: str, content: str) -> str:
    """Save UTF-8 text to a workspace file, creating it or replacing its contents.

    Args:
        relative_path: Destination path relative to the workspace root.
        content: Complete text content to save.
    """
    path = _resolve_workspace_path(relative_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output:
        output.write(content)
    return f"Saved workspace file: {path.relative_to(WORKSPACE_ROOT)}"
