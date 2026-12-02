from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import shutil

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services.transcript_equivalence import EQUIVALENT, NOT_EQUIVALENT, PARTIAL, pipeline
from app.services.transcript_equivalence.align import align
from app.services.transcript_equivalence.score import (
    fact_flags, label_pair, load_thresholds, negation_count, numbers, summarise,
)
from app.services.transcript_equivalence.segment import (
    STOPWORDS, normalize, split_sentences, srt_units, text_units,
)

SLOW = bool(os.environ.get("SIGNSURE_SLOW"))


class BagEmbedder:
    """Hashed bag of content words: cosine = word overlap, enough to exercise the alignment."""
    name = "fake-bag"

    def encode(self, texts):
        out = np.zeros((len(texts), 256))
        for row, text in enumerate(texts):
            for word in normalize(text).split():
                if word not in STOPWORDS:
                    out[row, int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1, norms)


class WordNli:
    """Entails when the hypothesis' content words are all in the premise; contradicts on a
    one-sided negation."""
    name = "fake-nli"

    def predict(self, pairs):
        rows = []
        for premise, hypothesis in pairs:
            if negation_count(premise) % 2 != negation_count(hypothesis) % 2:
                rows.append([0.9, 0.05, 0.05])
                continue
            p = {w for w in normalize(premise).split() if w not in STOPWORDS}
            h = {w for w in normalize(hypothesis).split() if w not in STOPWORDS}
            rows.append([0.02, 0.95, 0.03] if h <= p else [0.05, 0.1, 0.85])
        return np.asarray(rows)


STORY = ("The bakery opens at seven every morning. Maria bakes fresh bread for the village. "
         "Children stop by on their way to school. The baker gives them warm rolls. "
         "On Sundays the shop stays closed. Maria visits her sister in the city.")


def compare(srt_text, audio_text, **kwargs):
    return pipeline.compare_units(text_units(srt_text), text_units(audio_text),
                                  embedder=BagEmbedder(), nli=WordNli(), **kwargs)


def test_sentence_split_keeps_abbreviations_and_chunks_unpunctuated_text():
    assert split_sentences("Dr. Rao arrived. She sat down! Did it work?") == [
        "Dr. Rao arrived.", "She sat down!", "Did it work?"]
    chunks = split_sentences(" ".join(["word"] * 95))
    assert [len(c.split()) for c in chunks] == [40, 40, 15]


def test_srt_cues_are_rejoined_into_sentences_with_cue_clocks():
    srt = (b"1\n00:00:01,000 --> 00:00:02,000\nThe bakery opens\n\n"
           b"2\n00:00:02,100 --> 00:00:03,000\nat seven. Maria bakes\n\n"
           b"3\n00:00:03,100 --> 00:00:04,000\nfresh bread.\n\n"
           b"4\n00:00:04,100 --> 00:00:05,000\n[music]\n")
    units = srt_units("story.srt", srt)
    assert [u.text for u in units] == ["The bakery opens at seven.", "Maria bakes fresh bread."]
    assert (units[0].start_ms, units[0].end_ms) == (1000, 3000)
    assert (units[1].start_ms, units[1].end_ms) == (2100, 4000)


def test_identical_tellings_align_one_to_one_and_are_equivalent():
    result = compare(STORY, STORY)
    assert [(p["srt"], p["audio"]) for p in result["pairs"]] == [([i], [i]) for i in range(6)]
    assert result["coverage"] == {"subtitle": 1.0, "audio": 1.0}
    assert result["decision"] == EQUIVALENT


def test_a_sentence_split_in_two_aligns_as_a_merge():
    audio = STORY.replace("Maria bakes fresh bread for the village.",
                          "Maria bakes fresh bread. It is for the village.")
    result = compare(STORY, audio)
    assert {"srt": [1], "audio": [1, 2]}.items() <= {
        k: v for p in result["pairs"] if p["srt"] == [1] for k, v in p.items()}.items()
    assert result["decision"] == EQUIVALENT


def test_dropped_sentences_lower_subtitle_coverage_only():
    sentences = split_sentences(STORY)
    audio = " ".join(sentences[:2] + sentences[4:])
    result = compare(STORY, audio)
    assert result["unmatched"]["subtitle"] == [2, 3]
    assert result["coverage"]["audio"] == 1.0
    assert result["coverage"]["subtitle"] < 0.85
    assert result["decision"] == PARTIAL


def test_an_unrelated_telling_is_not_equivalent():
    other = ("The train left the station late. Passengers complained about the heat. "
             "A storm delayed every flight that evening.")
    result = compare(STORY, other)
    assert result["decision"] == NOT_EQUIVALENT
    assert result["coverage"]["subtitle"] < 0.5


def test_shuffled_telling_loses_coverage():
    sentences = split_sentences(STORY)
    result = compare(STORY, " ".join(sentences[::-1]))
    assert min(result["coverage"].values()) < 0.5


def test_number_swap_and_negation_flip_are_contradictions():
    assert fact_flags("The shop opens at 7.", "The shop opens at seven.") == []
    assert fact_flags("It costs 40 rupees.", "It costs fifty rupees.")[0].startswith("number")
    assert fact_flags("She can't swim.", "She can swim.") == ["negation on one side only"]
    assert numbers("on the 3rd of May, one of them paid 1,200") == {"3", "1", "1200"}


def test_extra_number_on_the_longer_side_is_not_a_contradiction():
    # Regression (calibration, office/audio_missing_third): a merged audio sentence added "at 8".
    assert fact_flags("Move to the third floor.", "Move to the third floor; movers come at 8.") == []
    assert fact_flags("Move to the third floor at 7.", "Move to the third floor at 8.") != []


