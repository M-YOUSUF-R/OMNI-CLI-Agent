"""Render chat transcripts (Markdown) to PDF with WeasyPrint.

WeasyPrint needs the bundled GTK runtime on Windows, so the DLL directory is
registered lazily before the import. The Markdown -> HTML step reuses the same
Markdown the UI already saves as a .md file, then sanitizes the HTML before it
reaches WeasyPrint (no raw HTML, images, styles or scripts from chat content).
"""

import os
import sys
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable

import markdown

PROJECT_ROOT = Path(__file__).resolve().parents[3]

ALLOWED_TAGS = {
    "a", "b", "blockquote", "br", "code", "dd", "del", "div", "dl", "dt",
    "em", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "i", "ins", "li", "mark",
    "ol", "p", "pre", "s", "span", "strong", "sub", "sup", "table", "tbody",
    "td", "tfoot", "th", "thead", "tr", "u", "ul",
}
VOID_TAGS = {"br", "hr"}
ALLOWED_ATTRS = {
    "a": {"href", "title"},
    "code": {"class"},
    "th": {"align"},
    "td": {"align"},
}
SAFE_URL_PREFIXES = ("http://", "https://", "mailto:", "#")
MARKDOWN_EXTENSIONS = ["fenced_code", "tables", "sane_lists"]

_gtk_prepared = False


class _HTMLSanitizer(HTMLParser):
    """Small allowlist sanitizer for the HTML produced by python-markdown."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: Iterable[tuple[str, str | None]]) -> None:
        if tag not in ALLOWED_TAGS:
            return

        cleaned = []
        for name, value in attrs:
            if value is None or name not in ALLOWED_ATTRS.get(tag, set()):
                continue
            if name == "href":
                if not value.strip().lower().startswith(SAFE_URL_PREFIXES):
                    continue
                cleaned.append((name, value.strip()))
            elif name == "class" and tag == "code":
                classes = [item for item in value.split() if item.startswith("language-")]
                if classes:
                    cleaned.append((name, " ".join(classes)))
            elif name == "align":
                if value.strip().lower() in {"left", "right", "center", "justify"}:
                    cleaned.append((name, value.strip().lower()))

        rendered_attrs = "".join(
            f' {name}="{escape(value, quote=True)}"' for name, value in cleaned
        )
        self.parts.append(f"<{tag}{rendered_attrs}>")
        if tag not in VOID_TAGS:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: Iterable[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag not in ALLOWED_TAGS or tag in VOID_TAGS or tag not in self.stack:
            return
        while self.stack:
            open_tag = self.stack.pop()
            self.parts.append(f"</{open_tag}>")
            if open_tag == tag:
                break

    def handle_data(self, data: str) -> None:
        self.parts.append(escape(data, quote=False))

    def close(self) -> None:
        super().close()
        while self.stack:
            self.parts.append(f"</{self.stack.pop()}>")

    def render(self) -> str:
        return "".join(self.parts)


def markdown_to_html(markdown_text: str) -> str:
    raw_html = markdown.markdown(markdown_text, extensions=MARKDOWN_EXTENSIONS)
    sanitizer = _HTMLSanitizer()
    sanitizer.feed(raw_html)
    sanitizer.close()
    return sanitizer.render()


def messages_to_markdown(messages: Iterable[Any]) -> str:
    lines = ["# OMNI Chat", ""]
    for message in messages:
        meta = " · ".join(
            value
            for value in (message.timestamp, message.resolvedModel or message.model)
            if value
        )
        heading = "You" if message.role == "user" else "OMNI"
        lines.append(f"## {heading}{f' · {meta}' if meta else ''}")
        lines.append("")
        lines.append(message.content or "_No text response._")
        lines.append("")
    return "\n".join(lines)


def _get_weasyprint_html():
    global _gtk_prepared
    if sys.platform == "win32" and not _gtk_prepared:
        gtk_bin = PROJECT_ROOT / "GTK3-Runtime Win64" / "bin"
        if gtk_bin.is_dir():
            os.add_dll_directory(str(gtk_bin))
        _gtk_prepared = True

    from weasyprint import HTML

    return HTML


PDF_STYLES = """
@page {
  size: A4;
  margin: 18mm 16mm 20mm;
  @bottom-center {
    content: counter(page) " / " counter(pages);
    color: #6b7280;
    font-size: 8pt;
  }
}
body {
  color: #1f2937;
  font-family: "Segoe UI", Helvetica, Arial, sans-serif;
  font-size: 10.5pt;
  line-height: 1.5;
}
h1 { font-size: 20pt; border-bottom: 2px solid #38bdf8; padding-bottom: 4px; }
h2 { font-size: 14pt; color: #0369a1; margin-top: 20px; }
h3 { font-size: 12pt; }
h4, h5, h6 { font-size: 11pt; }
p, li { overflow-wrap: anywhere; }
blockquote {
  margin: 8px 0;
  padding: 4px 10px;
  border-left: 3px solid #38bdf8;
  background: #f8fafc;
  color: #4b5563;
}
pre {
  background: #f3f4f6;
  border: 1px solid #e5e7eb;
  border-radius: 4px;
  padding: 8px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-family: Consolas, "Courier New", monospace;
  font-size: 9pt;
}
code {
  background: #f3f4f6;
  border-radius: 3px;
  padding: 1px 3px;
  font-family: Consolas, "Courier New", monospace;
  font-size: 9pt;
}
pre code { background: none; padding: 0; }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 8px 0; }
th, td { border: 1px solid #d1d5db; padding: 4px 6px; text-align: left; vertical-align: top; }
th { background: #f3f4f6; }
a { color: #0369a1; }
hr { border: none; border-top: 1px solid #e5e7eb; margin: 16px 0; }
"""


def render_markdown_pdf(markdown_text: str) -> bytes:
    body_html = markdown_to_html(markdown_text)
    document = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>OMNI Chat</title>
<style>{PDF_STYLES}</style></head>
<body>{body_html}</body></html>"""

    HTML = _get_weasyprint_html()
    return HTML(string=document).write_pdf()
