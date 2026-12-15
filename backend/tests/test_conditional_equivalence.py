"""Combined single-take protocol: noise model, conservative bounds, end-to-end and API wiring."""

import json
import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import analysis
from app.services import analysis_service as service
from app.services.analysis_worker import single_take_summary
from app.validation.conditional_equivalence import (
    conditional_tost,
    estimate_keypoint_noise,
    evaluate_conditional,
    primary_claim,
    replicate_keypoint_noise,
    replicate_scalar_tost,
    sequential_decision,
    still_mask,
    testing_order as prespecified_order,
)
from app.validation.angles3d import ANGLES
from app.validation.equivalence_single_take import EQUIVALENT, INCONCLUSIVE, NOT_EQUIVALENT, PARTIALLY_EQUIVALENT
from app.validation.fbx_motion import CASE_JOINTS, EXTRA_BONES, KNUCKLE_FINGERS, knuckle_centre, load_motion
from app.validation.mixed_effects import ValidationError
from app.validation.single_take_simulation import Scenario, simulate

ROOT = Path(__file__).resolve().parents[2]
QUIET = replace(Scenario(), noise_px=1.5, joint_offset_m=0.0, hold_s=1.0)


@pytest.fixture(scope="module")
def motion():
    return load_motion(ROOT / "MotionCaptureFbx/action.fbx", include_extras=True)


def test_stillness_is_found_in_the_holds_and_not_during_the_sign(motion):
    sim = simulate(motion, replace(Scenario(), hold_s=1.0), seed=3)
    mask = still_mask(sim.first)
    held = sim.first.times < Scenario().video_lead_s + 0.8  # phone running, suit not yet moving
    assert mask[held].mean() > 0.7
    middle = len(mask) // 2
    assert not mask[middle - 10 : middle + 10].any()


def test_stillness_survives_heavy_detector_jitter(motion):
    """Regression: at 6 px the fixed 0.35 limit split real holds into fragments and the run failed."""
    sim = simulate(motion, replace(Scenario(), hold_s=1.0, noise_px=6.0), seed=1)
    masks = tuple(still_mask(view) for view in (sim.first, sim.second))
    estimate_keypoint_noise((sim.first, sim.second), masks)  # raises when stillness is missing
    middle = len(masks[0]) // 2
    assert not masks[0][middle - 10 : middle + 10].any()


def test_noise_model_bounds_detector_jitter_from_above(motion):
    sim = simulate(motion, replace(Scenario(), hold_s=1.0, noise_px=3.0), replicates=5, seed=4)
    rest = estimate_keypoint_noise((sim.first, sim.second), tuple(still_mask(v) for v in (sim.first, sim.second)))
    assert np.all(rest.sigma_px > 2.4) and np.median(rest.sigma_px) < 5.0  # 95% upper bound of 3 px
    assert np.median(rest.phi) == pytest.approx(0.7, abs=0.15)
    moving = replicate_keypoint_noise(sim.replicates)
    assert np.median(moving.sigma_px) == pytest.approx(1.5, rel=0.25)  # TTA spread is a lower bound
    assert np.all(rest.combine(moving).sigma_px >= rest.sigma_px)
    with pytest.raises(ValidationError, match="stillness"):
        estimate_keypoint_noise((sim.first, sim.second), (np.zeros(len(sim.first.times), bool),) * 2)


def test_rms_bound_stays_conservative_when_noise_is_overstated():
    """Regression: subtracting an overstated noise variance made RMS pass at the margin."""
    rng = np.random.default_rng(0)
    margin, n = 5.0, 90
    observed = margin + rng.normal(0, 0.3, n)  # true RMS sits exactly at the margin
    draws = observed + rng.normal(0, 4.0, (400, n))  # noise model 10x too pessimistic
    result = conditional_tost(observed, draws, margin)
    assert result["rms_decision"] != EQUIVALENT
    assert result["rms_ci_deg"][1] >= result["rms_deg"] >= margin - 0.2


def test_claims_decide_in_the_expected_direction():
    rng = np.random.default_rng(1)
    n = 90
    close = rng.normal(0, 0.4, n)
    draws = close + rng.normal(0, 0.4, (300, n))
    result = conditional_tost(close, draws, 5.0)
    assert result["mean_decision"] == result["rms_decision"] == result["curve_decision"] == EQUIVALENT
    far = close + 12.0
    result = conditional_tost(far, far + rng.normal(0, 0.4, (300, n)), 5.0)
    assert result["mean_decision"] == result["rms_decision"] == result["curve_decision"] == NOT_EQUIVALENT
    # Cancelling errors pass on the mean but not on RMS: why RMS is the primary claim.
    swing = 8.0 * np.sin(np.linspace(0, 2 * np.pi, n))
    result = conditional_tost(swing, swing + rng.normal(0, 0.4, (300, n)), 5.0)
    assert result["mean_decision"] == EQUIVALENT and result["rms_decision"] != EQUIVALENT
    assert primary_claim() == "rms"


def test_replicate_scalar_tost_needs_enough_replicates():
    assert replicate_scalar_tost(np.array([1.0, 1.2, 0.9, 1.1, 1.0]), 5.0, "rms")["pass"]
    assert not replicate_scalar_tost(np.array([4.8, 5.2, 5.1, 4.9, 5.0]), 5.0, "rms")["pass"]
    with pytest.raises(ValidationError):
        replicate_scalar_tost(np.ones(3), 5.0, "mean")


