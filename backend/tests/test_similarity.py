"""Agreement score: anchored at the margin and never contradicting the RMS decision."""

import numpy as np
import pytest

from app.validation.equivalence_single_take import EQUIVALENT, INCONCLUSIVE, NOT_EQUIVALENT, load_margins
from app.validation.similarity import headline_text, score, score_item, similarity_section, within_margin


def test_score_is_100_at_zero_50_at_the_margin_and_decreasing():
    assert score(0.0, 15.0) == pytest.approx(100.0)
    assert score(15.0, 15.0) == pytest.approx(50.0)
    assert score(30.0, 15.0) == pytest.approx(100.0 / 16)
    values = [score(e, 15.0) for e in np.linspace(0, 60, 200)]
    assert all(a > b for a, b in zip(values, values[1:]))


def test_score_range_agrees_with_the_rms_decision_rule():
    """S(upper) > 50 <=> EQUIVALENT and S(lower) < 50 <=> NOT EQUIVALENT (conditional_tost's rule)."""
    rng = np.random.default_rng(0)
    for _ in range(2000):
        margin = float(rng.uniform(5, 30))
        lower, centre, upper = np.sort(rng.uniform(0, 2.5 * margin, 3))
        rule = EQUIVALENT if upper < margin else NOT_EQUIVALENT if lower > margin else INCONCLUSIVE
        item = score_item(float(centre), [float(lower), float(upper)], margin, decision=rule)
        low_score, high_score = item["range"]
        assert low_score <= item["score"] <= high_score
        assert (low_score > 50) == (rule == EQUIVALENT)
        assert (high_score < 50) == (rule == NOT_EQUIVALENT)
        assert item["implied_decision"] == rule and "note" not in item


def test_unusable_items_get_no_score_and_overridden_decisions_a_note():
    assert score_item(None, None, 15.0)["score"] is None
    failed = score_item(3.0, [1.0, 4.0], 15.0, failed=0.1)
    assert failed["score"] is None and "Monte Carlo" in failed["reason"]
    noisy = score_item(3.0, [1.0, 4.0], 20.0, reason="noise-dominated")
    assert noisy["score"] is None and noisy["reason"] == "noise-dominated"
    # The replicate check can turn a passing interval INCONCLUSIVE: keep the score, flag the decision.
    overridden = score_item(3.0, [1.0, 4.0], 15.0, decision=INCONCLUSIVE)
    assert overridden["score"] > 90 and overridden["implied_decision"] == EQUIVALENT and "precedence" in overridden["note"]


def _angle(rms, ci, decision=EQUIVALENT):
    return {"rms_deg": rms, "rms_ci_deg": ci, "margin_deg": 15.0, "decision": decision, "failed_draw_fraction": 0.0}


def test_section_groups_weakest_item_and_older_reports():
    report = {"angles": {
        "left_elbow_flexion": _angle(3.4, [0.0, 4.3]),
        "right_elbow_flexion": _angle(27.6, [25.5, 30.3], NOT_EQUIVALENT),
        "right_shoulder_abduction": _angle(8.7, [1.1, 11.3]),
    }}
    section = similarity_section(report)  # an older report: no timing, no HaMeR
    arms = section["groups"]["arms_trunk"]
    assert arms["status"] == "unavailable" and (arms["scored"], arms["total"]) == (3, 9)
    assert arms["score"] is None and headline_text(section) is None
    assert arms["items"]["right_elbow_flexion"]["score"] == pytest.approx(9.6, abs=0.1)
    assert arms["items"]["right_shoulder_abduction"]["range"][0] == pytest.approx(67.5, abs=0.1)
    for name in load_margins():
        report["angles"].setdefault(name, _angle(2.0, [1.0, 3.0]))
    section = similarity_section(report)
    arms = section["groups"]["arms_trunk"]
    assert arms["status"] == "ok" and arms["scored"] == arms["total"] == 9
    assert arms["range"][0] <= arms["score"] <= arms["range"][1]
    assert section["groups"]["timing"]["status"] == "unavailable"
    assert section["groups"]["handshape"]["status"] == "unavailable"
    assert headline_text(section).startswith("Arms & trunk agreement") and "right elbow flexion 10%" in headline_text(section)

    report["elastic"] = {"status": "ok", "timing": {"decision": EQUIVALENT, "value": 40.0, "ci": [10.0, 60.0], "margin": 90.0}}
    report["fingers_hamer"] = {"status": "ok", "hand": "right", "margin_deg": 20.0, "measures": {
        "index_flexion": {"decision": EQUIVALENT, "rms_deg": 6.0, "rms_ci_deg": [3.0, 9.0], "margin_deg": 20.0},
        "finger_spread": {"decision": NOT_EQUIVALENT, "rms_deg": 40.0, "rms_ci_deg": [35.0, 45.0], "margin_deg": 20.0, "excluded": True},
        "ring_flexion": {"decision": INCONCLUSIVE, "reason": "fewer than five annotated frames for this measure", "frames": 3},
    }}
    section = similarity_section(report)
    assert section["groups"]["timing"]["items"]["timing"]["unit"] == "ms"
    assert section["groups"]["timing"]["score"] == pytest.approx(score(40.0, 90.0))
    hand = section["groups"]["handshape"]
    assert "finger_spread" not in hand["items"]  # excluded by the pre-registered finger protocol
    assert hand["scored"] == 1 and hand["total"] == 6 and hand["score"] is None

    report["angles"]["left_elbow_flexion"]["failed_draw_fraction"] = 1.0
    arms = similarity_section(report)["groups"]["arms_trunk"]
    assert arms["scored"] == 8 and arms["score"] is None


def test_an_inverted_interval_gets_no_score():
    item = score_item(192.5, [232.6, 200.4], 15.0, decision=INCONCLUSIVE)
    assert item["score"] is None and "inverted" in item["reason"]


def test_pck_is_the_share_of_the_sign_within_the_margin():
    assert within_margin([0.0, 10.0, -14.9, 15.0, 20.0, float("nan")], 15.0) == pytest.approx(80.0)
    assert within_margin(None, 15.0) is None and within_margin([1.0], 0.0) is None
    report = {"angles": {name: {"rms_deg": 5.0, "rms_ci_deg": [3.0, 7.0], "margin_deg": margin,
                                "observed_deg": [0.0, -20.0, 3.0, 30.0]}
                         for name, margin in load_margins().items()}}
    section = similarity_section(report)
    assert all(item["pck"] == pytest.approx(50.0) for item in section["groups"]["arms_trunk"]["items"].values())
    assert section["pck"]["mean"] == pytest.approx(50.0) and section["pck"]["measured"] == 9
    # PCK is descriptive: it never changes the score
    assert section["groups"]["arms_trunk"]["score"] == pytest.approx(score(5.0, 15.0))
