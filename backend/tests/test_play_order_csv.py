"""CSV play-order plans: exact order, explicit pauses, no interpretation, missing recordings named.

The parser/chunker tests are pure. The API tests run against the local Signora library through the
real endpoints and are skipped wherever that library is not present (CI, fresh clones).
"""
import hashlib
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.services.play_order_csv import (
    MAX_SIGNS_PER_UNIT, build_play_order_units, parse_play_order, pause_ms, plan_hash, unit_rows,
)
from app.services.subtitle_service import SubtitleError

HEADER = "step,subtitle,start,end,item,gloss,filename,word,source_text\n"


def _csv(rows: list[tuple], header: str = HEADER) -> bytes:
    lines = [header]
    for step, (subtitle, item, gloss, *rest) in enumerate(rows, start=1):
        word = rest[0] if rest else ""
        lines.append(f'{step},{subtitle},"00:00:0{subtitle},000","00:00:0{subtitle},900",{item},{gloss},'
                     f'{gloss.lower() + "_01.fbx" if gloss else ""},{word},"Caption {subtitle}, with a comma."\n')
    return "".join(lines).encode()


SAMPLE = [
    (1, "sign", "HI"), (1, "sign", "EVERYBODY"), (2, "pause-word", ""),
    (2, "letter", "S", "SUBJECTIVE"), (2, "letter", "U", "SUBJECTIVE"), (2, "pause-phrase", ""),
    (3, "sign", "IN"),
]


# --- parsing ----------------------------------------------------------------------------------

def test_rows_are_read_in_step_order_with_every_field():
    steps = parse_play_order(b"\xef\xbb\xbf" + _csv(SAMPLE) + b"\n")
    assert [s.step for s in steps] == list(range(1, 8))
    assert [(s.item, s.gloss) for s in steps] == [(r[1], r[2]) for r in SAMPLE]
    assert steps[3].word == "SUBJECTIVE" and steps[3].filename == "s_01.fbx"
    assert steps[0].source_text == "Caption 1, with a comma."
    assert (steps[0].start_ms, steps[0].end_ms) == (1000, 1900)


def test_the_supplied_column_layout_without_filename_is_accepted():
    header = "step,subtitle,start,end,item,gloss,word,source_text,extra\n"
    payload = (header + '1,1,"00:00:01,000","00:00:02,000",sign,HI,,"Hi",x\n').encode()
    assert parse_play_order(payload)[0].filename == ""


@pytest.mark.parametrize("payload, message", [
    (_csv(SAMPLE).replace(b"\n2,1,", b"\n3,1,", 1), "out of order"),
    (_csv([(1, "wave", "HI")]), "unknown item type"),
    (_csv([(1, "sign", "")]), "requires a gloss"),
    (_csv([(1, "pause-word", "HI")]), "must not name a gloss"),
    (_csv([(1, "pause-word", "")]), "no sign or letter steps"),
    (HEADER.encode(), "no steps"),
    (b"step,gloss\n1,HI\n", "missing required play-order column"),
    (b"\xff\xfe" + _csv(SAMPLE), "UTF-8"),
    (_csv(SAMPLE).replace(b'"00:00:01,900"', b'"00:00:00,500"', 1), "end time is before start"),
    (_csv(SAMPLE).replace(b'"00:00:01,000"', b'"1 second"', 1), "Invalid subtitle timestamp"),
])
def test_invalid_play_orders_are_rejected_with_the_row(payload, message):
    with pytest.raises(SubtitleError, match=message):
        parse_play_order(payload)


def test_oversized_csv_is_rejected():
    with pytest.raises(SubtitleError, match="larger than 5 MB"):
        parse_play_order(b"x" * (5 * 1024 * 1024 + 1))


# --- units ------------------------------------------------------------------------------------

