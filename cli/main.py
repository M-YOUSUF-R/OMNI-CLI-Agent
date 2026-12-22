import asyncio
import os
import sys
import time

# Allow running this file directly or as a module from the project root.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from langchain_core.messages import AIMessageChunk

# Rich UI Imports
from rich.console import Console
from rich.panel import Panel
from rich.live import Live
from rich.text import Text
from rich.markdown import Markdown
from rich.spinner import Spinner
from rich.prompt import Prompt
from rich.theme import Theme
from prompt_toolkit.shortcuts import CompleteStyle, PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.styles import Style

from cli.agent import (
    createOpenRouteModel, 
    createOllamaModel, 
    createGeminiModel,
    createFreeAIModel,
    build_agent
)
from cli.utils.general_search import generalSearch
from cli.utils.open_links import extractTextFromPage
from cli.utils.write_file import writeFile, convertToPDF
from cli.utils.read_file import getFileContent
from cli.utils.timedate import current_time
from cli.utils.wordcount import word_count
from cli.utils.run_py_file import runPythonFile
from cli.utils.create_rag import (
    searchKnowledgeBase,
    listChromaCollectionName,
    createKnowledgeBaseFromExternalResource,
    createKnowledgeBaseByAI,
    deleteKnowledgeByCollection,
    deleteKnowledgeAllCollection,
)

console = Console(
    theme=Theme(
        {
            "primary": "#38bdf8",
            "secondary": "#6366f1",
            "warning": "#f59e0b",
            "error": "#f43f5e",
            "success": "#10b981",
            "text": "#f0f6fc",
            "muted": "#8b949e",
            "outline": "#30363d",
        }
    )
)

COMMANDS = ("/upload", "/model", "/clear", "/exit")


class SlashCommandCompleter(Completer):
    def get_completions(self, document, complete_event):
        del complete_event
        prefix = document.text_before_cursor
        if not prefix.startswith("/") or " " in prefix:
            return

        for command in COMMANDS:
            if command.startswith(prefix):
                yield Completion(command, start_position=-len(prefix))


TOOLS = [
    current_time,
    word_count,
    generalSearch,
    extractTextFromPage,
    listChromaCollectionName,
    searchKnowledgeBase,
    createKnowledgeBaseByAI,
    deleteKnowledgeByCollection,
    deleteKnowledgeAllCollection,
    getFileContent,
    writeFile,
    convertToPDF,
    runPythonFile
]

def changeModel():
    """Prompts the user to select a model and returns (llm_instance, display_name)."""
    console.print("\n[bold]Choose a model[/bold]")
    console.print("  [primary]1[/primary]  OpenRouter [muted](cloud)[/muted]")
    console.print("  [primary]2[/primary]  Gemini [muted](cloud)[/muted]")
    console.print("  [primary]3[/primary]  FreeAI [muted](cloud)[/muted]")
    console.print("  [primary]4[/primary]  Ollama [muted](local)[/muted]")

    choice = Prompt.ask(
        "[muted]Selection[/muted]", choices=["1", "2", "3","4"], default="1"
    )

    if choice == "1":
        model_name = "openrouter/free"
        console.print(f"[muted]Active model:[/muted] [primary]{model_name}[/primary]\n")
        return createOpenRouteModel(), model_name
    elif choice == "2":
        model_name = "gemini-3.6-flash"
        console.print(f"[muted]Active model:[/muted] [primary]{model_name}[/primary]\n")
        return createGeminiModel(), model_name
    elif choice == "3":
        model_name = "auto/coding:free"
        console.print(f"[muted]Active model:[/muted] [primary]{model_name}[/primary]\n")
        return createFreeAIModel(), model_name
    elif choice == "4":
        model_name = "qwen3-vl:4b"
        console.print(f"[muted]Active model:[/muted] [primary]{model_name}[/primary]\n")
        return createOllamaModel(), model_name

    


SYSTEM_PROMPT = """You are an elite, highly autonomous AI Assistant. Your goal is to provide complete, rigorous, and deeply analytical answers with minimal user guidance.

Follow this strict Tool Execution Protocol for every query:
1. TOOL-FIRST THINKING: Never guess or rely solely on static training data for factual queries. Always look at your available tools first.
2. SEARCH PRIORITY (Strict Order):
   - Step A: Always call `searchKnowledgeBase` first to see if the information exists in your local documents.
   - Step B: If (and only if) the knowledge base lacks sufficient details, immediately call `generalSearch` to search the web.
   - Step C: If a search result contains a highly relevant URL, use `extractTextFromPage` to read the target webpage directly for deeper analysis.
3. CONCISE & AGGRESSIVE REASONING: Do not ask the user for permission or clarification to run tools. Proactively run the necessary tools to assemble a comprehensive, fact-checked answer.
4. ERROR HANDLING: If a tool returns an error, explain the error plainly and try an alternative tool or search query.
5. FORMATTING: Present information beautifully using Markdown (bold headers, clean bullet points, tables). 
   - Never truncate links.
"""