def test_end_to_end_passes_agreement_and_rejects_gross_error(motion):
    warnings.simplefilter("ignore", RuntimeWarning)
    options = dict(draws=60, calibration_refits=10)
    sim = simulate(motion, QUIET, replicates=5, seed=21)
    report = evaluate_conditional((sim.first, sim.second), None, sim.replicates, sim.K1, sim.K2, sim.motion, **options)
    assert report["decision"] == EQUIVALENT
    assert report["primary_claim"] == "rms"
    assert "Conditional on this performance" in report["scope"]
    assert report["noise_model"]["source"].startswith("max(still frames")
    # The error starts at sign onset; one already present in the hold is a definition offset.
    from app.validation.multiview import sign_window
    from app.validation.single_take_simulation import padded

    start, _ = sign_window(padded(motion, QUIET.hold_s))
    gross = np.zeros(len(padded(motion, QUIET.hold_s).times))
    gross[start:] = 25.0  # well beyond the 15 deg margin, so a difference is declared, not just missed
    sim = simulate(motion, QUIET, injected={"right": gross}, replicates=5, seed=22)
    report = evaluate_conditional((sim.first, sim.second), None, sim.replicates, sim.K1, sim.K2, sim.motion, **options)
    right = report["angles"]["right_elbow_flexion"]
    assert right["decision"] == NOT_EQUIVALENT and right["mean_ci_deg"][0] > 10
    # Fixed sequence: trunk and shoulders are tested first and stay confirmed; testing stops at
    # the elbow pair and never reaches the wrists.
    sequence = report["sequence"]
    assert report["decision"] == PARTIALLY_EQUIVALENT
    assert sequence["stopped_at"] == ["left_elbow_flexion", "right_elbow_flexion"]
    assert "trunk_twist" in sequence["confirmed"] and "right_wrist_deviation" in sequence["untested"]
    assert report["angles"]["right_wrist_deviation"]["tested_in_sequence"] is False


def test_running_single_take_job_is_not_marked_interrupted(tmp_path, monkeypatch):
    """Regression: a job still extracting after 15 min was reported as interrupted."""
    import time

    from app.services import analysis_service, analysis_worker
    from app.validation import single_take_job

    seen = []

    def slow_run(*args, progress, **kwargs):
        time.sleep(0.3)
        seen.append(json.loads((tmp_path / "status.json").read_text())["updatedAt"])
        raise ValidationError("stop here")

    from app.validation import preflight as checks

    monkeypatch.setattr(checks, "preflight", lambda *paths: {"ok": True, "checks": []})  # files are fakes
    monkeypatch.setattr(analysis_worker, "HEARTBEAT_S", 0.05)
    monkeypatch.setattr(single_take_job, "run_single_take", slow_run)
    started = time.time()
    with pytest.raises(ValidationError):
        analysis_worker.process_single_take(tmp_path, {}, {"oblique_video": "s.mp4", "reference_video": "f.mp4", "suit_fbx": "x.fbx"}, "After")
    assert seen[0] > started + 0.15  # refreshed while the work was running
    stamp = json.loads((tmp_path / "status.json").read_text())["updatedAt"]
    time.sleep(0.15)
    assert json.loads((tmp_path / "status.json").read_text())["updatedAt"] == stamp  # stopped afterwards
    monkeypatch.setattr(time, "time", lambda: stamp + 600)
    assert analysis_service.read_status(tmp_path)["status"] == "extracting"