def test_sign_sequence_continues_across_subtitle_boundaries():
    steps = parse_play_order(_csv([(1, 'sign', 'HI'), (1, 'sign', 'EVERYBODY'),
                                   (2, 'sign', 'IN'), (2, 'sign', 'THIS')]))
    units = build_play_order_units(steps)
    assert len(units) == 1
    assert [row['gloss'] for row in units[0].cue_ids] == ['HI', 'EVERYBODY', 'IN', 'THIS']

def test_sign_and_letter_units_are_separate_even_without_pause():
    steps = parse_play_order(_csv([(1, 'sign', 'HI'), (1, 'letter', 'A', 'A'), (1, 'sign', 'BYE')]))
    units = build_play_order_units(steps)
    sign_units = [unit for unit in units if unit.cue_ids[0]['item'] in ('sign', 'letter')]
    assert [[row['item'] for row in unit.cue_ids] for unit in sign_units] == [['sign'], ['letter'], ['sign']]

def test_units_preserve_exact_order_and_isolate_every_pause():
    steps = parse_play_order(_csv(SAMPLE))
    units = build_play_order_units(steps)
    flattened = [row for unit in units for row in unit.cue_ids if row["step"] is not None]
    assert [row["step"] for row in flattened] == list(range(1, 8))
    assert [[row["gloss"] or row["item"] for row in unit.cue_ids] for unit in units] == [
        ["HI", "EVERYBODY"], ["pause-word"], ["S", "U"], ["pause-phrase"], ["IN"],
    ]
    assert [unit.ordinal for unit in units] == list(range(5))
    assert units[0].text == "Caption 1, with a comma."
    assert units[2].normalized_text == "S U"


def _holds(rows: list[tuple]) -> list[str]:
    """The sequence as compact tokens: glosses, `H` for a 0.5 s hold, `0` for a 0 ms pause row,
    `+H` for a hold the CSV did not contain."""
    tokens = []
    for unit in build_play_order_units(parse_play_order(_csv(rows))):
        row = unit.cue_ids[0]
        if row["item"] in {"sign", "letter"}:
            tokens.extend(r["gloss"] for r in unit.cue_ids)
        elif row.get("added"):
            assert pause_ms(unit.cue_ids) == 500 and row["step"] is None
            tokens.append("+H")
        else:
            tokens.append("H" if pause_ms(unit.cue_ids) == 500 else "0")
    return tokens


def test_pause_rows_next_to_a_fingerspelled_word_supply_its_holds():
    # pause-word before and pause-phrase after S U (SUBJECTIVE): both hold, nothing added.
    assert _holds(SAMPLE) == ["HI", "EVERYBODY", "H", "S", "U", "H", "IN"]


def test_a_missing_hold_after_a_word_is_added_once_like_noun_at_step_129():
    rows = [(1, "sign", "HAVE"), (1, "pause-word", ""), (1, "letter", "N", "NOUN"),
            (1, "letter", "O", "NOUN"), (1, "letter", "U", "NOUN"), (1, "letter", "N", "NOUN"),
            (2, "sign", "OKAY")]
    assert _holds(rows) == ["HAVE", "H", "N", "O", "U", "N", "+H", "OKAY"]


def test_missing_holds_before_and_after_are_added_including_at_the_ends():
    rows = [(1, "letter", "N", "NO"), (1, "letter", "O", "NO"), (1, "sign", "WE"),
            (1, "letter", "I", "IT"), (1, "letter", "T", "IT")]
    assert _holds(rows) == ["+H", "N", "O", "+H", "WE", "+H", "I", "T", "+H"]


def test_a_gap_shared_by_two_words_holds_once():
    adjacent = [(1, "letter", "B", "BE"), (1, "letter", "E", "BE"), (1, "letter", "I", "IT"),
                (1, "letter", "T", "IT")]
    assert _holds(adjacent) == ["+H", "B", "E", "+H", "I", "T", "+H"]
    with_pause = [(1, "letter", "B", "BE"), (1, "pause-word", ""), (1, "letter", "I", "IT")]
    assert _holds(with_pause) == ["+H", "B", "H", "I", "+H"]


