"""Explicitly ordered sign sequences supplied as a CSV ("play order") instead of subtitles.

A play-order CSV is a reviewer's exact signing script: every row is one step, and its order is
the order the avatar signs in. Unlike an SRT/VTT caption file, its text is never interpreted -
there is no function-word policy, phrase matching, plural rule or fingerspelling decision. A
`sign` or `letter` row names the gloss whose canonical recording is played.

Holds: every complete fingerspelled word (a run of consecutive `letter` rows sharing one `word`)
gets exactly one 0.5 s avatar hold immediately before it and one immediately after it.
  - A pause row (`pause-word` or `pause-phrase`) directly next to the word supplies that hold. A
    block of consecutive pause rows counts as one gap, and a gap shared by two fingerspelled words
    holds once, so a hold is never doubled.
  - Where the CSV has no pause row there (e.g. NOUN at step 129, STUDENTS at step 214, each
    followed directly by a sign), one hold is added. It is marked as added and has no step number.
  - Every other pause row is kept as an explicit step (so numbering and order stay complete and
    visible) but holds for 0 ms.

Columns (header required, extra columns ignored):
    step, subtitle, start, end, item, gloss, word, source_text   (required)
    filename                                                     (optional cross-check)

The sequence is split into bounded plan units rather than composed as one motion. Each pause row
becomes its own unit with no motion (the extension holds the avatar for its `pauseMs` of
wall-clock time, so a chosen signing speed never shortens a pause), and runs of signs are split at pauses,
when the motion type changes and after MAX_SIGNS_PER_UNIT signs. That keeps every composed payload small
(a whole lesson in one track is ~60k frames, hundreds of MB of JSON) and lets playback start as
soon as the first chunk is composed.
"""
from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass

from app.services.subtitle_service import MAX_SUBTITLE_BYTES, SubtitleError, TranslationUnit, _time_ms

SIGN_ITEMS = frozenset({"sign", "letter"})
PAUSE_ITEMS = frozenset({"pause-word", "pause-phrase"})
# The one hold placed before and after each complete fingerspelled word.
FINGERSPELL_HOLD_MS = 500
# A hold the CSV did not contain, added at a fingerspelled word's boundary.
ADDED_HOLD = "fingerspell-hold"
MAX_SIGNS_PER_UNIT = 12
REQUIRED_COLUMNS = ("step", "subtitle", "start", "end", "item", "gloss", "word", "source_text")
# Hashed together with the file bytes, so a CSV can never be mistaken for a caption plan (or for a
# plan built by an earlier CSV layout) that happens to share its bytes.
PLAN_FORMAT = b"signora-csv-play-order/6\n"
PLAN_KIND = "csv-play-order"


@dataclass(frozen=True)
class PlayOrderStep:
    step: int
    subtitle: str
    start_ms: int
    end_ms: int
    item: str
    gloss: str
    word: str
    source_text: str
    filename: str = ""

    @property
    def is_pause(self) -> bool:
        return self.item in PAUSE_ITEMS

    def as_row(self) -> dict:
        """The JSON form stored on a plan unit (in `source_cue_ids`)."""
        return {"step": self.step, "item": self.item, "gloss": self.gloss,
                "word": self.word, "filename": self.filename}


def is_play_order_filename(filename: str | None) -> bool:
    return (filename or "").lower().endswith(".csv")


def plan_hash(payload: bytes) -> str:
    return hashlib.sha256(PLAN_FORMAT + payload).hexdigest()


def parse_play_order(payload: bytes) -> list[PlayOrderStep]:
    """Parse and validate a play-order CSV, returning its rows in `step` order.

    Steps must be 1, 2, 3, ... in file order: a gap or a shuffled row is rejected rather than
    silently re-sorted, because the order is the whole point of the file.
    """
    if len(payload) > MAX_SUBTITLE_BYTES:
        raise SubtitleError("CSV file is larger than 5 MB.")
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SubtitleError("CSV file must use UTF-8 encoding.") from exc
    reader = csv.DictReader(io.StringIO(text, newline=""))
    fields = [name.strip() for name in reader.fieldnames or []]
    missing = [name for name in REQUIRED_COLUMNS if name not in fields]
    if missing:
        raise SubtitleError("CSV is missing required play-order column(s): " + ", ".join(missing) + ".")
    reader.fieldnames = fields

    result: list[PlayOrderStep] = []
    for row in reader:
        if not any((value or "").strip() for value in row.values() if isinstance(value, str)):
            continue  # a blank line
        try:
            number = int((row["step"] or "").strip())
            if number != len(result) + 1:
                raise ValueError(f"step {number} is out of order; expected step {len(result) + 1}")
            start, end = _time_ms(row["start"] or ""), _time_ms(row["end"] or "")
            if end < start:
                raise ValueError("end time is before start time")
            kind = (row["item"] or "").strip()
            gloss = (row["gloss"] or "").strip()
            if kind not in SIGN_ITEMS | PAUSE_ITEMS:
                raise ValueError(f"unknown item type {kind!r}")
            if kind in SIGN_ITEMS and not gloss:
                raise ValueError(f"a {kind} step requires a gloss")
            if kind in PAUSE_ITEMS and gloss:
                raise ValueError(f"a {kind} step must not name a gloss ({gloss!r})")
            result.append(PlayOrderStep(
                number, (row["subtitle"] or "").strip(), start, end, kind, gloss,
                (row["word"] or "").strip(), row["source_text"] or "",
                (row.get("filename") or "").strip(),
            ))
        except (ValueError, TypeError, AttributeError) as exc:
            raise SubtitleError(f"Invalid CSV row {reader.line_num}: {exc}") from exc
    if not result:
        raise SubtitleError("CSV contains no steps.")
    if not any(step.item in SIGN_ITEMS for step in result):
        raise SubtitleError("CSV contains no sign or letter steps.")
    return result


