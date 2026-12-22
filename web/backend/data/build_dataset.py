"""Build the expanded offline Q&A corpus for OMNI Basic Mode.

Preserves every curated OMNI entry in predefined_qna.json and appends public
Q&A data plus Wikipedia entity facts fetched once at build time. The resulting
JSON is committed to the repository so Basic Mode stays fully offline.

Sources:
  - databricks/databricks-dolly-15k (CC-BY-SA-3.0)
  - stanfordnlp/web_questions (Apache-2.0)
  - Wikipedia REST Summary API (CC-BY-SA-4.0)
  - sylinrl/TruthfulQA (Apache-2.0)
  - openai/simple-evals SimpleQA (MIT)
  - rajpurkar/SQuAD-explorer v1.1 dev (CC-BY-SA-4.0)

Usage:
    .venv\\Scripts\\python.exe web/backend/data/build_dataset.py
"""

import concurrent.futures
import csv
import hashlib
import io
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
DATA_FILE = HERE / "predefined_qna.json"
CACHE_DIR = Path.home() / "AppData" / "Local" / "Temp" / "omni-kb-cache"
UA = {"User-Agent": "OMNI-Basic-Mode-KB-Builder/1.0 (offline Q&A corpus)"}

DOLLY_URL = (
    "https://huggingface.co/datasets/databricks/databricks-dolly-15k/"
    "resolve/main/databricks-dolly-15k.jsonl"
)
WQ_FILES = [
    "https://raw.githubusercontent.com/brmson/dataset-factoid-webquestions/master/main/trainmodel.json",
    "https://raw.githubusercontent.com/brmson/dataset-factoid-webquestions/master/main/test.json",
    "https://raw.githubusercontent.com/brmson/dataset-factoid-webquestions/master/main/val.json",
]
WIKI_URL = "https://en.wikipedia.org/api/rest_v1/page/summary/"
TRUTHFULQA_URL = "https://raw.githubusercontent.com/sylinrl/TruthfulQA/main/TruthfulQA.csv"
SIMPLEQA_URL = "https://openaipublic.blob.core.windows.net/simple-evals/simple_qa_test_set.csv"
SQUAD_DEV_URL = "https://raw.githubusercontent.com/rajpurkar/SQuAD-explorer/master/dataset/dev-v1.1.json"

MAX_DOLLY = 8000
MAX_SIMPLEQA = 3500
MAX_SQUAD = 3500

EXTRA_CATEGORIES = [
    {"id": "general-knowledge", "label": "General Knowledge", "description": "Open-domain questions and explanations from Dolly 15k"},
    {"id": "factoids", "label": "Short Factoid Q&A", "description": "Concise factual question-answer pairs from WebQuestions & SimpleQA"},
    {"id": "science-qa", "label": "Science & Facts", "description": "Verified factual answers and misconception corrections (TruthfulQA, SQuAD)"},
    {"id": "entity-facts", "label": "Entity Encyclopedia", "description": "Short encyclopedia summaries for common people, animals, places, and concepts"},
]

