import os
import re
import sys
from pathlib import Path

import markdown

PROJECT_ROOT = Path(__file__).resolve().parents[2]
_gtk_dll_handle = None
if sys.platform == "win32":
    _gtk_bin = PROJECT_ROOT / "GTK3-Runtime Win64" / "bin"
    if _gtk_bin.is_dir():
        # Keep the handle alive for the whole process lifetime.
        _gtk_dll_handle = os.add_dll_directory(str(_gtk_bin))

from weasyprint import HTML
from tkinter import filedialog
from langchain_core.tools import tool

# Folders the user picked in this session: PDF conversion is limited to them.
_approved_dirs: set[Path] = set()

# Tags/attributes that could make WeasyPrint fetch local or remote resources.
_UNSAFE_HTML = re.compile(
    r"<(img|script|iframe|object|embed|link|style)\b[^>]*>", re.IGNORECASE
)
_STYLE_ATTR = re.compile(
    r"\sstyle\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.IGNORECASE
)


def _ask_directory():
    """Open the folder picker (runs in the agent's worker thread)."""
    import tkinter as tk

    root = tk.Tk()
    root.withdraw()  # Hide the main tiny Tkinter window
    root.attributes('-topmost', True)  # Bring the dialog to the front
    directory = filedialog.askdirectory(title='Select a Folder')
    root.destroy()
    return directory


@tool
def writeFile(file_name: str, content: str):
    """Write content to a file inside a user-selected directory.
    Use this tool when you need to save files, code, or documents to the disk.

    Args:
        file_name:str -> The name of the file (including extension, e.g., 'script.py').
        content:str -> The complete, raw text content to write inside the file.
    return:
      absolute_path of the written file.
    """
    # This tool runs in a worker thread under the async agent, so the modal
    # dialog can be called directly.
    working_dir = _ask_directory()

    if not working_dir:
        return "Error: User cancelled folder selection. File was not written."

    base_dir = Path(working_dir).resolve()
    target = (base_dir / file_name).resolve()

    # An absolute file_name or a ../ path would otherwise escape the chosen folder.
    if not target.is_relative_to(base_dir):
        return "Error: file name must stay inside the selected folder."

    if target.is_dir():
        return f'Error: Path is a folder, not a regular file: "{target}"'

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')
    except Exception as exc:
        return f"Error writing file at: {target}. Exception: {exc}"

    _approved_dirs.add(base_dir)
    return str(target)


@tool
def convertToPDF(file_path: str):
    """Convert a Markdown file to a PDF file next to it.

    Args:
      file_path:str -> path of a .md file in the workspace or in a folder
                      selected earlier with writeFile.
    return:
      absolute_path of the pdf file
    """
    path = Path(file_path).resolve()

    if path.suffix.lower() != ".md":
        return "Error: expected a .md file."

    cwd = Path.cwd().resolve()
    if not (path.is_relative_to(cwd) or any(path.is_relative_to(d) for d in _approved_dirs)):
        return "Error: convert only files in the workspace or in a folder selected in this session."

    if not path.is_file():
        return f'Error: file not found: "{path}"'

    try:
        md_text = path.read_text(encoding='utf-8')
    except Exception as exc:
        return f"Error reading file: {path}. Exception: {exc}"

    html_text = markdown.markdown(md_text, extensions=['fenced_code', 'tables'])
    html_text = _UNSAFE_HTML.sub('', html_text)
    html_text = _STYLE_ATTR.sub('', html_text)

    # Keep the PDF next to its Markdown source instead of the process CWD.
    output_path = path.with_suffix('.pdf')
    try:
        HTML(string=html_text).write_pdf(str(output_path))
    except Exception as exc:
        return f"Error writing PDF: {output_path}. Exception: {exc}"

    return str(output_path)