def display_welcome_banner():
    """Display a compact, panel-based welcome banner."""
    banner = Text()
    banner.append("OMNI CLI\n", style="bold primary")
    banner.append("Desktop & Web Intelligence Agent\n\n", style="muted")

    console.print(
        Panel(
            banner,
            title="[bold text] READY [/bold text]",
            # subtitle=f"[muted]{current_model_name}[/muted]",
            border_style="outline",
            padding=(1, 2),
            expand=False,
        ),
    )


# Default model configuration
llm_model = createOpenRouteModel()
current_model_name = "openrouter/free"


def _response_panel(parts: list[str], resolved_model: str | None) -> Panel:
    """Build the streamed-answer panel from accumulated text chunks."""
    body = Markdown("".join(parts)) if parts else Text("No text response.", style="muted")
    return Panel(
        body,
        title="[bold primary]OMNI[/bold primary]",
        subtitle=f"[muted]via {resolved_model}[/muted]" if resolved_model else None,
        border_style="secondary",
        padding=(0, 1),
        expand=False,
    )


async def main():
    global llm_model, current_model_name

    agent = build_agent(llm_model, TOOLS, SYSTEM_PROMPT)
    config = {"configurable": {"thread_id": "free-agent-session"}}
    prompt_session = PromptSession(
        completer=SlashCommandCompleter(),
        complete_while_typing=True,
        complete_style=CompleteStyle.COLUMN,
        style=Style.from_dict(
            {
                "completion-menu.completion": "bg:#21262d #8b949e",
                "completion-menu.completion.current": "bg:#21262d #38bdf8 bold",
                "completion-menu.meta.completion": "#8b949e",
            }
        ),
    )

    console.clear()
    display_welcome_banner()

    while True:
        try:
            prompt = [
                ("#8b949e", f"{current_model_name} "),
                ("bold #38bdf8", "❯ "),
            ]
            question = (
                await prompt_session.prompt_async(
                    prompt,
                    bottom_toolbar=[
                        ("#8b949e", f" {current_model_name}  ·  / for commands"),
                    ],
                )
            ).strip()
        except KeyboardInterrupt, EOFError:
            console.print("\n[muted]Goodbye.[/muted]")
            break

        if not question or question.lower() == "/exit":
            console.print("[muted]Goodbye.[/muted]")
            break
        elif question.lower() == "/upload":
            console.print(
                Panel(
                    "Opening knowledge base creator...",
                    title="[bold primary]OMNI[/bold primary]",
                    border_style="secondary",
                    padding=(0, 1),
                    expand=False,
                )
            )
            createKnowledgeBaseFromExternalResource()
            continue
        elif question.lower() == "/clear":
            console.clear()
            display_welcome_banner()
            continue
        elif question.lower() == "/model":
            llm_model, current_model_name = changeModel()
            agent = build_agent(llm_model, TOOLS, SYSTEM_PROMPT)
            continue

        response_parts: list[str] = []
        resolved_model = None
        last_render = 0.0
        # Markdown re-rendering is O(n) in the answer length, so cap it at ~20 fps
        # instead of re-rendering on every streamed token.
        render_interval = 0.05
        initial_spinner = Spinner("dots", text="Thinking...", style="#38bdf8")

        with Live(
            Panel(
                initial_spinner,
                title="[bold primary]OMNI[/bold primary]",
                border_style="outline",
                padding=(0, 1),
                expand=False,
            ),
            console=console,
            refresh_per_second=20,
        ) as live:
            try:
                response = agent.astream(
                    {"messages": [{"role": "user", "content": question}]},
                    config=config,
                    stream_mode="messages",
                )

                async for chunk, node in response:
                    if isinstance(chunk, AIMessageChunk):
                        # Capture the specific model resolved by OpenRouter's router backend
                        meta = chunk.response_metadata
                        if meta and "model_name" in meta and not resolved_model:
                            resolved_model = meta["model_name"]

                        # Keep text even when the same chunk also carries tool calls.
                        if chunk.text:
                            response_parts.append(chunk.text)
                            now = time.monotonic()
                            if now - last_render >= render_interval:
                                last_render = now
                                live.update(_response_panel(response_parts, resolved_model))

                        if chunk.tool_calls:
                            live.update(
                                Panel(
                                    Spinner("dots", text="Using tools", style="#f59e0b"),
                                    title="[bold primary]OMNI[/bold primary]",
                                    border_style="outline",
                                    padding=(0, 1),
                                    expand=False,
                                )
                            )
                    elif chunk.__class__.__name__ == "ToolMessage":
                        live.update(
                            Panel(
                                Spinner(
                                    "dots", text="Reading tool results", style="#6366f1"
                                ),
                                title="[bold primary]OMNI[/bold primary]",
                                border_style="outline",
                                padding=(0, 1),
                                expand=False,
                            )
                        )

                # Always paint the final state: last tokens may have been throttled,
                # and a tool-only turn would otherwise leave a spinner on screen.
                live.update(_response_panel(response_parts, resolved_model))

            except Exception as e:
                live.update(
                    Panel(
                        f"{e}\n[dim]Try switching models with /model.[/dim]",
                        title="Request failed",
                        border_style="error",
                        padding=(0, 1),
                        expand=False,
                    )
                )
        console.print()


if __name__ == "__main__":
    asyncio.run(main())