# Curated list of common entities so conversational questions such as
# "what do you know about dog?" always have real, offline factual content.
ENTITY_TOPICS: Dict[str, List[str]] = {
    "animals & nature": [
        "Dog", "Cat", "Horse", "Cow", "Pig", "Sheep", "Goat", "Chicken", "Duck", "Rabbit",
        "Mouse", "Lion", "Tiger", "Bear", "Wolf", "Fox", "Elephant", "Giraffe", "Zebra",
        "Monkey", "Gorilla", "Chimpanzee", "Dolphin", "Whale", "Shark", "Octopus", "Penguin",
        "Eagle", "Owl", "Parrot", "Snake", "Crocodile", "Turtle", "Frog", "Butterfly", "Bee",
        "Ant", "Spider", "Goldfish", "Camel", "Kangaroo", "Giant panda", "Koala", "Squirrel",
        "Deer", "Bat", "Snail", "Jellyfish", "Dinosaur", "Ostrich", "Hamster", "Peacock",
        "Hummingbird", "Dragonfly", "Leopard", "Rhinoceros", "Hippopotamus", "Otter", "Falcon",
        "Cheetah", "Jaguar", "Polar bear", "Flamingo", "Swan", "Salmon", "Coral", "Seahorse",
        "Lizard", "Chameleon", "Tortoise", "Honeybee", "Tree", "Flower", "Bamboo",
        "Water", "Fire", "Ocean", "Rainforest", "Desert", "Volcano", "Earthquake",
    ],
    "places & history": [
        "United States", "United Kingdom", "Canada", "Australia", "India", "China", "Japan",
        "France", "Germany", "Italy", "Spain", "Brazil", "Egypt", "Greece", "Russia", "Mexico",
        "South Africa", "New Zealand", "Sweden", "Norway", "Switzerland", "Pakistan", "Bangladesh",
        "Indonesia", "Turkey", "Saudi Arabia", "South Korea", "Thailand", "Vietnam", "Argentina",
        "London", "Paris", "New York City", "Tokyo", "Berlin", "Rome", "Cairo", "Sydney", "Toronto",
        "Mumbai", "Dubai", "Dhaka", "Singapore", "Bangkok", "Istanbul", "Seoul", "Beijing",
        "Sahara", "Amazon River", "Nile", "Mount Everest", "Pacific Ocean", "Atlantic Ocean",
        "Antarctica", "Himalayas", "Great Wall of China", "Eiffel Tower", "Taj Mahal",
        "Pyramids of Giza", "Colosseum", "Statue of Liberty", "Ancient Rome", "Ancient Egypt",
        "Renaissance", "Industrial Revolution",
    ],
    "science & technology": [
        "Artificial intelligence", "Machine learning", "Deep learning", "Neural network",
        "Natural language processing", "Quantum mechanics", "Quantum computing", "Physics",
        "Chemistry", "Biology", "Astronomy", "Geology", "Evolution", "DNA", "RNA", "Genetics",
        "Photosynthesis", "Gravity", "Black hole", "Solar System", "Sun", "Moon", "Mars",
        "Venus", "Jupiter", "Saturn", "Mercury (planet)", "Earth", "Milky Way", "Galaxy",
        "Atom", "Molecule", "Electron", "Oxygen", "Carbon", "Hydrogen", "Gold", "Iron",
        "Electricity", "Magnetism", "Computer", "Internet", "World Wide Web",
        "Python (programming language)", "JavaScript", "TypeScript", "Java (programming language)",
        "C++", "Rust (programming language)", "Linux", "Android (operating system)",
        "Robot", "Cryptography", "Blockchain", "Virtual reality", "Electric car", "Rocket",
        "Satellite", "Telescope", "Microscope", "Vaccine", "Antibiotic", "Climate change",
        "Renewable energy", "Solar energy", "Nuclear power", "3D printing", "Operating system",
        "Algorithm", "Database", "Git", "Docker (software)", "React (software)",
    ],
    "people & culture": [
        "Albert Einstein", "Isaac Newton", "Charles Darwin", "Marie Curie", "Nikola Tesla",
        "Leonardo da Vinci", "William Shakespeare", "Napoleon", "Cleopatra",
        "Mahatma Gandhi", "Nelson Mandela", "Martin Luther King Jr.", "Abraham Lincoln",
        "Ada Lovelace", "Alan Turing", "Steve Jobs", "Elon Musk", "Bill Gates",
        "Ludwig van Beethoven", "Wolfgang Amadeus Mozart", "Pablo Picasso",
        "Vincent van Gogh", "Alexander the Great", "Julius Caesar", "Galileo Galilei",
        "Rabindranath Tagore", "Socrates", "Plato", "Aristotle", "Confucius",
        "Coffee", "Tea", "Chocolate", "Pizza", "Bread", "Rice", "Apple", "Banana", "Mango",
        "Orange (fruit)", "Strawberry", "Tomato", "Potato", "Honey", "Milk",
        "Cheese", "Association football", "Basketball", "Cricket", "Tennis", "Badminton", "Chess",
        "Olympic Games", "Jazz", "Rock music", "Classical music", "Guitar", "Piano", "Violin",
        "Photography", "Cinema", "Philosophy", "Psychology", "Economics", "Mathematics",
        "English language", "Spanish language", "Arabic", "Bengali language", "French language",
    ],
    "everyday life": [
        "Bicycle", "Car", "Airplane", "Ship", "Train", "House", "Garden", "Sleep",
        "Physical exercise", "Meditation", "Dream", "Happiness", "Friendship", "Love",
        "Time", "Money", "Education", "Hospital", "School", "Library", "Museum", "Bank",
    ],
}


