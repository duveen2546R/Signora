"""Translate SRT/VTT to Groq-generated, inventory-grounded ISL draft text."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.subtitle_service import SubtitleError
from app.services.subtitle_translation_service import (
    GroqModel, TranslationError, _atomic_json, play_order_csv, translate_subtitles, translation_text,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("subtitle", nargs="?", type=Path)
    parser.add_argument("--text-mode", choices=["paired", "original"], default="paired",
                        help="paired: original on line 1, shortened reference on line 2")
    parser.add_argument("--rolling", action="store_true", help="Enable partial overlapping roll-up deduplication")
    parser.add_argument("--limit", type=int, help="Translate first N units; retain others as not-processed")
    parser.add_argument("--output", type=Path, help="JSON output path; a readable .txt file is also written")
    parser.add_argument("--check", action="store_true", help="Check Groq credentials and model access without translating")
    parser.add_argument("--engine", choices=["groq", "rules"], default="groq",
                        help="rules: local rule-based glossing, no API key or network needed")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    checkpoint = None
    try:
        if args.check:
            model = GroqModel()
            print(json.dumps({**model.ready(), "apiKeys": model.key_count}, indent=2))
            return 0
        if not args.subtitle:
            parser.error("provide a subtitle file or --check")
        def progress(report):
            nonlocal checkpoint
            checkpoint = report
            processed = sum(u["status"] != "not-processed" for u in report["units"])
            print(f"Prepared {processed}/{report['totalUnits']} units ({report['status']})", file=sys.stderr)
            if report["units"] and report["units"][-1].get("validationIssues"):
                print("Validation: " + report["units"][-1]["validationIssues"][-1], file=sys.stderr)
            if args.output:
                _atomic_json(args.output, report)
        report = translate_subtitles(args.subtitle.name, args.subtitle.read_bytes(),
                                     text_mode=args.text_mode, rolling=args.rolling,
                                     limit=args.limit, progress=progress, engine=args.engine)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            args.output.with_suffix(".txt").write_text(translation_text(report), encoding="utf-8")
            # One row per clip in playing order, with the subtitle clock and FBX filename.
            args.output.with_suffix(".play-order.csv").write_text(play_order_csv(report), encoding="utf-8")
            print(str(args.output.resolve()))
        else:
            print(translation_text(report))
        # Validation failures are machine-visible even when a report could be produced.
        return 2 if any(u["status"] == "needs-review" for u in report["units"]) else 0
    except (TranslationError, SubtitleError, OSError, ValueError) as exc:
        if args.output and checkpoint is not None:
            try:
                _atomic_json(args.output, {**checkpoint, "status": "failed", "error": str(exc)})
            except OSError:
                print("Could not save the failed-job checkpoint.", file=sys.stderr)
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
