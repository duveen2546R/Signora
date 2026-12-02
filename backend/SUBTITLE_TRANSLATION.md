# Groq subtitle translation text

This is the first stage of the subtitle-to-avatar system. It accepts SRT/VTT,
uses a Groq-hosted instruction model to propose ISL sign text, and exports the original
timestamps, meaning explanation, ordered sign IDs, filenames, required expressive
features, and unresolved concepts. It does not generate or play animation.

The bundled inventory contains the user's 434 declared sign/filename pairs.
No actual FBX directory is required to produce text proposals. The inventory
does not establish sign identity, grammatical correctness, or playable motion.
All outputs remain unreviewed drafts for a fluent ISL signer.

## Groq setup

The subtitle planner now uses Groq exclusively. No local model runtime or downloaded
weights are required. The default model is `openai/gpt-oss-120b`; the model must
support Groq strict Structured Outputs. `openai/gpt-oss-20b` is another supported
candidate to benchmark. Model availability and ISL quality must be checked for
this workflow; neither is an approved ISL specialist model.

Copy the root `.env.example` to `.env` and set `GROQ_API_KEY` there, or export the
key in your server environment. Both the root `.env` and `backend/.env` are read;
process environment values take priority. Keep the key on the backend and out of
source control, browser code, reports, and chat. `SIGNSURE_GROQ_API_KEY` is also
accepted. Check configuration and model access with:

```sh
.venv/bin/python backend/tools/translate_subtitles.py --check
```

Settings:

| Environment variable | Default |
|---|---|
| `GROQ_API_KEY` | Required |
| `GROQ_API_KEY_2`, `GROQ_API_KEY_3` | Optional extra keys |
| `SIGNSURE_GROQ_MODEL` | `openai/gpt-oss-120b` |
| `SIGNSURE_TRANSLATION_MAX_TOKENS` | `4096` |
| `SIGNSURE_TRANSLATION_REASONING_EFFORT` | `low` (`medium`, `high`) |
| `SIGNSURE_TRANSLATION_TIMEOUT` | `180` seconds per request |
| `SIGNSURE_TRANSLATION_CACHE_TTL_SECONDS` | `86400` (one day); `0` disables cache reuse |

Requests use the fixed HTTPS endpoint `https://api.groq.com/openai/v1`, without
forwarding credentials through redirects or proxy environment variables. There
is no fallback to another provider. Authentication, model-access, quota, and
network failures are reported separately from linguistic validation failures.
Quota failures are never retried as correction prompts. A per-minute limit (HTTP 429
with a stated wait of at most 120 s, from `Retry-After` or "try again in …") is waited
out and the same request resent, up to six times; a longer or unstated wait (a spent
daily quota) stops the run, so resubmit after the account limit resets. On the
on-demand tier (8,000 tokens per minute) one request with the full library is about
5,650 tokens, so a lesson runs at roughly one unit per minute. A 400
`json_validate_failed` (output not matching the schema) counts as a validation failure
and gets the one correction retry.

With `GROQ_API_KEY_2` / `GROQ_API_KEY_3` set, requests rotate across the keys in order.
A key that hits its per-minute limit is skipped until its stated wait ends, and the
request goes to the next free key. A key with a long or unstated wait (spent daily quota)
is dropped for the rest of the run. The run stops only when every key is spent. Units are
still translated one at a time, in order, because each unit uses the term context and
`spelledEarlier` from the units before it. `--check` tests every key and reports
`apiKeys`. Errors name the variable (e.g. `GROQ_API_KEY_2`), never the key. Keys in the
same Groq organization share one rate limit, so extra keys only help if they belong to
different organizations.

Request size: Groq sends the strict schema to the model as prompt text, so the
library already reaches the model through the schema's gloss enum; it is no longer also
listed in the request data (that saved ~1,100 of ~5,000 prompt tokens). A request
larger than the model's per-minute limit is refused with HTTP 413 and cannot succeed by
waiting. `openai/gpt-oss-20b` has its own quota (also 8,000 tokens per minute); select
it for a run with `SIGNSURE_GROQ_MODEL=openai/gpt-oss-20b`, and keep its output in a
separate file. `SIGNSURE_TRANSLATION_MAX_TOKENS=2048` was enough for lesson 01 units.

