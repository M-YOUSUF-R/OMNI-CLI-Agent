"""Offline predefined Q&A knowledgebase engine for OMNI Basic Mode.

Loads the bundled JSON corpus once at import, parses both user queries and Q&A
entries into multiple weighted signals, and ranks matches with an inverted
index. A deterministic verb/entity reply layer handles conversational prompts
such as "what do you know about dog?". No LLM, API key, or network is required.
"""

import heapq
import json
import math
import re
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional

from web.backend.services.common_replies import build_common_reply, pluralize
from web.backend.services.knowledge_rules import knowledge_rules
from web.backend.services.query_parser import (
    FOLLOW_UP_PATTERNS,
    SIGNAL_WEIGHTS,
    ParsedEntry,
    ParsedQuery,
    normalize_phrase,
    parse_entry,
    parse_query,
)

DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "predefined_qna.json"


class PredefinedKnowledgeBase:
    def __init__(self) -> None:
        with DATA_FILE.open("r", encoding="utf-8") as handle:
            self.data: Dict[str, Any] = json.load(handle)
        self.entries: List[Dict[str, Any]] = self.data["qna"]
        self.categories: List[Dict[str, str]] = self.data["categories"]
        self.category_labels: Dict[str, str] = {
            cat["id"]: cat["label"] for cat in self.categories
        }
        self.intents: Dict[str, Any] = self.data["intents"]
        self.entity_facts: Dict[str, Dict[str, Any]] = dict(self.data.get("entity_facts", {}))
        # Ensure disambiguated Wikipedia titles like "Python (programming language)"
        # also register their short alias ("python") for direct lookups.
        for fact in list(self.entity_facts.values()):
            canonical = str(fact.get("canonical", ""))
            short = re.sub(r"[^a-z0-9 ]+", "", re.sub(r"\s*\(.*?\)", "", canonical.lower())).strip()
            if short and short not in self.entity_facts:
                self.entity_facts[short] = fact
        self.data_sources: List[Dict[str, Any]] = self.data.get("data_sources", [])

        self._parsed: List[ParsedEntry] = [
            parse_entry(entry, self.category_labels.get(entry["category"], ""))
            for entry in self.entries
        ]
        self._entries_by_id: Dict[str, ParsedEntry] = {
            pe.entry["id"]: pe for pe in self._parsed
        }

        # Inverted index: token -> entry indices, plus exact phrase index.
        self._postings: Dict[str, List[int]] = {}
        self._phrase_postings: Dict[str, List[int]] = {}
        for idx, parsed in enumerate(self._parsed):
            for token in parsed.signals:
                self._postings.setdefault(token, []).append(idx)
            for phrase in parsed.phrases:
                if len(phrase) >= 4:
                    self._phrase_postings.setdefault(phrase, []).append(idx)

        total = len(self.entries)
        self._idf_cache: Dict[str, float] = {}
        for token, posting in self._postings.items():
            self._idf_cache[token] = math.log(1 + total / (1 + len(posting)))

        # Lightweight per-session context for short follow-up questions.
        self._last_match: Dict[str, str] = {}

    @property
    def name(self) -> str:
        return self.data["name"]

    @property
    def version(self) -> str:
        return self.data["version"]

    def _idf(self, token: str) -> float:
        return self._idf_cache.get(token, math.log(1 + len(self.entries)))

    def info(self) -> Dict[str, Any]:
        counts: Dict[str, int] = {}
        for entry in self.entries:
            counts[entry["category"]] = counts.get(entry["category"], 0) + 1
        return {
            "name": self.name,
            "version": self.version,
            "description": self.data["description"],
            "total_entries": len(self.entries),
            "entity_facts": len(self.entity_facts),
            "knowledge_rules": knowledge_rules.stats(),
            "offline": True,
            "data_sources": self.data_sources,
            "signal_weights": SIGNAL_WEIGHTS,
            "categories": [
                {
                    "id": cat["id"],
                    "label": cat["label"],
                    "description": cat["description"],
                    "count": counts.get(cat["id"], 0),
                    "sample_questions": [
                        e["question"] for e in self.entries if e["category"] == cat["id"]
                    ][:3],
                }
                for cat in self.categories
            ],
        }

    def list_qna(
        self,
        category: Optional[str] = None,
        limit: int = 25,
        offset: int = 0,
    ) -> Dict[str, Any]:
        items = self.entries
        if category:
            items = [e for e in items if e["category"] == category]
        limit = max(1, min(limit, 100))
        offset = max(0, offset)
        return {
            "total": len(items),
            "offset": offset,
            "limit": limit,
            "items": items[offset:offset + limit],
        }

    def parse(self, query: str) -> Dict[str, Any]:
        """Expose basic query parsing and top weighted entry signals."""
        parsed = parse_query(query)
        result = parsed.as_dict()
        ranked = self._rank(parsed)
        result["candidate_matches"] = [
            {
                **item["parsed"].breakdown(parsed.token_set),
                "score": round(item["score"], 4),
                "question": item["parsed"].entry["question"],
            }
            for item in ranked[:5]
        ]
        return result

    def _rank(self, parsed: ParsedQuery, limit: int = 12) -> List[Dict[str, Any]]:
        """Rank candidate entries using multiple independently weighted signals."""
        if not parsed.token_set and not parsed.phrase:
            return []

        candidates: set[int] = set()
        for token in parsed.token_set:
            candidates.update(self._postings.get(token, ()))
        if len(parsed.phrase) >= 4:
            candidates.update(self._phrase_postings.get(parsed.phrase, ()))
        if not candidates:
            return []

        query_norm = math.sqrt(sum(parsed.signals.values())) or 1.0
        focus_tokens = set(parsed.focus.split()) if parsed.focus else set()
        ranked: List[Dict[str, Any]] = []

        for idx in candidates:
            pe = self._parsed[idx]
            overlap = parsed.token_set & pe.signals.keys()
            if not overlap and parsed.phrase not in pe.phrases:
                continue

            signal_score = 0.0
            for token in overlap:
                # Query weight x entry field weight(s) x IDF. One token can
                # contribute from question, keywords, bigrams, answer, category,
                # and entity alias signals simultaneously.
                signal_score += parsed.signals[token] * pe.signals[token] * self._idf(token)
            score = signal_score / (query_norm * math.sqrt(pe.core_weight))

            exact_phrase = parsed.phrase == pe.question_phrase and bool(parsed.phrase)
            if exact_phrase:
                score += 1.6
            elif len(parsed.phrase) >= 8 and (
                parsed.phrase in pe.question_phrase or pe.question_phrase in parsed.phrase
            ):
                score += 0.30

            for phrase, weight in pe.phrases.items():
                if phrase != pe.question_phrase and len(phrase) >= 4 and phrase in parsed.phrase:
                    score += weight

            if overlap:
                score += 0.45 * (len(overlap) / len(parsed.token_set))
            if focus_tokens & pe.signals.keys():
                score += 0.22 * max(self._idf(t) for t in focus_tokens & pe.signals.keys())

            # When the user asks "what is X?", "who is X?", or "what do you know about X?",
            # prefer the canonical encyclopedia entry for X over incidental mentions.
            if (
                parsed.pattern in {"what_is", "who_is", "knowledge_about"}
                and parsed.focus_raw
                and pe.entry.get("category") == "entity-facts"
            ):
                entity_names = {
                    re.sub(r"\s*\([^)]*\)", "", e.lower()).strip()
                    for e in pe.entry.get("entities", [])
                }
                if parsed.focus_raw in entity_names:
                    score += 4.5

            score *= pe.tier
            ranked.append({
                "score": score,
                "parsed": pe,
                "matched_count": len(overlap),
                "exact_phrase": exact_phrase,
                "overlap": overlap,
            })

        top = heapq.nlargest(limit, ranked, key=lambda item: item["score"])
        top.sort(key=lambda item: item["score"], reverse=True)
        return top

    def _detect_intent(self, query: str) -> Optional[str]:
        phrase = normalize_phrase(query)
        words = phrase.split()
        best_intent = None
        best_len = 0
        for intent_name, intent in self.intents.items():
            if intent_name == "fallback":
                continue
            for keyword in intent.get("keywords", []):
                kw_phrase = normalize_phrase(keyword)
                if not kw_phrase or len(kw_phrase) <= best_len:
                    continue
                # Word-boundary match so "yo" does not match "you" or "hi" match "which".
                pattern = r"(?<![a-z0-9])" + re.escape(kw_phrase) + r"(?![a-z0-9])"
                if re.search(pattern, phrase):
                    best_intent = intent_name
                    best_len = len(kw_phrase)
        if best_intent and (len(words) <= 8 or best_len >= 6):
            return best_intent
        return None

    def _suggestions(
        self,
        ranked: List[Dict[str, Any]],
        entry: Optional[Dict[str, Any]],
        extra: Optional[List[str]] = None,
    ) -> List[str]:
        suggestions: List[str] = []
        for item in (extra or []) + (entry.get("follow_up", []) if entry else []):
            if item and item not in suggestions:
                suggestions.append(item)
        for candidate in ranked:
            question = candidate["parsed"].entry["question"]
            if question != (entry or {}).get("question") and question not in suggestions:
                suggestions.append(question)
            if len(suggestions) >= 4:
                break
        return suggestions[:4]

    def _result(
        self,
        answer: str,
        parsed: ParsedQuery,
        ranked: List[Dict[str, Any]],
        *,
        entry: Optional[Dict[str, Any]] = None,
        score: float = 0.0,
        intent: Optional[str] = None,
        reply_type: str = "kb",
        entity: Optional[str] = None,
        suggestions: Optional[List[str]] = None,
        overlap: Optional[set] = None,
        parsed_entry: Optional[ParsedEntry] = None,
        reasoning_trace: Optional[List[Dict[str, Any]]] = None,
        facts_used: Optional[List[str]] = None,
        rules_used: Optional[List[str]] = None,
        learned_facts: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        return {
            "answer": answer,
            "matched_id": entry["id"] if entry else None,
            "matched_question": entry["question"] if entry else None,
            "category": entry["category"] if entry else None,
            "category_label": self.category_labels.get(entry["category"], entry["category"]) if entry else None,
            "score": round(score, 4),
            "intent": intent,
            "reply_type": reply_type,
            "entity": entity,
            "suggestions": suggestions if suggestions is not None else self._suggestions(ranked, entry),
            "parse": parsed.as_dict(),
            "matched_signals": parsed_entry.breakdown(overlap or set()) if parsed_entry else {},
            "reasoning_trace": reasoning_trace or [],
            "facts_used": facts_used or [],
            "rules_used": rules_used or [],
            "learned_facts": learned_facts or [],
            "source": "predefined_kb",
            "total_entries": len(self.entries),
        }

    def search(self, query: str, limit: int = 5) -> Dict[str, Any]:
        if not query or not query.strip():
            return {"query": query or "", "matches": [], "total_entries": len(self.entries)}
        parsed = parse_query(query)
        ranked = self._rank(parsed, limit=max(1, min(limit, 20)))
        return {
            "query": query,
            "parse": parsed.as_dict(),
            "total_entries": len(self.entries),
            "matches": [
                {
                    "id": item["parsed"].entry["id"],
                    "category": item["parsed"].entry["category"],
                    "category_label": self.category_labels.get(
                        item["parsed"].entry["category"], item["parsed"].entry["category"]
                    ),
                    "question": item["parsed"].entry["question"],
                    "answer": item["parsed"].entry["answer"],
                    "score": round(item["score"], 4),
                    "matched_signals": item["parsed"].breakdown(item["overlap"]),
                }
                for item in ranked
            ],
        }

    def answer(self, query: str, session_id: Optional[str] = None) -> Dict[str, Any]:
        parsed = parse_query(query)
        if not parsed.raw:
            return self._result(
                "Please type a question and I'll look it up in the predefined knowledgebase.",
                parsed,
                [],
                intent="empty",
                reply_type="fallback",
                suggestions=[cat["sample_questions"][0] for cat in self.info()["categories"][:4]],
            )

        # Classical AI learning: passively capture harmless user facts (name, likes/dislikes).
        learned_now = knowledge_rules.passive_learn(parsed.raw, session_id)

        # Explicit Fact/Rule teaching, inspection, and logical inference run before Q&A search.
        rule_result = knowledge_rules.handle_query(parsed.raw, session_id=session_id)
        if rule_result:
            return self._result(
                rule_result["answer"],
                parsed,
                [],
                score=10.0,
                intent=None,
                reply_type=rule_result["reply_type"],
                entity=rule_result.get("entity"),
                suggestions=rule_result.get("suggestions"),
                reasoning_trace=rule_result.get("reasoning_trace"),
                facts_used=rule_result.get("facts_used"),
                rules_used=rule_result.get("rules_used"),
                learned_facts=learned_now,
            )

        ranked = self._rank(parsed)
        best = ranked[0] if ranked else None
        best_score = best["score"] if best else 0.0
        best_entry = best["parsed"].entry if best else None
        best_pe = best["parsed"] if best else None
        best_overlap = best["overlap"] if best else set()
        intent = self._detect_intent(parsed.raw)
        common = build_common_reply(parsed, self.entity_facts)

        # Explicit conversational intents take priority on short greetings,
        # thanks, farewells, and identity questions, even when a large corpus
        # happens to contain a literal entry mentioning the same word.
        exact_curated = bool(
            best and best["exact_phrase"] and best["parsed"].entry.get("source") == "curated"
        )
        short_utterance = len(parsed.phrase.split()) <= 6
        if intent and not exact_curated and (short_utterance or best_score < 0.60):
            responses = self.intents[intent]["responses"]
            index = (sum(ord(ch) for ch in parsed.phrase) + len(ranked)) % len(responses)
            return self._result(
                responses[index], parsed, ranked,
                score=best_score, intent=intent, reply_type="intent",
                learned_facts=learned_now,
            )

        # Short follow-ups borrow topic context from the previous turn in this session.
        if session_id and parsed.phrase in FOLLOW_UP_PATTERNS:
            previous_id = self._last_match.get(session_id)
            if previous_id:
                if previous_id.startswith("entity:"):
                    entity_key = previous_id.split(":", 1)[1]
                    fact = self.entity_facts.get(entity_key)
                    if fact:
                        fact_lines = knowledge_rules.summarize_entity_facts(fact["canonical"], session_id=session_id)
                        extra = f"\n\n**Related facts:** {'; '.join(fact_lines[:4])}." if fact_lines else ""
                        return self._result(
                            f"More about **{fact['canonical']}**: {fact['summary']}{extra}",
                            parsed,
                            ranked,
                            score=1.5,
                            reply_type="entity_focus",
                            entity=fact["canonical"],
                            facts_used=fact_lines[:4],
                            suggestions=[f"What facts do you know about {fact['canonical']}?", f"Do you like {pluralize(fact['canonical'])}?"],
                            learned_facts=learned_now,
                        )
                elif previous_id in self._entries_by_id:
                    prev_pe = self._entries_by_id[previous_id]
                    best_pe = prev_pe
                    best_entry = prev_pe.entry
                    best_score = max(best_score, 1.5)
                    return self._result(
                        best_entry["answer"],
                        parsed,
                        ranked,
                        entry=best_entry,
                        score=best_score,
                        reply_type="kb_followup",
                        overlap=best_overlap,
                        parsed_entry=best_pe,
                        learned_facts=learned_now,
                    )

        # Confidence + token-overlap floor avoids false positives on incidental words.
        has_enough_overlap = (
            best is not None
            and (best["matched_count"] >= 2 or len(parsed.token_set) <= 2 or best["exact_phrase"])
        )
        entity_intent = parsed.pattern in {"knowledge_about", "you_like", "user_like"}
        focus_tokens = set(parsed.focus.split()) if parsed.focus else set()
        focus_in_match = best_pe is not None and (
            not entity_intent
            or not focus_tokens
            or bool(focus_tokens & best_pe.signals.keys())
        )
        strong_match = (
            best_entry is not None
            and best_score >= 1.0
            and has_enough_overlap
            and focus_in_match
        )

        if strong_match:
            answer = best_entry["answer"]
            reply_type = "kb"
            extra_suggestions: List[str] = []
            facts_used: List[str] = []
            rules_used: List[str] = []
            # Enrich entity encyclopedia answers with a conversational entity/you line
            # plus symbolic facts (and learned user preference when available).
            if common and best_entry.get("category") == "entity-facts":
                plural = pluralize(common["entity"])
                animal_note = common.get("animal_note", "")
                you_focus = parsed.pattern in {"you_like", "user_like"} and parsed.sentiment != "negative"
                symbolic_facts = knowledge_rules.summarize_entity_facts(common["entity"], session_id=session_id)
                if symbolic_facts:
                    facts_used = symbolic_facts[:4]
                parts = [f"You like {plural}!" if you_focus else "", answer]
                if animal_note and animal_note not in answer:
                    parts.append(animal_note)
                # Note if we already learned the user likes this entity in this session.
                if session_id and knowledge_rules.infer("user_likes", [common["entity"]], session_id)["proved"]:
                    parts.append(f"(I remember you like {plural}!)")
                else:
                    parts.append(f"Do you like {plural}?")
                answer = " ".join(p for p in parts if p)
                reply_type = "kb+entity"
                extra_suggestions = common["suggestions"] + ([f"What facts do you know about {common['entity']}?"] if symbolic_facts else [])
            if session_id:
                if len(self._last_match) > 500:
                    self._last_match.clear()
                self._last_match[session_id] = best_entry["id"]
            return self._result(
                answer, parsed, ranked,
                entry=best_entry, score=best_score, intent=None,
                reply_type=reply_type, entity=common["entity"] if common else None,
                suggestions=self._suggestions(ranked, best_entry, extra_suggestions),
                overlap=best_overlap, parsed_entry=best_pe,
                facts_used=facts_used, rules_used=rules_used,
                learned_facts=learned_now,
            )

        # Verb/entity intelligence: respond to the focus or verb even with no
        # confident Q&A match (e.g. "what do you know about dog?", "do you like cat?").
        if common:
            if session_id and common.get("entity"):
                if len(self._last_match) > 500:
                    self._last_match.clear()
                self._last_match[session_id] = "entity:" + common["entity"].lower()
            facts_used = knowledge_rules.summarize_entity_facts(common["entity"], session_id=session_id)[:4] if common.get("entity") else []
            return self._result(
                common["answer"], parsed, ranked,
                score=best_score, intent=None,
                reply_type=common["reply_type"], entity=common["entity"],
                suggestions=common["suggestions"] + self._suggestions(ranked, None)[:2],
                facts_used=facts_used,
                learned_facts=learned_now,
            )

        fallback = self.intents["fallback"]["responses"]
        index = sum(ord(ch) for ch in parsed.phrase) % len(fallback)
        return self._result(
            fallback[index], parsed, ranked,
            score=best_score, intent="fallback", reply_type="fallback",
            learned_facts=learned_now,
        )

    async def stream_answer(
        self, query: str, session_id: Optional[str] = None
    ) -> AsyncGenerator[str, None]:
        result = self.answer(query, session_id=session_id)
        answer = result["answer"]

        yield f"event: start\ndata: {json.dumps({'model': 'predefined-kb', 'mode': 'basic'})}\n\n"
        yield f"event: meta\ndata: {json.dumps({'resolved_model': 'predefined-kb', 'kb': True})}\n\n"
        match_event = {
            key: result[key]
            for key in (
                "matched_id", "matched_question", "category", "category_label",
                "score", "intent", "suggestions", "total_entries", "reply_type",
                "entity", "parse", "matched_signals",
                "reasoning_trace", "facts_used", "rules_used", "learned_facts",
            )
        }
        yield f"event: kb_match\ndata: {json.dumps(match_event)}\n\n"

        # Stream in short word groups so Basic Mode feels like a chatbot while
        # staying fully deterministic and local.
        words = answer.split(" ")
        buffer: List[str] = []
        for word in words:
            buffer.append(word)
            if len(buffer) >= 4:
                yield f"event: token\ndata: {json.dumps({'token': ' '.join(buffer) + ' '})}\n\n"
                buffer = []
        if buffer:
            yield f"event: token\ndata: {json.dumps({'token': ' '.join(buffer)})}\n\n"

        yield (
            f"event: done\ndata: {json.dumps({'full_text': answer, 'resolved_model': 'predefined-kb', 'kb_match': result})}\n\n"
        )


predefined_kb = PredefinedKnowledgeBase()
