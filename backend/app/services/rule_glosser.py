"""Rule-based ISL gloss drafts from subtitles, with no language model.

It applies the same policy the Groq prompt asks for, but deterministically: library signs
first, then another form of the same word, then a reviewed alternative from
`resources/sign_alternatives.txt`, then omission of English-only grammar, and fingerspelling
only for quoted forms and content words with no sign. It does not paraphrase or restructure
sentences beyond moving NOT and question words to the clause end, so its output keeps
English order and still needs fluent ISL review.
"""
from __future__ import annotations

import re
from pathlib import Path

from app.services.sign_inventory_service import SignInventory
from app.services.subtitle_service import TranslationUnit

ALTERNATIVES_PATH = Path(__file__).resolve().parents[2] / "resources" / "sign_alternatives.txt"
RULES_VERSION = 1
WITHHELD = {"AM", "I_M", "HE_S", "SHE_S", "THEY_RE", "YOU_RE"}
_QUOTES = "‘’“”\"'"
# Contractions and pronouns whose sign is fixed; [] means the English form is not signed.
# Keyed by the lower-case form with a straight apostrophe, so we're / we'll never read as were / well.
_FIXED = {
    "i": ["ME"], "i'm": ["ME"], "i've": ["ME"], "i'll": ["ME"], "i'd": ["ME"], "me": ["ME"],
    "mine": ["MY"], "you're": ["YOU"], "you've": ["YOU"], "you'll": ["YOU"], "he's": ["HE"],
    "him": ["HE"], "she's": ["SHE"], "her": ["SHE"], "we're": ["WE"], "we've": ["WE"], "we'll": ["WE"],
    "they're": ["THEY"], "they've": ["THEY"], "they'll": ["THEY"], "them": ["THEY"],
    "that's": ["THAT"], "what's": ["WHAT"], "here's": ["HERE"], "there's": [], "it's": [],
    "let's": [], "it": [], "it'll": [],
}
_NEGATIONS = {"not", "no", "never", "cannot", "don't", "doesn't", "didn't", "isn't", "aren't",
              "wasn't", "weren't", "can't", "won't", "wouldn't", "shouldn't", "couldn't", "haven't",
              "hasn't"}
_WH = {"WHAT", "WHERE", "WHEN", "WHY", "WHO", "HOW", "WHICH", "WHOSE"}
# Words that only fill speech; dropping them loses no information for the viewer.
_FILLERS = {"um", "uh", "oh", "ah", "actually", "basically", "just", "quite", "kind", "sort"}
# A final -s on these is not a plural noun, so they never get MANY.
_NOT_PLURAL = {"sometimes", "always", "perhaps", "besides", "towards", "afterwards", "is", "was",
               "has", "does", "yes", "us", "this", "its", "thus", "plus", "bus", "gas"}
# After one of these (or a quoted letter), an -s word is a verb: "it sounds", "'y' comes".
_SUBJECTS = {"it", "he", "she", "this", "that", "which", "who", "what", "one", "everybody",
             "somebody", "something", "word", "letter", "sound"}
_TOKEN = re.compile(
    r"(?P<letter>[‘’'“”\"](?P<l>[A-Za-z])[‘’'“”\"](?![A-Za-z]))"
    # ’ is also an apostrophe (I’m, they’re), so a closing quote must not be followed by a letter.
    r"|(?P<quote>[‘“\"](?P<q>[^\n]+?)[’”\"](?![A-Za-z]))"
    r"|(?P<word>[A-Za-z0-9]+(?:['’\-][A-Za-z0-9]+)*)"
    r"|(?P<stop>[.!?;]+)")


def read_alternatives(path: Path = ALTERNATIVES_PATH) -> dict[tuple[str, ...], list[str]]:
    """`source words - GLOSS GLOSS` lines; a reviewer extends this file, code never guesses."""
    table: dict[tuple[str, ...], list[str]] = {}
    if not path.is_file():
        return table
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        # "words -" with nothing after the dash means: leave these words out.
        match = re.fullmatch(r"([a-z' ]+?)\s+-(?:\s+([A-Z0-9_ ]+))?", line)
        if not match:
            raise ValueError(f"Invalid sign alternative: {line}")
        table[tuple(match[1].replace("'", "").split())] = (match[2] or "").split()
    return table


