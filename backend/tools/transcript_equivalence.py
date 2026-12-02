"""Compare an SRT transcript with an audio recording for semantic equivalence.

  ../.venv/bin/python tools/transcript_equivalence.py --srt talk.srt --audio talk.m4a --output DIR

Writes ``DIR/report.json`` (decision, coverage both ways, every aligned sentence pair with its
label and reasons) and ``DIR/report.html`` (side-by-side table), and prints a one-line verdict.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.subtitle_service import SubtitleError  # noqa: E402
from app.services.transcript_equivalence import TranscriptError  # noqa: E402
from app.services.transcript_equivalence.pipeline import compare_files  # noqa: E402

_COLOURS = {"same": "#e6f4ea", "partial": "#fff4d6", "contradiction": "#fde2e1",
            "different": "#eceff1", "unmatched": "#f3e5f5"}


def html_report(result: dict) -> str:
    srt, audio = result["subtitleUnits"], result["audioUnits"]
    rows = []
    events = [(p["srt"][0], p["audio"][0], "pair", p) for p in result["pairs"]]
    events += [(i, -1, "srt", srt[i]) for i in result["unmatched"]["subtitle"]]
    events += [(-1, j, "audio", audio[j]) for j in result["unmatched"]["audio"]]
    # Interleave unmatched sentences at their position on their own side.
    events.sort(key=lambda e: (e[0] if e[0] >= 0 else _nearest(result, audio_index=e[1]),
                               e[1] if e[1] >= 0 else 0))
    for _, _, kind, item in events:
        if kind == "pair":
            rows.append((item["label"], item["srtText"], item["audioText"],
                         f"cos {item['cosine']:.2f} · entail {item['entailSrtToAudio']:.2f}/"
                         f"{item['entailAudioToSrt']:.2f}" + "".join(f"<br>{html.escape(r)}"
                                                                  for r in item["reasons"])))
        elif kind == "srt":
            rows.append(("unmatched", item["text"], "", "only in the subtitle"))
        else:
            rows.append(("unmatched", "", item["text"], "only in the audio"))
    body = "\n".join(
        f'<tr style="background:{_COLOURS[label]}"><td>{label}</td><td>{html.escape(a)}</td>'
        f"<td>{html.escape(b)}</td><td>{note}</td></tr>" for label, a, b, note in rows)
    cov = result["coverage"]
    return f"""<!doctype html><meta charset="utf-8"><title>Transcript equivalence</title>
<style>body{{font:14px system-ui;margin:2rem;background:#fff;color:#111}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ccc;padding:.4rem;vertical-align:top}}</style>
<h1>{html.escape(result['decision'])}</h1><p>{html.escape(result['reason'])}</p>
<p>Coverage: subtitle {cov['subtitle']:.0%}, audio {cov['audio']:.0%}; mean similarity
{result['meanSimilarity']:.2f}; contradictions {result['contradictions']}.</p>
<p><small>{html.escape(result['scope'])}</small></p>
<table><tr><th>Label</th><th>Subtitle</th><th>Audio (transcribed)</th><th>Scores</th></tr>{body}</table>"""


def _nearest(result: dict, audio_index: int) -> float:
    """Place an audio-only sentence just after the subtitle sentence its neighbour matched."""
    before = [p["srt"][-1] for p in result["pairs"] if p["audio"][-1] < audio_index]
    return (before[-1] if before else -1) + 0.5


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--srt", type=Path, required=True)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--asr-model", default=None, help="faster-whisper model (default small.en)")
    args = parser.parse_args(argv)
    try:
        result = compare_files(args.srt, args.audio, asr_model=args.asr_model,
                               progress=lambda stage: print(f"… {stage}", file=sys.stderr))
    except (TranscriptError, SubtitleError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "report.json").write_text(json.dumps(result, indent=1))
    (args.output / "report.html").write_text(html_report(result))
    print(f"{result['decision']}: {result['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