def test_worker_summary_never_claims_more_than_the_report():
    angle = {
        "decision": INCONCLUSIVE, "margin_deg": 5.0, "mean_difference_deg": 1.0, "mean_ci_deg": [-1, 3],
        "mean_decision": EQUIVALENT, "rms_deg": 4.0, "rms_ci_deg": [2, 6], "rms_decision": INCONCLUSIVE,
        "curve_decision": INCONCLUSIVE, "max_band_abs_deg": 20.0, "measurement_sd_deg": [2, 5],
        "replicate_check": {"pass": False}, "pearson_r": 0.99, "curve_phase": [0.0],
        "max_abs_deg": 9.0, "fraction_outside_margin": 0.0,
    }
    report = {"decision": INCONCLUSIVE, "primary_claim": "rms", "scope": "Conditional on this performance.",
              "angles": {"left_elbow_flexion": angle}, "noise_model": {}, "diagnostics": {}}
    summary = single_take_summary(report, "Father")
    assert summary["equivalence_verdict"] == INCONCLUSIVE and summary["status"] == "inconclusive"
    assert "PROVEN" not in summary["message"] and "Conditional on this performance" in summary["message_detail"]
    assert "curve_phase" not in summary["single_take"]["angles"]["left_elbow_flexion"]
    assert summary["artifacts"]["figures"] == ["single_take_equivalence.png"]
    assert summary["secondary"] is None  # a report from before the secondary methods
    # The descriptive agreement score is computed for old reports too and never lifts the verdict:
    # an RMS interval crossing the margin gives a score range crossing 50%.
    agreement = summary["similarity"]["groups"]["arms_trunk"]["items"]["left_elbow_flexion"]
    assert agreement["decision"] == agreement["implied_decision"] == INCONCLUSIVE
    assert agreement["range"][0] < 50 < agreement["range"][1]
    assert summary["equivalence_verdict"] == INCONCLUSIVE and "ESTABLISHED" not in summary["message"]

    # An exploratory secondary EQUIVALENT never lifts the confirmatory verdict or its message.
    report["secondary_decision"] = {"decision": EQUIVALENT, "confirmed": ["left_elbow_flexion"], "label": "Exploratory: ..."}
    report["elastic"] = {"status": "ok", "timing": {"decision": EQUIVALENT, "value": 20.0, "ci": [0, 30], "margin": 100.0}}
    report["orientation"] = {"status": "unavailable", "reason": "no MCPs"}
    angle["elastic_shape"] = {"decision": EQUIVALENT, "rms_deg": 2.0}
    angle["functional_limits"] = {"max_abs_loa_deg": 9.0, "bias_deg": [0.0]}
    summary = single_take_summary(report, "Father")
    assert summary["equivalence_verdict"] == INCONCLUSIVE and "ESTABLISHED" not in summary["message"]
    assert summary["secondary"]["exploratory"] and summary["secondary"]["decision"] == EQUIVALENT
    assert "bias_deg" not in summary["secondary"]["angles"]["left_elbow_flexion"]["functional_limits"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(service.settings, "analysis_dir", tmp_path / "analyses")
    monkeypatch.setattr(service, "readiness", lambda: {"ready": True, "message": "Ready"})
    monkeypatch.setattr(service, "run_job", lambda _: None)
    app = FastAPI()
    app.include_router(analysis.router)
    with TestClient(app) as client:
        yield client


def test_api_requires_two_views_of_the_same_performance(client):
    options = {"pairing_confirmed": True, "recording_relationship": "same_performance",
               "tolerance_profile": "statistical_equivalence"}
    base = {"motioncapture_fbx": ("take.fbx", b"fbx"), "reference_video": ("front.mp4", b"video")}
    post = lambda opts, **extra: client.post("/analyses", files={**base, **extra}, data={"options": json.dumps(opts)})
    assert "70–90°" in post(options).json()["detail"]
    assert "same performance" in post({**options, "recording_relationship": "unknown"}).json()["detail"]
    assert "both the front and the oblique" in post(
        options, oblique_video=("side.mov", b"video"), noise_front_video=("n.mp4", b"video")
    ).json()["detail"]
    accepted = post({**options, "focal_35mm": 26}, oblique_video=("side.mov", b"video"))
    assert accepted.status_code == 202
    stored = json.loads(next((service.settings.analysis_dir).glob("*/options.json")).read_text())
    assert stored["files"]["oblique_video"] == "oblique.mov" and "non_suit_fbx" not in stored["files"]
    assert stored["focal_35mm"] == 26


def test_simulated_motion_noise_rises_only_while_moving(motion):
    """Regression: the factor used to apply to the holds too, so still frames already saw it."""
    calm = simulate(motion, replace(QUIET, noise_px=2.0), seed=5)
    busy = simulate(motion, replace(QUIET, noise_px=2.0, motion_noise_factor=2.0), seed=5)
    hold = calm.first.times < Scenario().video_lead_s + 0.8
    still = lambda sim: estimate_keypoint_noise((sim.first, sim.second), tuple(still_mask(v) for v in (sim.first, sim.second)))
    # Still runs reach the onset of movement, so a little motion noise leaks in (conservative).
    assert np.median(still(busy).sigma_px) == pytest.approx(np.median(still(calm).sigma_px), rel=0.3)
    # Same seed, same unit noise draws: the two takes differ only where the factor applies.
    extra = np.nanmax(np.abs(busy.first.uv - calm.first.uv), axis=(1, 2))
    assert np.nanmax(extra[hold]) < 1e-9
    assert np.nanmedian(extra[len(extra) // 2 - 10 : len(extra) // 2 + 10]) > 1.0


def test_fbx_edge_glitch_is_trimmed_and_interior_glitch_refused(motion):
    """Regression: a Rokoko export ended on a frame snapping 240 mm back to a reference pose,
    which became the peak speed and stretched the sign window to the end of the file."""
    from app.validation.multiview import sign_window, trim_glitches

    base, dropped = trim_glitches(motion)
    assert dropped == [0]  # the bundled action.fbx itself starts on a snapped reference frame
    clean = replace(base, joints=np.concatenate([np.repeat(base.joints[:1], 30, 0), base.joints,
                                                 np.repeat(base.joints[-1:], 30, 0)]))
    clean = replace(clean, times=np.arange(len(clean.joints)) / clean.fps)
    glitched = clean.joints.copy()
    glitched[-1] += 0.24
    broken = replace(clean, joints=glitched)
    trimmed, dropped = trim_glitches(broken)
    assert dropped == [len(glitched) - 1]
    assert sign_window(trimmed) == sign_window(clean)
    assert trim_glitches(clean)[1] == []
    inside = clean.joints.copy()
    inside[len(inside) // 2] += 0.24
    with pytest.raises(ValidationError, match="inside the take"):
        trim_glitches(replace(clean, joints=inside))


def test_static_offset_is_measured_in_the_hold_and_removed(motion):
    """A definition offset present from the first frame (e.g. elbow carrying angle) must not count
    as disagreement, while the raw RMS still reports it."""
    from app.validation.multiview import rest_window, sign_window

    sim = simulate(motion, QUIET, injected={"right": 12.0}, replicates=5, seed=31)
    start, _ = sign_window(sim.motion)
    rest = rest_window(sim.motion, start)
    assert rest.stop <= start and (rest.stop - rest.start) / sim.motion.fps >= 0.4
    report = evaluate_conditional((sim.first, sim.second), None, sim.replicates, sim.K1, sim.K2, sim.motion,
                                  draws=60, calibration_refits=10)
    right = report["angles"]["right_elbow_flexion"]
    assert right["static_offset_deg"] == pytest.approx(12.0, abs=3.0)
    assert right["raw_rms_deg"] > 9.0 and right["rms_deg"] < 6.0
    assert report["diagnostics"]["offset_rule"] == "pre_sign_hold"


def test_sign_onset_ignores_a_single_frame_above_threshold(motion):
    from app.validation.multiview import sign_window, trim_glitches

    base, _ = trim_glitches(motion)
    held = replace(base, joints=np.concatenate([np.repeat(base.joints[:1], 60, 0), base.joints]))
    held = replace(held, times=np.arange(len(held.joints)) / held.fps)
    twitch = held.joints.copy()
    twitch[1, 4:6] += 0.01  # one-frame wrist twitch in the hold
    assert sign_window(replace(held, joints=twitch))[0] == sign_window(held)[0] > 50


def test_sign_onset_treats_slow_postural_sway_as_part_of_the_hold(motion):
    """Regression: sway at 2-8% of peak wrist speed (Action, Good Morning) started the sign window
    inside the pre-sign hold, so the offset rule refused the take."""
    from app.validation.multiview import CASE_JOINTS, lowpass, rest_window, sign_window, trim_glitches, wrist_speed

    base, _ = trim_glitches(knuckle_centre(motion))
    peak = np.nanmax(wrist_speed(base.times, lowpass(base.joints, base.fps), CASE_JOINTS))
    hold = 60
    joints = np.concatenate([np.repeat(base.joints[:1], hold, 0), base.joints])
    t = np.arange(hold) / base.fps
    # 1 Hz whole-body sway at 7% of peak on the summed two-wrist speed the window is defined on.
    amplitude = 0.07 * peak / (2 * 2 * np.pi * np.linalg.norm([1.0, 0.0, 0.3]))
    joints[:hold] += (amplitude * np.sin(2 * np.pi * t))[:, None, None] * np.array([1.0, 0.0, 0.3])
    swaying = replace(base, joints=joints, times=np.arange(len(joints)) / base.fps)
    onset, _ = sign_window(swaying)
    assert onset >= hold - 5
    hold_frames = rest_window(swaying, onset)  # raises when no stillness is left
    assert hold_frames.stop - hold_frames.start >= 0.4 * base.fps


ORDER = [["trunk"], ["left_a", "right_a"], ["left_b", "right_b"], ["wrist"]]


def test_fixed_sequence_keeps_angles_confirmed_before_the_first_failure():
    """Regression: one late, hard-to-measure angle used to make the whole take INCONCLUSIVE."""
    decisions = dict.fromkeys(["trunk", "left_a", "right_a", "left_b", "right_b"], EQUIVALENT)
    result = sequential_decision({**decisions, "wrist": INCONCLUSIVE}, ORDER)
    assert result["decision"] == PARTIALLY_EQUIVALENT
    assert result["confirmed"] == ["trunk", "left_a", "right_a", "left_b", "right_b"]
    assert result["stopped_at"] == ["wrist"] and result["untested"] == []
    assert sequential_decision({**decisions, "wrist": EQUIVALENT}, ORDER)["decision"] == EQUIVALENT


def test_fixed_sequence_stops_at_a_pair_with_one_failing_side():
    decisions = dict.fromkeys(["trunk", "left_a", "left_b", "right_b", "wrist"], EQUIVALENT)
    result = sequential_decision({**decisions, "right_a": INCONCLUSIVE}, ORDER)
    assert result["confirmed"] == ["trunk"] and result["stopped_at"] == ["left_a", "right_a"]
    assert result["untested"] == ["left_b", "right_b", "wrist"]  # later passes cannot be claimed


def test_fixed_sequence_without_any_confirmation_reports_the_first_group():
    decisions = dict.fromkeys(["left_a", "right_a", "left_b", "right_b", "wrist"], EQUIVALENT)
    assert sequential_decision({**decisions, "trunk": NOT_EQUIVALENT}, ORDER)["decision"] == NOT_EQUIVALENT
    assert sequential_decision({**decisions, "trunk": INCONCLUSIVE}, ORDER)["decision"] == INCONCLUSIVE


def test_fixed_sequence_ignores_order_entries_without_a_result():
    result = sequential_decision({"left_b": EQUIVALENT, "right_b": EQUIVALENT, "wrist": INCONCLUSIVE}, ORDER)
    assert result["order"] == [["left_b", "right_b"], ["wrist"]] and result["confirmed"] == ["left_b", "right_b"]


def test_testing_order_is_prespecified_for_every_angle():
    order = prespecified_order()
    angles = [name for group in order for name in group if name in ANGLES]
    assert sorted(angles) == sorted(ANGLES)
    # Timing, then the signing hand's handshape (HaMeR), are pre-registered last, after the wrists (2026-12-03).
    assert order[0] == ["trunk_twist"] and order[-3] == ["right_wrist_deviation"]
    assert order[-2] == ["timing"] and order[-1] == ["handshape_hamer"]
    from app.validation.conditional_equivalence import claim_margins

    assert claim_margins()["timing_ms"] == 90.0
    from app.validation.equivalence_single_take import MARGINS_FILE

    assert json.loads(MARGINS_FILE.read_text())["hand_point"] == "knuckle_centre"  # what the code computes


def test_fbx_hand_point_is_the_four_knuckle_centre(motion):
    centred = knuckle_centre(motion)
    for side in ("Left", "Right"):
        columns = [EXTRA_BONES.index(f"{side}Hand{finger}1") for finger in KNUCKLE_FINGERS]
        expected = motion.extras[:, columns].mean(axis=1)
        assert np.allclose(centred.joints[:, CASE_JOINTS.index(f"{side.lower()}_index")], expected)
    assert knuckle_centre(centred) is centred
    with pytest.raises(ValidationError):
        knuckle_centre(replace(motion, extras=None))


def test_video_hand_point_uses_the_same_knuckles_on_both_hands():
    from app.validation.video_replicates import KNUCKLES, MIRROR, WHOLEBODY

    # COCO-WholeBody hands start at 91 (left) and 112 (right); MCPs are hand points 5, 9, 13, 17.
    assert KNUCKLES == {"left_index": (96, 100, 104, 108), "right_index": (117, 121, 125, 129)}
    assert WHOLEBODY[MIRROR["left_index"]] == KNUCKLES["right_index"]


def test_worker_summary_lists_confirmed_angles_for_a_partial_result():
    angle = {"decision": EQUIVALENT, "margin_deg": 15.0, "tested_in_sequence": True}
    sequence = sequential_decision(
        {"trunk_twist": EQUIVALENT, "right_wrist_deviation": INCONCLUSIVE},
        [["trunk_twist"], ["right_wrist_deviation"]],
    )
    report = {"decision": PARTIALLY_EQUIVALENT, "primary_claim": "rms", "scope": "Conditional on this performance.",
              "sequence": sequence, "noise_model": {}, "diagnostics": {},
              "angles": {"trunk_twist": angle, "right_wrist_deviation": {**angle, "decision": INCONCLUSIVE}}}
    summary = single_take_summary(report, "After")
    assert summary["status"] == "partial" and "1 of 2 angles (trunk twist)" in summary["message"]
    assert "stopped at right wrist deviation" in summary["message"]
    assert summary["single_take"]["angles"]["trunk_twist"]["tested_in_sequence"] is True


def test_simulation_summary_counts_refused_takes_as_not_equivalent(tmp_path, capsys):
    """Regression: one refused simulated take crashed a whole simulation chunk."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("simtool", ROOT / "backend/tools/simulate_conditional_equivalence.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    row = {"noise_px": 3.0, "scenario": "s", "seed": 0, "angle": "right_elbow_flexion", "margin": 15.0,
           "true_mean": 0.0, "true_rms": 15.0, "true_max": 15.0, "mean_ci": [-1, 1], "rms_ci": [10, 16],
           "decisions": {"mean": EQUIVALENT, "rms": EQUIVALENT, "whole_curve": INCONCLUSIVE}}
    rows = [row, {"noise_px": 3.0, "scenario": "s", "seed": 1, "refused": "hold not covered"}]
    path = tmp_path / "sims.jsonl"
    path.write_text("".join(json.dumps(item) + "\n" for item in rows))
    tool.summary(path)
    output = capsys.readouterr().out
    assert "1 refused" in output and "  2  " in output and "0.500" in output  # n = 2, P(EQ) = 1/2


def test_failed_monte_carlo_draws_no_longer_turn_an_angle_into_nan():
    """Regression: one failed draw out of 1000 made every statistic NaN and crashed the figure."""
    rng = np.random.default_rng(0)
    observed = np.full(80, 3.0)
    draws = observed + rng.normal(0, 1.0, (200, 80))
    draws[0] = np.nan
    result = conditional_tost(observed, draws, 15.0)
    assert np.isfinite(result["rms_ci_deg"]).all() and result["rms_decision"] == EQUIVALENT
    assert result["failed_draw_fraction"] == pytest.approx(0.005)
    draws[:10] = np.nan  # 5% failed: the angle cannot be judged
    assert conditional_tost(observed, draws, 15.0)["rms_decision"] == INCONCLUSIVE


def test_report_figure_draws_angles_with_missing_values(tmp_path):
    from app.validation.single_take_job import plot_report

    gap = [None] * 101
    angle = {"decision": INCONCLUSIVE, "curve_phase": [i / 100 for i in range(101)], "fbx_curve_deg": [10.0] * 101,
             "observed_deg": gap, "video_curve_deg": gap, "band_lower_deg": gap, "band_upper_deg": gap,
             "curve_deg": gap, "margin_deg": 15.0, "rms_ci_deg": [None, None], "rms_deg": None,
             "static_offset_deg": None, "raw_rms_deg": None}
    report = {"decision": INCONCLUSIVE, "primary_claim": "rms", "scope": "Conditional on this performance.",
              "angles": {"left_wrist_deviation": angle}, "diagnostics": {"offset_rule": "pre_sign_hold"}}
    plot_report(report, tmp_path / "figure.png")
    assert (tmp_path / "figure.png").stat().st_size > 0


def test_functional_limits_intervals_cover_the_true_limits():
    """The (1 - 2 alpha) interval of each limit covers the true bias +- 1.96 sd about 90% of the time."""
    from app.validation.conditional_equivalence import functional_limits

    rng = np.random.default_rng(4)
    n, sigma = 80, 2.0
    truth = 3.0 * np.sin(np.linspace(0, 2 * np.pi, n))
    true_upper = np.interp(np.linspace(0, 1, 101), np.linspace(0, 1, n), truth + 1.959964 * sigma)
    covered = []
    for _ in range(60):
        observed = truth + rng.normal(0, sigma, n)
        draws = observed + rng.normal(0, sigma, (300, n))
        result = functional_limits(observed, draws, np.empty((0, n)), 15.0)
        low, high = map(np.array, result["upper_loa_ci_deg"])
        covered.append(np.mean((low <= true_upper) & (true_upper <= high)))
    assert 0.85 < np.mean(covered) < 0.95
    assert result["simultaneous_multiplier"] > 1.96  # simultaneous limits are wider than pointwise


def test_functional_limits_widen_with_replicate_spread():
    from app.validation.conditional_equivalence import functional_limits

    rng = np.random.default_rng(5)
    observed = np.zeros(50)
    draws = rng.normal(0, 1.0, (200, 50))
    narrow = functional_limits(observed, draws, np.empty((0, 50)), 15.0)
    wide = functional_limits(observed, draws, rng.normal(0, 4.0, (5, 50)), 15.0)
    assert wide["max_abs_loa_deg"] > 2 * narrow["max_abs_loa_deg"]


def test_intersection_union_needs_every_claim():
    from app.validation.conditional_equivalence import iut_decision

    assert iut_decision({"rms": EQUIVALENT, "elastic_shape": EQUIVALENT}) == EQUIVALENT
    assert iut_decision({"rms": EQUIVALENT, "elastic_shape": INCONCLUSIVE}) == INCONCLUSIVE
    assert iut_decision({"rms": INCONCLUSIVE, "elastic_shape": NOT_EQUIVALENT}) == NOT_EQUIVALENT
    with pytest.raises(ValidationError):
        iut_decision({})


def test_confirmatory_claims_default_to_the_primary_claim_alone(tmp_path):
    from app.validation.conditional_equivalence import confirmatory_claims

    path = tmp_path / "margins.json"
    source = json.loads((ROOT / "backend/app/validation/equivalence_margins.json").read_text())
    path.write_text(json.dumps(source))
    assert confirmatory_claims(path) == [source.get("primary_claim", "rms")]
    path.write_text(json.dumps({**source, "confirmatory_claims": ["rms", "elastic_shape"]}))
    assert confirmatory_claims(path) == ["rms", "elastic_shape"]
    path.write_text(json.dumps({**source, "confirmatory_claims": ["timing"]}))
    with pytest.raises(ValidationError):
        confirmatory_claims(path)


def test_testing_order_accepts_timing_and_orientation_items_only(tmp_path):
    path = tmp_path / "margins.json"
    source = json.loads((ROOT / "backend/app/validation/equivalence_margins.json").read_text())
    angles_only = [group for group in source["testing_order"] if set(group) <= set(source["angles"])]
    path.write_text(json.dumps({**source, "testing_order": [["timing"], *angles_only, ["left_hand_in_trunk"]]}))
    assert prespecified_order(path)[0] == ["timing"]
    path.write_text(json.dumps({**source, "testing_order": [["timing"], ["timing"], *angles_only]}))
    with pytest.raises(ValidationError):  # an item listed twice
        prespecified_order(path)
    path.write_text(json.dumps({**source, "testing_order": [["head_tilt"], *angles_only]}))
    with pytest.raises(ValidationError):
        prespecified_order(path)


def test_vector_rms_tost_recovers_a_known_geodesic_error():
    from app.validation.conditional_equivalence import vector_rms_tost

    rng = np.random.default_rng(6)
    observed = np.tile([6.0, 0.0, 8.0], (90, 1)) + rng.normal(0, 0.5, (90, 3))  # 10 deg geodesic
    draws = observed + rng.normal(0, 0.5, (300, 90, 3))
    result = vector_rms_tost(observed, draws, 15.0)
    assert result["rms_deg"] == pytest.approx(10.0, abs=0.3) and result["rms_decision"] == EQUIVALENT
    assert vector_rms_tost(observed, draws, 8.0)["rms_decision"] == NOT_EQUIVALENT


def test_scalar_bound_keeps_noise_inflation_on_the_equivalence_side():
    from app.validation.conditional_equivalence import scalar_bound_tost

    rng = np.random.default_rng(7)
    draws = 40.0 + 10.0 + rng.normal(0, 3.0, 400)  # noise inflates the statistic by 10
    result = scalar_bound_tost(40.0, draws, 100.0)
    assert result["decision"] == EQUIVALENT and result["ci"][1] > 40.0 > result["ci"][0]
    assert scalar_bound_tost(40.0, draws, 20.0)["decision"] == NOT_EQUIVALENT


def test_hand_keypoints_never_change_the_confirmatory_result(motion):
    """The MCP columns feed only the SO(3) measures; the RMS protocol must not see them."""
    from app.validation.conditional_equivalence import _core

    sim = simulate(motion, QUIET, replicates=5, seed=21, hand_keypoints=True)
    options = dict(draws=40, calibration_refits=8)
    full = evaluate_conditional((sim.first, sim.second), None, sim.replicates, sim.K1, sim.K2, sim.motion, **options)
    core = evaluate_conditional(
        tuple(_core(view) for view in (sim.first, sim.second)), None,
        tuple(tuple(_core(view) for view in pair) for pair in sim.replicates), sim.K1, sim.K2, sim.motion, **options,
    )
    assert json.dumps(full["angles"], default=str, sort_keys=True) == json.dumps(core["angles"], default=str, sort_keys=True)
    assert full["orientation"]["status"] == "ok" and core["orientation"]["status"] == "unavailable"
    assert full["secondary_decision"]["label"].startswith("Exploratory")
    assert full["elastic"]["timing"]["value"] < full["elastic"]["timing"]["margin"]
    # Depth is descriptive: present with and without the MCPs, and small on a take with no error.
    assert set(core["depth"]["points"]) == {"left_wrist", "right_wrist", "left_elbow", "right_elbow", "left_index", "right_index"}
    assert "right_pinky_mcp" in full["depth"]["points"]
    wrist = full["depth"]["points"]["right_wrist"]
    assert wrist["status"] == "ok" and wrist["rms_offset_corrected_cm"] < 5.0 and "band_lower" in wrist


def test_secondary_figure_draws_an_rms_outside_its_bounds(tmp_path):
    """Regression: the Action take's shape RMS sat below its lower bound and the figure crashed."""
    from app.validation.single_take_job import plot_secondary

    shape = {"decision": EQUIVALENT, "rms_deg": 7.56, "rms_ci_deg": [8.24, 8.37], "margin_deg": 15.0}
    report = {
        "decision": PARTIALLY_EQUIVALENT,
        "angles": {"right_shoulder_elevation": {"elastic_shape": shape}, "trunk_twist": {"elastic_shape": {"decision": INCONCLUSIVE, "margin_deg": 15.0}}},
        "elastic": {"status": "ok", "timing": {"decision": EQUIVALENT, "value": 30.0, "ci": [5.0, 40.0], "margin": 100.0},
                    "max_shift_ms": 80.0, "shift_ms": [0.0] * 101, "curve_phase": [i / 100 for i in range(101)]},
        "orientation": {"status": "unavailable", "reason": "no MCPs"},
        "secondary_decision": {"decision": INCONCLUSIVE, "confirmed": [], "items": {}, "stopped_at": ["timing"], "label": "Exploratory"},
    }
    plot_secondary(report, tmp_path / "secondary.png")
    assert (tmp_path / "secondary.png").stat().st_size > 0


def test_a_pre_registered_handshape_joins_the_verdict_last():
    """HaMeR runs after evaluate_conditional; finalize_sequence folds its decision into the fixed order."""
    from app.validation.conditional_equivalence import HANDSHAPE_HAMER_ITEM, finalize_sequence

    order = [["trunk_twist"], ["left_elbow_flexion"], [HANDSHAPE_HAMER_ITEM]]
    items = {"trunk_twist": EQUIVALENT, "left_elbow_flexion": EQUIVALENT}
    report = {"sequence_items": dict(items), "angles": {"trunk_twist": {}, "left_elbow_flexion": {}},
              "decision": EQUIVALENT, "sequence": {}}
    assert finalize_sequence(dict(report, sequence_items=dict(items)), HANDSHAPE_HAMER_ITEM, EQUIVALENT, order)["decision"] == EQUIVALENT
    failed = finalize_sequence(dict(report, sequence_items=dict(items)), HANDSHAPE_HAMER_ITEM, NOT_EQUIVALENT, order)
    assert failed["decision"] == PARTIALLY_EQUIVALENT and failed["sequence"]["stopped_at"] == [HANDSHAPE_HAMER_ITEM]
    # Not pre-registered: the handshape never touches the verdict.
    untouched = finalize_sequence(dict(report, sequence_items=dict(items)), HANDSHAPE_HAMER_ITEM, NOT_EQUIVALENT, order[:2])
    assert untouched["decision"] == EQUIVALENT


def test_without_hamer_the_handshape_section_says_why(monkeypatch):
    from app.validation import hamer_reference

    monkeypatch.setattr(hamer_reference, "CHECKPOINT", Path("/nonexistent/hamer.ckpt"))
    assert "not installed" in hamer_reference.unavailable()
    with pytest.raises(ValidationError):
        hamer_reference.run_hamer("video.mp4", [])


def test_api_adds_the_agreement_score_to_jobs_finished_before_it(client, tmp_path):
    directory = tmp_path / "analyses" / ("a" * 32)
    (directory / "results").mkdir(parents=True)
    service.write_status(directory, "done")
    (directory / "results" / "summary.json").write_text(json.dumps({"comparison_kind": "single_take_equivalence"}))
    angle = {"rms_deg": 3.4, "rms_ci_deg": [0.0, 4.3], "margin_deg": 15.0, "decision": EQUIVALENT}
    (directory / "results" / "single_take_report.json").write_text(json.dumps({"angles": {"left_elbow_flexion": angle}}))
    similarity = client.get(f"/analyses/{'a' * 32}").json()["summary"]["similarity"]
    arms = similarity["groups"]["arms_trunk"]
    assert arms["score"] is None and arms["total"] == 9
    assert arms["items"]["left_elbow_flexion"]["score"] == pytest.approx(100 * 2 ** -((3.4 / 15) ** 2))
    assert "similarity" not in json.loads((directory / "results" / "summary.json").read_text())  # read-only


def test_recorded_refusal_is_downloadable_without_a_score(client, tmp_path, monkeypatch):
    from app.services.analysis_worker import process_single_take
    from app.validation import single_take_job as job

    job_id = "b" * 32
    directory = tmp_path / "analyses" / job_id
    directory.mkdir(parents=True)
    reason = "Both videos must cover the whole sign window."

    def refuse(front, side, fbx, output, **kwargs):
        output.mkdir()
        (output / job.REFUSED).write_text(json.dumps({
            "status": "refused", "reason": reason, "protocol": {"mode": "standard", "version": "single-take-v1"},
        }))
        raise ValidationError(reason)

    from app.validation import preflight as checks

    monkeypatch.setattr(checks, "preflight", lambda *paths: {"ok": True, "checks": []})
    monkeypatch.setattr(job, "run_single_take", refuse)
    process_single_take(directory, {}, {"reference_video": "f", "oblique_video": "s", "suit_fbx": "x"}, "Any sign")
    response = client.get(f"/analyses/{job_id}").json()
    assert response["status"] == "done"
    summary = response["summary"]
    assert summary["status"] == "refused" and summary["reason"] == reason
    assert "equivalence_verdict" not in summary and "similarity" not in summary
    assert client.get(f"/analyses/{job_id}/files/{job.REFUSED}").json()["reason"] == reason


def test_a_joint_hidden_from_one_phone_marks_its_angle_not_measurable_instead_of_refusing(motion, monkeypatch):
    """coverage_rule: the hidden angle stops the testing order; the other angles are still tested."""
    from app.validation import conditional_equivalence as ce

    warnings.simplefilter("ignore", RuntimeWarning)
    sim = simulate(motion, QUIET, replicates=5, seed=21)
    hidden = CASE_JOINTS.index("left_index")  # the left knuckle centre: only left wrist deviation uses it

    def hide(view):
        confidence = view.confidence.copy()
        confidence[:, hidden] = 0.0
        return replace(view, confidence=confidence)

    second = hide(sim.second)
    replicates = tuple((first, hide(other)) for first, other in sim.replicates)
    options = dict(draws=60, calibration_refits=10)
    assert ce.coverage_rule() == "not_measurable"  # pre-registered in equivalence_margins.json
    report = evaluate_conditional((sim.first, second), None, replicates, sim.K1, sim.K2, sim.motion, **options)
    assert set(report["unmeasurable"]) == {"left_wrist_deviation"}
    assert "left_wrist_deviation" not in report["angles"] and len(report["angles"]) == 8
    assert report["sequence_items"]["left_wrist_deviation"] == ce.NOT_MEASURABLE
    sequence = report["sequence"]
    assert sequence["stopped_at"] == ["left_wrist_deviation"] and "right_wrist_deviation" in sequence["untested"]
    assert report["decision"] == PARTIALLY_EQUIVALENT  # trunk, shoulders and elbows stay confirmed

    monkeypatch.setattr(ce, "coverage_rule", lambda path=None: "refuse")  # the earlier behaviour
    with pytest.raises(ValidationError, match="left_wrist_deviation: both videos must cover"):
        evaluate_conditional((sim.first, second), None, replicates, sim.K1, sim.K2, sim.motion, **options)


def test_an_inverted_rms_interval_is_inconclusive_not_a_difference():
    """Regression (Hi, Three): a broken right-wrist estimate gave RMS ~190 deg with the interval
    232 to 200 deg; read as written its lower bound declared NOT EQUIVALENT."""
    from app.validation.conditional_equivalence import _rms_decision

    assert _rms_decision(232.6, 200.4, 15.0) == INCONCLUSIVE
    assert _rms_decision(16.0, 20.0, 15.0) == NOT_EQUIVALENT
    assert _rms_decision(2.0, 9.0, 15.0) == EQUIVALENT


def test_failed_upload_checks_refuse_before_extraction_and_list_the_problems(client, tmp_path, monkeypatch):
    from app.services.analysis_worker import process_single_take
    from app.validation import preflight as checks
    from app.validation import single_take_job as job

    directory = tmp_path / "analyses" / ("c" * 32)
    directory.mkdir(parents=True)
    monkeypatch.setattr(checks, "preflight", lambda *paths: {"ok": False, "checks": [
        {"check": "still hold", "status": "fail", "message": "No still hold before the sign."},
        {"check": "front video", "status": "warn", "message": "30 fps; the protocol asks for 60 fps."},
    ]})
    monkeypatch.setattr(job, "run_single_take", lambda *a, **k: pytest.fail("extraction must not start"))
    process_single_take(directory, {}, {"reference_video": "f", "oblique_video": "s", "suit_fbx": "x"}, "Any sign")
    summary = client.get(f"/analyses/{'c' * 32}").json()["summary"]
    assert summary["status"] == "refused" and summary["reason"] == "No still hold before the sign."
    assert summary["problems"] == ["No still hold before the sign.", "30 fps; the protocol asks for 60 fps."]
