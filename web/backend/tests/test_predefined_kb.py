"""Offline tests for the Basic Mode predefined Q&A knowledgebase, parser, and Fact/Rule engine.

Run from the project root:
    .venv\\Scripts\\python.exe web/backend/tests/test_predefined_kb.py
"""

import asyncio
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from web.backend.main import app  # noqa: E402
from web.backend.services.agent_service import agent_manager  # noqa: E402
from web.backend.services.knowledge_rules import knowledge_rules  # noqa: E402
from web.backend.services.predefined_kb import predefined_kb  # noqa: E402


def parse_sse(text: str):
    events = []
    for raw in text.strip().split("\n\n"):
        if not raw.strip():
            continue
        name = "token"
        data = ""
        for line in raw.splitlines():
            if line.startswith("event: "):
                name = line[7:].strip()
            elif line.startswith("data: "):
                data += line[6:]
        events.append((name, json.loads(data)))
    return events


def main() -> None:
    info = predefined_kb.info()
    assert info["total_entries"] >= 100
    assert len(info["categories"]) >= 12
    assert info["offline"] is True
    assert info["knowledge_rules"]["total_facts"] >= 100
    assert info["knowledge_rules"]["total_rules"] >= 8
    for src in info["data_sources"]:
        assert src["entries"] >= 0, f"Invalid negative count for source: {src}"

    expected = [
        ("how do I start the web version?", "gs-003"),
        ("what is Basic Mode?", "bm-001"),
        ("how does Basic Mode match my question?", "bm-002"),
        ("pdf upload limits", "kb-002"),
        ("what permission modes exist?", "pm-001"),
        ("how do I save a chat?", "cm-001"),
        ("what is the security vault?", "sec-001"),
        ("which models are available in the web version?", "mdl-001"),
        ("why is the model dropdown disabled?", "bm-006"),
        ("what is RAG?", "kb-010"),
    ]
    for query, expected_id in expected:
        result = predefined_kb.answer(query)
        assert result["matched_id"] == expected_id, (
            f"{query!r} -> {result['matched_id']} ({result['score']}), expected {expected_id}"
        )
        # Every matched question must carry more than one weighted signal.
        sig_count = len(result["matched_signals"].get("matched_signals", {}))
        assert sig_count >= 1, f"No weighted signals for {query!r}"
        first_token = next(iter(result["matched_signals"]["matched_signals"].values()))
        assert len(first_token["fields"]) >= 2 or sig_count >= 2, (
            f"Expected multi-signal weights for {query!r}: {result['matched_signals']}"
        )

    # Conversational intents
    assert predefined_kb.answer("hello")["intent"] == "greeting"
    assert predefined_kb.answer("thanks a lot")["intent"] == "thanks"
    assert predefined_kb.answer("who are you")["intent"] == "identity"
    assert predefined_kb.answer("goodbye")["intent"] == "farewell"

    # Verb/entity parsing & common replies
    dog = predefined_kb.answer("what do you know about dog?")
    assert dog["entity"] == "Dog"
    assert "know" in dog["parse"]["verbs"]
    assert "do" not in dog["parse"]["verbs"], dog["parse"]
    assert "dog" in dog["answer"].lower()
    assert "good animal" in dog["answer"].lower() or "like dogs" in dog["answer"].lower()

    dog_like = predefined_kb.answer("do you like dog?")
    assert dog_like["entity"] == "Dog"
    assert "like" in dog_like["parse"]["verbs"]
    assert "you like dogs" in dog_like["answer"].lower()

    elephant = predefined_kb.answer("tell me about elephant")
    assert elephant["parse"]["pattern"] == "knowledge_about", elephant["parse"]
    assert elephant["entity"] == "Elephant", elephant

    py = predefined_kb.answer("what is a python?")
    assert py["entity"] == "Python", py
    assert py["parse"]["focus"] == "python", py["parse"]

    # Classical AI Fact & Rule inference
    is_dog_animal = predefined_kb.answer("is a dog an animal?")
    assert is_dog_animal["reply_type"] == "rule_inference", is_dog_animal
    assert "R1" in is_dog_animal["rules_used"]
    assert "yes" in is_dog_animal["answer"].lower()

    is_cat_mammal = predefined_kb.answer("is a cat a mammal?")
    assert is_cat_mammal["reply_type"] == "rule_inference"
    assert "yes" in is_cat_mammal["answer"].lower()

    # Defeasible reasoning (birds can fly, penguins CANNOT fly)
    eagle_fly = predefined_kb.answer("can an eagle fly?")
    assert eagle_fly["reply_type"] == "rule_inference"
    assert "yes" in eagle_fly["answer"].lower()
    assert "R4" in eagle_fly["rules_used"]

    penguin_fly = predefined_kb.answer("can a penguin fly?")
    assert penguin_fly["reply_type"] == "rule_exception"
    assert "no" in penguin_fly["answer"].lower()

    # Capital/location transitivity
    paris_europe = predefined_kb.answer("is paris in europe?")
    assert paris_europe["reply_type"] == "rule_inference"
    assert "yes" in paris_europe["answer"].lower()

    # Session-scoped learning: teaching a fact & passive preference learning
    learn_session = "22222222-2222-2222-2222-222222222222"
    taught = predefined_kb.answer("A corgi is a dog.", session_id=learn_session)
    assert taught["reply_type"] == "fact_learned", taught
    corgi_mammal = predefined_kb.answer("is a corgi a mammal?", session_id=learn_session)
    assert corgi_mammal["reply_type"] == "rule_inference", corgi_mammal
    assert "yes" in corgi_mammal["answer"].lower()
    # Other sessions must stay isolated
    other_corgi = knowledge_rules.infer("is_a", ["corgi", "mammal"], session_id="33333333-3333-3333-3333-333333333333")
    assert other_corgi["proved"] is False

    # Teaching a custom rule (puppy and corgi are both dogs, so rule fires via forward chaining)
    rule_reply = predefined_kb.answer("Rule: IF ?x is a dog THEN ?x is playful", session_id=learn_session)
    assert rule_reply["reply_type"] == "rule_learned", rule_reply
    assert knowledge_rules.infer("property", ["puppy", "playful"], session_id=learn_session)["proved"] is True
    assert knowledge_rules.infer("property", ["corgi", "playful"], session_id=learn_session)["proved"] is True

    # Passive learning remembers user preference
    predefined_kb.answer("I like dogs", session_id=learn_session)
    assert knowledge_rules.infer("user_likes", ["dog"], session_id=learn_session)["proved"] is True
    assert knowledge_rules.infer("user_might_like", ["animal"], session_id=learn_session)["proved"] is True
    knowledge_rules.clear_session(learn_session)

    # Unknown input produces a fallback with suggestions, never a fabricated answer
    unknown = predefined_kb.answer("zzzz quantum banana llama")
    assert unknown["intent"] == "fallback"
    assert unknown["matched_id"] is None
    assert unknown["suggestions"]

    # Follow-up keeps the prior topic within a session (even when follow-up is all stopwords)
    session = "11111111-1111-1111-1111-111111111111"
    first = predefined_kb.answer("what is the security vault?", session_id=session)
    assert first["matched_id"] == "sec-001"
    follow_up = predefined_kb.answer("tell me more", session_id=session)
    assert follow_up["matched_id"] == "sec-001", follow_up

    # Streaming emits the same SSE contract as the agent, plus kb_match
    async def collect_events():
        return [event async for event in predefined_kb.stream_answer("what is Basic Mode?")]

    events = asyncio.run(collect_events())
    events = parse_sse("\n\n".join(events))
    names = [name for name, _ in events]
    assert names[0] == "start"
    assert "meta" in names and "kb_match" in names and names[-1] == "done"
    assert "".join(data["token"] for name, data in events if name == "token").strip() == (
        predefined_kb.answer("what is Basic Mode?")["answer"]
    )

    client = TestClient(app)
    assert client.get("/api/basic/info").status_code == 200
    assert client.get("/api/basic/qna?category=basic-mode&limit=5").status_code == 200
    assert client.get("/api/basic/parse", params={"query": "what do you know about dog?"}).status_code == 200
    assert client.get("/api/basic/facts", params={"entity": "dog"}).status_code == 200
    assert client.get("/api/basic/rules").status_code == 200
    infer_res = client.post("/api/basic/infer", json={"predicate": "is_a", "args": ["dog", "animal"]})
    assert infer_res.status_code == 200 and infer_res.json()["proved"] is True
    search = client.post("/api/basic/search", json={"query": "pdf upload limits"})
    assert search.status_code == 200
    assert search.json()["matches"][0]["id"] == "kb-002"

    # Teach & clear fact via API
    teach_res = client.post(
        "/api/basic/facts",
        json={"predicate": "is_a", "args": ["beagle", "dog"], "session_id": learn_session},
    )
    assert teach_res.status_code == 200
    assert any(f["expression"] == "is_a(beagle, mammal)" for f in teach_res.json()["newly_derived"])
    assert client.delete("/api/basic/facts", params={"session_id": learn_session}).status_code == 200

    # Basic mode chat stream must work without any model or API key
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"query": "what is Basic Mode?", "mode": "basic", "session_id": session},
    ) as response:
        assert response.status_code == 200
        streamed = parse_sse("".join(response.iter_text()))
    assert streamed[-1][0] == "done"
    assert streamed[-1][1]["resolved_model"] == "predefined-kb"
    assert any(name == "kb_match" for name, _ in streamed)
    assert any(item["query"] == "what is Basic Mode?" for item in agent_manager.history)

    # An explicitly invalid mode is rejected
    bad = client.post("/api/chat/stream", json={"query": "hi", "mode": "nope"})
    assert bad.status_code == 422

    print(
        f"predefined knowledgebase OK | qna={info['total_entries']} "
        f"| facts={info['knowledge_rules']['total_facts']} "
        f"| rules={info['knowledge_rules']['total_rules']}"
    )


if __name__ == "__main__":
    main()
