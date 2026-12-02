"""Pair labels, coverage both ways and the overall decision.

Raw measurements (``measure``) need the models; labelling and the decision (``label_pair``,
``summarise``) are pure functions of those measurements and the thresholds, so calibration can
re-decide thousands of threshold settings without re-running a model.

Pair labels:
  same          both directions entail (or near-identical wording) and nothing contradicts;
  partial       one direction entails: one side says more than the other;
  contradiction NLI contradiction, a different number, or a negation present on one side only;
  different     matched by topic but neither entails the other.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import EQUIVALENT, NOT_EQUIVALENT, PARTIAL, TranscriptError
from .align import Alignment
from .asr import low_confidence
from .models import CONTRADICTION, ENTAILMENT, Nli
from .segment import Unit

THRESHOLDS_PATH = Path(__file__).with_name("thresholds.json")
THRESHOLD_KEYS = ("gap", "entail", "cosine", "cosine_same", "contradiction",
                  "coverage_equivalent", "coverage_partial", "similarity_equivalent")
# Covered share of a sentence's content words, by label, for the side that says more.
_LABEL_CREDIT = {"same": 1.0, "contradiction": 0.0, "different": 0.0}

_SMALL = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen".split())}
_SMALL.update({"first": 1, "twice": 2, "third": 3})
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
         "eighty": 80, "ninety": 90}
_SCALES = {"hundred": 100, "thousand": 1000, "million": 1_000_000}
_NEGATIONS = frozenset("not no never nobody nothing none neither nor without cannot n't "
                       "nowhere".split())


def load_thresholds(path: Path = THRESHOLDS_PATH) -> dict:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise TranscriptError(f"Cannot read thresholds {path}: {exc}") from exc
    missing = [key for key in THRESHOLD_KEYS if key not in data.get("thresholds", {})]
    if missing:
        raise TranscriptError(f"Thresholds file lacks {', '.join(missing)}.")
    return data


def numbers(text: str) -> frozenset[str]:
    """Numbers as values, so spoken words and Whisper's digits compare equal: "forty five" = 45,
    "two hundred" = 200, "eight thousand" = 8,000, and a clock time "nine fifteen" = 9.15 = 9:15
    (both read as the two numbers 9 and 15)."""
    tokens = re.findall(r"\d+(?:[.:,]\d+)*(?:st|nd|rd|th)?|[a-z]+", text.casefold())
    found: set[str] = set()
    total = current = None  # value of the number-word phrase being read
    last = ""  # "small", "tens" or "scale": what the previous number word was

    def flush():
        nonlocal total, current, last
        if current is not None or total is not None:
            found.add(str((total or 0) + (current or 0)))
        total = current = None
        last = ""

    for token in tokens:
        if token[0].isdigit():
            flush()
            token = re.sub(r"(st|nd|rd|th)$", "", token)
            if re.fullmatch(r"\d{1,2}[.:]\d{2}", token):  # clock time
                found.update(str(int(part)) for part in re.split(r"[.:]", token))
            else:
                found.add(token.replace(",", "").rstrip("0").rstrip(".") if "." in token
                          else token.replace(",", ""))
        elif token in _SCALES:
            current = (current or 1) * _SCALES[token]
            if _SCALES[token] >= 1000:
                total, current = (total or 0) + current, None
            last = "scale"
        elif token in _TENS:
            if last in ("small", "tens"):
                flush()
            current = (current or 0) + _TENS[token]
            last = "tens"
        elif token in _SMALL:
            if last == "small" or (last == "tens" and _SMALL[token] >= 10):
                flush()  # "nine fifteen": two numbers, not one
            elif last == "tens" and current is not None and current % 10:
                flush()
            current = (current or 0) + _SMALL[token]
            last = "small"
        elif token == "and" and last == "scale":
            continue  # "two hundred and five"
        else:
            flush()
    flush()
    return frozenset(found)


def negation_count(text: str) -> int:
    expanded = re.sub(r"n't\b", " n't", text.casefold().replace("’", "'"))
    return sum(1 for word in re.findall(r"[a-z']+", expanded) if word in _NEGATIONS)


def fact_flags(srt_text: str, audio_text: str) -> list[str]:
    flags = []
    srt_numbers, audio_numbers = numbers(srt_text), numbers(audio_text)
    # An extra number on the side that says more is omission, not contradiction: flag only when
    # neither side's numbers contain the other's (a changed value).
    if srt_numbers and audio_numbers and not (srt_numbers <= audio_numbers
                                              or audio_numbers <= srt_numbers):
        flags.append(f"number mismatch: {sorted(srt_numbers)} vs {sorted(audio_numbers)}")
    if negation_count(srt_text) % 2 != negation_count(audio_text) % 2:
        flags.append("negation on one side only")
    return flags


def measure(srt: list[Unit], audio: list[Unit], alignment: Alignment, nli: Nli) -> list[dict]:
    """Model measurements for every matched pair, in alignment order."""
    texts = [(" ".join(srt[i].text for i in m.srt), " ".join(audio[j].text for j in m.audio))
             for m in alignment.matches]
    forward = nli.predict(texts)  # SRT premise -> audio hypothesis
    backward = nli.predict([(b, a) for a, b in texts])
    pairs = []
    for match, (a, b), f, r in zip(alignment.matches, texts, forward, backward):
        pairs.append({
            "srt": list(match.srt), "audio": list(match.audio), "srtText": a, "audioText": b,
            "cosine": match.cosine,
            "entailSrtToAudio": round(float(f[ENTAILMENT]), 4),
            "entailAudioToSrt": round(float(r[ENTAILMENT]), 4),
            "contradiction": round(float(max(f[CONTRADICTION], r[CONTRADICTION])), 4),
            "factFlags": fact_flags(a, b),
            "asrUncertain": any(low_confidence(audio[j]) for j in match.audio),
        })
    return pairs


def label_pair(pair: dict, t: dict) -> tuple[str, list[str]]:
    forward, backward = pair["entailSrtToAudio"], pair["entailAudioToSrt"]
    both = min(forward, backward) >= t["entail"]
    reasons = list(pair["factFlags"])
    if pair["contradiction"] >= t["contradiction"]:
        reasons.append(f"NLI contradiction {pair['contradiction']:.2f}")
    if any(r.startswith("number") for r in reasons) or (reasons and not both):
        return "contradiction", reasons
    if pair["cosine"] >= t["cosine_same"] or (both and pair["cosine"] >= t["cosine"]):
        return "same", reasons
    if forward >= t["entail"]:
        return "partial", ["the subtitle says more than the audio", *reasons]
    if backward >= t["entail"]:
        return "partial", ["the audio says more than the subtitle", *reasons]
    if pair["cosine"] >= t["cosine"]:
        return "partial", ["related wording without entailment either way", *reasons]
    return "different", reasons


def _credit(label: str, reasons: list[str], side: str) -> float:
    """A partial pair fully covers the side that says less and half-covers the side that says more."""
    if label != "partial":
        return _LABEL_CREDIT[label]
    more = "subtitle" if "subtitle says more" in reasons[0] else (
        "audio" if "audio says more" in reasons[0] else "both")
    return 0.5 if more in (side, "both") else 1.0


def summarise(srt: list[Unit], audio: list[Unit], pairs: list[dict], thresholds: dict) -> dict:
    t = thresholds["thresholds"]
    covered = {"subtitle": 0.0, "audio": 0.0}
    labelled = []
    for pair in pairs:
        label, reasons = label_pair(pair, t)
        labelled.append({**pair, "label": label, "reasons": reasons})
        for side, units, indices in (("subtitle", srt, pair["srt"]), ("audio", audio, pair["audio"])):
            covered[side] += _credit(label, reasons, side) * sum(units[i].content_weight for i in indices)
    total = {"subtitle": sum(u.content_weight for u in srt), "audio": sum(u.content_weight for u in audio)}
    coverage = {side: round(covered[side] / total[side], 4) for side in total}
    weights = [sum(srt[i].content_weight for i in p["srt"]) for p in pairs]
    similarity = (sum(w * p["cosine"] for w, p in zip(weights, pairs)) / sum(weights)) if pairs else 0.0
    contradictions = sum(1 for p in labelled if p["label"] == "contradiction")
    lowest = min(coverage.values())
    if lowest >= t["coverage_equivalent"] and not contradictions \
            and similarity >= t["similarity_equivalent"]:
        decision = EQUIVALENT
    elif lowest >= t["coverage_partial"]:
        decision = PARTIAL
    else:
        decision = NOT_EQUIVALENT
    counts = {label: sum(1 for p in labelled if p["label"] == label)
              for label in ("same", "partial", "contradiction", "different")}
    return {"decision": decision,
            "coverage": coverage,
            "meanSimilarity": round(similarity, 4),
            "contradictions": contradictions,
            "labelCounts": counts,
            "pairs": labelled,
            "reason": _reason(decision, coverage, contradictions, similarity, t)}


def _reason(decision, coverage, contradictions, similarity, t) -> str:
    parts = [f"{coverage['subtitle']:.0%} of the subtitle's meaning is found in the audio and "
             f"{coverage['audio']:.0%} of the audio's in the subtitle"]
    if contradictions:
        parts.append(f"{contradictions} aligned sentence(s) contradict")
    if decision == EQUIVALENT:
        return "; ".join(parts) + f" (equivalence needs both ≥ {t['coverage_equivalent']:.0%})."
    if similarity < t["similarity_equivalent"] and min(coverage.values()) >= t["coverage_equivalent"]:
        parts.append(f"mean similarity {similarity:.2f} is below {t['similarity_equivalent']:.2f}")
    return "; ".join(parts) + "."
