"""Suit–video agreement score: the RMS results restated as a 0–100% similarity.

The equivalence test says whether the gap between suit and video is ruled out; readers also want
to know how close the two are. The score uses a Gaussian keypoint-similarity curve (like COCO's
OKS) on the bias-corrected RMS error, scaled so it is exactly 50% at the pre-registered margin:

    S(e) = 100 * 2 ** -((e / margin) ** 2)

S decreases as e increases, so the RMS interval [lo, hi] maps to [S(hi), S(lo)], and
S(hi) > 50 exactly when hi < margin, the RMS claim's EQUIVALENT rule (S(lo) < 50 exactly
when it is NOT EQUIVALENT). The score therefore never contradicts the RMS decision, adds no
estimate of its own, and stays descriptive: the pre-registered decision is the equivalence test.
It measures agreement between two measurements of this take, not suit accuracy.
"""

from __future__ import annotations

import json
import math

from .conditional_equivalence import MAX_FAILED_DRAWS
from .equivalence_single_take import EQUIVALENT, INCONCLUSIVE, MARGINS_FILE, NOT_EQUIVALENT

LABEL = (
    "Suit–video agreement for this take (descriptive; the pre-registered decision is the "
    "equivalence test). It measures how closely two measurements of one performance agree, "
    "not the suit's accuracy and not whether the sign was performed correctly."
)
FORMULA = "100 * 2^-((RMS / margin)^2), with 100% at zero difference and 50% at the reported margin"
RANGE_MEANING = "every item at its bound (conservative), not a confidence interval"
PCK_LABEL = ("Share of the sign window in which the suit-video difference (after the pre-sign-hold offset) "
             "stays within the margin. Descriptive: frames are autocorrelated, so it is not a test, and it "
             "keeps the video's noise (the score removes its bias).")


def score(error: float, margin: float) -> float:
    """Agreement in percent for a non-negative error; 50 at the margin."""
    return 100.0 * 2.0 ** -((error / margin) ** 2)


def within_margin(differences, margin) -> float | None:
    """PCK: percent of the sign window whose |difference| is within the margin, or None without data."""
    if not differences or not _finite(margin) or margin <= 0:
        return None
    values = [abs(v) for v in differences if _finite(v)]
    return 100.0 * sum(v <= margin for v in values) / len(values) if values else None


def _finite(*values) -> bool:
    return all(isinstance(v, (int, float)) and math.isfinite(v) for v in values)


def score_item(value, ci, margin, *, decision: str | None = None, reason: str | None = None,
               failed: float | None = None, unit: str = "deg") -> dict:
    """One item's score and range from its RMS (or timing) value, interval and margin.

    No score when the numbers are missing or the measurement itself was judged unusable (too many
    failed Monte Carlo draws, a noise-dominated finger measure): a number would suggest a
    precision the test refused to grant.
    """
    entry = {"value": value, "ci": ci, "margin": margin, "unit": unit, "decision": decision}
    if failed is not None and failed > MAX_FAILED_DRAWS:
        reason = reason or f"{failed:.0%} of the Monte Carlo draws failed; the measurement is unusable."
    usable = ci is not None and len(ci) == 2 and _finite(value, *ci, margin) and margin > 0
    if usable and ci[0] > ci[1]:
        reason = reason or "The RMS interval is inverted: the measurement is unstable, so no score."
    if reason or not usable:
        return {**entry, "score": None, "range": None, "reason": reason or "No RMS value and interval for this item."}
    lower, upper = ci
    implied = EQUIVALENT if upper < margin else NOT_EQUIVALENT if lower > margin else INCONCLUSIVE
    entry.update(score=score(value, margin), range=[score(upper, margin), score(lower, margin)], implied_decision=implied)
    if decision is not None and decision != implied:
        entry["note"] = (
            f"The equivalence decision ({decision}) also uses checks this score does not show "
            "(e.g. the pose-model replicate check); the decision takes precedence."
        )
    return entry


def _group(items: dict[str, dict], name: str, required) -> dict:
    """Average only a complete group, keeping individual measurements available for inspection."""
    scored = {key: item for key, item in items.items() if item["score"] is not None}
    required = set(required)
    count = len(required.intersection(scored))
    group = {"name": name, "items": items, "scored": count, "total": len(required)}
    if not required or scored.keys() != required or items.keys() != required:
        return {**group, "status": "unavailable", "score": None, "range": None, "weakest": None,
                "reason": f"The score requires the registered set of {len(required)} measures. "
                          f"{count} required measures have scores."}
    def mean(values: list[float]) -> float:
        return float(sum(values) / len(values))

    weakest = min(scored, key=lambda key: scored[key]["score"])
    return {
        **group, "status": "ok",
        "score": mean([item["score"] for item in scored.values()]),
        "range": [mean([item["range"][0] for item in scored.values()]), mean([item["range"][1] for item in scored.values()])],
        "range_meaning": RANGE_MEANING,
        "weakest": {"name": weakest, "score": scored[weakest]["score"]},
    }


def _unavailable(name: str, reason: str) -> dict:
    return {"name": name, "status": "unavailable", "reason": reason, "score": None, "range": None,
            "weakest": None, "items": {}, "scored": 0, "total": 0}


