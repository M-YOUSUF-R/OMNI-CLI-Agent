import difflib
import os
import shlex
import subprocess
import sys
from pathlib import Path

from langchain_core.tools import tool

_MAX_SUGGESTIONS = 5
_MAX_SCANNED_FILES = 1000


def _normalise_path(file_path: str) -> str:
    """Strip quotes/whitespace and an optional leading '@' from a file path."""
    path = str(file_path).strip().strip("\"'")
    if path.startswith("@"):
        path = path[1:].strip()
    return os.path.expanduser(path)


def _suggest_py_files(base_dir: Path, wanted: str = "") -> str:
    """Build a 'did you mean' hint listing python files as '@'-prefixed paths."""
    candidates = []
    try:
        for path in base_dir.rglob("*.py"):
            if path.is_file():
                candidates.append(str(path.relative_to(base_dir)).replace(os.sep, "/"))
                if len(candidates) >= _MAX_SCANNED_FILES:
                    break
    except OSError:
        return ""

    if not candidates:
        return ""

    wanted = wanted.replace("\\", "/").removeprefix("./")
    matches = difflib.get_close_matches(wanted, candidates, n=_MAX_SUGGESTIONS, cutoff=0.4)

    if not matches:
        by_name = {Path(candidate).name: candidate for candidate in candidates}
        name_matches = difflib.get_close_matches(
            Path(wanted).name, list(by_name), n=_MAX_SUGGESTIONS, cutoff=0.4
        )
        matches = [by_name[name] for name in name_matches]

    if matches:
        header = "Did you mean (point at it with '@'):"
    else:
        matches = candidates[:_MAX_SUGGESTIONS]
        header = "Available python files (point at one with '@'):"

    return "\n".join([header, *(f"  @{match}" for match in matches)])


@tool
def runPythonFile(working_dir: str = None, file_path: str = None, args: str = None, timeout: int = 30):
    """Run a python file inside the working directory.

    Point at the file with '@', e.g. file_path='@cli/utils/run_py_file.py'.
    A plain path without '@' is accepted as well.

    Args:
        working_dir:str -> working directory (defaults to the current directory)
        file_path:str -> the python file to run, optionally preceded by '@'
        args:str -> extra command line arguments, e.g. "--name foo -v"
        timeout:int -> maximum run time in seconds (default 30)
    """
    base_dir = Path(os.path.abspath(working_dir or os.getcwd()))

    if not file_path or not str(file_path).strip():
        hint = _suggest_py_files(base_dir)
        message = 'Error: no file path given. Point at a python file with "@", e.g. "@script.py".'
        return f"{message}\n{hint}" if hint else message

    raw_path = _normalise_path(file_path)

    if not raw_path:
        hint = _suggest_py_files(base_dir)
        message = 'Error: nothing after "@". Provide a path, e.g. "@path/to/script.py".'
        return f"{message}\n{hint}" if hint else message

    target = Path(raw_path)
    if not target.is_absolute():
        target = base_dir / target

    base_resolved = base_dir.resolve()
    target_resolved = target.resolve()

    if not target_resolved.is_relative_to(base_resolved):
        return (
            f'Error: Cannot execute "{file_path}" as it is outside the permitted '
            f'working directory "{base_resolved}".'
        )

    if not target_resolved.exists():
        hint = _suggest_py_files(base_resolved, raw_path)
        message = f'Error: File "{file_path}" was not found in "{base_resolved}".'
        if not str(file_path).strip().startswith("@"):
            message += '\nTip: point at the file with "@", e.g. "@path/to/script.py".'
        return f"{message}\n{hint}" if hint else message

    if target_resolved.is_dir():
        return f'Error: "{target_resolved}" is a directory, not a python file.'

    if target_resolved.suffix.lower() not in {".py", ".pyw"}:
        return f'Error: "{target_resolved}" is not a python file (expected .py or .pyw).'

    if args is None:
        extra_args = []
    elif isinstance(args, str):
        extra_args = shlex.split(args)
    else:
        extra_args = [str(arg) for arg in args]

    try:
        timeout = int(timeout)
    except (TypeError, ValueError):
        timeout = 30

    command = [sys.executable, str(target_resolved), *extra_args]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=str(base_resolved),
        )
    except subprocess.TimeoutExpired:
        return f'Error: "{target_resolved}" did not finish within {timeout} seconds.'
    except Exception as exc:
        return (
            f'Error executing python file "{target_resolved}". Exception: {exc}\n'
            f'Or something is wrong with the executable "{sys.executable}".'
        )

    output = []

    if result.stdout:
        output.append(f"STDOUT:\n{result.stdout}")

    if result.stderr:
        output.append(f"STDERR:\n{result.stderr}")

    if result.returncode != 0:
        output.append(f"Process exited with code {result.returncode}")

    return "\n".join(output) if output else "No output produced."
