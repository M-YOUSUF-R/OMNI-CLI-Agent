"""Chat memory regression test: saved messages must seed a thread and be seen
by the model on the next turn (uses a local fake model, no network).

Run from the project root:
    .venv\\Scripts\\python.exe web/backend/tests/test_chat_memory.py
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from langchain_core.language_models.chat_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402

from web.backend.services.agent_service import agent_manager  # noqa: E402

SEEN = []


class RecordingModel(BaseChatModel):
    @property
    def _llm_type(self):
        return "recording"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        SEEN.append([message.content for message in messages])
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="ok"))])


def main() -> None:
    session = "99999999-9999-9999-9999-999999999999"

    imported = agent_manager.import_thread_memory(
        session,
        [
            {"role": "user", "content": "first question"},
            {"role": "assistant", "content": "first answer"},
        ],
    )
    assert imported == 2

    agent = agent_manager._build_agent(RecordingModel(), "safe")
    config = {"configurable": {"thread_id": session}}

    assert agent_manager._apply_pending_import(agent, config, session) == 2
    # The seed is consumed once.
    assert agent_manager._apply_pending_import(agent, config, session) == 0

    agent.invoke({"messages": [HumanMessage(content="follow up")]}, config)
    assert SEEN[-1][-3:] == ["first question", "first answer", "follow up"], SEEN[-1]

    state = agent.get_state(config)
    assert [message.content for message in state.values["messages"]] == [
        "first question",
        "first answer",
        "follow up",
        "ok",
    ]

    assert agent_manager.clear_thread_memory(session)
    print("chat memory OK")


if __name__ == "__main__":
    main()