def fingerspelled_runs(steps: list[PlayOrderStep]) -> list[tuple[int, int]]:
    """(first, last) indices of each complete fingerspelled word: consecutive `letter` rows that
    share one `word` (or consecutive letters with no word given)."""
    runs: list[tuple[int, int]] = []
    index = 0
    while index < len(steps):
        if steps[index].item != "letter":
            index += 1
            continue
        last = index
        while (last + 1 < len(steps) and steps[last + 1].item == "letter"
               and steps[last + 1].word == steps[index].word):
            last += 1
        runs.append((index, last))
        index = last + 1
    return runs


def plan_holds(steps: list[PlayOrderStep]) -> tuple[dict[int, str], dict[int, str]]:
    """Where the fingerspelling holds go.

    Returns (holding, added): `holding` maps the index of each pause row that supplies a hold to
    what it is for; `added` maps a step index to the hold inserted immediately before that step
    (`len(steps)` means after the last step). Each gap between a word and its neighbour holds once.
    """
    holding: dict[int, list[str]] = {}
    added: dict[int, list[str]] = {}

    def block_start(index: int) -> int:
        while index > 0 and steps[index - 1].is_pause:
            index -= 1
        return index

    for first, last in fingerspelled_runs(steps):
        word = steps[first].word or "".join(step.gloss for step in steps[first:last + 1])
        if first > 0 and steps[first - 1].is_pause:
            holding.setdefault(block_start(first - 1), []).append(f"before {word}")
        else:
            added.setdefault(first, []).append(f"before {word}")
        if last + 1 < len(steps) and steps[last + 1].is_pause:
            holding.setdefault(last + 1, []).append(f"after {word}")
        else:
            added.setdefault(last + 1, []).append(f"after {word}")
    join = lambda reasons: " and ".join(dict.fromkeys(reasons))  # noqa: E731
    return ({index: join(r) for index, r in holding.items()},
            {index: join(r) for index, r in added.items()})


def build_play_order_units(steps: list[PlayOrderStep],
                           max_signs: int = MAX_SIGNS_PER_UNIT) -> list[TranslationUnit]:
    """Split ordered steps into plan units without reordering or dropping any step.

    Concatenating every unit's CSV rows in ordinal order reproduces `steps` exactly; the only
    additions are the fingerspelling holds described in the module docstring, each its own unit.
    """
    if max_signs < 1:
        raise ValueError("max_signs must be at least 1")
    holding, added = plan_holds(steps)
    units: list[TranslationUnit] = []
    run: list[PlayOrderStep] = []

    def emit_signs(rows: list[PlayOrderStep]) -> None:
        units.append(TranslationUnit(
            len(units), min(step.start_ms for step in rows), max(step.end_ms for step in rows),
            " ".join(dict.fromkeys(step.source_text.strip() for step in rows if step.source_text.strip()))
            or " ".join(step.gloss for step in rows),
            " ".join(step.gloss for step in rows), [step.as_row() for step in rows],
        ))

    def emit_pause(index: int) -> None:
        step = steps[index]
        reason = holding.get(index)
        row = {**step.as_row(), "hold_ms": FINGERSPELL_HOLD_MS if reason else 0}
        text = (f"Hold 0.5 s {reason} fingerspelling ({step.item}, step {step.step})" if reason
                else f"No hold ({step.item}, step {step.step})")
        units.append(TranslationUnit(len(units), step.start_ms, step.end_ms, text, "", [row]))

    def emit_added(index: int) -> None:
        near = steps[min(index, len(steps) - 1)]
        where = f"before step {steps[index].step}" if index < len(steps) else f"after step {steps[-1].step}"
        row = {"step": None, "item": ADDED_HOLD, "gloss": "", "word": "", "filename": "",
               "hold_ms": FINGERSPELL_HOLD_MS, "added": True}
        units.append(TranslationUnit(
            len(units), near.start_ms, near.start_ms,
            f"Hold 0.5 s {added[index]} fingerspelling (added {where}; no pause row in the CSV)",
            "", [row]))

    def flush() -> None:
        nonlocal run
        if run:
            emit_signs(run)
            run = []

    for index, step in enumerate(steps):
        if index in added:
            flush()
            emit_added(index)
        if step.is_pause:
            flush()
            emit_pause(index)
            continue
        if run and (len(run) >= max_signs or step.item != run[-1].item):
            flush()
        run.append(step)
    flush()
    if len(steps) in added:
        emit_added(len(steps))
    return units


def unit_rows(source_cue_ids) -> list[dict] | None:
    """The CSV rows a plan unit was built from, or None for an ordinary caption unit."""
    if (isinstance(source_cue_ids, list) and source_cue_ids
            and all(isinstance(row, dict) and "step" in row and "item" in row for row in source_cue_ids)):
        return source_cue_ids
    return None


def pause_ms(rows: list[dict]) -> int:
    return sum(int(row.get("hold_ms", 0)) for row in rows)
