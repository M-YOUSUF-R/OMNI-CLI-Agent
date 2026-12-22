# OMNI Basic Mode — Parsing, Datasets, Common Replies & Facts/Rules Engine

This document explains what was built and updated for **OMNI Basic Mode** (`predefined-kb`) and how every stage of the offline pipeline works at runtime. Basic Mode requires **no LLM, no API key, and no network access** at runtime.

---

## 1. Architecture & Request Pipeline

Every Basic Mode message flows through a deterministic, layered pipeline inside `PredefinedKnowledgeBase.answer()` before returning a response (and streaming the same SSE events as Agent Mode: `start` → `meta` → `kb_match` → `token` → `done`).

```mermaid
flowchart TD
    Q["User Query"] --> P["1. parse_query() (tokens, verbs, focus, pattern, sentiment, weights)"]
    P --> PL["2. knowledge_rules.passive_learn() (name, likes/dislikes per session)"]
    PL --> KR["3. knowledge_rules.handle_query() (teach fact/rule, list rules/facts, verify & explain)"]
    KR -->|Matched| R["Return Response + reasoning_trace + facts_used + rules_used"]
    KR -->|Not matched| RK["4. Weighted Inverted-Index Search (_rank across 21,533 Q&A entries)"]
    RK --> IN{"5. Conversational Intent? (greeting, thanks, farewell, identity)"}
    IN -->|Yes & short/not exact curated| R
    IN -->|No| FU{"6. Follow-up Pattern? (e.g. 'tell me more')"}
    FU -->|Yes & session has previous ID| R
    FU -->|No| SM{"7. Strong Q&A Match? (score >= 1.0, overlap & focus checks)"}
    SM -->|Yes| EN["Enrich entity-facts with common reply & symbolic facts"] --> R
    SM -->|No| CR{"8. Common Verb/Entity Reply?"}
    CR -->|Yes| R
    CR -->|No| FB["9. Honest Fallback + Suggested Topics"] --> R
```

---

## 2. File Map