def _key(word: str) -> str:
    return re.sub(r"['’\-]", "", word).lower()


def _tokens(text: str) -> list[tuple[str, str]]:
    """(kind, text) in order. A quote holding one word is a literal form being taught; a
    longer quote is a sentence being quoted, whose words are glossed normally."""
    out: list[tuple[str, str]] = []
    for m in _TOKEN.finditer(text):
        if m["letter"]:
            out.append(("letter", m["l"].upper()))
        elif m["quote"]:
            inner = m["q"]
            words = re.findall(r"[A-Za-z]+(?:['’\-][A-Za-z]+)*", inner)
            if len(words) == 1 and len(words[0]) > 1:
                out.append(("quoted", words[0]))
            else:
                # A chant like "a, e, i, o, u and sometimes y" lists letters; in a quoted
                # sentence like "I'm not a student", I and a are ordinary words.
                chant = sum(len(w) == 1 for w in words) * 2 > len(words)
                for word in words:
                    out.append(("letter", word.upper()) if chant and len(word) == 1 else ("word", word))
                out.append(("quote", ""))  # marks the end of a quotation for the -s verb rule
                if re.search(r"[.!?]\s*$", inner):  # "Not a…" trails off; it does not end the sentence
                    out.append(("stop", "."))
        elif m["word"]:
            out.append(("word", m["word"]))
        else:
            out.append(("stop", m["stop"]))
    return out


_SPELLING_TALK = re.compile(r"\b(letters?|vowels?|consonants?|sounds?|spell\w*|alphabet)\b|"
                            r"[‘’'“”\"][A-Za-z][‘’'“”\"](?![A-Za-z])", re.I)