Token cost per request (measured on lesson 01, prompt version 16): the system prompt
was cut from 6,648 to 2,076 characters, keeping every rule the validator enforces and
dropping prose the code already guarantees. Prompt tokens fell from ~5,000 to ~2,550,
and `reasoning_effort=low` cut gpt-oss's hidden reasoning from ~1,070 to ~220–530
output tokens, about 2,800 tokens per call in total instead of ~6,100. With 200K tokens
per model per day on the free tier, that is roughly 70 subtitle units a day instead of
~35. On `gpt-oss-20b` most units still failed validation at low and medium effort, so
use `gpt-oss-120b`. A unit whose signed items are fewer than half its content words is
flagged as possibly dropping ideas. Requests are serialized to preserve
source context and avoid quota bursts. Groq API use may incur account charges.

### Data sent to Groq

Original subtitle unit text, its reference line, relevant neighboring text,
source-backed term context, and the library sign IDs are sent to Groq for inference.
The request does not upload FBX files. Source clocks, file mapping, fingerspelling
expansion, boundary creation, and validation remain in the backend. Reports and
cache files stay local, but generation is cloud processing (`provider: groq`,
`localOnly: false`).

The downloaded project-local Ollama runtime and weights have been removed. Historical
local-model reports remain historical outputs; they are not relabelled as Groq results.

## Rules engine (no LLM)

`--engine rules` (CLI) or form field `engine=rules` (API) translates with local rules in
`app/services/rule_glosser.py`: no API key, no network, no quota. Lesson 01 (84 units)
takes about half a second. Per word, in order:

1. A quoted single letter (‘a’) is a letter; a quoted single word (“cat”) is spelled as a
   teaching target; a quoted sentence or chant (“a, e, i, o, u and sometimes y”) is glossed.
2. Reviewed phrases and alternatives from `backend/resources/sign_alternatives.txt`
   (longest first): `the rest - ALL OTHER`, `said - SAY`; a line with nothing after the
   dash (`there are -`) leaves those words out. Two-word library compounds (GOOD_MORNING).
