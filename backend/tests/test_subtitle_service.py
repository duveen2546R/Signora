import pytest

from app.services.subtitle_service import SubtitleError, build_translation_units, parse_subtitles


def test_srt_parses_bom_multiline_and_deduplicates_rolling_captions():
    data = ("\ufeff1\n00:00:01,000 --> 00:00:02,000\nHello\n\n"
            "2\n00:00:01,800 --> 00:00:03,000\nHello world\n").encode()
    cues = parse_subtitles("captions.srt", data, rolling=True)
    assert [cue.text for cue in cues] == ["Hello", "world"]
    units = build_translation_units(cues)
    assert [u.text for u in units] == ["Hello", "world"]
    assert units[0].start_ms == 1000 and units[-1].end_ms == 3000


def test_webvtt_handles_voice_tags_settings_and_non_speech():
    data = b"""WEBVTT\n\nintro\n00:00.000 --> 00:01.000 align:start\n<v Sam>Hello &amp; welcome</v>\n\n00:01.100 --> 00:02.000\n[Music]\n"""
    cues = parse_subtitles("captions.vtt", data)
    assert [(cue.text, cue.speaker) for cue in cues] == [("Hello & welcome", "Sam")]


@pytest.mark.parametrize("name,data", [
    ("captions.txt", b"text"),
    ("captions.srt", b"1\n00:00:02,000 --> 00:00:01,000\nWrong\n"),
    ("captions.srt", b"1\n00:00:02,000 -->\nWrong\n"),
])
def test_invalid_subtitles_are_rejected(name, data):
    with pytest.raises(SubtitleError):
        parse_subtitles(name, data)


def test_unit_boundaries_respect_punctuation_speaker_and_gap():
    data = b"""WEBVTT\n\n00:00.000 --> 00:01.000\nHello.\n\n00:01.050 --> 00:02.000\nFather\n\n00:03.000 --> 00:04.000\nThank you\n"""
    units = build_translation_units(parse_subtitles("x.vtt", data))
    assert [unit.text for unit in units] == ["Hello.", "Father", "Thank you"]


def test_long_caption_keeps_real_timestamps_instead_of_inventing_word_alignment():
    text = " ".join(["caption"] * 50)
    data = f"1\n00:00:00,000 --> 00:00:20,000\n{text}\n".encode()
    units = build_translation_units(parse_subtitles("x.srt", data))
    assert len(units) == 1
    assert units[0].text == text
    assert (units[0].start_ms, units[0].end_ms) == (0, 20_000)


def test_paired_lines_missing_separator_and_repetitions_preserve_source():
    data = ("6\n00:00:14,619 --> 00:00:18,983\n“I’m not a student”.\ni m not a student\n"
            "7\n00:00:18,983 --> 00:00:21,377\n‘Not’ means it’s not true.\nnot mean not true\n\n"
            "8\n00:00:21,377 --> 00:00:23,000\n“I’m not a student”.\ni m not a student\n\n"
            "9\n00:00:23,000 --> 00:00:25,000\n“I’m not a student”.\ni m not a student\n").encode()
    cues = parse_subtitles("lesson.srt", data, text_mode="paired")
    assert [c.cue_id for c in cues] == ["6", "7", "8", "9"]
    assert cues[0].text == "“I’m not a student”."
    assert cues[0].reference_text == "i m not a student"
    assert cues[1].start_ms == 18_983
    assert "Recovered" in cues[1].diagnostics[0]
    units = build_translation_units(cues)
    assert [u.cue_ids for u in units] == [["6"], ["7"], ["8"], ["9"]]
    assert "i'm" in units[0].normalized_text


def test_original_mode_keeps_both_wrapped_lines_and_paired_mode_is_explicit():
    data = b"1\n00:00:00,000 --> 00:00:02,000\nThe first half\nand the second half.\n"
    assert parse_subtitles("x.srt", data)[0].text == "The first half and the second half."
    paired = parse_subtitles("x.srt", data, text_mode="paired")[0]
    assert paired.text == "The first half"
    assert paired.reference_text == "and the second half."


def test_identical_overlapping_captions_survive_even_in_rolling_mode():
    data = b"1\n00:00:00,000 --> 00:00:02,000\nRepeat.\n\n2\n00:00:01,900 --> 00:00:03,000\nRepeat.\n"
    assert len(parse_subtitles("x.srt", data, rolling=True)) == 2


def test_complete_sentence_groups_across_three_cues_with_source_anchors():
    data = b"1\n00:00:00,000 --> 00:00:04,000\nWe discuss pronouns,\n\n2\n00:00:04,000 --> 00:00:06,000\nbe verbs,\n\n3\n00:00:06,000 --> 00:00:10,000\nand the word not.\n"
    units = build_translation_units(parse_subtitles("x.srt", data))
    assert len(units) == 1 and units[0].cue_ids == ["1", "2", "3"]
    assert [(c["startMs"], c["endMs"]) for c in units[0].source_cues] == [(0, 4000), (4000, 6000), (6000, 10000)]