| File | Status | Responsibility |
| :--- | :--- | :--- |
| [facts_rules.json](file:///c:/MyProjects/Open-Agents/web/backend/data/facts_rules.json) | Added | Classical AI base knowledge: **217 Facts** and **10 IF–THEN Horn-clause Rules** (`R1`–`R10`). |
| [knowledge_rules.py](file:///c:/MyProjects/Open-Agents/web/backend/services/knowledge_rules.py) | Added | Forward/backward-style symbolic inference engine, defeasible negation-as-failure checks, proof/explanation traces, and session-scoped learning. |
| [query_parser.py](file:///c:/MyProjects/Open-Agents/web/backend/services/query_parser.py) | Updated | Deterministic parsing for user queries and Q&A entries, multi-field weights, verb extraction, pattern matching, and sentiment detection. |
| [common_replies.py](file:///c:/MyProjects/Open-Agents/web/backend/services/common_replies.py) | Updated | Verb- and entity-aware conversational replies (e.g., `"what do you know about dog?"`, `"do you like dog?"`, `"I like cat"`). |
| [predefined_kb.py](file:///c:/MyProjects/Open-Agents/web/backend/services/predefined_kb.py) | Updated | Inverted index, ranking, follow-ups via `_entries_by_id`, entity alias registration, integration with `knowledge_rules`, and SSE streaming. |
| [build_dataset.py](file:///c:/MyProjects/Open-Agents/web/backend/data/build_dataset.py) | Updated | Offline corpus builder adding TruthfulQA, SimpleQA, SQuAD v1.1 dev, and expanded Wikipedia entity summaries. |
| [predefined_qna.json](file:///c:/MyProjects/Open-Agents/web/backend/data/predefined_qna.json) | Rebuilt (`v3.0.0`) | **21,533** deduplicated Q&A entries (~11.55 MB) and **306** entity aliases. |
| [basic_mode.py](file:///c:/MyProjects/Open-Agents/web/backend/routers/basic_mode.py) | Updated | REST endpoints for info, browse, search, parse inspection, facts, rules, and inference. |
| [AgentChat.jsx](file:///c:/MyProjects/Open-Agents/web/frontend/src/components/AgentChat.jsx) | Updated | Compact pills under Basic Mode answers showing score, parsed `focus`/`verb`, `rules`, `facts`, and `learned` facts. |
| [test_predefined_kb.py](file:///c:/MyProjects/Open-Agents/web/backend/tests/test_predefined_kb.py) | Updated | Comprehensive offline test suite covering parsing, multi-signal weights, dataset metadata, common replies, Facts/Rules inference, session learning, SSE, and REST endpoints. |

---

## 3. Basic Query Parsing & Multi-Signal Weighting

Implemented in [query_parser.py](file:///c:/MyProjects/Open-Agents/web/backend/services/query_parser.py).

### How user queries are parsed (`parse_query`)
Each query produces a `ParsedQuery` containing:
- **Normalized phrase & stemmed tokens**: lowercase tokenization, stopword removal, synonym mapping (e.g., `kb` → `knowledgebase`, `faq` → `qna`, `chroma` → `chromadb`), and lightweight suffix stemming.
- **Question type**: `what`, `who`, `when`, `where`, `why`, `how`, `which`, `yes_no`, or `statement`.
- **Detected pattern** (ordered regex matching):
  - Knowledge-representation patterns: `teach_rule`, `teach_fact`, `explain_fact`, `verify_fact`
  - Conversational/entity patterns: `knowledge_about`, `you_like`, `user_like`
  - Standard question patterns: `how_to`, `who_is`, `what_is`, `why_is`, `when_is`, `where_is`
- **Verbs**: mapped to base forms via `VERB_LEXICON`. Auxiliary verbs (`do`, `does`, `did`, `is`, `are`, etc.) are filtered out whenever a main verb is present, so `"what do you know about dog?"` yields `verbs: ["know"]` instead of `["do", "know"]`.
- **Focus & Entities**: strips leading articles/fillers (`"what is a python?"` → `focus: "python"`).
- **Pronouns & Sentiment**: tracks `mentions_you`, `mentions_i`, and `positive` / `negative` sentiment.
- **Query term weights (`QUERY_WEIGHTS`)**:

| Role in Query | Weight |
| :--- | ---: |
| Focus token(s) | `1.40` |
| General content token | `1.00` |
| Verb token | `0.75` |

### How Q&A entries are parsed (`parse_entry`)
Every Q&A entry accumulates **multiple independent weighted signals** across its fields (capped at `3.2` per token), and records which fields contributed (`signal_sources`) for transparency:

| Entry Field | Weight |
| :--- | ---: |
| `entity` (canonical entity names) | `2.00` |
| `keyword` (explicit keywords / aliases) | `1.65` |
| `question` (exact stemmed question words) | `1.25` |
| `question_bigram` (adjacent word pairs in question) | `1.05` |
| `category` (category label terms) | `0.22` |
| `answer` (distinctive concepts, first 600 chars / 24 tokens) | `0.18` |

Entries also carry a **`tier` multiplier**:
- Curated OMNI docs: `1.35`
- Wikipedia entity summaries: `1.15`
- TruthfulQA: `1.12`
- SimpleQA: `1.02`
- Dolly-15k: `1.00`
- SQuAD v1.1 dev: `0.98`
- WebQuestions: `0.95`

Additional ranking bonuses in `PredefinedKnowledgeBase._rank()`:
- IDF weighting via `log(1 + N / (1 + df))`.
- Exact question phrase bonus (`+1.6`), partial substring bonus (`+0.30`), and keyword phrase bonus (`+0.22`).
- Token coverage ratio bonus (`+0.45 * overlap / len(query_tokens)`).
- Focus-term match bonus (`+0.22 * max_idf(focus_overlap)`).
- **Canonical entity boost (`+4.5`)**: when the user asks `what_is`, `who_is`, or `knowledge_about` and `focus_raw` matches an `entity-facts` entry's entity name, so `"what is a python?"` returns the Python language entry instead of an unrelated doc mentioning `"Python version"`.

---

## 4. Verb- & Entity-Aware Common Replies

Implemented in [common_replies.py](file:///c:/MyProjects/Open-Agents/web/backend/services/common_replies.py).

This layer complements Q&A lookup by reacting to the extracted verb, pronoun focus (`you`/`I`), and subject entity:
- **`"what do you know about dog?"`** → combines the Wikipedia dog summary, the animal note (`"Dogs are good animals and, for many people, loyal companions."`), and `"Do you like dogs?"` (or `"(I remember you like dogs!)"` if already learned in that session).
- **`"do you like dog?"`** / **`"I like cat"`** → replies directly with `"You like dogs!"` / `"You like cats!"` plus a short fact and follow-up chips.
- **`"I <verb> <object>"`** → verb-driven conversational replies for positive, negative, or general action statements.
- **Guards**: skips `teach_fact`, `teach_rule`, and `explain_fact` patterns (and unverified `verify_fact` queries with no entity match) so it does not interfere with the Facts/Rules engine.

---

## 5. Classical AI Facts, Rules & Inference Engine

Implemented in [facts_rules.json](file:///c:/MyProjects/Open-Agents/web/backend/data/facts_rules.json) and [knowledge_rules.py](file:///c:/MyProjects/Open-Agents/web/backend/services/knowledge_rules.py).

### Knowledge Representation
- **Facts**: grounded predicates of the form `predicate(arg1, arg2, ...)`, e.g.:
  - Taxonomy: `is_a(dog, canine)`, `is_a(canine, mammal)`, `is_a(mammal, vertebrate)`, `is_a(vertebrate, animal)`, `is_a(animal, living thing)`
  - Attributes & abilities: `property(dog, loyal)`, `has(bird, wings)`, `can(bird, fly)`
  - Exceptions: `cannot(penguin, fly)`, `cannot(ostrich, fly)`, `cannot(whale, breathe underwater)`
  - Geography, tech & OMNI: `capital_of(france, paris)`, `located_in(france, europe)`, `is_a(python, programming language)`, `is_a(basic mode, offline chatbot)`
- **Rules**: 10 base Horn-clause rules with variables (`?x`, `?y`, `?z`) and optional negation-as-failure (`negated`):

| ID | Name | Rule |
| :--- | :--- | :--- |
| `R1` | Transitive Taxonomy | `IF is_a(?x, ?y) AND is_a(?y, ?z) THEN is_a(?x, ?z)` |
| `R2` | Property Inheritance | `IF is_a(?x, ?y) AND property(?y, ?p) THEN property(?x, ?p)` |
| `R3` | Attribute Inheritance | `IF is_a(?x, ?y) AND has(?y, ?h) THEN has(?x, ?h)` |
| `R4` | Defeasible Ability Inheritance | `IF is_a(?x, ?y) AND can(?y, ?a) AND NOT cannot(?x, ?a) THEN can(?x, ?a)` |
| `R5` | Capital Implies City | `IF capital_of(?country, ?city) THEN is_a(?city, city)` |
| `R6` | Capital Implies Location | `IF capital_of(?country, ?city) THEN located_in(?city, ?country)` |
| `R7` | Transitive Location | `IF located_in(?x, ?y) AND located_in(?y, ?z) THEN located_in(?x, ?z)` |
| `R8` | Preference Generalization | `IF user_likes(?x) AND is_a(?x, ?category) THEN user_might_like(?category)` |
| `R9` | Pet Care Hint | `IF is_a(?x, pet) AND is_a(?x, animal) THEN property(?x, needs food, water, and care)` |
| `R10` | Mammal Breathing | `IF is_a(?x, mammal) THEN can(?x, breathe air)` |

### Forward Chaining & Proof Traces
- On startup, `_forward_chain()` derives the closure of the 217 base facts using `R1`–`R10` (bounded by `MAX_CHAIN_ITERATIONS = 8` and `MAX_DERIVED_FACTS = 4000`), producing **932 derived facts** (**1,149 total**).
- Every derived fact records its `rule_id`, `rule_name`, supporting `premises`, and any `negated_checked` atoms.
- When answering verification or explanation queries (`_explain()`), the engine builds a deduplicated step-by-step reasoning trace in Markdown:
  - `"is a dog an animal?"` → **Yes**, proved via `R1` chain (`dog → canine → mammal → vertebrate → animal`).
  - `"can an eagle fly?"` → **Yes**, proved via `R4` (`is_a(eagle, bird)`, `can(bird, fly)`, `NOT cannot(eagle, fly)`).
  - `"can a penguin fly?"` → **No** (`reply_type: "rule_exception"`), because `cannot(penguin, fly)` blocks `R4`.
  - `"is paris in europe?"` → **Yes**, proved via `R6` (`paris` in `france`) + `R7` (`france` in `europe`).

### Session-Scoped Learning
Users can teach facts and rules at runtime without modifying `facts_rules.json` on disk:
- **Explicit facts**: `"Fact: mars is red"`, `"Remember that ..."`, `"Learn that ..."`, or simple declarative statements like `"A corgi is a dog."`
- **Explicit rules**: `"Rule: IF ?x is a dog THEN ?x is playful"` (supports `AND` and `NOT`)
- **Passive learning**: `"My name is ..."` → `user_name(...)`; `"I like dogs"` → `user_likes(dog)` (which triggers `R8` to infer `user_might_like(animal)`).
- **Inspection**: `"What rules do you have?"`, `"What did you learn?"`, `"What facts do you know about dog?"`.
- **Isolation**: learned facts and rules are stored in memory per `session_id` (capped at `MAX_SESSIONS = 300`). Sessions cannot see each other's learned knowledge, and restarting the backend resets session-learned state.
- **Derived preview ordering**: `learn_fact()` and `learn_rule()` sort `newly_derived` with `is_a` relations first, return up to 20 preview items, and include `newly_derived_count`.

---

## 6. Expanded Offline Q&A Dataset (`v3.0.0`)

Rebuilt with [build_dataset.py](file:///c:/MyProjects/Open-Agents/web/backend/data/build_dataset.py) into [predefined_qna.json](file:///c:/MyProjects/Open-Agents/web/backend/data/predefined_qna.json) (**11.55 MB**). All external sources use permissive, commercial-safe open licenses and are cached locally during build.

| Source | License | Entries (post-dedup) | Notes |
| :--- | :--- | ---: | :--- |
| Curated OMNI documentation | Project | 130 | Hand-authored docs & FAQs (`tier: 1.35`) |
| `databricks-dolly-15k` | CC-BY-SA-3.0 | 7,859 | Self-contained open QA, classification, general QA |
| `WebQuestions` | Apache-2.0 | 5,619 | Short factoid Q&A |
| `TruthfulQA` *(new)* | Apache-2.0 | 784 | Verified answers & misconception corrections (`science-qa`) |
| `SimpleQA` *(new)* | MIT | 3,500 | Concise factual Q&A (`factoids`) |
| `SQuAD v1.1 dev` *(new)* | CC-BY-SA-4.0 | 3,343 | Answer + supporting context sentence (`science-qa`) |
| Wikipedia REST Summary API *(expanded)* | CC-BY-SA-4.0 | 298 | Short summaries across animals, places, science, tech, people & everyday life |
| **Total** | | **21,533** | Plus **306** entity aliases |

### Known Build Note
During the latest fetch, **12** Wikipedia titles hit HTTP `429 Too Many Requests` (`Rainforest`, `Bangladesh`, `Indonesia`, `Turkey`, `Dubai`, `Dhaka`, `Blockchain`, `Virtual reality`, `Solar energy`, `Nuclear power`, `3D printing`, `Database`). Re-running the builder later reuses all cached downloads and fetches only missing pages:

```powershell
.venv\Scripts\python.exe web/backend/data/build_dataset.py
```

*(Note: `build_dataset.py` also includes the `entity_facts` alias fix so disambiguated titles like `Python (programming language)` register `"python"` directly in the JSON file as well as at load time in `predefined_kb.py`.)*

---

## 7. API Endpoints (`/api/basic`)

Defined in [basic_mode.py](file:///c:/MyProjects/Open-Agents/web/backend/routers/basic_mode.py).

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/basic/info` | Dataset metadata, categories, `signal_weights`, `data_sources`, and `knowledge_rules` stats. |
| `GET` | `/api/basic/qna` | Browse Q&A entries (`category`, `limit`, `offset`). |
| `GET` | `/api/basic/parse?query=...` | Inspect `ParsedQuery` and top weighted candidate entry signal breakdowns. |
| `POST` | `/api/basic/search` | Rank Q&A matches for `{ "query": "...", "limit": 5 }`. |
| `GET` | `/api/basic/facts` | List base, learned, and derived facts (`session_id`, `entity`, `source`, `limit`). |
| `POST` | `/api/basic/facts` | Teach a session-scoped fact (`predicate`, `args`, `session_id`, optional `note`) and return newly derived facts. |
| `DELETE` | `/api/basic/facts?session_id=...` | Clear session-scoped learned facts and rules. |
| `GET` | `/api/basic/rules` | List base and session-learned IF–THEN rules. |
| `POST` | `/api/basic/rules` | Teach a session-scoped rule (`conditions`, optional `negated`, `conclusion`, `session_id`, optional `name`). |
| `POST` | `/api/basic/infer` | Verify a predicate (`predicate`, `args`, optional `session_id`) and return `proved` / `disproved` plus the proof `trace`. |

Basic Mode chat streaming uses the existing `POST /api/chat/stream` with `"mode": "basic"`. The `kb_match` SSE event now also carries `reasoning_trace`, `facts_used`, `rules_used`, and `learned_facts`.

---

## 8. Frontend Integration

In [AgentChat.jsx](file:///c:/MyProjects/Open-Agents/web/frontend/src/components/AgentChat.jsx), Basic Mode messages retain the existing `Matched Q&A` line and follow-up suggestion chips, and now also show:
- The match score beside `Matched Q&A`.
- Compact metadata pills when present: `focus`, `verb`, `rules`, `facts` count, and `learned` expressions.

---

## 9. Bug Fixes Applied

1. **Follow-up bug in `predefined_kb.py`**: `"tell me more"` consists entirely of stopwords, so `_rank()` returned `[]` and the previous topic was never matched. Fixed by adding an `_entries_by_id` index (and handling `entity:<key>` follow-ups directly).
2. **Negative source count in `build_dataset.py`**: `data_sources[0]["entries"]` previously reported `-13` because it subtracted pre-dedup external counts from post-dedup total length. Fixed using `Counter` over the final deduplicated list.
3. **Regex spacing bug in `query_parser.py`**: `knowledge_about` required two spaces when the optional modifier was omitted (`tell me  about`), breaking `"tell me about elephant"`. Fixed to `tell me (?:(?:something|more|all)\s+)?about`.
4. **Missing `Iterable` import in `query_parser.py`**: added `Iterable` to the `typing` import.
5. **Auxiliary verb noise & article capture**: filtered auxiliary verbs (`do`, `does`, `is`, etc.) when a main verb exists, and stripped leading articles (`a`, `an`, `the`) from `focus_display`.
6. **Parenthetical entity alias bug**: `build_dataset.py` previously stripped `(` and `)` before removing parenthetical disambiguations (`"Python (programming language)"`). Fixed in both `build_dataset.py` and at load time in `predefined_kb.py`.

---

## 10. Verification

Run the backend offline test suite and frontend production build:

```powershell
.venv\Scripts\python.exe web/backend/tests/test_predefined_kb.py
npm --prefix web/frontend run build
```

Verified results:
- `predefined knowledgebase OK | qna=21533 | facts=1149 | rules=10` (covers multi-signal weights, non-negative source counts, intents, follow-ups, verb/entity replies, canonical entity boosts, forward/backward chaining, defeasible penguin exception, session-isolated teaching & passive learning, SSE streaming, and all `/api/basic/*` endpoints).
- Frontend production build succeeded (`vite build`, `dist/` generated in 1.09s).
