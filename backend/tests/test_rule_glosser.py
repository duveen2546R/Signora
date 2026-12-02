import pytest

from app.services.rule_glosser import WITHHELD, gloss_unit, read_alternatives
from app.services.sign_inventory_service import SignInventory
from app.services.subtitle_service import TranslationUnit
from app.services.subtitle_translation_service import translate_units, translation_text


def unit(text, ordinal=0):
    return TranslationUnit(ordinal, 0, 1000, text, text.lower(), [str(ordinal)],
                           [{"id": str(ordinal), "text": text, "referenceText": "", "startMs": 0, "endMs": 1000}])


def gloss(text):
    report = translate_units([unit(text)], engine="rules")
    return report["units"][0]


@pytest.mark.parametrize("text,expected", [
    ("Hi, everybody and welcome to this video.", "HI EVERYBODY WELCOME THIS VIDEO"),
    ("‘d’ consonant.", "fs-D | fs-C fs-O fs-N fs-S fs-O fs-N fs-A fs-N fs-T"),
    ("‘e’ is a vowel.", "fs-E | VOWELS"),
    ("There are five main vowels.", "5 MAIN VOWELS"),
    ("Now all English words have vowels.", "NOW ALL ENGLISH WORD MANY HAVE VOWELS"),
    ("Let’s look at these words.", "LOOK THESE WORD"),
    ("And the rest are consonants.", "ALL OTHER | fs-C fs-O fs-N fs-S fs-O fs-N fs-A fs-N fs-T fs-S"),
    ("‘y’ sounds like ‘e’.", "fs-Y | SOUND LIKE | fs-E"),
    ("One more time, faster.", "1 MORE TIME FAST"),
    ("Okay, and that’s the end of this video. Thank you.", "OKAY THAT END THIS VIDEO / THANKYOU"),
    ("I’m not a student.", "ME STUDENT NOT"),
    ("Good morning everybody.", "GOOD_MORNING EVERYBODY"),
])
def test_rules_follow_the_meaning_first_policy(text, expected):
    row = gloss(text)
    assert row["translationText"] == expected
    assert row["sourceText"] == text


def test_rules_never_spell_grammar_numbers_or_words_with_signs():
    row = gloss("Now, in the English alphabet, there are twenty-six letters.")
    assert "2 6" in row["translationText"]
    assert row["fingerspelledWords"] == ["ALPHABET", "LETTERS"]
    assert not {"THE", "ARE", "THERE", "TWENTYSIX"} & set(row["fingerspelledWords"])


def test_quoted_words_and_chants_are_literal_but_quoted_sentences_are_glossed():
    assert gloss("The first word is “cat”.")["translationText"] == "FIRST WORD | fs-C fs-A fs-T"
    chant = gloss("“a, e, i, o, u and sometimes y.”")
    assert chant["translationText"] == "fs-A | fs-E | fs-I | fs-O | fs-U | SOMETIME | fs-Y"


def test_verbs_and_adverbs_ending_in_s_get_no_many_and_sounds_stay_letters():
    row = gloss("Usually, if ‘y’ comes at the beginning of a word, or if it makes a /u/ sound.")
    text = row["translationText"]
    assert "COME MANY" not in text and "MAKE MANY" not in text and "US" not in text.split()
    assert "fs-U" in text


def test_contractions_are_not_confused_with_real_words():
    assert gloss("We’ll talk later.")["translationText"] == "WE TALK LATER"
    assert gloss("Well, we were late.")["translationText"].startswith("WELL")


def test_questions_move_the_question_word_to_the_end():
    row = gloss("What is your name?")
    assert row["translationText"] == "YOUR NAME WHAT"
    assert row["draft"]["sentenceType"] == "wh"


def test_dropped_and_swapped_words_are_reported_for_review():
    row = gloss("Actually, I said the rest are consonants.")
    assert "actually" in row["droppedWords"]
    assert "said -> SAY" in row["alternativesUsed"] and "the rest -> ALL OTHER" in row["alternativesUsed"]


def test_whole_lesson_needs_no_model_or_key(monkeypatch):
    from app.core.config import settings
    from pydantic import SecretStr
    monkeypatch.setattr(settings, "groq_api_key", SecretStr(""))
    units = [unit(t, i) for i, t in enumerate(["‘c’ is a consonant.", "‘g’ consonant.", "‘k’ consonant."])]
    report = translate_units(units, engine="rules")
    assert report["provider"] == "rules" and report["localOnly"] is True and report["status"] == "complete"
    assert report["spelledTerms"][0] == {"word": "CONSONANT", "count": 3, "ordinals": [0, 1, 2]}
    assert "CONSONANT ×3" in translation_text(report)


def test_alternatives_file_only_names_real_library_signs():
    signs = set(SignInventory.read().filenames) - WITHHELD
    table = read_alternatives()
    assert table[("the", "rest")] == ["ALL", "OTHER"] and table[("there", "are")] == []
    for words, glosses in table.items():
        assert set(glosses) <= signs, (words, glosses)


def test_rule_draft_passes_the_same_validator_as_model_output():
    inventory = SignInventory.read()
    from app.services.subtitle_translation_service import validate_draft
    for text in ["So, we have the main vowels: ‘a’, ’e’, ‘i’, ‘o’, ‘u’.", "In the word, “why”, the letter ‘y’ sounds like ‘i’."]:
        result = gloss_unit(unit(text), inventory)
        validate_draft(result["draft"], unit(text), inventory, set(inventory.filenames) - WITHHELD)


def test_api_runs_the_rules_engine_without_a_key(monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from pydantic import SecretStr
    from app.api.v1 import subtitle_translation as endpoint
    from app.core.config import settings
    monkeypatch.setattr(settings, "base_dir", tmp_path)
    monkeypatch.setattr(settings, "groq_api_key", SecretStr(""))
    app = FastAPI()
    app.include_router(endpoint.router)
    client = TestClient(app)
    srt = "1\n00:00:01,000 --> 00:00:02,000\n‘e’ is a vowel.\n".encode()
    created = client.post("/subtitle-translations", files={"subtitle": ("x.srt", srt)},
                          data={"engine": "rules", "text_mode": "original"})
    assert created.status_code == 202 and created.json()["localOnly"] is True
    result = client.get(f"/subtitle-translations/{created.json()['id']}").json()
    assert result["status"] == "complete" and result["units"][0]["translationText"] == "fs-E | VOWELS"
    assert client.post("/subtitle-translations", files={"subtitle": ("x.srt", srt)},
                       data={"engine": "other"}).status_code == 422


def test_play_order_lists_clips_in_sequence_with_pauses_and_clock():
    from app.services.subtitle_translation_service import play_order, play_order_csv
    units = [unit("‘e’ is a vowel.", 0), unit("Okay, and that’s the end of this video. Thank you.", 1)]
    report = translate_units(units, engine="rules")
    rows = play_order(report)
    assert [(r["item"], r["gloss"], r["filename"]) for r in rows[:3]] == [
        ("letter", "E", "e_01.fbx"), ("pause-word", "", ""), ("sign", "VOWELS", "vowels_01.fbx")]
    assert [r["step"] for r in rows] == list(range(1, len(rows) + 1))
    assert rows[0]["start"] == "00:00:00,000" and rows[0]["subtitle"] == 1
    assert ("pause-phrase", "") in [(r["item"], r["filename"]) for r in rows]
    assert rows[-1]["gloss"] == "THANKYOU" and rows[-1]["filename"] == "thankyou_01.fbx"
    assert play_order_csv(report).splitlines()[0] == "step,subtitle,start,end,item,gloss,filename,word,source_text"
