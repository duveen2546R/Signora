"""Calibrate the transcript-equivalence thresholds on labelled, spoken perturbations.

Each passage in ``resources/transcript_equivalence/passages.json`` has an original and a
paraphrase. The audio side is spoken with macOS ``say`` and transcribed by the real ASR, so the
thresholds absorb transcription noise; the subtitle side is the text written as an SRT. Variants
(per passage, label in brackets):

  original / paraphrase / spoken paraphrase vs. the other wording        [EQUIVALENT]
  a third of the sentences dropped; unrelated sentences added;
  one negation flipped; one number changed; audio missing the last third [PARTIAL]
  one sentence left; a different passage                                 [NOT EQUIVALENT]

Models run once per variant; the grid search only re-decides. Passages are split by passage into
a dev set (thresholds chosen there by macro-F1) and a held-out test set (reported, never tuned on).

  ../.venv/bin/python tools/calibrate_transcript_equivalence.py [--write] [--report PATH]
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import random
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.services.transcript_equivalence import (  # noqa: E402
    DECISIONS, EQUIVALENT, NOT_EQUIVALENT, PARTIAL, asr, models,
)
from app.services.transcript_equivalence.align import align  # noqa: E402
from app.services.transcript_equivalence.score import (  # noqa: E402
    THRESHOLDS_PATH, load_thresholds, measure, summarise,
)
from app.services.transcript_equivalence.segment import split_sentences, srt_units  # noqa: E402

PASSAGES = Path(__file__).resolve().parents[1] / "resources" / "transcript_equivalence" / "passages.json"
DEV_FRACTION = 0.6
GRID = {
    "entail": [0.3, 0.5, 0.7],
    "cosine": [0.5, 0.6, 0.7],
    "cosine_same": [0.88, 0.92, 0.96],
    "contradiction": [0.5, 0.7, 0.9],
    "coverage_equivalent": [0.75, 0.8, 0.85, 0.9],
    "coverage_partial": [0.3, 0.4, 0.5, 0.6],
    "similarity_equivalent": [0.6, 0.7, 0.8],
}
_NUMBER_SWAP = {"one": "four", "two": "five", "three": "seven", "four": "nine", "five": "eight",
                "six": "ten", "eight": "three", "nine": "six", "eleven": "sixteen",
                "twelve": "twenty", "fifteen": "fifty", "twenty": "twelve", "thirty": "sixty",
                "forty": "ninety", "hundred": "thousand", "thousand": "hundred"}
_AUX = re.compile(r"\b(is|are|was|were|can|will|should|must|has|have|may)\b(?! not)")


def flip_negation(sentence: str) -> str | None:
    if re.search(r"\b(not|n't)\b", sentence):
        return re.sub(r"\s*\bnot\b", "", sentence, count=1)
    if _AUX.search(sentence):
        return _AUX.sub(r"\1 not", sentence, count=1)
    return None


def swap_number(sentence: str) -> str | None:
    for word, replacement in _NUMBER_SWAP.items():
        if re.search(rf"\b{word}\b", sentence, re.IGNORECASE):
            return re.sub(rf"\b{word}\b", replacement, sentence, count=1, flags=re.IGNORECASE)
    return None


def _edit_one(sentences: list[str], edit, rng: random.Random) -> str | None:
    order = list(range(len(sentences)))
    rng.shuffle(order)
    for index in order:
        changed = edit(sentences[index])
        if changed and changed != sentences[index]:
            return " ".join([*sentences[:index], changed, *sentences[index + 1:]])
    return None


def variants(passage: dict, other: dict, rng: random.Random) -> list[dict]:
    original, paraphrase = split_sentences(passage["original"]), split_sentences(passage["paraphrase"])
    third = max(1, round(len(original) / 3))
    dropped = sorted(rng.sample(range(len(original)), third))
    rows = [
        ("original", passage["original"], "original", EQUIVALENT),
        ("paraphrase_subtitle", passage["paraphrase"], "original", EQUIVALENT),
        ("paraphrase_audio", passage["original"], "paraphrase", EQUIVALENT),
        ("drop_third", " ".join(s for i, s in enumerate(original) if i not in dropped), "paraphrase", PARTIAL),
        ("added_unrelated", " ".join([*original, *split_sentences(other["original"])[:third]]), "original", PARTIAL),
        ("negation_flip", _edit_one(paraphrase, flip_negation, rng), "original", PARTIAL),
        ("number_swap", _edit_one(paraphrase, swap_number, rng), "original", PARTIAL),
        ("audio_missing_third", passage["original"], "short", PARTIAL),
        ("one_sentence", original[rng.randrange(len(original))], "paraphrase", NOT_EQUIVALENT),
        ("different_passage", other["original"], "original", NOT_EQUIVALENT),
    ]
    return [{"passage": passage["id"], "variant": name, "subtitle": text, "audio": audio, "label": label}
            for name, text, audio, label in rows if text]


def write_srt(text: str, path: Path, words_per_cue: int = 8):
    words, lines = text.split(), []
    for cue, offset in enumerate(range(0, len(words), words_per_cue)):
        start, end = cue * 3000, cue * 3000 + 2900
        stamp = lambda ms: f"00:{ms // 60000:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"  # noqa: E731
        lines += [str(cue + 1), f"{stamp(start)} --> {stamp(end)}",
                  " ".join(words[offset:offset + words_per_cue]), ""]
    path.write_text("\n".join(lines))


def speak(text: str, path: Path, voice: str | None):
    if not path.is_file():
        command = ["say", "-o", str(path), "-r", "185"] + (["-v", voice] if voice else [])
        subprocess.run([*command, text], check=True)


def collect(work: Path, voice: str | None) -> list[dict]:
    corpus = json.loads(PASSAGES.read_text())["passages"]
    thresholds = load_thresholds()
    embed, nli = models.embedder(), models.nli()
    rng = random.Random(20261203)
    docs = []
    for index, passage in enumerate(corpus):
        other = corpus[(index + 1) % len(corpus)]
        paraphrase = split_sentences(passage["paraphrase"])
        audio_texts = {"original": passage["original"], "paraphrase": passage["paraphrase"],
                       "short": " ".join(paraphrase[:len(paraphrase) - max(1, round(len(paraphrase) / 3))])}
        transcripts = {}
        for key, text in audio_texts.items():
            path = work / f"{passage['id']}-{key}.aiff"
            speak(text, path, voice)
            transcripts[key] = asr.transcript_units(asr.transcribe(path))
        for row in variants(passage, other, rng):
            srt_path = work / f"{passage['id']}-{row['variant']}.srt"
            write_srt(row["subtitle"], srt_path)
            srt = srt_units(srt_path.name, srt_path.read_bytes())
            audio = transcripts[row["audio"]]
            alignment = align(srt, audio, embed, gap=thresholds["thresholds"]["gap"])
            docs.append({**row, "srt_units": srt, "audio_units": audio,
                         "pairs": measure(srt, audio, alignment, nli)})
        print(f"  {passage['id']}: {len(docs)} variants so far", flush=True)
    return docs


def macro_f1(truth: list[str], predicted: list[str]) -> float:
    scores = []
    for label in DECISIONS:
        tp = sum(t == p == label for t, p in zip(truth, predicted))
        fp = sum(p == label != t for t, p in zip(truth, predicted))
        fn = sum(t == label != p for t, p in zip(truth, predicted))
        scores.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return sum(scores) / len(scores)


def decide(docs, thresholds) -> list[str]:
    return [summarise(d["srt_units"], d["audio_units"], d["pairs"], thresholds)["decision"] for d in docs]


def search(dev: list[dict], base: dict) -> tuple[dict, float]:
    truth = [d["label"] for d in dev]
    defaults = base["thresholds"]
    best, best_key = None, None
    for values in itertools.product(*GRID.values()):
        t = {**defaults, **dict(zip(GRID, values))}
        if t["coverage_partial"] >= t["coverage_equivalent"] or t["cosine"] >= t["cosine_same"]:
            continue
        f1 = macro_f1(truth, decide(dev, {"thresholds": t}))
        # Ties go to the setting nearest the defaults, so the choice does not drift on noise.
        distance = sum(abs(t[k] - defaults[k]) for k in GRID)
        key = (round(f1, 6), -distance)
        if best_key is None or key > best_key:
            best, best_key = t, key
    return best, best_key[0]


def confusion(docs, predicted) -> dict:
    return {t: {p: sum(d["label"] == t and q == p for d, q in zip(docs, predicted)) for p in DECISIONS}
            for t in DECISIONS}


def per_class(docs, predicted) -> dict:
    out = {}
    for label in DECISIONS:
        tp = sum(d["label"] == q == label for d, q in zip(docs, predicted))
        out[label] = {"precision": tp / max(1, sum(q == label for q in predicted)),
                      "recall": tp / max(1, sum(d["label"] == label for d in docs))}
    return out


def markdown_report(dev, test, chosen, dev_f1, test_pred, metadata) -> str:
    matrix = confusion(test, test_pred)
    classes = per_class(test, test_pred)
    lines = [
        "# Transcript semantic equivalence: calibration", "",
        f"Calibrated {metadata['date']} on {len(dev) + len(test)} labelled variants of "
        f"{metadata['passages']} passages, spoken with macOS `say` and transcribed by "
        f"`{metadata['models']['asr']}`. Embedding `{metadata['models']['embedding']}`, NLI "
        f"`{metadata['models']['nli']}`. Split by passage: dev {metadata['dev_passages']}, held-out "
        f"test {metadata['test_passages']}.", "",
        "## Chosen thresholds (dev macro-F1 "
        f"{dev_f1:.3f})", "", "| Threshold | Value |", "|---|---|",
        *[f"| {k} | {v} |" for k, v in chosen.items()], "",
        f"## Held-out test (macro-F1 {metadata['test_macro_f1']:.3f})", "",
        "| True \\ predicted | " + " | ".join(DECISIONS) + " |", "|---" * (len(DECISIONS) + 1) + "|",
        *[f"| {t} | " + " | ".join(str(matrix[t][p]) for p in DECISIONS) + " |" for t in DECISIONS], "",
        "| Class | Precision | Recall |", "|---|---|---|",
        *[f"| {k} | {v['precision']:.2f} | {v['recall']:.2f} |" for k, v in classes.items()], "",
        "## Test errors", "",
        *([f"- {d['passage']} / {d['variant']}: expected {d['label']}, got {q}"
           for d, q in zip(test, test_pred) if d["label"] != q] or ["- none"]), "",
        "## Limits", "",
        "- Synthetic TTS speech is cleaner than real recordings; real audio will lower coverage "
        "through ASR errors, so re-calibrate with real pairs when they exist.",
        "- Perturbations are rule-based (one edit per variant); the corpus is small "
        f"({len(dev) + len(test)} variants), so the test estimates are coarse.",
        "- A pass means these two transcripts agree in meaning as judged by these models — not "
        "that either transcript is correct.", "",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path, default=settings.transcript_dir / "calibration")
    parser.add_argument("--voice", default=None, help="macOS say voice (default: system voice)")
    parser.add_argument("--write", action="store_true", help="write thresholds.json")
    parser.add_argument("--report", type=Path,
                        default=settings.repo_root / "reports" / "Transcript semantic equivalence.md")
    args = parser.parse_args(argv)
    if not shutil.which("say"):
        print("Calibration speaks the passages with macOS `say`.", file=sys.stderr)
        return 2
    args.work.mkdir(parents=True, exist_ok=True)
    docs = collect(args.work, args.voice)
    ids = sorted({d["passage"] for d in docs})
    dev_ids = set(ids[:round(len(ids) * DEV_FRACTION)])
    dev = [d for d in docs if d["passage"] in dev_ids]
    test = [d for d in docs if d["passage"] not in dev_ids]
    base = load_thresholds()
    chosen, dev_f1 = search(dev, base)
    test_pred = decide(test, {"thresholds": chosen})
    test_f1 = macro_f1([d["label"] for d in test], test_pred)
    metadata = {
        "date": date.today().isoformat(), "passages": len(ids),
        "passagesSha256": hashlib.sha256(PASSAGES.read_bytes()).hexdigest()[:16],
        "dev_passages": sorted(dev_ids), "test_passages": sorted(set(ids) - dev_ids),
        "variants": len(docs), "dev_macro_f1": round(dev_f1, 4), "test_macro_f1": round(test_f1, 4),
        "models": {"asr": settings.transcript_asr_model, "embedding": settings.transcript_embed_model,
                   "nli": settings.transcript_nli_model},
    }
    print(json.dumps({"thresholds": chosen, **metadata}, indent=2))
    for d, q in zip(test, test_pred):
        if d["label"] != q:
            print(f"  test miss: {d['passage']}/{d['variant']} expected {d['label']} got {q}")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(markdown_report(dev, test, chosen, dev_f1, test_pred, metadata))
    raw = [{k: v for k, v in d.items() if k not in ("srt_units", "audio_units")} for d in docs]
    (args.work / "calibration_pairs.json").write_text(json.dumps(raw, indent=1))
    if args.write:
        THRESHOLDS_PATH.write_text(json.dumps({"thresholds": chosen, "calibration": metadata}, indent=2) + "\n")
        print(f"wrote {THRESHOLDS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
