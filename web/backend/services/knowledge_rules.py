"""Classical AI Facts, Rules, and Inference Engine for OMNI Basic Mode.

Implements textbook Knowledge-Based System primitives with zero external
dependencies:
  - Facts: grounded predicates such as is_a(dog, canine), property(dog, loyal),
    cannot(penguin, fly), capital_of(france, paris), user_likes(dog).
  - Rules: Horn clauses with variables (?x, ?y, ?z) and optional negation-as-
    failure (`negated`) for default/defeasible reasoning (e.g. birds can fly,
    unless explicitly known to `cannot(X, fly)` like penguins).
  - Forward chaining: derives new facts to fixpoint (bounded) and stores
    provenance so every derived fact can explain which rule & facts produced it.
  - Backward chaining: answers verification queries with a readable proof trace.
  - Session learning: lets users teach facts and rules naturally in chat
    ("a husky is a dog", "remember that mars is red", "if X is a puppy then X is a dog",
    "I like dogs") without mutating the bundled base file.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

FACTS_RULES_FILE = Path(__file__).resolve().parents[1] / "data" / "facts_rules.json"

MAX_CHAIN_ITERATIONS = 8
MAX_DERIVED_FACTS = 4000
MAX_SESSIONS = 300
MAX_PROOF_DEPTH = 6

FactKey = Tuple[str, Tuple[str, ...]]


def _norm(value: str) -> str:
    """Normalize an entity/predicate string for symbolic matching."""
    text = re.sub(r"\s+", " ", str(value or "").strip().lower()).strip("?!.,;:")
    for prefix in ("the ", "a ", "an "):
        if text.startswith(prefix) and len(text) > len(prefix) + 1:
            text = text[len(prefix):].strip()
    return text


def _singular(term: str) -> str:
    text = _norm(term)
    if " " in text:
        parts = text.split()
        parts[-1] = _singular(parts[-1])
        return " ".join(parts)
    if text in {"species", "series", "news", "mars", "venus", "paris", "gas", "lens", "bus", "physics", "mathematics"}:
        return text
    if text.endswith("ies") and len(text) > 4:
        return text[:-3] + "y"
    if text.endswith(("ses", "xes", "ches", "shes")) and len(text) > 4:
        return text[:-2]
    if text.endswith("s") and not text.endswith("ss") and len(text) > 3:
        return text[:-1]
    return text


def _is_var(term: str) -> bool:
    return term.startswith("?")


def _format_fact(key: FactKey) -> str:
    pred, args = key
    return f"{pred}({', '.join(args)})"


def _human_fact(key: FactKey) -> str:
    pred, args = key
    if pred == "is_a" and len(args) == 2:
        article = "an" if args[1][:1] in "aeiou" else "a"
        return f"{args[0]} is {article} {args[1]}"
    if pred == "property" and len(args) == 2:
        return f"{args[0]} is {args[1]}"
    if pred == "has" and len(args) == 2:
        return f"{args[0]} has {args[1]}"
    if pred == "can" and len(args) == 2:
        return f"{args[0]} can {args[1]}"
    if pred == "cannot" and len(args) == 2:
        return f"{args[0]} cannot {args[1]}"
    if pred == "capital_of" and len(args) == 2:
        return f"{args[1]} is the capital of {args[0]}"
    if pred == "located_in" and len(args) == 2:
        return f"{args[0]} is located in {args[1]}"
    if pred == "used_for" and len(args) == 2:
        return f"{args[0]} is used for {args[1]}"
    if pred == "user_likes" and len(args) == 1:
        return f"you like {args[0]}"
    if pred == "user_dislikes" and len(args) == 1:
        return f"you dislike {args[0]}"
    if pred == "user_might_like" and len(args) == 1:
        return f"you might like {args[0]}"
    if pred == "user_name" and len(args) == 1:
        return f"your name is {args[0]}"
    if pred == "note" and len(args) == 1:
        return args[0]
    return _format_fact(key)


@dataclass
class Atom:
    predicate: str
    args: Tuple[str, ...]

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "Atom":
        pred = _norm(raw["predicate"]).replace(" ", "_")
        args = tuple(a.strip().lower() if _is_var(str(a).strip()) else _norm(a) for a in raw["args"])
        return cls(predicate=pred, args=args)

    def substitute(self, env: Dict[str, str]) -> FactKey:
        return (self.predicate, tuple(env.get(a, a) for a in self.args))

    def as_dict(self) -> Dict[str, Any]:
        return {"predicate": self.predicate, "args": list(self.args)}


@dataclass
class Rule:
    id: str
    name: str
    conditions: List[Atom]
    conclusion: Atom
    negated: List[Atom] = field(default_factory=list)
    description: str = ""
    source: str = "base"

    @classmethod
    def from_dict(cls, raw: Dict[str, Any], source: str = "base") -> "Rule":
        conditions = [Atom.from_dict(c) for c in raw.get("conditions", [])]
        negated = [Atom.from_dict(n) for n in raw.get("negated", [])]
        conclusion = Atom.from_dict(raw["conclusion"])
        desc = raw.get("description") or cls._build_desc(conditions, negated, conclusion)
        return cls(
            id=str(raw.get("id") or "R"),
            name=str(raw.get("name") or "Custom Rule"),
            conditions=conditions,
            conclusion=conclusion,
            negated=negated,
            description=desc,
            source=source,
        )

    @staticmethod
    def _build_desc(conditions: Sequence[Atom], negated: Sequence[Atom], conclusion: Atom) -> str:
        parts = [f"{a.predicate}({', '.join(a.args)})" for a in conditions]
        parts.extend(f"NOT {a.predicate}({', '.join(a.args)})" for a in negated)
        return f"IF {' AND '.join(parts)} THEN {conclusion.predicate}({', '.join(conclusion.args)})."

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "conditions": [c.as_dict() for c in self.conditions],
            "negated": [n.as_dict() for n in self.negated],
            "conclusion": self.conclusion.as_dict(),
            "description": self.description,
            "source": self.source,
        }


@dataclass
class FactRecord:
    key: FactKey
    source: str  # "base" | "learned" | "derived"
    rule_id: Optional[str] = None
    rule_name: Optional[str] = None
    premises: Tuple[FactKey, ...] = ()
    negated_checked: Tuple[str, ...] = ()
    note: Optional[str] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "predicate": self.key[0],
            "args": list(self.key[1]),
            "expression": _format_fact(self.key),
            "statement": _human_fact(self.key),
            "source": self.source,
            "rule_id": self.rule_id,
            "rule_name": self.rule_name,
            "premises": [_format_fact(p) for p in self.premises],
            "note": self.note,
        }


def _match_atom(atom: Atom, fact: FactKey, env: Dict[str, str]) -> Optional[Dict[str, str]]:
    if atom.predicate != fact[0] or len(atom.args) != len(fact[1]):
        return None
    new_env = dict(env)
    for pattern, value in zip(atom.args, fact[1]):
        if _is_var(pattern):
            bound = new_env.get(pattern)
            if bound is not None and bound != value:
                return None
            new_env[pattern] = value
        elif pattern != value:
            return None
    return new_env


def _unify_fact_goal(atom: Atom, goal: FactKey) -> Optional[Dict[str, str]]:
    """Unify a rule conclusion atom with a grounded query goal."""
    return _match_atom(atom, goal, {})


def _match_conditions(
    conditions: Sequence[Atom],
    facts_by_pred: Dict[str, List[FactKey]],
    env: Dict[str, str],
    used: Tuple[FactKey, ...],
) -> List[Tuple[Dict[str, str], Tuple[FactKey, ...]]]:
    if not conditions:
        return [(env, used)]
    head, *rest = conditions
    results: List[Tuple[Dict[str, str], Tuple[FactKey, ...]]] = []
    for fact in facts_by_pred.get(head.predicate, ()):
        next_env = _match_atom(head, fact, env)
        if next_env is None:
            continue
        results.extend(_match_conditions(rest, facts_by_pred, next_env, used + (fact,)))
    return results


def _parse_simple_atom(text: str) -> Optional[Atom]:
    """Parse either `pred(a, b)` or simple English clauses like `?x is a dog`."""
    raw = text.strip().strip("?!.,;")
    func = re.match(r"^([a-z_][a-z0-9_ ]*)\s*\(([^)]*)\)$", raw, re.IGNORECASE)
    if func:
        pred = _norm(func.group(1)).replace(" ", "_")
        args = [a.strip() for a in func.group(2).split(",") if a.strip()]
        if pred and args:
            return Atom.from_dict({"predicate": pred, "args": args})

    def to_var(tok: str) -> str:
        clean = tok.strip()
        if clean.startswith("?"):
            return clean.lower()
        if re.fullmatch(r"[A-Za-z]", clean):
            return "?" + clean.lower()
        return _singular(clean)

    m = re.match(r"^(.+?)\s+is\s+(?:a|an)\s+(.+)$", raw, re.IGNORECASE)
    if m:
        return Atom("is_a", (to_var(m.group(1)), to_var(m.group(2))))
    m = re.match(r"^(.+?)\s+cannot\s+(.+)$", raw, re.IGNORECASE)
    if m:
        return Atom("cannot", (to_var(m.group(1)), _norm(m.group(2))))
    m = re.match(r"^(.+?)\s+can\s+(.+)$", raw, re.IGNORECASE)
    if m:
        return Atom("can", (to_var(m.group(1)), _norm(m.group(2))))
    m = re.match(r"^(.+?)\s+has\s+(.+)$", raw, re.IGNORECASE)
    if m:
        return Atom("has", (to_var(m.group(1)), _norm(m.group(2))))
    m = re.match(r"^(.+?)\s+is\s+in\s+(.+)$", raw, re.IGNORECASE)
    if m:
        return Atom("located_in", (to_var(m.group(1)), to_var(m.group(2))))
    m = re.match(r"^(.+?)\s+is\s+(.+)$", raw, re.IGNORECASE)
    if m:
        return Atom("property", (to_var(m.group(1)), _norm(m.group(2))))
    return None


class KnowledgeRuleEngine:
    """Symbolic Fact & Rule knowledge base with forward & backward chaining."""

    def __init__(self, data_file: Path = FACTS_RULES_FILE) -> None:
        self.data_file = data_file
        self.base_facts: Dict[FactKey, FactRecord] = {}
        self.base_rules: List[Rule] = []
        self._load_base()

        # Precompute base forward-chained closure once for instant queries.
        self._base_closure: Dict[FactKey, FactRecord] = self._forward_chain(
            dict(self.base_facts), list(self.base_rules)
        )
        # Session-scoped learned facts and rules (kept in memory, never alters disk).
        self._session_facts: Dict[str, Dict[FactKey, FactRecord]] = {}
        self._session_rules: Dict[str, List[Rule]] = {}
        self._session_closure: Dict[str, Dict[FactKey, FactRecord]] = {}

    def _load_base(self) -> None:
        with self.data_file.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
        for item in raw.get("facts", []):
            pred = _norm(item["predicate"]).replace(" ", "_")
            args = tuple(_norm(a) for a in item["args"])
            key: FactKey = (pred, args)
            self.base_facts[key] = FactRecord(
                key=key, source="base", note=item.get("note")
            )
        for item in raw.get("rules", []):
            self.base_rules.append(Rule.from_dict(item, source="base"))

    def _touch_session(self, session_id: str) -> None:
        if len(self._session_facts) > MAX_SESSIONS and session_id not in self._session_facts:
            self._session_facts.clear()
            self._session_rules.clear()
            self._session_closure.clear()

    def _closure(self, session_id: Optional[str]) -> Dict[FactKey, FactRecord]:
        if not session_id:
            return self._base_closure
        if session_id not in self._session_facts and session_id not in self._session_rules:
            return self._base_closure
        cached = self._session_closure.get(session_id)
        if cached is not None:
            return cached
        merged = dict(self.base_facts)
        merged.update(self._session_facts.get(session_id, {}))
        rules = list(self.base_rules) + list(self._session_rules.get(session_id, []))
        closure = self._forward_chain(merged, rules)
        self._session_closure[session_id] = closure
        return closure

    def _rules(self, session_id: Optional[str]) -> List[Rule]:
        if not session_id:
            return list(self.base_rules)
        return list(self.base_rules) + list(self._session_rules.get(session_id, []))

    @staticmethod
    def _forward_chain(
        initial_facts: Dict[FactKey, FactRecord],
        rules: Sequence[Rule],
    ) -> Dict[FactKey, FactRecord]:
        """Forward chaining to fixpoint with negation-as-failure checks."""
        known: Dict[FactKey, FactRecord] = dict(initial_facts)
        facts_by_pred: Dict[str, List[FactKey]] = {}
        for key in known:
            facts_by_pred.setdefault(key[0], []).append(key)

        for _ in range(MAX_CHAIN_ITERATIONS):
            added: List[FactRecord] = []
            for rule in rules:
                if not rule.conditions:
                    continue
                for env, used in _match_conditions(rule.conditions, facts_by_pred, {}, ()):
                    # Check negated premises (default/defeasible reasoning).
                    blocked = False
                    neg_labels: List[str] = []
                    for neg in rule.negated:
                        neg_key = neg.substitute(env)
                        if neg_key in known:
                            blocked = True
                            break
                        neg_labels.append(f"NOT {_format_fact(neg_key)}")
                    if blocked:
                        continue
                    derived_key = rule.conclusion.substitute(env)
                    # Skip trivial self-loops or non-ground conclusions.
                    if any(_is_var(a) for a in derived_key[1]):
                        continue
                    if derived_key in known:
                        continue
                    rec = FactRecord(
                        key=derived_key,
                        source="derived",
                        rule_id=rule.id,
                        rule_name=rule.name,
                        premises=used,
                        negated_checked=tuple(neg_labels),
                    )
                    known[derived_key] = rec
                    added.append(rec)
                    facts_by_pred.setdefault(derived_key[0], []).append(derived_key)
                    if len(known) >= MAX_DERIVED_FACTS:
                        return known
            if not added:
                break
        return known

    def _explain(self, key: FactKey, closure: Dict[FactKey, FactRecord], depth: int = 0) -> List[Dict[str, Any]]:
        """Build a readable proof tree / reasoning trace for a fact."""
        if depth > MAX_PROOF_DEPTH:
            return []
        rec = closure.get(key)
        if not rec:
            return []
        steps: List[Dict[str, Any]] = []
        if rec.source == "derived":
            for premise in rec.premises:
                steps.extend(self._explain(premise, closure, depth + 1))
            steps.append({
                "kind": "rule",
                "rule_id": rec.rule_id,
                "rule_name": rec.rule_name,
                "premises": [_human_fact(p) for p in rec.premises],
                "negated_checked": list(rec.negated_checked),
                "conclusion": _human_fact(rec.key),
                "expression": _format_fact(rec.key),
            })
        else:
            steps.append({
                "kind": rec.source,
                "expression": _format_fact(rec.key),
                "statement": _human_fact(rec.key),
            })
        # Deduplicate while preserving derivation order.
        seen: Set[str] = set()
        deduped: List[Dict[str, Any]] = []
        for step in steps:
            sig = json.dumps(step, sort_keys=True)
            if sig not in seen:
                seen.add(sig)
                deduped.append(step)
        return deduped

    def _negation_blocked_trace(
        self, predicate: str, args: Tuple[str, ...], session_id: Optional[str]
    ) -> Optional[List[Dict[str, Any]]]:
        """Explain when a defeasible rule (like birds can fly) was blocked (penguin!)."""
        if predicate != "can" or len(args) != 2:
            return None
        closure = self._closure(session_id)
        block_key: FactKey = ("cannot", args)
        if block_key not in closure:
            return None
        return self._explain(block_key, closure)

    def stats(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        closure = self._closure(session_id)
        learned = len(self._session_facts.get(session_id, {})) if session_id else 0
        derived = sum(1 for rec in closure.values() if rec.source == "derived")
        rules = self._rules(session_id)
        return {
            "base_facts": len(self.base_facts),
            "learned_facts": learned,
            "derived_facts": derived,
            "total_facts": len(closure),
            "total_rules": len(rules),
        }

    def list_facts(
        self,
        session_id: Optional[str] = None,
        entity: Optional[str] = None,
        source: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        closure = self._closure(session_id)
        target = _singular(entity) if entity else None
        results: List[Dict[str, Any]] = []
        for rec in closure.values():
            if source and rec.source != source:
                continue
            if target and target not in rec.key[1] and not any(target in a for a in rec.key[1]):
                continue
            results.append(rec.as_dict())
        # Show learned & base facts before derived ones for clarity.
        order = {"learned": 0, "base": 1, "derived": 2}
        results.sort(key=lambda item: (order.get(item["source"], 3), item["predicate"], item["expression"]))
        return results[:max(1, min(limit, 500))]

    def list_rules(self, session_id: Optional[str] = None) -> List[Dict[str, Any]]:
        return [r.as_dict() for r in self._rules(session_id)]

    def learn_fact(
        self,
        predicate: str,
        args: Sequence[str],
        *,
        session_id: str,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        self._touch_session(session_id)
        pred = _norm(predicate).replace(" ", "_")
        norm_args = tuple(_singular(a) if pred in {"is_a", "user_likes", "user_dislikes"} else _norm(a) for a in args)
        key: FactKey = (pred, norm_args)
        before = set(self._closure(session_id).keys())
        rec = FactRecord(key=key, source="learned", note=note)
        self._session_facts.setdefault(session_id, {})[key] = rec
        self._session_closure.pop(session_id, None)
        after_closure = self._closure(session_id)
        newly_derived_all = [
            after_closure[k].as_dict()
            for k in after_closure
            if k not in before and k != key and after_closure[k].source == "derived"
        ]
        newly_derived_all.sort(key=lambda f: (0 if f["predicate"] == "is_a" else 1, f["predicate"], f["expression"]))
        return {
            "fact": rec.as_dict(),
            "newly_derived": newly_derived_all[:20],
            "newly_derived_count": len(newly_derived_all),
            "stats": self.stats(session_id),
        }

    def learn_rule(
        self,
        conditions: Sequence[Dict[str, Any]],
        conclusion: Dict[str, Any],
        *,
        session_id: str,
        name: Optional[str] = None,
        negated: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        self._touch_session(session_id)
        existing_rules = self._session_rules.setdefault(session_id, [])
        rule_id = f"U{len(existing_rules) + 1}"
        rule = Rule.from_dict(
            {
                "id": rule_id,
                "name": name or f"User Rule {rule_id}",
                "conditions": list(conditions),
                "negated": list(negated or []),
                "conclusion": conclusion,
            },
            source="learned",
        )
        before = set(self._closure(session_id).keys())
        existing_rules.append(rule)
        self._session_closure.pop(session_id, None)
        after_closure = self._closure(session_id)
        newly_derived_all = [
            after_closure[k].as_dict()
            for k in after_closure
            if k not in before and after_closure[k].source == "derived"
        ]
        newly_derived_all.sort(key=lambda f: (0 if f["predicate"] == "is_a" else 1, f["predicate"], f["expression"]))
        return {
            "rule": rule.as_dict(),
            "newly_derived": newly_derived_all[:20],
            "newly_derived_count": len(newly_derived_all),
            "stats": self.stats(session_id),
        }

    def clear_session(self, session_id: str) -> None:
        self._session_facts.pop(session_id, None)
        self._session_rules.pop(session_id, None)
        self._session_closure.pop(session_id, None)

    def infer(
        self,
        predicate: str,
        args: Sequence[str],
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Verify a symbolic goal using the forward-chained closure + proof trace."""
        pred = _norm(predicate).replace(" ", "_")
        norm_args = tuple(_singular(a) if pred in {"is_a", "user_likes", "user_dislikes"} else _norm(a) for a in args)
        key: FactKey = (pred, norm_args)
        closure = self._closure(session_id)
        # Also handle explicit negative queries against `cannot`.
        if pred == "can" and len(norm_args) == 2 and ("cannot", norm_args) in closure:
            trace = self._explain(("cannot", norm_args), closure)
            return {
                "query": _format_fact(key),
                "proved": False,
                "disproved": True,
                "fact": closure[("cannot", norm_args)].as_dict(),
                "trace": trace,
            }
        if key in closure:
            rec = closure[key]
            return {
                "query": _format_fact(key),
                "proved": True,
                "disproved": False,
                "fact": rec.as_dict(),
                "trace": self._explain(key, closure),
            }
        return {
            "query": _format_fact(key),
            "proved": False,
            "disproved": False,
            "fact": None,
            "trace": [],
        }

    def summarize_entity_facts(self, entity: str, session_id: Optional[str] = None) -> List[str]:
        """Return concise, natural facts (base, learned, and derived) for one entity."""
        closure = self._closure(session_id)
        target = _singular(entity)
        lines: List[str] = []
        seen_pred_val: Set[Tuple[str, str]] = set()
        for pred in ("is_a", "property", "has", "can", "cannot", "capital_of", "located_in", "used_for"):
            for rec in closure.values():
                if rec.key[0] != pred:
                    continue
                if len(rec.key[1]) == 2 and rec.key[1][0] == target:
                    sig = (pred, rec.key[1][1])
                    if sig in seen_pred_val:
                        continue
                    seen_pred_val.add(sig)
                    lines.append(_human_fact(rec.key))
        return lines[:10]

    def format_trace_markdown(self, trace: Sequence[Dict[str, Any]]) -> str:
        if not trace:
            return ""
        lines: List[str] = ["**Reasoning trace (Facts & Rules):**"]
        for step in trace:
            if step["kind"] == "rule":
                conds = " AND ".join(step["premises"])
                neg = f" AND {', '.join(step['negated_checked'])}" if step.get("negated_checked") else ""
                lines.append(f"- Rule **{step['rule_id']} ({step['rule_name']})**: IF {conds}{neg} → **{step['conclusion']}**")
            else:
                label = "Learned Fact" if step["kind"] == "learned" else "Fact"
                lines.append(f"- {label}: `{step['expression']}` ({step['statement']})")
        return "\n".join(lines)

    # ---------- Natural-language learning & reasoning router ----------

    def passive_learn(self, query: str, session_id: Optional[str]) -> List[Dict[str, Any]]:
        """Silently capture harmless user preferences / name into session facts."""
        if not session_id:
            return []
        text = query.strip().strip("?!.,;")
        learned: List[Dict[str, Any]] = []
        m = re.match(r"^(?:my name is|call me)\s+([A-Za-z][A-Za-z \-]{0,30})$", text, re.IGNORECASE)
        if m:
            res = self.learn_fact("user_name", [m.group(1).strip()], session_id=session_id)
            learned.append(res["fact"])
            return learned
        m = re.match(r"^i\s+(?:really\s+)?(?:like|love|enjoy|prefer)\s+(.+)$", text, re.IGNORECASE)
        if m:
            obj = _singular(m.group(1))
            if obj and len(obj.split()) <= 4:
                res = self.learn_fact("user_likes", [obj], session_id=session_id)
                learned.append(res["fact"])
            return learned
        m = re.match(r"^i\s+(?:really\s+)?(?:hate|dislike|don't like|do not like)\s+(.+)$", text, re.IGNORECASE)
        if m:
            obj = _singular(m.group(1))
            if obj and len(obj.split()) <= 4:
                res = self.learn_fact("user_dislikes", [obj], session_id=session_id)
                learned.append(res["fact"])
        return learned

    def handle_query(self, query: str, session_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Handle explicit teaching, listing, explanation, or verification queries."""
        raw = (query or "").strip()
        if not raw:
            return None
        lower = raw.lower().strip()
        sid = session_id or "_global_preview"

        # 1) Explicit rule teaching: "Rule: IF ... THEN ..." or "if X is a Y then X is a Z"
        rule_match = re.match(r"^(?:rule\s*:\s*)?if\s+(.+?)\s+then\s+(.+?)\.?$", raw, re.IGNORECASE)
        if rule_match:
            cond_text, concl_text = rule_match.group(1), rule_match.group(2)
            # Only intercept when it looks like a rule (not a normal hypothetical question).
            if not raw.endswith("?"):
                cond_parts = re.split(r"\s+and\s+", cond_text, flags=re.IGNORECASE)
                conditions: List[Dict[str, Any]] = []
                negated: List[Dict[str, Any]] = []
                ok = True
                for part in cond_parts:
                    p = part.strip()
                    is_neg = False
                    if re.match(r"^not\s+", p, re.IGNORECASE):
                        is_neg = True
                        p = re.sub(r"^not\s+", "", p, flags=re.IGNORECASE).strip()
                    atom = _parse_simple_atom(p)
                    if not atom:
                        ok = False
                        break
                    (negated if is_neg else conditions).append(atom.as_dict())
                concl = _parse_simple_atom(concl_text)
                if ok and conditions and concl:
                    res = self.learn_rule(conditions, concl.as_dict(), negated=negated, session_id=sid)
                    derived_msg = ""
                    if res["newly_derived"]:
                        sample = "; ".join(f["statement"] for f in res["newly_derived"][:4])
                        derived_msg = f"\n\nForward chaining derived {len(res['newly_derived'])} new fact(s): {sample}."
                    return {
                        "answer": f"Learned **Rule {res['rule']['id']}**: `{res['rule']['description']}`{derived_msg}",
                        "reply_type": "rule_learned",
                        "reasoning_trace": [{"kind": "rule", "rule_id": res["rule"]["id"], "rule_name": res["rule"]["name"], "premises": [c["predicate"] for c in conditions], "negated_checked": [], "conclusion": res["rule"]["description"], "expression": res["rule"]["description"]}],
                        "facts_used": [],
                        "rules_used": [res["rule"]["id"]],
                        "suggestions": ["What rules do you have?", "What did you learn?"],
                    }

        # 2) Explicit fact teaching: "Fact: ...", "Remember that ...", or "A husky is a dog."
        fact_match = re.match(r"^(?:fact\s*:|remember(?:\s+that)?|learn(?:\s+that)?)\s+(.+?)\.?$", raw, re.IGNORECASE)
        if fact_match:
            body = fact_match.group(1).strip()
            atom = _parse_simple_atom(body)
            if atom and not any(_is_var(a) for a in atom.args):
                res = self.learn_fact(atom.predicate, atom.args, session_id=sid)
                derived_msg = ""
                if res["newly_derived"]:
                    sample = "; ".join(f["statement"] for f in res["newly_derived"][:5])
                    derived_msg = f"\n\nForward chaining inferred: {sample}."
                return {
                    "answer": f"Saved **Fact**: `{res['fact']['expression']}` ({res['fact']['statement']}).{derived_msg}",
                    "reply_type": "fact_learned",
                    "reasoning_trace": [{"kind": "learned", "expression": res["fact"]["expression"], "statement": res["fact"]["statement"]}],
                    "facts_used": [res["fact"]["expression"]],
                    "rules_used": list({d["rule_id"] for d in res["newly_derived"] if d.get("rule_id")}),
                    "suggestions": ["What did you learn?", f"What facts do you know about {atom.args[0]}?"],
                }

        # Declarative `is_a` / `cannot` learning statements (must end without `?` and be concise).
        if not raw.endswith("?") and len(raw.split()) <= 8:
            decl = re.match(r"^(?:a |an )?([a-z][a-z ]{1,25})\s+is\s+(?:a|an)\s+([a-z][a-z ]{1,25})\.?$", raw, re.IGNORECASE)
            if decl:
                subj, obj = _singular(decl.group(1)), _singular(decl.group(2))
                if subj not in {"this", "that", "it", "there", "here", "what", "who", "omni", "he", "she"}:
                    res = self.learn_fact("is_a", [subj, obj], session_id=sid)
                    derived_msg = ""
                    if res["newly_derived"]:
                        sample = "; ".join(f["statement"] for f in res["newly_derived"][:5])
                        derived_msg = f" From my rules, I also inferred: {sample}."
                    return {
                        "answer": f"Got it! I learned the **Fact**: `{res['fact']['expression']}` ({res['fact']['statement']}).{derived_msg}",
                        "reply_type": "fact_learned",
                        "reasoning_trace": [{"kind": "learned", "expression": res["fact"]["expression"], "statement": res["fact"]["statement"]}],
                        "facts_used": [res["fact"]["expression"]],
                        "rules_used": list({d["rule_id"] for d in res["newly_derived"] if d.get("rule_id")}),
                        "suggestions": [f"Is a {subj} an animal?", f"What facts do you know about {subj}?"],
                    }

        # 3) Inspect rules / learned facts / entity facts
        if re.search(r"\b(?:what|which|show|list)\s+(?:are\s+)?(?:your\s+|the\s+)?rules\b", lower):
            rules = self._rules(session_id)
            lines = [f"I use **{len(rules)} IF–THEN rules** for Basic Mode reasoning:"]
            for r in rules:
                tag = " *(learned)*" if r.source == "learned" else ""
                lines.append(f"- **{r.id} — {r.name}**{tag}: {r.description}")
            return {
                "answer": "\n".join(lines),
                "reply_type": "rules_list",
                "reasoning_trace": [],
                "facts_used": [],
                "rules_used": [r.id for r in rules],
                "suggestions": ["Is a dog an animal?", "Can a penguin fly?", "What did you learn?"],
            }

        if re.search(r"\b(?:what did you learn|learned facts|my facts|show learned)\b", lower):
            learned = self.list_facts(session_id=session_id, source="learned")
            user_rules = [r for r in self._rules(session_id) if r.source == "learned"]
            if not learned and not user_rules:
                return {
                    "answer": "I haven't learned any custom facts or rules in this session yet. Try teaching me: `A husky is a dog.` or `Fact: mars is red` or `Rule: IF ?x is a puppy THEN ?x is cute`.",
                    "reply_type": "facts_list",
                    "reasoning_trace": [],
                    "facts_used": [],
                    "rules_used": [],
                    "suggestions": ["A husky is a dog.", "Fact: polar bears are strong", "What rules do you have?"],
                }
            lines = ["Here is what I learned in this session:"]
            for f in learned:
                lines.append(f"- Fact: `{f['expression']}` ({f['statement']})")
            for r in user_rules:
                lines.append(f"- Rule **{r.id}**: {r.description}")
            return {
                "answer": "\n".join(lines),
                "reply_type": "facts_list",
                "reasoning_trace": [],
                "facts_used": [f["expression"] for f in learned],
                "rules_used": [r.id for r in user_rules],
                "suggestions": ["What rules do you have?", "Is a dog an animal?"],
            }

        m = re.match(r"^(?:what )?facts (?:do you know )?about\s+(.+?)\s*\??$", lower)
        if m:
            entity = _singular(m.group(1))
            fact_lines = self.summarize_entity_facts(entity, session_id=session_id)
            if fact_lines:
                bullets = "\n".join(f"- {line.capitalize()}." for line in fact_lines)
                return {
                    "answer": f"Here are my symbolic **Facts** (base, learned & rule-inferred) about **{entity}**:\n{bullets}",
                    "reply_type": "facts_list",
                    "entity": entity,
                    "reasoning_trace": [],
                    "facts_used": fact_lines,
                    "rules_used": [],
                    "suggestions": [f"What do you know about {entity}?", f"Is a {entity} an animal?"],
                }

        # 4) Logical verification & explanation queries ("is a dog an animal?", "why is a dog a mammal?", "can a penguin fly?")
        verify_patterns: List[Tuple[str, str, bool]] = [
            (r"^(?:why|explain why)\s+(?:is\s+|are\s+)?(?:a |an )?(.+?)\s+(?:a |an )?(.+?)\s*\??$", "is_a", True),
            (r"^(?:why|explain why)\s+(?:can't|cannot)\s+(?:a |an )?(.+?)\s+(.+?)\s*\??$", "cannot", True),
            (r"^(?:why|explain why)\s+can\s+(?:a |an )?(.+?)\s+(.+?)\s*\??$", "can", True),
            (r"^(?:is|are)\s+(?:a |an )?(.+?)\s+(?:located\s+)?in\s+(.+?)\s*\??$", "located_in", False),
            (r"^(?:is|are)\s+(?:a |an )?(.+?)\s+(?:the\s+)?capital\s+of\s+(.+?)\s*\??$", "capital_of_rev", False),
            (r"^(?:is|are)\s+(?:a |an )?(.+?)\s+(?:a |an )\s*(.+?)\s*\??$", "is_a", False),
            (r"^(?:is|are)\s+(?:a |an )?(.+?)\s+(.+?)\s*\??$", "property", False),
            (r"^can\s+(?:a |an )?(.+?)\s+(.+?)\s*\??$", "can", False),
            (r"^(?:does|do)\s+(?:a |an )?(.+?)\s+have\s+(.+?)\s*\??$", "has", False),
        ]
        for regex, pred, explain_mode in verify_patterns:
            match = re.match(regex, raw, re.IGNORECASE)
            if not match:
                continue
            subj = _singular(match.group(1))
            obj = _norm(match.group(2))
            if pred in {"is_a", "located_in", "capital_of_rev"}:
                obj = _singular(obj)
            # Ignore conversational "are you ..." or "is it ..."
            if subj in {"you", "your", "i", "we", "this", "that", "it", "there", "he", "she"}:
                continue
            if pred == "capital_of_rev":
                res = self.infer("capital_of", [obj, subj], session_id=session_id)
                pred_used = "capital_of"
            else:
                res = self.infer(pred, [subj, obj], session_id=session_id)
                pred_used = pred
                # Fallback for "is a dog warm-blooded?" vs "is a dog mammal?"
                if not res["proved"] and pred == "property":
                    alt = self.infer("is_a", [subj, _singular(obj)], session_id=session_id)
                    if alt["proved"]:
                        res = alt
                        pred_used = "is_a"

            if res["proved"]:
                fact_stmt = _human_fact((pred_used, (obj, subj) if pred == "capital_of_rev" else (subj, obj)))
                trace_md = self.format_trace_markdown(res["trace"])
                rules_used = [s["rule_id"] for s in res["trace"] if s["kind"] == "rule"]
                facts_used = [s["expression"] for s in res["trace"] if s["kind"] != "rule"]
                prefix = f"Because: " if explain_mode else f"**Yes**, {fact_stmt}!\n\n"
                if explain_mode:
                    body = f"**{fact_stmt.capitalize()}** — derived via forward/backward chaining.\n\n{trace_md}"
                else:
                    body = f"{prefix}{trace_md}"
                return {
                    "answer": body,
                    "reply_type": "rule_inference" if rules_used else "fact_lookup",
                    "entity": subj,
                    "reasoning_trace": res["trace"],
                    "facts_used": facts_used,
                    "rules_used": rules_used,
                    "suggestions": [
                        f"What facts do you know about {subj}?",
                        f"What do you know about {subj}?",
                        "What rules do you have?",
                    ],
                }
            if res["disproved"]:
                trace_md = self.format_trace_markdown(res["trace"])
                return {
                    "answer": f"**No**, {subj} cannot {obj} (exception rule overrides the general rule).\n\n{trace_md}",
                    "reply_type": "rule_exception",
                    "entity": subj,
                    "reasoning_trace": res["trace"],
                    "facts_used": [s["expression"] for s in res["trace"] if s["kind"] != "rule"],
                    "rules_used": ["R4"],
                    "suggestions": [
                        f"What facts do you know about {subj}?",
                        "Can an eagle fly?",
                        "What rules do you have?",
                    ],
                }
            # Only respond "I don't know" if the subject is actually known in our symbolic KB
            # AND the question is an explicit `is_a`, `can`, or `does have` query — otherwise let
            # the Q&A search engine handle it!
            closure = self._closure(session_id)
            subj_known = any(subj in key[1] for key in closure)
            if explain_mode and subj_known:
                return {
                    "answer": f"I don't have enough facts or rules to prove that `{pred_used}({subj}, {obj})` yet. You can teach me with `Fact: {subj} is a {obj}`.",
                    "reply_type": "rule_unknown",
                    "entity": subj,
                    "reasoning_trace": [],
                    "facts_used": [],
                    "rules_used": [],
                    "suggestions": [f"What facts do you know about {subj}?", "What rules do you have?"],
                }

        return None


knowledge_rules = KnowledgeRuleEngine()