3. Pronouns and contractions (I/I'm → ME, it's/let's → nothing); negations become NOT at
   the clause end; in a question, WH-signs move to the end.
4. English-only grammar (`GLUE_WORDS`) and fillers are dropped.
5. Numbers become number signs (twenty-six → 2 6).
6. A library sign, else another form of the same word (vowel → VOWELS, talking → TALK).
   A plural signed with its singular gets MANY unless a number or quantity sign precedes
   it; -s verbs after a subject or a letter (“'y' sounds”) and adverbs (sometimes) do not.
7. Otherwise: unknown -ly adverbs are dropped; any other word is fingerspelled.

Each unit lists `droppedWords` and `alternativesUsed` for review. The draft passes the
same validator, repairs and review flags as model output. Limits: English word order is
kept apart from NOT and question words; no paraphrase, role shift or spatial grammar;
the word lists are heuristics. Extend `sign_alternatives.txt` as signers approve entries
(a test checks every gloss there exists in the library).

## Translate a file

```sh
.venv/bin/python backend/tools/translate_subtitles.py \
  "/absolute/path/to/lesson.srt" \
  --text-mode paired --limit 5 \
  --output backend/data/subtitle-translations/lesson-draft.json
```

The command writes JSON and a readable `.txt` companion. Remove `--limit` to
process all units. A limited report retains other units as `not-processed`; it
does not pretend the entire file was translated. Exit status 2 means some
processed units have explicit review risks, unresolved concepts, or validation
failures; status 1 means setup or input failed. Even status 0 remains unreviewed.

Use `--text-mode paired` only for original-English line 1 plus shortened-reference
line 2. Use `--text-mode original` for ordinary subtitles: all wrapped lines belong
to the original. Deduplication is disabled by default. `--rolling` enables partial
roll-up deduplication for overlapping captions while preserving identical drills.

## API

The regular FastAPI backend includes:

- `GET /api/v1/subtitle-translations/readiness`: model and inventory readiness.
- `GET /api/v1/subtitle-translations/catalog`: declared sign IDs and filenames.
- `POST /api/v1/subtitle-translations`: multipart `subtitle`, `text_mode`, optional
  `rolling` and `limit`; returns a job ID with HTTP 202.
- `GET /api/v1/subtitle-translations/{id}`: progress and final JSON.
- `GET /api/v1/subtitle-translations/{id}/text`: readable text export.

Only one API translation runs at a time; another request returns HTTP 409. Jobs
run as backend background tasks, not a durable worker queue. If the backend restarts
while a job is queued or processing, resubmit that subtitle. Successful unit
proposals can be reused from the content-addressed local cache.

## Output and safeguards

Each result includes `sourceText`, `sourceCueIds`, `sourceCues` with their exact
timestamps and reference lines, `meaning`, `translationText`, `glosses`,
`filenames`, `draft.facts`, `requiredFeatures`, and `unresolved` issues.
`fs-` marks an alphabet token, `|` marks a word boundary, and `/` marks a
proposed phrase boundary.

### Word groups and boundaries

The authoritative structured output is `sequence`, with three node types:
`sign` (gloss and filename), `fingerspell` (the complete word and ordered letter
assets), and `boundary` (`level: word` or `phrase`, `durationMs: null`).
Consecutive letters inside a word stay inside that word's node. Word boundaries
separate fingerspelling from neighboring words; phrase boundaries separate clauses.
For example:

```json
[
  {"type": "fingerspell", "text": "A", "letters": [{"gloss": "A", "filename": "a_01.fbx"}]},
  {"type": "boundary", "level": "word", "durationMs": null},
  {"type": "fingerspell", "text": "ARTICLE", "letters": [
    {"gloss": "A", "filename": "a_01.fbx"},
    {"gloss": "R", "filename": "r_01.fbx"},
    {"gloss": "T", "filename": "t_01.fbx"},
    {"gloss": "I", "filename": "i_01.fbx"},
    {"gloss": "C", "filename": "c_01.fbx"},
    {"gloss": "L", "filename": "l_01.fbx"},
    {"gloss": "E", "filename": "e_01.fbx"}
  ]}
]
```

The example omits only clause indices. Boundaries are planning instructions with no FBX filename.
They must not be played as signs. A later animation composer will choose reviewed
holds/relaxations and measure their duration. No fixed pause time or return to
neutral after every letter is assumed. The flat `glosses`, `filenames`, and expanded
`draft.clauses[].signs` remain for compatibility but cannot represent these gaps.
Original subtitle timestamps remain unchanged.

### Existing signs can express a relationship

The prompt proposes whole constructions rather than separate replacements for
English function words such as “is an.” A limited, explicitly unreviewed candidate
for `"'A' is an article."` uses:

```text
ENGLISH WORD | fs-A | fs-A fs-R fs-T fs-I fs-C fs-L fs-E | EXAMPLE
```

This expresses the proposed relationship “the English word A is an example of
the category ARTICLE.” It keeps the literal A distinct from ARTICLE. The candidate
only applies to complete quoted-word classifications in the grammar categories
article, noun, verb, pronoun, and adjective, when the necessary assets exist.
It does not apply to newspaper articles, quoted people, questions, or negation.
The original model proposal is retained and the construction requires ISL review.

### Earlier definitions and term context

Each unit receives bounded earlier source excerpts and relevant `termContext`.
The model may return `introducedTerms`: an exact source label, `kind` (definition
or label), an exact `definitionText` excerpt, and its `definitionOrdinal`.
Code rejects invented excerpts, terms absent from current/earlier source, and
future definitions. The definition may precede the label in a different unit.

The report retains up to 32 term records; each prompt receives up to four relevant
records or the two most recent records. References are case-insensitive, without
invented synonym or singular/plural aliases. `contextTerms` on each output unit
records what it received. Prior source-backed definitions can survive beyond the
neighboring-caption window. The cache includes this context so a term used in a
different context does not silently reuse an incompatible proposal.

The prompt avoids adding a definition when the source simply reuses an established
term. It still preserves explanations and repetitions actually spoken by the
teacher. Defining a term and merely labelling it are distinct. These records are
model interpretations marked unreviewed; checking source provenance does not prove
that an excerpt correctly defines a concept. Reviewers must still check meaning,
relationships, ambiguity, and whether explanations were repeated unnecessarily.

The **essential-only** policy reserves spelling for names, English forms being taught,
and essential concepts without a suitable sign. Translate grammatical relationships
in context. In a greeting, “and welcome to this video” needs no spelling of AND or TO.
When the teacher discusses the English word “and,” keep its spelling.

The model sees the **whole library** (all 434 IDs except the six withheld contraction
labels) and is asked to work in this order: a sign with that meaning; a library sign or
short combination with the same meaning in context (“the rest” → OTHER / ALL OTHER);
omission of English-only grammar; fingerspelling last. Code enforces the hard limits and
sends a specific correction on the one retry:

- `teaching-target` is accepted only for a word inside quotation marks in the subtitle
  (curly, double, or straight single quotes that are not apostrophes).
- An unquoted word that has a library sign (THERE, HERE, IN…) cannot be spelled.
- Unquoted English glue (`GLUE_WORDS`: articles, forms of be, to, of, so, it, let's,
  here's…; apostrophes are stripped, so LET'S is checked as LETS) cannot be spelled.
- Unquoted number words (five, twenty-six) cannot be spelled; the model is told to use
  the number IDs 0–10, 100, 1000. Multi-digit sequences such as `2 6` get a review flag,
  because how ISL forms a number is a signer's decision, not a code rule.

Two softer checks only add review flags. A unit whose `name`/`essential-concept`
spellings outnumber its signs is flagged as mostly fingerspelled; quoted teaching targets
and literal letters do not count, because in a letters lesson they are the content. Every
non-literal spelling is counted across the file. Later occurrences carry
`repeatSpelling: true`, the model receives the list as `spelledEarlier`, and the third
spelling of a word adds a flag to record a sign or agree a reference form with a signer.
The report's `spelledTerms` (and the top of the `.txt` export) ranks these words by
count: it is the list of signs most worth recording next. Code never invents an
abbreviation or initialised sign.

A previously spelled word that carries the subtitle's main information is still spelled;
the prompt forbids replacing it with THIS or THAT ("Here's the alphabet" keeps ALPHABET).

**Plurals and word forms.** `libraryForms` gives the model, per subtitle, the library sign
for a source word that has no exact entry but exists in another plain inflection (vowel →
VOWELS, words → WORD, talking → TALK; never synonyms). A plural noun with only a singular
sign is signed singular + MANY (ALL when it means all of them; EVERYBODY only for all
people). A number or quantity sign (5, MANY, SOME, ALL, BOTH…) already marks the plural, so
no MANY is added. If a plural is signed with the bare singular and nothing marks the
number, the unit gets a plural review flag.

**Schema refusals.** Groq returns the output it refused with `json_validate_failed`. Our
validator checks that output: if it passes, it is used (noted in `validationIssues`)
without spending the retry; otherwise the specific fault (e.g. an ID outside the library)
is sent as the correction.

The model emits the complete original word as a
`mode: fingerspell` token. Code verifies the source word and all required letter
IDs, then expands it atomically into ordered letter tokens and filenames. For
example ARTICLE becomes `fs-A fs-R fs-T fs-I fs-C fs-L fs-E`. The JSON also records
`fingerspelledWords` and `fallbackPolicy`. No partial word is exported when a
letter is unavailable. Fingerspelling identifies the English word; comprehension
and the actual alphabet recordings still require review.
Complete hyphenated words and contractions retain one spelling group. Only their
letters become alphabet clips; `sourceForm` on the sequence node preserves the
original apostrophe/hyphen form, and the original subtitle is unchanged. A fragment
such as M from I'm is still rejected. Punctuation-specific teaching remains a
review requirement; letter clips alone do not render an apostrophe or hyphen.

The pipeline restricts output to library IDs, rejects invented IDs,
requires source-grounded facts to cover the source, checks clause references and
idea order, and flags possible lost negation. Validation failures get one retry.
Unresolved meaning remains visible; no partial result is marked approved.
Alphabet IDs are constrained to fingerspelling tokens. Quotation typography is
normalized only for source matching; the original subtitle remains unchanged.
Contraction-labelled assets (AM, I_M, HE_S, SHE_S, THEY_RE, YOU_RE) are withheld
from model proposals until their actual meanings are reviewed. The prompt contains
one explicitly unreviewed category-denial drafting example; it is not a reviewed
ISL reference pair or evidence of translation accuracy.
Complete simple category denials can also use the explicitly named unreviewed
`present-category-denial-v1` candidate (for example ME STUDENT NOT). It preserves
the exact available category label, including plural forms; it does not apply to
questions, past tense, mixed clauses, or missing categories. The original model
draft is retained as `modelDraft` whenever this candidate is applied. Review the
candidate construction and actual recordings before approving its use.
Curriculum terms without exact inventory mappings, quoted English forms,
future-intention/movement ambiguity, and suspiciously missing meaning relations
produce explicit review risks. These heuristics can produce false positives and
do not replace review of the complete translation.

These checks are structural and heuristic, not proof of semantic equivalence.
A model can still misunderstand a sentence or the meaning of an FBX label.
Review pronouns, plural forms, quoted grammar terms, fingerspelling, synonyms,
negation scope, and facial/spatial requirements with the ISL reviewer.
Both source and model output are retained so that the reviewer can correct them.

The cache keys include source/context, retrieved vocabulary, complete inventory
hash, Groq provider/model metadata, prompt version, and completion token limit.
Hosted weight digests cannot be pinned. Validated proposals expire after the
configured cache lifetime; cache hits do not extend that lifetime. Cached values
are validated again before use. Cache and job reports remain local under `backend/data/`
and are ignored by Git. No word timing is invented and no timing-fit guarantee is
made until actual animation durations are available.

## Next stage

Collect reviewer corrections and approved constructions; improve the Groq model
prompt against held-out examples. Then connect approved text to registered FBX
clips, assess required expressive features, and add measured animation scheduling
with automatic video pauses. Those playback changes are outside this text stage.