def test_other_pause_rows_hold_nothing_and_a_block_of_pauses_holds_once():
    rows = [(1, "sign", "HI"), (1, "pause-word", ""), (1, "sign", "WE"), (1, "pause-phrase", ""),
            (1, "pause-word", ""), (1, "letter", "S", "S"), (1, "pause-word", ""),
            (1, "pause-phrase", ""), (1, "sign", "IN")]
    assert _holds(rows) == ["HI", "0", "WE", "H", "0", "S", "H", "0", "IN"]


def test_long_runs_are_split_without_losing_or_moving_a_step():
    rows = [(1, "letter", letter) for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
    units = [unit for unit in build_play_order_units(parse_play_order(_csv(rows)))
             if unit.cue_ids[0]["item"] == "letter"]
    assert [len(unit.cue_ids) for unit in units] == [MAX_SIGNS_PER_UNIT, MAX_SIGNS_PER_UNIT, 2]
    assert "".join(row["gloss"] for unit in units for row in unit.cue_ids) == "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def test_csv_units_are_distinguishable_from_caption_units():
    units = build_play_order_units(parse_play_order(_csv(SAMPLE)))
    assert unit_rows(units[0].cue_ids) == units[0].cue_ids
    assert unit_rows(["1", "2"]) is None
    assert unit_rows([]) is None
    payload = _csv(SAMPLE)
    assert plan_hash(payload) != hashlib.sha256(payload).hexdigest()


# --- against the local library ----------------------------------------------------------------

def _library_glosses() -> set[str]:
    from app.core.db import SessionLocal
    from app.models import Gloss, SignClip
    from app.services.compose_service import landmark_path
    try:
        with SessionLocal() as session:
            clips = session.scalars(select(SignClip).join(Gloss).where(SignClip.is_canonical.is_(True))).all()
            return {clip.gloss.name for clip in clips if landmark_path(clip).exists()}
    except Exception:  # no database at all
        return set()


LIBRARY = _library_glosses()
NEEDED = {"HI", "EVERYBODY", "S", "U", "IN"}
needs_library = pytest.mark.skipif(not NEEDED <= LIBRARY, reason="local sign library not present")


@pytest.fixture(scope="module")
def client():
    from app.main import app
    with TestClient(app) as test_client:
        yield test_client


def _post(client, payload: bytes, name: str = "lesson.play-order.csv") -> dict:
    response = client.post("/api/v1/video-plans", data={"youtube_url": "https://youtu.be/abcdefghijk"},
                           files={"subtitle": (name, payload, "text/csv")})
    assert response.status_code == 202, response.text
    return response.json()


def _wait(client, plan_id: str, timeout: float = 240.0) -> dict:
    deadline = time.time() + timeout
    while True:
        plan = client.get(f"/api/v1/video-plans/{plan_id}").json()
        if plan["status"] in {"ready", "failed"} or time.time() > deadline:
            return plan
        time.sleep(0.25)


@needs_library
def test_csv_plan_signs_exactly_the_given_order(client):
    plan = _post(client, _csv(SAMPLE + [(4, "sign", "HI")]))
    try:
        assert plan["kind"] == "csv-play-order"
        plan = _wait(client, plan["id"])
        assert plan["status"] == "ready", plan.get("error")
        units = plan["units"]
        assert [u["csv"]["kind"] for u in units] == ["signs", "pause", "signs", "pause", "signs", "signs"]
        assert [u["glosses"] for u in units] == [["HI", "EVERYBODY"], [], ["S", "U"], [], ["IN"], ["HI"]]
        assert [step for u in units for step in u["sourceCueIds"]] == list(range(1, 9))
        assert [u["csv"]["pauseMs"] for u in units if u["csv"]["kind"] == "pause"] == [500, 500]
        assert all(not u["motionAvailable"] for u in units if u["csv"]["kind"] == "pause")
        assert all(u["motionAvailable"] and u["status"] == "csv-order" for u in units if u["csv"]["kind"] == "signs")
        assert units[2]["fingerspelledWords"] == ["SUBJECTIVE"]

        first = client.get(units[0]["motionUrl"]).json()
        second = client.get(units[2]["motionUrl"]).json()
        assert [s["gloss"] for s in first["segments"] if s["kind"] == "sign"] == ["HI", "EVERYBODY"]
        assert first["segments"][0]["kind"] == "sign", "the first chunk has nothing to lead in from"
        # Later chunks open with a bounded transition from the previous chunk's final pose.
        assert second["segments"][0]["kind"] == "transition"
        assert second["segments"][0]["mode"] == "csv-lead-in"
        assert [s["gloss"] for s in second["segments"] if s["kind"] == "sign"] == ["S", "U"]
        end_of_first = first["rightHand"][-1][0]
        lead = second["rightHand"][0][0]
        start_of_sign = second["rightHand"][second["segments"][1]["startFrame"]][0]
        for axis in range(3):
            low, high = sorted((end_of_first[axis], start_of_sign[axis]))
            assert low - 1e-3 <= lead[axis] <= high + 1e-3
    finally:
        client.delete(f"/api/v1/video-plans/{plan['id']}")


@needs_library
def test_missing_recordings_block_the_plan_and_name_every_step(client):
    payload = _csv([(1, "sign", "HI"), (1, "sign", "ZZQ_NOT_A_SIGN"), (2, "pause-word", ""),
                    (2, "sign", "QQZ_ALSO_MISSING")])
    plan = _post(client, payload)
    try:
        plan = _wait(client, plan["id"], timeout=30)
        assert plan["status"] == "failed"
        assert "step 2 ZZQ_NOT_A_SIGN" in plan["error"] and "step 4 QQZ_ALSO_MISSING" in plan["error"]
        assert not any(u["motionAvailable"] for u in plan["units"]), "nothing is composed or played"
        missing = [issue for u in plan["units"] for issue in u["issues"] if issue["code"] == "csv-missing-recording"]
        assert [issue["steps"] for issue in missing] == [[2], [4]]
        assert plan["units"][0]["status"] == "unsupported"
    finally:
        client.delete(f"/api/v1/video-plans/{plan['id']}")


@needs_library
def test_csv_text_is_never_interpreted(client):
    # "everybody" and "S" written as caption text would go through the caption policy; as CSV
    # glosses they are only looked up. A lowercase gloss resolves only by exact case-folded name.
    payload = _csv([(1, "sign", "everybody"), (1, "letter", "s")])
    plan = _wait(client, _post(client, payload)["id"])
    try:
        assert plan["status"] == "ready", plan.get("error")
        assert [g for u in plan["units"] for g in u["glosses"]] == ["everybody", "s"]
        assert plan["units"][0]["issues"][0]["code"] == "csv-play-order"
    finally:
        client.delete(f"/api/v1/video-plans/{plan['id']}")


@needs_library
def test_subtitle_plans_are_unchanged(client):
    srt = b"1\n00:00:01,000 --> 00:00:02,000\nHi everybody.\n"
    response = client.post("/api/v1/video-plans", data={"youtube_url": "https://youtu.be/abcdefghijk"},
                           files={"subtitle": ("captions.srt", srt, "application/x-subrip")})
    assert response.status_code == 202
    plan = _wait(client, response.json()["id"])
    try:
        assert plan["kind"] == "captions"
        assert "csv" not in plan["units"][0]
        assert all(isinstance(cue, str) for cue in plan["units"][0]["sourceCueIds"])
        assert plan["status"] == "ready"
    finally:
        client.delete(f"/api/v1/video-plans/{plan['id']}")


def test_invalid_csv_upload_is_a_422(client):
    response = client.post("/api/v1/video-plans", data={"youtube_url": "https://youtu.be/abcdefghijk"},
                           files={"subtitle": ("bad.csv", b"step,gloss\n1,HI\n", "text/csv")})
    assert response.status_code == 422
    assert "missing required play-order column" in response.json()["detail"]