def gloss_unit(unit: TranslationUnit, inventory: SignInventory,
               alternatives: dict[tuple[str, ...], list[str]] | None = None,
               context: list[str] | None = None) -> dict:
    """Return the draft dict (same schema as a Groq proposal) and what was dropped or swapped."""
    from app.services.subtitle_translation_service import (
        GLUE_WORDS, QUANTITY_SIGNS, _number_glosses, _other_forms,
    )
    alternatives = read_alternatives() if alternatives is None else alternatives
    signs_available = set(inventory.filenames) - WITHHELD
    tokens = _tokens(unit.text)
    spelling_context = any(_SPELLING_TALK.search(t) for t in [unit.text, *(context or [])])
    clauses: list[dict] = []
    current: list[dict] = []
    negated = False
    dropped: list[str] = []
    swapped: list[str] = []
    spelled: list[str] = []

    def close(question: bool):
        nonlocal current, negated
        if negated:
            current.append({"gloss": "NOT", "mode": "sign"})
        if question:  # ISL places the question word at the end of the clause.
            wh = [t for t in current if t["gloss"] in _WH and t["mode"] == "sign"]
            current = [t for t in current if t not in wh] + wh
        if current:
            clauses.append({"meaning": "", "signs": current, "requiredFeatures": [],
                            "missingConcepts": []})
            if negated:
                clauses[-1]["requiredFeatures"].append("negation headshake over the predicate (review)")
            if question:
                clauses[-1]["requiredFeatures"].append("question facial expression (review)")
        current, negated = [], False

    def emit(gloss: str, mode: str = "sign", purpose: str | None = None):
        token = {"gloss": gloss, "mode": mode}
        if purpose:
            token["spellingPurpose"] = purpose
        current.append(token)

    i = 0
    while i < len(tokens):
        kind, text = tokens[i]
        if kind == "stop":
            close("?" in text)
            i += 1
            continue
        if kind == "quote":
            i += 1
            continue
        if kind == "letter":
            emit(text, "letter")
            i += 1
            continue
        if kind == "quoted":
            # A quoted word is taught for its letters when the lesson around it talks about
            # letters or sounds ("cat" next to 'c' is a consonant); otherwise it is taught for
            # its meaning ('not', 'we'), so its sign is used when the library has one.
            quoted_key = _key(text)
            sign = next((g for g in ([quoted_key.upper()] + (_FIXED.get(text.lower().replace("’", "'")) or []))
                         if g in signs_available and len(g) > 1), None)
            if sign and not spelling_context:
                emit(sign)
            else:
                emit(text.upper(), "fingerspell", "teaching-target")
                spelled.append(text.upper())
            i += 1
            continue
        # Longest reviewed phrase first, then two-word library compounds (GOOD_MORNING).
        words = []
        while len(words) < 4 and i + len(words) < len(tokens) and tokens[i + len(words)][0] == "word":
            words.append(_key(tokens[i + len(words)][1]))
        span = next((n for n in range(len(words), 0, -1) if tuple(words[:n]) in alternatives), 0)
        if span:
            glosses = alternatives[tuple(words[:span])]
            for g in glosses:
                emit(g)
            swapped.append(f"{' '.join(words[:span])} -> {' '.join(glosses) or '(omitted)'}")
            i += span
            continue
        if len(words) >= 2 and (compound := f"{words[0]}_{words[1]}".upper()) in signs_available:
            emit(compound)
            i += 2
            continue
        raw = text.lower().replace("’", "'")
        word = _key(text)
        upper = word.upper()
        i += 1
        if raw in _NEGATIONS:
            negated = True
            continue
        if raw in _FIXED:
            for g in _FIXED[raw]:
                emit(g)
            continue
        if upper in GLUE_WORDS or word in _FILLERS:
            if upper not in GLUE_WORDS:
                dropped.append(word)
            continue
        if word.isdigit():
            glosses = [word] if word in signs_available else list(word)
            for g in glosses:
                emit(g)
            continue
        if numbers := _number_glosses(upper):
            for g in numbers:
                emit(g)
            continue
        if len(word) == 1 and word not in {"a", "i"}:  # an unquoted letter or sound, e.g. /u/
            emit(upper, "letter")
            continue
        if upper in signs_available and len(upper) > 1:
            emit(upper)
            continue
        other = (next((v for v in _other_forms(upper) if v in signs_available and len(v) > 1), None)
                 if len(word) >= 3 else None)
        if other:
            emit(other)
            previous = current[-2]["gloss"] if len(current) > 1 else ""
            kind_before, text_before = tokens[i - 2] if i >= 2 else ("", "")
            verb_reading = kind_before in {"letter", "quoted", "quote"} or _key(text_before) in _SUBJECTS
            plural = (upper.endswith("S") and not other.endswith("S") and word not in _NOT_PLURAL
                      and not verb_reading and other in (upper[:-1], upper[:-2], upper[:-3] + "Y"))
            if plural and previous not in QUANTITY_SIGNS and not previous.isdigit():
                emit("MANY")
            continue
        if word.endswith("ly"):  # unknown manner adverbs rarely carry the teaching point
            dropped.append(word)
            continue
        if set(upper) <= set(inventory.filenames):
            emit(upper, "fingerspell", "essential-concept")
            spelled.append(upper)
        else:
            dropped.append(word)
    close(unit.text.rstrip().endswith("?"))
    if not clauses:
        clauses = [{"meaning": "", "signs": [], "requiredFeatures": [],
                    "missingConcepts": ["No signable content after removing English-only words."]}]
    sentence_type = ("wh" if unit.text.rstrip().endswith("?") and any(
        t["gloss"] in _WH for c in clauses for t in c["signs"]) else "yes-no" if unit.text.rstrip().endswith("?")
        else "negative" if any(t["gloss"] == "NOT" for c in clauses for t in c["signs"]) else "statement")
    negative = any(t["gloss"] == "NOT" for c in clauses for t in c["signs"])
    meaning = unit.text + (" (negation: NOT)" if negative else "")
    for clause in clauses:
        clause["meaning"] = meaning
    draft = {"meaning": meaning, "sentenceType": sentence_type,
             "metaLinguistic": any(t["mode"] == "letter" or t.get("spellingPurpose") == "teaching-target"
                                   for c in clauses for t in c["signs"]),
             "facts": [{"source": unit.text, "meaning": unit.text,
                        "clauseIndices": list(range(len(clauses)))}],
             "clauses": clauses, "unresolved": [], "introducedTerms": []}
    return {"draft": draft, "droppedWords": dropped, "alternativesUsed": swapped}
