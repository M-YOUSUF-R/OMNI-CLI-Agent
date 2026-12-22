"""Verb- and entity-aware conversational replies for OMNI Basic Mode.

This rule-based layer complements Q&A lookup: when a user asks about a topic or
mentions a verb + name (e.g. "what do you know about dog?" or "do you like dog?"),
it extracts the focus and responds in a natural, deterministic way using entity
facts from the bundled corpus. No LLM or network access is used.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from web.backend.services.query_parser import ParsedQuery

IRREGULAR_PLURALS = {
    "mouse": "mice", "goose": "geese", "child": "children", "person": "people",
    "man": "men", "woman": "women", "foot": "feet", "tooth": "teeth",
    "fish": "fish", "sheep": "sheep", "deer": "deer", "species": "species",
}

POSITIVE_VERBS = {"like", "love", "enjoy", "prefer"}
NEGATIVE_VERBS = {"hate", "dislike"}


def pluralize(term: str) -> str:
    clean = term.strip()
    lower = clean.lower()
    if lower.endswith("s") and not lower.endswith("ss"):
        return clean
    if lower in IRREGULAR_PLURALS:
        return IRREGULAR_PLURALS[lower]
    if lower.endswith("y") and len(lower) > 2 and lower[-2] not in "aeiou":
        return clean[:-1] + "ies"
    if lower.endswith(("s", "x", "ch", "sh")):
        return clean + "es"
    return clean + "s"


def singular_key(term: str) -> str:
    text = re.sub(r"[^a-z0-9 ]+", "", term.lower()).strip()
    if text.endswith("ies") and len(text) > 4:
        return text[:-3] + "y"
    if text.endswith("es") and text[:-2] in {"fox", "bus", "box", "watch"}:
        return text[:-2]
    if text.endswith("s") and not text.endswith("ss") and len(text) > 3:
        return text[:-1]
    return text


def lookup_entity(parsed: ParsedQuery, entity_facts: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    for candidate in (parsed.focus_raw, parsed.focus_display, parsed.focus):
        if not candidate:
            continue
        normalized = re.sub(r"\s*\(.*?\)", "", re.sub(r"[^a-z0-9 ]+", "", candidate.lower())).strip()
        for key in (normalized, singular_key(normalized)):
            if key and key in entity_facts:
                return entity_facts[key]
    return None


def _short_fact(fact: Dict[str, Any], max_chars: int = 260) -> str:
    summary = fact.get("summary", "").strip()
    if len(summary) <= max_chars:
        return summary.rstrip()
    cut = summary[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:")
    return cut + "."


def _entity_terms(parsed: ParsedQuery, fact: Optional[Dict[str, Any]]) -> Tuple[str, str]:
    """Return (canonical display, lowercase reference used in sentences)."""
    canonical = fact["canonical"] if fact else (parsed.focus_display or "")
    canonical = re.sub(r"\s*\([^)]*\)", "", canonical).strip().strip("?!.,;:")
    if not canonical:
        return "", ""
    if fact and fact.get("topic") == "animals & nature":
        reference = pluralize(canonical).lower()
    else:
        reference = canonical.lower()
    return canonical, reference


def _animal_comment(fact: Optional[Dict[str, Any]], reference: str) -> str:
    if fact and fact.get("topic") == "animals & nature":
        return f"{reference.capitalize()} are good animals and, for many people, loyal companions."
    return ""


def _suggestions(canonical: str, reference: str) -> List[str]:
    items = [
        f"Do you like {reference}?",
        f"What do you know about {canonical}?",
        f"Tell me more about {canonical}",
    ]
    return list(dict.fromkeys(items))[:4]


def build_common_reply(
    parsed: ParsedQuery,
    entity_facts: Dict[str, Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Generate a conversational reply when a verb/entity pattern is detected."""
    fact = lookup_entity(parsed, entity_facts)
    canonical, reference = _entity_terms(parsed, fact)
    if not canonical:
        return None

    # Avoid misfiring on teach/list/explain patterns handled by the Fact/Rule engine.
    if parsed.pattern in {"teach_fact", "teach_rule", "explain_fact"}:
        return None
    if parsed.pattern == "verify_fact" and not fact:
        return None

    fact_text = _short_fact(fact) if fact else ""
    animal_note = _animal_comment(fact, reference)
    pattern = parsed.pattern
    mentions_you = parsed.mentions_you or pattern == "you_like"
    is_negative = (
        parsed.sentiment == "negative"
        or any(v in NEGATIVE_VERBS for v in parsed.verbs)
        and pattern in {"user_like", "you_like"}
    )

    if pattern in {"you_like", "user_like"}:
        opener = f"You don't seem to like {reference}." if is_negative else f"You like {reference}!"
        parts = [opener]
        if animal_note:
            parts.append(animal_note)
        elif fact_text:
            parts.append(fact_text)
        else:
            parts.append(f"{reference.capitalize()} is a topic you can ask me about in more detail.")
        parts.append(f"Would you like to know more about {reference}?")
        return {
            "answer": " ".join(parts),
            "reply_type": "entity_you",
            "entity": canonical,
            "reference": reference,
            "fact": bool(fact),
            "animal_note": animal_note,
            "suggestions": _suggestions(canonical, reference),
        }

    if pattern == "knowledge_about" or (fact and parsed.focus):
        parts: List[str] = []
        if fact:
            parts.append(f"Here's what I know about {canonical}: {fact_text}")
        elif mentions_you:
            parts.append(f"You're curious about {reference} — do you like {reference}?")
        else:
            parts.append(f"I don't have a dedicated entry about {canonical} in my offline knowledgebase yet.")
        if animal_note and animal_note not in parts:
            parts.append(animal_note)
        if fact:
            parts.append(f"Do you like {reference}?")
        else:
            parts.append("Try a more specific question, or switch to Agent Mode for a live web search.")
        return {
            "answer": " ".join(parts),
            "reply_type": "entity_focus" if fact else "generic_entity",
            "entity": canonical,
            "reference": reference,
            "fact": bool(fact),
            "animal_note": animal_note,
            "suggestions": _suggestions(canonical, reference),
        }

    # Verb-driven general reply when the user states an action with an object.
    if parsed.mentions_i and parsed.verbs:
        verb = parsed.verbs[0]
        obj = reference or ""
        if obj and verb in POSITIVE_VERBS:
            return {
                "answer": f"You {verb} {obj}! " + (animal_note or fact_text or f"{obj.capitalize()} is an interesting topic to explore.")
                + f" Would you like to know more about {obj}?",
                "reply_type": "verb_statement",
                "entity": canonical,
                "reference": reference,
                "fact": bool(fact),
                "animal_note": animal_note,
                "suggestions": _suggestions(canonical, reference),
            }
        if obj:
            return {
                "answer": f"You mentioned that you {verb} {obj}. " + (fact_text or "Ask me a specific question about it and I'll check my knowledgebase."),
                "reply_type": "verb_statement",
                "entity": canonical,
                "reference": reference,
                "fact": bool(fact),
                "animal_note": animal_note,
                "suggestions": _suggestions(canonical, reference),
            }

    if fact and parsed.focus and parsed.pattern in {"what_is", "who_is", "knowledge_about", None}:
        return {
            "answer": f"Here's what I know about {canonical}: {fact_text} Do you like {reference}?",
            "reply_type": "entity_focus",
            "entity": canonical,
            "reference": reference,
            "fact": bool(fact),
            "animal_note": animal_note,
            "suggestions": _suggestions(canonical, reference),
        }

    return None
