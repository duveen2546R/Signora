import json

from app.services.ingest_service import gloss_and_take_from_filename
from tools.import_sign_library import ROOT, build_plan


def test_plan_names_one_take_per_sign_and_only_reuses_reviewed_times():
    plan = {row["gloss"]: row for row in build_plan()}
    assert len(plan) == 434
    assert plan["HELLO"]["source"] == "trainer/Hello_mixamo.fbx"
    assert plan["ANOTHER"]["source"].startswith("New_Interpreter_Signs/")
    timed = [row for row in plan.values() if row["start"] is not None]
    assert len(timed) == 27
    assert all(row["start"] < row["end"] for row in timed)


def test_import_names_round_trip_to_their_gloss():
    for row in build_plan():
        assert gloss_and_take_from_filename(f"{row['gloss'].lower()}_01") == (row["gloss"], 1)


def test_every_authored_timestamp_has_a_recording_to_apply_to():
    signs = json.loads((ROOT / "backend/data/sign_phases.json").read_text(encoding="utf-8"))["signs"]
    planned = {row["gloss"] for row in build_plan()}
    assert {sign["gloss"] for sign in signs} <= planned
    assert all(0 <= sign["signStartSeconds"] < sign["signEndSeconds"] <= sign["durationSeconds"] for sign in signs)