@pytest.mark.parametrize("spoken, written", [
    # Regression: Whisper writes digits; these were flagged as contradictions in calibration.
    ("leaves at nine fifteen", "leaves at 9.15"),
    ("leaves at nine fifteen", "leaves at 9:15"),
    ("lasts about forty five minutes", "lasts about 45 minutes"),
    ("soak one cup for thirty minutes", "soak 1 cup for 30 minutes"),
    ("scored two hundred runs", "scored 200 runs"),
    ("more than eight thousand books", "more than 8,000 books"),
    ("two hundred and five people", "205 people"),
    ("a hundred years ago", "100 years ago"),
])
def test_spoken_and_written_numbers_agree(spoken, written):
    assert numbers(spoken) == numbers(written)
    assert fact_flags(spoken, written) == []
    for audio in (STORY.replace("seven", "nine"), STORY.replace("stays closed", "does not stay closed")):
        result = compare(STORY, audio)
        assert result["contradictions"] == 1
        assert result["decision"] == PARTIAL


def test_one_sided_entailment_is_partial_and_names_the_longer_side():
    thresholds = load_thresholds()["thresholds"]
    pair = {"cosine": 0.8, "entailSrtToAudio": 0.9, "entailAudioToSrt": 0.1,
            "contradiction": 0.0, "factFlags": []}
    assert label_pair(pair, thresholds) == ("partial", ["the subtitle says more than the audio"])
    pair.update(entailSrtToAudio=0.1, entailAudioToSrt=0.9)
    assert label_pair(pair, thresholds)[1] == ["the audio says more than the subtitle"]


def test_decision_boundaries():
    # Fixed values, independent of whatever calibration last wrote to thresholds.json.
    t = {**load_thresholds()["thresholds"], "coverage_equivalent": 0.85, "coverage_partial": 0.5,
         "similarity_equivalent": 0.7}
    thresholds = {"thresholds": t}
    units = text_units("Alpha beta gamma. Delta epsilon zeta.")
    same = {"cosine": 0.95, "entailSrtToAudio": 0.9, "entailAudioToSrt": 0.9,
            "contradiction": 0.0, "factFlags": [], "srt": [0], "audio": [0]}
    both = [same, {**same, "srt": [1], "audio": [1]}]
    assert summarise(units, units, both, thresholds)["decision"] == EQUIVALENT
    # Half the content uncovered on each side: exactly at the partial threshold.
    assert summarise(units, units, both[:1], thresholds)["decision"] == PARTIAL
    assert summarise(units, units, both[:1], {"thresholds": {**t, "coverage_partial": 0.51}}
                     )["decision"] == NOT_EQUIVALENT
    assert summarise(units, units, [], thresholds)["decision"] == NOT_EQUIVALENT
    low = [{**p, "cosine": t["similarity_equivalent"] - 0.01, "entailSrtToAudio": 0.9} for p in both]
    assert summarise(units, units, low, thresholds)["decision"] == PARTIAL


def test_alignment_skips_when_nothing_is_similar_enough():
    srt, audio = text_units("Red apples fall."), text_units("Blue whales sing.")
    result = align(srt, audio, BagEmbedder(), gap=0.3)
    assert result.matches == [] and result.srt_unmatched == [0] and result.audio_unmatched == [0]


def test_api_round_trip(tmp_path, monkeypatch):
    from app.api.v1 import transcript_equivalence as router
    from app.main import app

    monkeypatch.setattr(settings, "transcript_dir", tmp_path)
    transcript = {"model": "fake", "language": "en", "durationS": 6.0,
                  "segments": [{"text": STORY, "startMs": 0, "endMs": 6000, "avgLogprob": -0.2}]}
    monkeypatch.setattr(router.asr, "transcribe", lambda path, **_: transcript)
    monkeypatch.setattr(router, "_models", lambda: {"embedder": BagEmbedder(), "nli": WordNli()})
    srt = b"1\n00:00:01,000 --> 00:00:09,000\n" + STORY.encode() + b"\n"
    client = TestClient(app)
    response = client.post("/api/v1/transcript-equivalence",
                           files={"subtitle": ("story.srt", io.BytesIO(srt)),
                                  "audio": ("story.wav", io.BytesIO(b"RIFF0000"))})
    assert response.status_code == 202, response.text
    job = client.get(f"/api/v1/transcript-equivalence/{response.json()['id']}").json()
    assert job["status"] == "done", job
    assert job["result"]["decision"] == EQUIVALENT
    assert job["audioFilename"] == "story.wav"
    bad = client.post("/api/v1/transcript-equivalence",
                      files={"subtitle": ("story.srt", io.BytesIO(srt)),
                             "audio": ("story.exe", io.BytesIO(b"x"))})
    assert bad.status_code == 400
    assert client.get("/api/v1/transcript-equivalence/not-a-uuid").status_code == 404


@pytest.mark.skipif(not SLOW or not shutil.which("say"), reason="set SIGNSURE_SLOW=1 on macOS (TTS + real models)")
def test_real_models_on_spoken_story(tmp_path):
    audio = tmp_path / "story.aiff"
    subprocess.run(["say", "-o", str(audio), STORY], check=True)
    srt = tmp_path / "story.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:09,000\n" + STORY + "\n")
    same = pipeline.compare_files(srt, audio)
    assert same["decision"] == EQUIVALENT, json.dumps(same["pairs"], indent=1)
    srt.write_text("1\n00:00:00,000 --> 00:00:09,000\nThe train left the station late. "
                   "Passengers complained about the heat all the way to the coast.\n")
    assert pipeline.compare_files(srt, audio)["decision"] == NOT_EQUIVALENT
