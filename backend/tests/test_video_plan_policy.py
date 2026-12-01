import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.v1.video import youtube_video_id
from app.core.db import Base
from app.models import Gloss, SignClip
from app.services.video_plan_service import resolve_caption


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as value:
        yield value


def add(session, name, english=""):
    gloss = Gloss(name=name, english=english)
    session.add(gloss)
    session.flush()
    session.add(SignClip(
        gloss_id=gloss.id, rig_digest="d" * 16, take=1, is_canonical=True,
        source_csv="x.fbx", clip_path="x.signclip", content_hash=name.lower(),
        fps=60, frame_count=60, duration=1, byte_size=1, qc={},
    ))
    session.flush()


def test_caption_policy_removes_articles_but_keeps_content_sign(session):
    add(session, "FATHER", "father")
    result = resolve_caption(session, "the father")
    assert result.status == "literal-preview"
    assert [item.gloss for item in result.items] == ["FATHER"]


def test_educational_caption_preserves_a_and_an(session):
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        add(session, letter)
    add(session, "USE", "use")
    result = resolve_caption(session, "use a or an", preserve_articles=True)
    assert result.status == "literal-preview"
    assert [item.gloss for item in result.items] == ["USE", "A", "O", "R", "A", "N"]


def test_educational_caption_plays_available_single_letter_recordings(session):
    for letter in "BIOU":
        add(session, letter)
    for word in ("b", "B", "i", "o", "u"):
        result = resolve_caption(session, word, preserve_articles=True)
        assert result.status == "literal-preview"
        assert [item.gloss for item in result.items] == [word.upper()]


def test_video_caption_uses_available_single_letters_without_article_mode(session):
    for letter in "IS":
        add(session, letter)
    result = resolve_caption(session, "i s")
    assert result.status == "literal-preview"
    assert [item.gloss for item in result.items] == ["I", "S"]


@pytest.mark.parametrize("word, gloss", [("woman", "WOMEN"), ("we're", "WE"), ("we’re", "WE")])
def test_requested_literal_word_substitutions(session, word, gloss):
    add(session, gloss)
    result = resolve_caption(session, word)
    assert result.status == "literal-preview"
    assert [item.gloss for item in result.items] == [gloss]


def test_past_tense_were_is_not_replaced_by_we(session):
    add(session, "WE")
    result = resolve_caption(session, "were")
    assert not any(item.gloss == "WE" for item in result.items)


@pytest.mark.parametrize("word,gloss", [("woman", "WOMEN"), ("vowel", "VOWELS"), ("verb", "VERBS"), ("love", "LOVER")])
def test_similar_recording_is_labelled_for_review(session, word, gloss):
    add(session, gloss)
    result = resolve_caption(session, word, preserve_articles=True)
    assert [item.gloss for item in result.items] == [gloss]
    assert any(i['code'] == 'similar-sign-preview' for i in result.issues)


def test_video_article_teaching_keeps_forms_but_ordinary_article_is_omitted(session):
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        add(session, letter)
    add(session, "USE", "use")
    add(session, "BOOK", "book")
    teaching = resolve_caption(session, "we use a or an")
    assert any(i.gloss == 'A' for i in teaching.items)
    assert any(i.get('code') == 'educational-article-preview' for i in teaching.issues)
    ordinary = resolve_caption(session, "a book")
    assert [i.gloss for i in ordinary.items] == ['BOOK']


def test_educational_caption_uses_number_one_recording(session):
    add(session, "1")
    for letter in "ONE":
        add(session, letter)
    result = resolve_caption(session, "one", preserve_articles=True)
    assert [item.gloss for item in result.items] == ["1"]
    assert not result.items[0].fingerspelled


@pytest.mark.parametrize("word, digit", [
    ("zero", "0"), ("one", "1"), ("two", "2"), ("three", "3"),
    ("four", "4"), ("five", "5"), ("six", "6"), ("seven", "7"),
    ("eight", "8"), ("nine", "9"), ("ten", "10"),
    ("hundred", "100"), ("thousand", "1000"),
])
def test_video_caption_uses_available_number_recording(session, word, digit):
    add(session, digit)
    result = resolve_caption(session, word, preserve_articles=True)
    assert [item.gloss for item in result.items] == [digit]
    assert not result.items[0].fingerspelled


def test_unknown_word_skips_whole_unit_when_alphabet_is_incomplete(session):
    add(session, "FATHER", "father")
    add(session, "X", "")
    result = resolve_caption(session, "father xyz")
    assert result.status == "unsupported"
    assert result.items == []
    assert result.unmapped == ["xyz"]


def test_fingerspelling_is_allowed_only_with_complete_alphabet(session):
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        add(session, letter)
    result = resolve_caption(session, "cat")
    assert [item.gloss for item in result.items] == ["C", "A", "T"]
    assert all(item.fingerspelled for item in result.items)


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "https://youtu.be/dQw4w9WgXcQ?t=2",
    "https://www.youtube.com/shorts/dQw4w9WgXcQ",
    "dQw4w9WgXcQ",
])
def test_youtube_url_forms(url):
    assert youtube_video_id(url) == "dQw4w9WgXcQ"


def test_non_youtube_url_is_rejected():
    with pytest.raises(ValueError):
        youtube_video_id("https://example.com/watch?v=dQw4w9WgXcQ")