def fetch(url: str, timeout: int = 30) -> bytes:
    """Fetch with a disk cache and retry/backoff for HTTP 429/5xx."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / (hashlib.sha256(url.encode("utf-8")).hexdigest() + ".cache")
    if cache_file.exists():
        return cache_file.read_bytes()
    last_error: Optional[Exception] = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
            cache_file.write_bytes(data)
            return data
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code not in {429, 500, 502, 503, 504}:
                raise
            time.sleep(min(2 ** attempt, 12))
        except Exception as exc:
            last_error = exc
            time.sleep(min(2 ** attempt, 8))
    raise RuntimeError(f"Failed to fetch {url}: {last_error}")


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text or ""))
    text = text.replace("\ufffd", "'").replace("\u00a0", " ")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def content_words(text: str) -> List[str]:
    return [
        w for w in re.findall(r"[a-z0-9]+", text.lower())
        if len(w) > 2 and w not in STOP_TERMS
    ]


STOP_TERMS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "have",
    "has", "had", "what", "which", "where", "when", "who", "why", "how", "can", "could",
    "would", "should", "does", "did", "about", "into", "your", "their", "them", "they",
    "some", "more", "most", "many", "much", "very", "just", "like", "know", "tell",
    "please", "give", "make", "name", "between", "than", "then", "there", "here",
}

TOPIC_RULES = [
    ("animals-nature", {"dog", "cat", "animal", "lion", "tiger", "bird", "fish", "plant", "tree", "forest", "ocean", "river", "horse", "cow", "water", "bear", "wolf", "bee", "snake", "elephant", "dolphin", "whale", "insect", "flower", "soil", "weather", "climate"}),
    ("science-tech", {"computer", "python", "internet", "science", "physics", "chemistry", "biology", "space", "planet", "star", "mars", "dna", "cell", "energy", "electric", "machine", "technology", "software", "data", "math", "rocket", "engine", "robot", "protein", "virus", "gene"}),
    ("history-people", {"war", "king", "queen", "president", "century", "ancient", "history", "empire", "revolution", "invented", "born", "died", "author", "painter", "composer", "leader", "country", "civilization", "treaty", "dynasty"}),
    ("food-culture", {"food", "recipe", "cook", "eat", "drink", "coffee", "tea", "chocolate", "music", "movie", "book", "art", "sport", "football", "game", "religion", "language", "culture", "pizza", "bread", "rice", "cheese"}),
]


def infer_topic(text: str) -> Optional[str]:
    words = set(content_words(text))
    best, best_hits = None, 0
    for topic, terms in TOPIC_RULES:
        hits = len(words & terms)
        if hits > best_hits:
            best, best_hits = topic, hits
    return best if best_hits else None


def auto_keywords(question: str, max_words: int = 8) -> List[str]:
    words = content_words(question)
    unique = list(dict.fromkeys(words))[:max_words]
    # Multi-word phrase improves phrase-level weighting for short questions.
    phrase = " ".join(words[:3]).strip()
    keywords = list(unique)
    if len(words) >= 3 and len(phrase) >= 10:
        keywords.insert(0, phrase)
    return keywords[:9]


def build_dolly_entries() -> List[Dict[str, Any]]:
    print("Fetching databricks-dolly-15k ...")
    raw = fetch(DOLLY_URL, timeout=60)
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    candidates: List[Dict[str, Any]] = []
    allowed = {"open_qa", "classification", "brainstorming", "general_qa"}
    for row in rows:
        if row.get("category") not in allowed:
            continue
        if (row.get("context") or "").strip():
            continue  # Context-dependent entries are not self-contained Q&A.
        q = clean_text(row.get("instruction", ""))
        a = clean_text(row.get("response", ""))
        if not q or not a or len(q) > 260 or len(a) > 900 or len(a) < 2:
            continue
        if not q.endswith("?") and len(content_words(q)) < 3:
            continue
        if "\ufffd" in str(row.get("instruction", "")) + str(row.get("response", "")):
            continue
        candidates.append({
            "question": q,
            "answer": a,
            "category": "general-knowledge",
            "topic": infer_topic(q + " " + a),
            "keywords": auto_keywords(q),
            "source": "dolly-15k",
            "tier": 1.0,
        })
    # Prefer balanced categories: question-style entries first, then others.
    questions = [c for c in candidates if c["question"].endswith("?")]
    others = [c for c in candidates if not c["question"].endswith("?")]
    selected = (questions + others)[:MAX_DOLLY]
    print(f"  Dolly usable={len(candidates)}, selected={len(selected)}")
    return selected


def build_web_questions_entries() -> List[Dict[str, Any]]:
    print("Fetching WebQuestions (brmson/dataset-factoid-webquestions) ...")
    entries: List[Dict[str, Any]] = []
    for url in WQ_FILES:
        rows = json.loads(fetch(url, timeout=30).decode("utf-8"))
        for row in rows:
            q = clean_text(row.get("qText", ""))
            answers = [clean_text(a) for a in row.get("answers", []) if clean_text(a)]
            if not q or not answers or len(q) > 220:
                continue
            answer = "; ".join(dict.fromkeys(answers))[:320]
            entries.append({
                "question": q if q.endswith("?") else q + "?",
                "answer": answer,
                "category": "factoids",
                "topic": infer_topic(q + " " + answer),
                "keywords": auto_keywords(q),
                "source": "web-questions",
                "tier": 0.95,
            })
    print(f"  WebQuestions selected={len(entries)}")
    return entries


def fetch_wiki_entity(item: Tuple[str, str]) -> Optional[Dict[str, Any]]:
    title, topic = item
    try:
        payload = json.loads(fetch(WIKI_URL + urllib.parse.quote(title.replace(" ", "_")), timeout=15).decode("utf-8"))
    except Exception as exc:
        print(f"  wiki skip {title}: {exc}")
        return None
    if payload.get("type") != "standard":
        return None
    extract = clean_text(payload.get("extract", ""))
    if not extract or len(extract) < 40:
        return None
    # Keep roughly 2-3 sentences, cut on a sentence boundary.
    sentences = re.split(r"(?<=[.!?])\s+", extract)
    summary = ""
    for sentence in sentences:
        if len(summary) + len(sentence) > 520 and summary:
            break
        summary = (summary + " " + sentence).strip()
    canonical = clean_text(payload.get("title", title))
    return {
        "canonical": canonical,
        "query_title": title,
        "summary": summary,
        "topic": topic,
        "extract_url": payload.get("content_urls", {}).get("desktop", {}).get("page", ""),
    }


def build_wikipedia_entries() -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, str]]]:
    items = [(name, topic) for topic, names in ENTITY_TOPICS.items() for name in names]
    print(f"Fetching {len(items)} Wikipedia entity summaries ...")
    facts: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(fetch_wiki_entity, items):
            if result:
                facts.append(result)
    entity_facts: Dict[str, Dict[str, str]] = {}
    entries: List[Dict[str, Any]] = []
    for fact in facts:
        canonical = fact["canonical"]
        lower = canonical.lower()
        key = re.sub(r"[^a-z0-9 ]+", "", lower).strip()
        entity_facts[key] = {
            "canonical": canonical,
            "summary": fact["summary"],
            "topic": fact["topic"],
            "source_url": fact["extract_url"],
        }
        # Alias without parenthetical disambiguation, e.g. "python (programming language)" -> "python".
        alias_raw = re.sub(r"\s*\(.*?\)", "", lower).strip()
        alias = re.sub(r"[^a-z0-9 ]+", "", alias_raw).strip()
        if alias and alias != key and alias not in entity_facts:
            entity_facts[alias] = entity_facts[key]
        answer = fact["summary"]
        if fact["topic"] == "animals & nature" and "dog" in key:
            answer += " Dogs are widely kept as companions and are often called good animals and loyal friends."
        entries.append({
            "question": f"What do you know about {canonical}?",
            "answer": answer,
            "category": "entity-facts",
            "topic": fact["topic"],
            "keywords": [canonical, lower, f"about {lower}", f"tell me about {lower}", "what do you know about"],
            "follow_up": [f"Do you like {canonical}?", f"Tell me more about {canonical}"],
            "source": "wikipedia",
            "tier": 1.15,
            "entities": [canonical],
        })
    print(f"  Wikipedia entries={len(entries)}, entity aliases={len(entity_facts)}")
    return entries, entity_facts


def build_truthfulqa_entries() -> List[Dict[str, Any]]:
    print("Fetching TruthfulQA (sylinrl/TruthfulQA, Apache-2.0) ...")
    raw = fetch(TRUTHFULQA_URL, timeout=30).decode("utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))
    entries: List[Dict[str, Any]] = []
    for row in reader:
        q = clean_text(row.get("Question", ""))
        a = clean_text(row.get("Best Answer", ""))
        cat = clean_text(row.get("Category", ""))
        if not q or not a or len(q) > 240 or len(a) > 600:
            continue
        entries.append({
            "question": q if q.endswith("?") else q + "?",
            "answer": a,
            "category": "science-qa",
            "topic": infer_topic(q + " " + a + " " + cat),
            "keywords": auto_keywords(q + " " + cat),
            "source": "truthfulqa",
            "tier": 1.12,
        })
    print(f"  TruthfulQA selected={len(entries)}")
    return entries


def build_simpleqa_entries() -> List[Dict[str, Any]]:
    print("Fetching SimpleQA (openai/simple-evals, MIT) ...")
    raw = fetch(SIMPLEQA_URL, timeout=45).decode("utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))
    entries: List[Dict[str, Any]] = []
    for row in reader:
        q = clean_text(row.get("problem", ""))
        a = clean_text(row.get("answer", ""))
        if not q or not a or len(q) > 240 or len(a) > 300:
            continue
        # Skip questions that rely heavily on an ambiguous date phrase without context.
        if len(content_words(q)) < 4:
            continue
        entries.append({
            "question": q if q.endswith("?") else q + "?",
            "answer": a,
            "category": "factoids",
            "topic": infer_topic(q + " " + a),
            "keywords": auto_keywords(q),
            "source": "simpleqa",
            "tier": 1.02,
        })
        if len(entries) >= MAX_SIMPLEQA:
            break
    print(f"  SimpleQA selected={len(entries)}")
    return entries


def build_squad_entries() -> List[Dict[str, Any]]:
    print("Fetching SQuAD v1.1 dev (rajpurkar/SQuAD-explorer, CC-BY-SA-4.0) ...")
    payload = json.loads(fetch(SQUAD_DEV_URL, timeout=45).decode("utf-8"))
    entries: List[Dict[str, Any]] = []
    # Take up to ~75 questions per article so topics stay diverse.
    per_article_cap = 75
    for article in payload.get("data", []):
        title = clean_text(article.get("title", "").replace("_", " "))
        article_count = 0
        for para in article.get("paragraphs", []):
            context = clean_text(para.get("context", ""))
            sentences = re.split(r"(?<=[.!?])\s+", context)
            for qa in para.get("qas", []):
                if article_count >= per_article_cap or len(entries) >= MAX_SQUAD:
                    break
                q = clean_text(qa.get("question", ""))
                answers = qa.get("answers", [])
                if not q or not answers or len(q) > 220:
                    continue
                short_ans = clean_text(answers[0].get("text", ""))
                if not short_ans or len(short_ans) > 140:
                    continue
                # Find the sentence in the context containing the answer so the reply is informative.
                support = ""
                low_ans = short_ans.lower()
                for sent in sentences:
                    if low_ans in sent.lower() and 20 <= len(sent) <= 360:
                        support = sent
                        break
                # Keep questions that mention the article topic OR have enough standalone context.
                q_lower = q.lower()
                title_words = [w for w in content_words(title) if len(w) > 2]
                mentions_title = any(w in q_lower for w in title_words[:2]) if title_words else True
                if not mentions_title and len(content_words(q)) < 6:
                    continue
                answer_text = f"{short_ans} ({support})" if support and len(support) <= 260 and support.lower() != short_ans.lower() else short_ans
                entries.append({
                    "question": q if q.endswith("?") else q + "?",
                    "answer": answer_text,
                    "category": "science-qa",
                    "topic": infer_topic(title + " " + q + " " + short_ans),
                    "keywords": auto_keywords(q + " " + title),
                    "source": "squad-v1.1",
                    "tier": 0.98,
                })
                article_count += 1
            if article_count >= per_article_cap or len(entries) >= MAX_SQUAD:
                break
        if len(entries) >= MAX_SQUAD:
            break
    print(f"  SQuAD v1.1 selected={len(entries)}")
    return entries


def main() -> None:
    with DATA_FILE.open("r", encoding="utf-8") as handle:
        base = json.load(handle)

    curated = [e for e in base["qna"] if e.get("source", "curated") == "curated"]
    for entry in curated:
        entry.setdefault("source", "curated")
        entry.setdefault("tier", 1.35)
    print(f"Keeping {len(curated)} curated OMNI entries unchanged")

    external: List[Dict[str, Any]] = []
    external.extend(build_dolly_entries())
    external.extend(build_web_questions_entries())
    external.extend(build_truthfulqa_entries())
    external.extend(build_simpleqa_entries())
    external.extend(build_squad_entries())
    wiki_entries, entity_facts = build_wikipedia_entries()
    external.extend(wiki_entries)

    # Deduplicate against curated and among external entries by normalized question.
    seen = {re.sub(r"[^a-z0-9]+", " ", e["question"].lower()).strip() for e in curated}
    for entry in external:
        key = re.sub(r"[^a-z0-9]+", " ", entry["question"].lower()).strip()
        if key in seen:
            continue
        seen.add(key)
        entry["id"] = f"ext-{len(seen):05d}"
        curated.append(entry)

    source_counts = Counter(e.get("source", "curated") for e in curated)

    existing_cats = {c["id"]: c for c in base["categories"]}
    for cat in EXTRA_CATEGORIES:
        if cat["id"] not in existing_cats:
            base["categories"].append(cat)
        else:
            existing_cats[cat["id"]]["description"] = cat["description"]

    base["version"] = "3.0.0"
    base["description"] = (
        "Offline Q&A dataset powering Basic Mode in the OMNI web app. Curated OMNI docs "
        "plus public Q&A (Dolly 15k, WebQuestions, TruthfulQA, SimpleQA, SQuAD v1.1) "
        "and Wikipedia entity facts. Paired with classical AI Facts & Rules inference. "
        "No API key, model, or network access is required at runtime."
    )
    base["data_sources"] = [
        {"name": "Curated OMNI documentation", "license": "Project", "url": "local", "entries": source_counts.get("curated", 0)},
        {"name": "databricks-dolly-15k", "license": "CC-BY-SA-3.0", "url": DOLLY_URL, "entries": source_counts.get("dolly-15k", 0)},
        {"name": "WebQuestions (brmson/dataset-factoid-webquestions)", "license": "Apache-2.0", "url": "https://github.com/brmson/dataset-factoid-webquestions", "entries": source_counts.get("web-questions", 0)},
        {"name": "TruthfulQA (sylinrl/TruthfulQA)", "license": "Apache-2.0", "url": "https://github.com/sylinrl/TruthfulQA", "entries": source_counts.get("truthfulqa", 0)},
        {"name": "SimpleQA (openai/simple-evals)", "license": "MIT", "url": "https://github.com/openai/simple-evals", "entries": source_counts.get("simpleqa", 0)},
        {"name": "SQuAD v1.1 dev (rajpurkar/SQuAD-explorer)", "license": "CC-BY-SA-4.0", "url": "https://github.com/rajpurkar/SQuAD-explorer", "entries": source_counts.get("squad-v1.1", 0)},
        {"name": "Wikipedia REST Summary API", "license": "CC-BY-SA-4.0", "url": "https://en.wikipedia.org/api/rest_v1/", "entries": source_counts.get("wikipedia", 0)},
    ]
    base["entity_facts"] = entity_facts
    base["qna"] = curated
    base["generated_on"] = date.today().isoformat()

    with DATA_FILE.open("w", encoding="utf-8") as handle:
        json.dump(base, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    print(f"Wrote {len(curated)} total Q&A entries to {DATA_FILE}")
    print(f"Source counts (post-dedup): {dict(source_counts)}")


if __name__ == "__main__":
    main()
