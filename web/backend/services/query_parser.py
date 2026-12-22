"""Deterministic basic parser for user queries and Q&A entries in Basic Mode.

Produces weighted parsing signals for both sides of the match:
  - User queries: question type, leading pattern, verbs, subject/entity focus,
    pronoun references, sentiment, and weighted token/bigram signals.
  - Q&A entries: weighted signals from the question, keywords, multi-word
    phrases, category, answer concepts, entity aliases, and curated tier.

No LLM or external dependency is used.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "am", "do", "does", "did", "can", "could", "would", "should", "will",
    "shall", "may", "might", "i", "you", "your", "my", "me", "we", "our",
    "it", "its", "this", "that", "these", "those", "of", "to", "in", "on",
    "for", "with", "at", "by", "from", "about", "into", "as", "and", "or",
    "but", "if", "then", "than", "so", "not", "no", "yes", "please", "tell",
    "give", "show", "what", "when", "where", "which", "who", "whom", "how",
    "why", "there", "here", "get", "got", "have", "has", "had", "use", "using",
    "some", "any", "much", "many", "more", "most", "very", "thing", "things",
    "something", "anything", "everything", "someone", "anyone", "like",
}

SYNONYMS = {
    "faqs": "qna", "faq": "qna", "q&a": "qna", "questions": "question",
    "answers": "answer", "knowledgebase": "knowledgebase", "knowledge_base": "knowledgebase",
    "knowledge": "knowledgebase", "base": "knowledgebase", "kb": "knowledgebase",
    "bot": "chatbot", "assistant": "chatbot", "omni_basic": "basic",
    "chroma": "chromadb", "weaviate_cloud": "weaviate", "vectorstore": "vector",
    "vectors": "vector", "embeddings": "embedding", "models": "model",
    "providers": "provider", "permissions": "permission", "approvals": "approval",
    "files": "file", "attachments": "attachment", "attached": "attachment",
    "uploads": "upload", "uploaded": "upload", "collections": "collection",
    "commands": "command", "tools": "tool", "tokens": "token",
    "api_keys": "api_key", "keys": "key", "chats": "chat", "messages": "message",
    "exports": "export", "formatting": "format", "formats": "format",
    "troubleshoot": "troubleshooting", "fix": "troubleshooting",
    "differences": "difference", "compare": "comparison", "comparison": "comparison",
    "stream": "streaming", "streamed": "streaming", "hitl": "hitl",
    "human_in_the_loop": "hitl", "auto": "auto", "basic_kb": "basic",
    "rag": "rag", "retrieval_augmented_generation": "rag",
}

# Multi-signal weights applied when parsing each Q&A entry. A single question
# accumulates independent weighted evidence from several fields.
SIGNAL_WEIGHTS = {
    "question": 1.25,        # exact question words
    "question_bigram": 1.05, # adjacent word pairs in the question
    "keyword": 1.65,         # explicit keywords / aliases
    "answer": 0.18,          # distinctive concepts in the answer
    "category": 0.22,        # category label terms
    "entity": 2.00,          # canonical entity names
}

QUERY_WEIGHTS = {
    "content": 1.0,
    "focus": 1.4,
    "verb": 0.75,
}

FOLLOW_UP_PATTERNS = {
    "tell me more", "more", "go on", "continue", "explain", "elaborate",
    "give an example", "example", "examples", "why", "how so", "and then",
    "what else", "details", "more details", "can you explain that",
}

QUESTION_WORDS = {"what", "who", "whom", "whose", "when", "where", "why", "how", "which"}

AUXILIARIES = {
    "is", "are", "am", "was", "were", "be", "been", "being", "do", "does",
    "did", "can", "could", "would", "should", "will", "shall", "may", "might",
    "have", "has", "had",
}

# Conjugated forms -> base verb. Used for verb-aware conversational replies.
VERB_LEXICON: Dict[str, str] = {}
for _base, _forms in {
    "like": ["like", "likes", "liked", "liking"],
    "love": ["love", "loves", "loved", "loving"],
    "enjoy": ["enjoy", "enjoys", "enjoyed", "enjoying"],
    "prefer": ["prefer", "prefers", "preferred", "preferring"],
    "hate": ["hate", "hates", "hated", "hating"],
    "dislike": ["dislike", "dislikes", "disliked"],
    "know": ["know", "knows", "knew", "known", "knowing"],
    "think": ["think", "thinks", "thought", "thinking"],
    "want": ["want", "wants", "wanted", "wanting"],
    "need": ["need", "needs", "needed", "needing"],
    "play": ["play", "plays", "played", "playing"],
    "eat": ["eat", "eats", "ate", "eaten", "eating"],
    "drink": ["drink", "drinks", "drank", "drunk", "drinking"],
    "read": ["read", "reads", "reading"],
    "write": ["write", "writes", "wrote", "written", "writing"],
    "build": ["build", "builds", "built", "building"],
    "make": ["make", "makes", "made", "making"],
    "do": ["do", "does", "did", "done", "doing"],
    "go": ["go", "goes", "went", "gone", "going"],
    "see": ["see", "sees", "saw", "seen", "seeing"],
    "learn": ["learn", "learns", "learned", "learnt", "learning"],
    "help": ["help", "helps", "helped", "helping"],
    "work": ["work", "works", "worked", "working"],
    "live": ["live", "lives", "lived", "living"],
    "fly": ["fly", "flies", "flew", "flown", "flying"],
    "swim": ["swim", "swims", "swam", "swum", "swimming"],
    "run": ["run", "runs", "ran", "running"],
    "sleep": ["sleep", "sleeps", "slept", "sleeping"],
    "say": ["say", "says", "said", "saying"],
    "tell": ["tell", "tells", "told", "telling"],
    "ask": ["ask", "asks", "asked", "asking"],
    "give": ["give", "gives", "gave", "given", "giving"],
    "take": ["take", "takes", "took", "taken", "taking"],
    "find": ["find", "finds", "found", "finding"],
    "create": ["create", "creates", "created", "creating"],
    "open": ["open", "opens", "opened", "opening"],
    "start": ["start", "starts", "started", "starting"],
    "stop": ["stop", "stops", "stopped", "stopping"],
    "save": ["save", "saves", "saved", "saving"],
    "delete": ["delete", "deletes", "deleted", "deleting"],
    "search": ["search", "searches", "searched", "searching"],
    "watch": ["watch", "watches", "watched", "watching"],
    "listen": ["listen", "listens", "listened", "listening"],
    "buy": ["buy", "buys", "bought", "buying"],
    "cook": ["cook", "cooks", "cooked", "cooking"],
    "travel": ["travel", "travels", "travelled", "traveling", "travelling"],
    "study": ["study", "studies", "studied", "studying"],
    "teach": ["teach", "teaches", "taught", "teaching"],
    "understand": ["understand", "understands", "understood", "understanding"],
    "remember": ["remember", "remembers", "remembered", "remembering"],
    "forget": ["forget", "forgets", "forgot", "forgotten", "forgetting"],
    "believe": ["believe", "believes", "believed", "believing"],
    "describe": ["describe", "describes", "described", "describing"],
    "explain": ["explain", "explains", "explained", "explaining"],
    "compare": ["compare", "compares", "compared", "comparing"],
    "follow": ["follow", "follows", "followed", "following"],
    "care": ["care", "cares", "cared", "caring"],
}.items():
    for _form in _forms:
        VERB_LEXICON[_form] = _base

# Ordered regex patterns: (pattern_name, compiled regex with one capture group).
_PATTERN_SOURCES: List[Tuple[str, str]] = [
    ("teach_rule", r"^(?:rule\s*:\s*)?if\s+(.+?)\s+then\s+(.+?)\.?$"),
    ("teach_fact", r"^(?:fact\s*:|remember(?:\s+that)?|learn(?:\s+that)?)\s+(.+?)\.?$"),
    ("explain_fact", r"^(?:why|explain why)\s+(.+?)\s*\??$"),
    ("knowledge_about",
        r"(?:(?:what|everything|anything)\s+)?(?:do you know about|tell me (?:(?:something|more|all)\s+)?about|"
        r"what can you tell me about|say something about|give me (?:some\s+)?info(?:rmation)? (?:on|about)|"
        r"describe|explain)\s+(.+?)\s*\??$"
    ),
    ("you_like",
        r"(?:do you like|are you a fan of|you like|what do you think (?:of|about)|"
        r"how do you feel about|do you (?:love|enjoy|prefer|hate|dislike))\s+(.+?)\s*\??$"
    ),
    ("user_like",
        r"\bi\s+(?:really\s+)?(like|love|enjoy|hate|dislike|prefer)\s+(.+?)\s*\??$"
    ),
    ("verify_fact",
        r"^(?:is|are|can|does|do)\s+(?:a |an )?(.+?)\s*\??$"
    ),
    ("how_to",
        r"(?:how (?:do|can|should) i|how to|what is the best way to)\s+(.+?)\s*\??$"
    ),
    ("who_is", r"who (?:is|was|are|were)\s+(.+?)\s*\??$"),
    ("what_is", r"what (?:is|are|was|were)\s+(.+?)\s*\??$"),
    ("why_is", r"why (?:is|are|do|does|did|can|could)\s+(.+?)\s*\??$"),
    ("when_is", r"when (?:is|are|was|were|did|will)\s+(.+?)\s*\??$"),
    ("where_is", r"where (?:is|are|was|were|did)\s+(.+?)\s*\??$"),
]
PATTERNS: List[Tuple[str, re.Pattern]] = [
    (name, re.compile(source, re.IGNORECASE)) for name, source in _PATTERN_SOURCES
]

ENTITY_CLEAN_WORDS = {"please", "about", "the", "a", "an", "it", "that", "this", "in particular"}


def stem(token: str) -> str:
    if len(token) <= 3:
        return token
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith("ing") and len(token) > 5:
        return token[:-3]
    if token.endswith("ed") and len(token) > 4:
        return token[:-2]
    if token.endswith("s") and not token.endswith("ss") and len(token) > 4:
        return token[:-1]
    return token


def normalize_phrase(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9&_]+", str(text or "").lower()))


def tokenize(text: str) -> List[str]:
    raw = re.findall(r"[a-z0-9&_]+", str(text or "").lower())
    result: List[str] = []
    for part in raw:
        part = SYNONYMS.get(part, part)
        word = stem(part)
        if word and word not in STOPWORDS and not word.isdigit():
            result.append(word)
    return result


def bigrams(tokens: List[str]) -> List[str]:
    return [f"{a} {b}" for a, b in zip(tokens, tokens[1:])]


@dataclass
class ParsedQuery:
    raw: str
    phrase: str
    tokens: List[str]
    token_set: Set[str]
    question_type: str
    pattern: Optional[str] = None
    verbs: List[str] = field(default_factory=list)
    entities: List[str] = field(default_factory=list)
    focus: Optional[str] = None          # stemmed single token / normalized phrase
    focus_raw: Optional[str] = None      # unstemmed normalized capture for entity lookup
    focus_display: Optional[str] = None  # human-readable captured text
    mentions_you: bool = False
    mentions_i: bool = False
    sentiment: Optional[str] = None
    signals: Dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "phrase": self.phrase,
            "tokens": self.tokens,
            "question_type": self.question_type,
            "pattern": self.pattern,
            "verbs": self.verbs,
            "entities": self.entities,
            "focus": self.focus_display or self.focus,
            "mentions_you": self.mentions_you,
            "mentions_i": self.mentions_i,
            "sentiment": self.sentiment,
            "weighted_signals": dict(sorted(self.signals.items(), key=lambda kv: kv[1], reverse=True)[:12]),
        }


@dataclass
class ParsedEntry:
    entry: Dict[str, Any]
    tier: float
    signals: Dict[str, float]                 # token -> summed field weight
    signal_sources: Dict[str, List[str]]      # token -> field names (for transparency)
    phrases: Dict[str, float]                 # multi-word phrase -> bonus weight
    question_phrase: str
    core_weight: float

    def breakdown(self, query_tokens: Set[str]) -> Dict[str, Any]:
        hits = {
            token: {
                "weight": round(self.signals[token], 3),
                "fields": self.signal_sources.get(token, []),
            }
            for token in sorted(query_tokens & set(self.signals))
        }
        return {
            "id": self.entry["id"],
            "tier": self.tier,
            "matched_signals": hits,
        }


def parse_entry(entry: Dict[str, Any], category_label: str = "") -> ParsedEntry:
    """Parse one Q&A entry into multiple independently weighted signals."""
    q_tokens = tokenize(entry["question"])
    k_tokens = tokenize(" ".join(entry.get("keywords", [])))
    a_tokens = list(dict.fromkeys(tokenize(entry.get("answer", "")[:600])))[:24]
    c_tokens = tokenize(category_label)
    e_tokens = tokenize(" ".join(entry.get("entities", [])))

    signals: Dict[str, float] = {}
    sources: Dict[str, List[str]] = {}

    def add(tokens: Iterable[str], weight: float, field: str) -> None:
        for token in set(tokens):
            signals[token] = min(3.2, signals.get(token, 0.0) + weight)
            src = sources.setdefault(token, [])
            if field not in src:
                src.append(field)

    add(q_tokens, SIGNAL_WEIGHTS["question"], "question")
    add(bigrams(q_tokens), SIGNAL_WEIGHTS["question_bigram"], "question_bigram")
    add(k_tokens, SIGNAL_WEIGHTS["keyword"], "keyword")
    add(a_tokens, SIGNAL_WEIGHTS["answer"], "answer")
    add(c_tokens, SIGNAL_WEIGHTS["category"], "category")
    add(e_tokens, SIGNAL_WEIGHTS["entity"], "entity")

    phrases: Dict[str, float] = {}
    for raw_keyword in entry.get("keywords", []):
        normalized = normalize_phrase(raw_keyword)
        if len(normalized) >= 4:
            phrases[normalized] = 0.22
    q_phrase = normalize_phrase(entry["question"])
    if len(q_phrase) >= 8:
        phrases[q_phrase] = 1.5

    core_weight = sum(
        SIGNAL_WEIGHTS[key] for key in ("question", "keyword", "entity")
    ) + 0.5
    return ParsedEntry(
        entry=entry,
        tier=float(entry.get("tier", 1.0)),
        signals=signals,
        signal_sources=sources,
        phrases=phrases,
        question_phrase=q_phrase,
        core_weight=core_weight,
    )


def _clean_capture(raw: str) -> Tuple[str, str, str]:
    """Return (display, normalized_phrase, stemmed_token) for a captured entity."""
    text = raw.strip().strip("?!.,;:")
    for suffix in (" in particular", " specifically", " please", " too", " as well"):
        if text.lower().endswith(suffix):
            text = text[: -len(suffix)].strip()
    for prefix in ("the ", "a ", "an ", "about ", "please "):
        if text.lower().startswith(prefix) and len(text) > len(prefix) + 1:
            text = text[len(prefix):].strip()
    display = text
    words = re.findall(r"[a-z0-9&_]+", text.lower())
    while words and words[0] in ENTITY_CLEAN_WORDS:
        words.pop(0)
    normalized = " ".join(words[:6]).strip()
    stemmed = " ".join(stem(w) for w in normalized.split() if w not in STOPWORDS).strip()
    return display, normalized, stemmed


def parse_query(text: str) -> ParsedQuery:
    """Basic deterministic parsing of a user's query."""
    raw = (text or "").strip()
    phrase = normalize_phrase(raw)
    raw_words = re.findall(r"[a-z0-9&_]+", raw.lower())
    tokens = tokenize(raw)
    token_set = set(tokens)

    first_word = raw_words[0] if raw_words else ""
    if first_word in QUESTION_WORDS:
        question_type = first_word
    elif any(raw_words[i:i + 2] == ["do", "you"] for i in range(len(raw_words) - 1)) or \
            any(raw_words[i:i + 2] == ["are", "you"] for i in range(len(raw_words) - 1)):
        question_type = "yes_no"
    else:
        question_type = "statement"

    pattern: Optional[str] = None
    capture = ""
    for name, regex in PATTERNS:
        match = regex.search(raw.strip())
        if match:
            # Skip teach_rule if it's actually a question ending in `?`.
            if name == "teach_rule" and raw.strip().endswith("?"):
                continue
            pattern = name
            capture = match.group(match.lastindex or 1).strip()
            if name == "user_like":
                # First group is the sentiment verb; second is the object.
                capture = match.group(2).strip()
            elif name in {"teach_rule", "teach_fact"}:
                capture = match.group(1).strip()
            break

    focus_display, focus_raw, focus_stem = _clean_capture(capture) if capture else ("", "", "")
    if focus_stem:
        focus_parts = focus_stem.split()
        focus = focus_parts[-1] if len(focus_parts) == 1 else focus_stem
    else:
        focus = None

    raw_verbs: List[str] = []
    for word in raw_words:
        base = VERB_LEXICON.get(word)
        if base and base not in raw_verbs:
            raw_verbs.append(base)
    non_aux_verbs = [v for v in raw_verbs if v not in AUXILIARIES]
    verbs = non_aux_verbs if non_aux_verbs else raw_verbs

    # Candidate entities: content words that are not verbs, auxiliaries, or question words.
    entities: List[str] = []
    for token in tokens:
        if token in {stem(v) for v in verbs} or token in AUXILIARIES or token in QUESTION_WORDS:
            continue
        if token not in entities:
            entities.append(token)
    if focus_stem and focus_stem not in entities:
        entities.append(focus_stem)

    mentions_you = any(w in {"you", "your", "yourself"} for w in raw_words)
    mentions_i = any(w in {"i", "me", "my", "myself"} for w in raw_words)
    combined = " ".join(raw_words)
    if re.search(r"\b(?:like|love|enjoy|prefer|favorite|favourite|good|great|awesome)\b", combined):
        sentiment = "positive"
    elif re.search(r"\b(?:hate|dislike|don't like|do not like|bad|awful)\b", combined):
        sentiment = "negative"
    else:
        sentiment = None

    signals: Dict[str, float] = {}
    for token in token_set:
        weight = QUERY_WEIGHTS["content"]
        if focus and (token == focus or token in focus.split()):
            weight = QUERY_WEIGHTS["focus"]
        elif token in {stem(v) for v in verbs}:
            weight = QUERY_WEIGHTS["verb"]
        signals[token] = weight

    return ParsedQuery(
        raw=raw,
        phrase=phrase,
        tokens=tokens,
        token_set=token_set,
        question_type=question_type,
        pattern=pattern,
        verbs=verbs,
        entities=entities,
        focus=focus,
        focus_raw=focus_raw or None,
        focus_display=focus_display or None,
        mentions_you=mentions_you,
        mentions_i=mentions_i,
        sentiment=sentiment,
        signals=signals,
    )