def similarity_section(report: dict) -> dict:
    """Agreement scores for the confirmatory items: the angles, timing and the HaMeR handshape.

    Works on reports from before the timing and HaMeR items (those groups are then unavailable).
    """
    angles = {
        name: score_item(item.get("rms_deg"), item.get("rms_ci_deg"), item.get("margin_deg"),
                         decision=item.get("decision"), failed=item.get("failed_draw_fraction"))
        for name, item in (report.get("angles") or {}).items()
    }
    for name, item in (report.get("angles") or {}).items():
        angles[name]["pck"] = within_margin(item.get("observed_deg"), item.get("margin_deg"))
    for name, item in (report.get("unmeasurable") or {}).items():  # hidden from a camera: no score
        angles[name] = score_item(None, None, item.get("margin_deg"), decision=item.get("decision"), reason=item.get("reason"))
    rules = json.loads(MARGINS_FILE.read_text())
    groups = {"arms_trunk": _group(angles, "Arms & trunk", rules["angles"])}

    elastic = report.get("elastic") or {}
    timing = elastic.get("timing")
    if elastic.get("status") == "ok" and timing:
        item = score_item(timing.get("value"), timing.get("ci"), timing.get("margin"), decision=timing.get("decision"),
                          reason=timing.get("reason"), failed=timing.get("failed_draw_fraction"), unit="ms")
        groups["timing"] = _group({"timing": item}, "Timing", ["timing"])
    else:
        groups["timing"] = _unavailable("Timing", elastic.get("reason") or "No timing result in the report.")

    hamer = report.get("fingers_hamer") or {}
    if hamer.get("status") == "ok":
        measures = {
            name: score_item(item.get("rms_deg"), item.get("rms_ci_deg"), item.get("margin_deg", hamer.get("margin_deg")),
                             decision=item.get("decision"), reason=item.get("reason"))
            for name, item in (hamer.get("measures") or {}).items() if not item.get("excluded")
        }
        groups["handshape"] = _group(measures, f"Handshape ({hamer.get('hand', 'signing')} hand, HaMeR)",
                                     rules["finger_protocol"]["measures"])
    else:
        groups["handshape"] = _unavailable("Handshape (HaMeR)", hamer.get("reason") or "No HaMeR handshape in the report.")

    location = report.get("location") or {}
    if location.get("status") == "ok":
        items = {
            name: score_item(p.get("rms_cm"), p.get("rms_ci_cm"), p.get("margin_cm"), decision=p.get("decision"),
                             reason=p.get("reason") if p.get("status") == "ok" else p.get("reason") or "not measured", unit="cm")
            for name, p in (location.get("points") or {}).items()
        }
        groups["location"] = _group(items, f"Hand location ({location.get('hand')} hand)", list(items))
    else:
        groups["location"] = _unavailable("Hand location", location.get("reason") or "No hand location in the report.")

    mode = (report.get("protocol") or {}).get("mode")
    label = LABEL
    if mode == "exploratory":
        label = "Exploratory suit–video agreement for this take, using the settings recorded in this report."
    elif mode != "standard":
        label = "Historical suit–video agreement for this take, using the margins recorded in this report."
    pck = [item["pck"] for item in angles.values() if item.get("pck") is not None]
    return {"label": label, "formula": FORMULA, "headline": "arms_trunk", "groups": groups,
            "overall": overall_score(groups),
            "pck": {"label": PCK_LABEL, "mean": float(sum(pck) / len(pck)) if pck else None,
                    "measured": len(pck), "total": len(angles)}}


def overall_score(groups: dict) -> dict:
    """Suit-video similarity for the whole take: upper body and fingers weighted equally.

    Each part is the mean of its scored items, so a part is still scored when one of its items
    could not be measured; `partial` and `missing` say so. Descriptive; never a decision.
    """
    parts, missing = {}, []
    for key in ("arms_trunk", "handshape"):
        items = groups.get(key, {}).get("items") or {}
        scored = [item for item in items.values() if item.get("score") is not None]
        missing += [name for name, item in items.items() if item.get("score") is None]
        if scored:
            parts[key] = {
                "score": float(sum(i["score"] for i in scored) / len(scored)),
                "range": [float(sum(i["range"][0] for i in scored) / len(scored)),
                          float(sum(i["range"][1] for i in scored) / len(scored))],
                "scored": len(scored), "total": len(items),
            }
    if not parts:
        return {"score": None, "range": None, "parts": {}, "partial": True, "missing": missing}
    score = sum(p["score"] for p in parts.values()) / len(parts)
    low = sum(p["range"][0] for p in parts.values()) / len(parts)
    high = sum(p["range"][1] for p in parts.values()) / len(parts)
    return {"score": float(score), "range": [float(low), float(high)], "parts": parts,
            "partial": bool(missing) or len(parts) < 2, "missing": missing}


def headline_text(section: dict) -> str | None:
    """'Arms & trunk agreement 87% (weakest: right elbow flexion 10%)', or None without a score."""
    group = section["groups"][section["headline"]]
    if group["score"] is None:
        return None
    weakest = group["weakest"]
    return (f"{group['name']} agreement {group['score']:.0f}% "
            f"(weakest: {weakest['name'].replace('_', ' ')} {weakest['score']:.0f}%)")
