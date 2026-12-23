import pytest

from app.services.subtitle_service import build_translation_units, parse_subtitles
from app.services.youtube_captions import build_caption_units, parse_captions


def _srt(*cues):
    return "\n\n".join(f"{i}\n{start} --> {end}\n{text}" for i, (start, end, text) in enumerate(cues, 1)).encode()


def test_rolling_captions_are_signed_once():
    data = _srt(("00:00:01,000", "00:00:02,000", "Hello"), ("00:00:01,800", "00:00:03,000", "Hello world"))
    units = build_caption_units(parse_captions("x.srt", data))
    assert [unit.text for unit in units] == ["Hello world"]
    assert (units[0].start_ms, units[0].end_ms) == (1000, 3000)


@pytest.mark.parametrize("seconds,words", [(20, 50), (30, 10)])
def test_long_caption_is_split_into_short_units(seconds, words):
    data = _srt(("00:00:00,000", f"00:00:{seconds},000", " ".join(["caption"] * words)))
    units = build_caption_units(parse_captions("x.srt", data))
    assert len(units) > 1
    assert units[-1].end_ms == seconds * 1000
    assert sum(len(unit.text.split()) for unit in units) == words
    # A chunk closes at the first word boundary past the limit, so allow one word's duration.
    assert all(len(unit.text) <= 120 and unit.end_ms - unit.start_ms <= 8_000 + seconds * 1000 / words for unit in units)


def test_units_respect_punctuation_and_gap():
    data = _srt(("00:00:00,000", "00:00:01,000", "Hello."), ("00:00:01,050", "00:00:02,000", "Father"),
                ("00:00:03,000", "00:00:04,000", "Thank you"))
    assert [unit.text for unit in build_caption_units(parse_captions("x.srt", data))] == ["Hello.", "Father", "Thank you"]


def test_transcript_rules_stay_separate():
    """The shared parser must keep repeated cues and long units: other features compare its text."""
    data = _srt(("00:00:00,000", "00:00:10,000", "Again"), ("00:00:10,000", "00:00:20,000", "Again"))
    assert len(parse_subtitles("x.srt", data)) == 2
    assert len(parse_captions("x.srt", data)) == 1
    long = _srt(("00:00:00,000", "00:00:20,000", " ".join(["caption"] * 50)))
    assert len(build_translation_units(parse_subtitles("x.srt", long))) == 1
