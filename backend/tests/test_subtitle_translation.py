import copy
import json
import io
from urllib.error import HTTPError, URLError

from pydantic import SecretStr

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import subtitle_translation as endpoint
from app.core.config import settings
from app.services.sign_inventory_service import SignInventory
from app.services.subtitle_service import TranslationUnit
from app.services.subtitle_translation_service import (
    GroqModel, ProviderError, TranslationDraft, TranslationError, groq_schema, category_denial_candidate, semantic_review_risks, translate_units, translation_text, validate_draft,
)


def source(text="I am not a student."):
    return TranslationUnit(0, 1000, 2500, text, text.lower(), ["1"],
                           [{"id": "1", "text": text, "referenceText": "i m not student",
                             "startMs": 1000, "endMs": 2500}])


def candidate(text="I am not a student."):
    return {"meaning": "The speaker is not a student.", "sentenceType": "negative", "metaLinguistic": False,
            "facts": [{"source": text, "meaning": "The speaker denies being a student.", "clauseIndices": [0]}],
            "clauses": [{"meaning": "The speaker is not a student.", "signs": [
                {"gloss": "ME", "mode": "sign"}, {"gloss": "STUDENT", "mode": "sign"},
                {"gloss": "NOT", "mode": "sign"}], "requiredFeatures": ["review negation scope"],
                "missingConcepts": []}], "unresolved": []}


class FakeModel:
    def __init__(self, answers=None):
        self.answers = answers or [candidate()]
        self.calls = []

    def ready(self):
        return {"model": "test-groq", "provider": "groq", "created": 123, "localOnly": False}

    def generate(self, messages, schema):
        self.calls.append((copy.deepcopy(messages), schema))
        return copy.deepcopy(self.answers[min(len(self.calls) - 1, len(self.answers) - 1)])


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "translation_cache_dir", tmp_path / "cache")
    monkeypatch.setattr(settings, "base_dir", tmp_path)
    monkeypatch.setattr(settings, "groq_api_key", SecretStr("test-key"))
    # Never let a developer's real extra keys from .env leak into tests.
    monkeypatch.setattr(settings, "groq_api_key_2", SecretStr(""))
    monkeypatch.setattr(settings, "groq_api_key_3", SecretStr(""))


def test_manifest_is_complete_declared_vocabulary_not_an_assertion_of_motion():
    inventory = SignInventory.read()
    assert len(inventory.filenames) == 434
    assert set("ABCDEFGHIJKLMNOPQRSTUVWXYZ").issubset(inventory.filenames)
    entries = inventory.candidates("I'm not a student")
    assert {"ME", "STUDENT", "NOT"}.issubset({e["gloss"] for e in entries})
    assert all(e["meaningUnverified"] for e in entries)
    assert next(e for e in entries if e["gloss"] == "I")["ambiguous"]


def test_output_keeps_timestamp_order_and_resolves_only_real_filenames():
    model = FakeModel()
    units = [source(), TranslationUnit(1, 3000, 4500, source().text, "", ["2"])]
    report = translate_units(units, model=model)
    assert report["status"] == "complete"
    assert report["reviewStatus"] == "unreviewed" and report["summary"]["approvedUnits"] == 0
    assert [(r["startMs"], r["endMs"]) for r in report["units"]] == [(1000, 2500), (3000, 4500)]
    assert report["units"][0]["translationText"] == "ME STUDENT NOT"
    assert report["units"][0]["filenames"] == ["me_01.fbx", "student_01.fbx", "not_01.fbx"]
    assert report["units"][0]["sourceCues"][0]["referenceText"] == "i m not student"
    assert "fluent signer review" in translation_text(report)


def test_unknown_sign_is_rejected_then_corrected_in_one_retry():
    bad = candidate()
    bad["clauses"][0]["signs"][1]["gloss"] = "UNRECORDED_STUDENT"
    model = FakeModel([bad, candidate()])
    report = translate_units([source()], model=model)
    assert len(model.calls) == 2
    assert report["units"][0]["status"] == "machine-gloss-preview"
    assert "UNRECORDED_STUDENT" not in report["units"][0]["glosses"]


def test_repeated_failure_does_not_publish_partial_sign_text():
    bad = candidate()
    bad["clauses"][0]["signs"][0]["gloss"] = "INVENTED"
    report = translate_units([source()], model=FakeModel([bad]))
    assert report["units"][0]["status"] == "needs-review"
    assert "translationText" not in report["units"][0]


@pytest.mark.parametrize("kind", ["missing-source", "invalid-fact", "negation", "unknown-clause", "letter"])
def test_semantic_and_structure_failures_are_visible(kind):
    raw = candidate()
    if kind == "missing-source": raw["facts"][0]["source"] = "student"
    if kind == "invalid-fact": raw["facts"][0]["source"] = "invented sentence"
    if kind == "negation": raw["meaning"] = "The speaker is a student."
    if kind == "unknown-clause": raw["facts"][0]["clauseIndices"] = [7]
    if kind == "letter": raw["clauses"][0]["signs"][1]["mode"] = "letter"
    with pytest.raises(TranslationError):
        validate_draft(raw, source(), SignInventory.read(), {"ME", "STUDENT", "NOT"})


def test_missing_concept_is_retained_as_unresolved_instead_of_dropped():
    raw = candidate()
    raw["clauses"][0]["missingConcepts"] = ["student identity not verified"]
    report = translate_units([source()], model=FakeModel([raw]))
    assert report["units"][0]["status"] == "needs-review"
    assert report["units"][0]["unresolved"] == ["student identity not verified"]


def spelling_candidate(word="ARTICLE", text="Read this article."):
    raw = candidate(text)
    raw["meaning"] = "Read this written article."
    raw["sentenceType"] = "instruction"
    raw["facts"][0]["meaning"] = raw["meaning"]
    raw["clauses"][0].update(meaning=raw["meaning"], signs=[
        {"gloss": "READ", "mode": "sign"}, {"gloss": "THIS", "mode": "sign"},
        {"gloss": word, "mode": "fingerspell", "spellingPurpose": "essential-concept"}], requiredFeatures=[])
    return raw


def test_missing_word_fingerspelling_expands_in_order_and_preserves_filename_mapping():
    model = FakeModel([spelling_candidate()])
    report = translate_units([source("Read this article.")], model=model)
    row = report["units"][0]
    assert report["fallbackPolicy"] == "essential-only"
    assert row["translationText"] == "READ THIS | fs-A fs-R fs-T fs-I fs-C fs-L fs-E"
    assert row["fingerspelledWords"] == ["ARTICLE"]
    token_schema = model.calls[0][1]["$defs"]["SignToken"]
    branches = {b["properties"]["mode"]["enum"][0]: b for b in token_schema["anyOf"]}
    assert set(branches) == {"sign", "letter", "fingerspell"}
    assert "IS" not in branches["sign"]["properties"]["gloss"]["enum"]
    assert "enum" not in branches["fingerspell"]["properties"]["gloss"]
    assert "ARTICLE" in json.loads(model.calls[0][0][1]["content"])["spellingWords"]
    assert row["filenames"][-7:] == [f"{c.lower()}_01.fbx" for c in "ARTICLE"]
    assert (row["startMs"], row["endMs"]) == (1000, 2500)
    # Cache retains the complete word request and expands it again on reuse.
    assert translate_units([source("Read this article.")], model=FakeModel())["units"][0]["fingerspelledWords"] == ["ARTICLE"]


def simple_draft(text, signs):
    raw = candidate(text)
    raw.update(meaning=text, sentenceType="statement")
    raw["facts"][0]["meaning"] = text
    raw["clauses"][0].update(meaning=text, signs=signs, requiredFeatures=[])
    return raw


def test_classification_preserves_relationship_and_separates_a_from_article():
    text = "'A' is an article."
    raw = simple_draft(text, [{"gloss": "A", "mode": "fingerspell", "spellingPurpose": "essential-concept"},
                              {"gloss": "ARTICLE", "mode": "fingerspell", "spellingPurpose": "essential-concept"}])
    row = translate_units([source(text)], model=FakeModel([raw]))["units"][0]
    assert row["candidatePattern"] == {"id": "english-word-classification-example-v1", "reviewStatus": "unreviewed"}
    assert row["meaning"] == "The English word 'A' is an example of the grammatical category ARTICLE."
    assert row["draft"]["metaLinguistic"] is True
    assert row["status"] == "needs-review"
    assert row["translationText"] == "ENGLISH WORD | fs-A | fs-A fs-R fs-T fs-I fs-C fs-L fs-E | EXAMPLE"
    assert row["fingerspelledWords"] == ["A", "ARTICLE"]
    groups = [n for n in row["sequence"] if n["type"] == "fingerspell"]
    assert [g["text"] for g in groups] == ["A", "ARTICLE"]
    assert [letter["gloss"] for letter in groups[1]["letters"]] == list("ARTICLE")
    assert all(n["durationMs"] is None for n in row["sequence"] if n["type"] == "boundary")
    assert "IS" not in row["glosses"] and "AN" not in row["glosses"]
    assert "EXAMPLE" in row["glosses"]


@pytest.mark.parametrize("text", ["Read this article.", "'John' is a student.",
                                  "'A' is not an article.", "Is 'A' an article?", "'A' was an article."])
def test_grammar_candidate_does_not_rewrite_other_senses_or_sentence_types(text):
    from app.services.subtitle_translation_service import word_classification_candidate
    assert word_classification_candidate(text, SignInventory.read()) is None


def test_grammar_candidate_does_not_claim_an_example_is_a_definition():
    text = "'A' is an article."
    raw = simple_draft(text, [{"gloss": "ARTICLE", "mode": "fingerspell", "spellingPurpose": "essential-concept"}])
    raw["introducedTerms"] = [{"term": "article", "kind": "definition",
                               "definitionText": text, "definitionOrdinal": 0}]
    report = translate_units([source(text)], model=FakeModel([raw]))
    assert report["termContext"][0]["kind"] == "label"
    assert report["units"][0]["modelDraft"]["introducedTerms"][0]["kind"] == "definition"


def test_word_and_phrase_boundaries_are_not_added_inside_fingerspelled_words():
    text = "Read this article. Another article."
    raw = spelling_candidate(text=text)
    raw["clauses"].append(copy.deepcopy(raw["clauses"][0]))
    raw["facts"][0]["clauseIndices"] = [0, 1]
    report = translate_units([source(text)], model=FakeModel([raw]))
    row = report["units"][0]
    assert [n["level"] for n in row["sequence"] if n["type"] == "boundary"] == ["word", "phrase", "word"]
    assert row["translationText"].count("/") == 1
    assert all(len(n["letters"]) == 7 for n in row["sequence"] if n["type"] == "fingerspell")
    # The compatibility clip list contains assets only, never a fake pause gloss.
    sequence_glosses = []
    for n in row["sequence"]:
        if n["type"] == "sign": sequence_glosses.append(n["gloss"])
        if n["type"] == "fingerspell": sequence_glosses.extend(l["gloss"] for l in n["letters"])
    assert sequence_glosses == row["glosses"]


def test_term_definition_before_label_is_carried_beyond_neighboring_captions():
    texts = ["A, an and the are small English words used before nouns.",
             "We call these words articles.", *["Next example."] * 5, "Remember articles."]
    units = [TranslationUnit(i, i * 2000, (i + 1) * 2000, text, text.lower(), [str(i)])
             for i, text in enumerate(texts)]
    answers = [simple_draft(text, [{"gloss": "WORD", "mode": "sign"}]) for text in texts]
    answers[1]["introducedTerms"] = [{"term": "articles", "kind": "definition",
                                      "definitionText": texts[0], "definitionOrdinal": 0}]
    model = FakeModel(answers)
    report = translate_units(units, model=model)
    data = json.loads(model.calls[-1][0][1]["content"])
    assert all(u["ordinal"] > 0 for u in data["earlierSource"])
    assert data["termContext"][0]["definitionText"] == texts[0]
    assert data["termContext"][0]["definitionOrdinal"] == 0
    assert data["termContext"][0]["reviewStatus"] == "unreviewed"
    assert report["units"][-1]["contextTerms"][0]["term"] == "articles"
    assert [(r["startMs"], r["endMs"]) for r in report["units"]] == [(u.start_ms, u.end_ms) for u in units]


@pytest.mark.parametrize("failure", ["future", "invented-excerpt", "invented-term"])
def test_term_memory_requires_real_earlier_source(failure):
    previous = source("Small words used before nouns.")
    current = TranslationUnit(1, 3000, 5000, "These are called articles.", "", ["2"])
    raw = simple_draft(current.text, [{"gloss": "WORD", "mode": "sign"}])
    term = {"term": "articles", "kind": "definition", "definitionText": previous.text, "definitionOrdinal": 0}
    if failure == "future": term["definitionOrdinal"] = 2
    if failure == "invented-excerpt": term["definitionText"] = "A fabricated explanation."
    if failure == "invented-term": term["term"] = "adverbs"
    raw["introducedTerms"] = [term]
    with pytest.raises(TranslationError):
        validate_draft(raw, current, SignInventory.read(), {"WORD"}, earlier_units=[previous])


def test_ungrouped_letters_cannot_be_used_for_a_whole_word():
    raw = spelling_candidate()
    raw["clauses"][0]["signs"][-1:] = [{"gloss": l, "mode": "letter"} for l in "ARTICLE"]
    with pytest.raises(TranslationError, match="ungrouped letters"):
        validate_draft(raw, source("Read this article."), SignInventory.read(), set(SignInventory.read().filenames))


def test_missing_letter_rejects_whole_word_without_partial_fingerspelling():
    original = SignInventory.read()
    inventory = SignInventory({g: f for g, f in original.filenames.items() if g != "R"}, "missing-r")
    report = translate_units([source("Read this article.")], model=FakeModel([spelling_candidate()]), inventory=inventory)
    assert report["units"][0]["status"] == "needs-review"
    assert "translationText" not in report["units"][0]
    assert "missing alphabet IDs: R" in report["units"][0]["issues"][0]


@pytest.mark.parametrize("word,text", [("ARTICLES", "Read this article."), ("M", "I'm a student.")])
def test_fingerspelling_does_not_invent_inflections_or_contraction_fragments(word, text):
    with pytest.raises(TranslationError, match="complete word"):
        validate_draft(spelling_candidate(word, text), source(text), SignInventory.read(), {"READ", "THIS"})


def test_complete_contraction_and_hyphenated_words_keep_source_forms():
    text = "O'clock practice check-in."
    raw = simple_draft(text, [{"gloss": "O'CLOCK", "mode": "fingerspell", "spellingPurpose": "essential-concept"},
                              {"gloss": "PRACTICE", "mode": "sign"},
                              {"gloss": "CHECK-IN", "mode": "fingerspell", "spellingPurpose": "essential-concept"}])
    row = translate_units([source(text)], model=FakeModel([raw]))["units"][0]
    groups = [node for node in row["sequence"] if node["type"] == "fingerspell"]
    assert [(node["text"], node["sourceForm"]) for node in groups] == [("OCLOCK", "O'clock"), ("CHECKIN", "check-in")]
    assert row["sourceText"] == text
    assert row["fingerspelledWords"] == ["OCLOCK", "CHECKIN"]


def spell(word, purpose="essential-concept"):
    return {"gloss": word, "mode": "fingerspell", "spellingPurpose": purpose}


@pytest.mark.parametrize("text,word,expected", [
    ("Let's look at the board.", "LET'S", "English grammar"),
    ("And the rest are consonants.", "THE", "English grammar"),
    ("So, it is a vowel.", "SO", "English grammar"),
    ("There are twenty-six letters.", "THERE", "library sign"),
    ("Here's the alphabet.", "HERE'S", "English grammar"),
    ("There are twenty-six letters.", "TWENTY-SIX", "number IDs"),
    ("There are five main vowels.", "FIVE", "number IDs"),
    ("One special vowel.", "VOWEL", "use VOWELS"),
    ("Look at these words.", "WORDS", "use WORD"),
])
def test_unneeded_spelling_is_refused_with_a_specific_correction(text, word, expected):
    raw = simple_draft(text, [spell(word)])
    with pytest.raises(TranslationError, match=expected):
        validate_draft(raw, source(text), SignInventory.read(), set(SignInventory.read().filenames))


def test_teaching_target_must_be_quoted_even_in_a_metalinguistic_lesson():
    text = "And the rest are consonants."
    raw = simple_draft(text, [spell("CONSONANTS", "teaching-target")])
    raw["metaLinguistic"] = True
    with pytest.raises(TranslationError, match="not quoted"):
        validate_draft(raw, source(text), SignInventory.read(), set(SignInventory.read().filenames))
    # The same word quoted as the thing being taught may be spelled, even a library word.
    quoted = "The word “there” is short."
    raw = simple_draft(quoted, [spell("THERE", "teaching-target")])
    validate_draft(raw, source(quoted), SignInventory.read(), set(SignInventory.read().filenames))


def test_full_library_and_number_signs_are_offered_to_the_model():
    text = "There are twenty-six letters."
    model = FakeModel([simple_draft(text, [{"gloss": "2", "mode": "sign"}, {"gloss": "6", "mode": "sign"},
                                           spell("LETTERS")])])
    row = translate_units([source(text)], model=model)["units"][0]
    assert "catalogIds" not in json.loads(model.calls[0][0][1]["content"])
    branches = {br["properties"]["mode"]["enum"][0]: br for br in model.calls[0][1]["$defs"]["SignToken"]["anyOf"]}
    catalog = branches["sign"]["properties"]["gloss"]["enum"] + branches["letter"]["properties"]["gloss"]["enum"]
    assert {"OTHER", "2", "6", "1000", "VOWELS"}.issubset(catalog) and "I_M" not in catalog
    assert len(catalog) == 434 - 6
    assert any("number" in risk for risk in row["reviewRisks"])


def test_repeated_spelling_is_tracked_and_ranked_for_new_signs():
    texts = ["‘b’ is a consonant.", "‘c’ is a consonant.", "‘d’ is a consonant.", "Read this article."]
    units = [TranslationUnit(i, i * 1000, i * 1000 + 900, t, t.lower(), [str(i)],
                             [{"id": str(i), "text": t, "referenceText": "", "startMs": i * 1000, "endMs": i * 1000 + 900}])
             for i, t in enumerate(texts)]
    answers = [simple_draft(t, [{"gloss": t[1].upper(), "mode": "letter"}, spell("CONSONANT")]) for t in texts[:3]]
    answers.append(spelling_candidate())
    model = FakeModel(answers)
    report = translate_units(units, model=model)
    assert report["spelledTerms"][0] == {"word": "CONSONANT", "count": 3, "ordinals": [0, 1, 2]}
    assert json.loads(model.calls[2][0][1]["content"])["spelledEarlier"] == ["CONSONANT"]
    assert [n.get("repeatSpelling") for u in report["units"][:3] for n in u["sequence"]
            if n["type"] == "fingerspell" and n["text"] == "CONSONANT"] == [False, True, True]
    assert any("fingerspelled 3 times" in r for r in report["units"][2]["reviewRisks"])
    assert not any("fingerspelled 3 times" in r for r in report["units"][1]["reviewRisks"])
    assert "CONSONANT ×3" in translation_text(report)


def test_mostly_spelled_unit_is_flagged_but_quoted_letters_are_not():
    text = "Rest are consonants and vowels."
    raw = simple_draft(text, [spell("REST"), spell("CONSONANTS"), {"gloss": "VOWELS", "mode": "sign"}])
    row = translate_units([source(text)], model=FakeModel([raw]))["units"][0]
    assert any("Most of this unit is fingerspelled" in r for r in row["reviewRisks"])
    lesson = "‘b’ is a consonant."
    raw = simple_draft(lesson, [{"gloss": "B", "mode": "letter"}, spell("CONSONANT")])
    row = translate_units([source(lesson)], model=FakeModel([raw]))["units"][0]
    assert not any("Most of this unit" in r for r in row["reviewRisks"])


def test_reversing_source_ideas_is_rejected():
    unit = source("I learn. You teach.")
    raw = candidate(unit.text)
    raw["meaning"] = "I learn and you teach."
    raw["clauses"] *= 2
    raw["facts"] = [
        {"source": "I learn.", "meaning": "I learn", "clauseIndices": [1]},
        {"source": "You teach.", "meaning": "You teach", "clauseIndices": [0]},
    ]
    with pytest.raises(TranslationError, match="reverses"):
        validate_draft(raw, unit, SignInventory.read(), {"ME", "STUDENT", "NOT"})


def test_separator_punctuation_need_not_be_copied_into_meaning_facts():
    unit = source("Hello, everybody.")
    raw = candidate(unit.text)
    raw["meaning"] = "Hello everyone"
    raw["facts"] = [{"source": "Hello", "meaning": "Greeting", "clauseIndices": [0]},
                    {"source": "everybody", "meaning": "Addressing everyone", "clauseIndices": [0]}]
    assert validate_draft(raw, unit, SignInventory.read(), {"ME", "STUDENT", "NOT"})


def test_quote_typography_does_not_change_source_grounding():
    unit = source('She says “I’m not a student”.')
    raw = candidate("She says 'I'm not a student'.")
    assert validate_draft(raw, unit, SignInventory.read(), {"ME", "STUDENT", "NOT"})


def test_alphabet_initial_cannot_silently_replace_a_word():
    raw = candidate()
    raw["clauses"][0]["signs"][0] = {"gloss": "S", "mode": "sign"}
    with pytest.raises(TranslationError, match="alphabet ID"):
        validate_draft(raw, source(), SignInventory.read(), {"S", "STUDENT", "NOT"})


def test_missing_curriculum_term_remains_a_review_risk_despite_fluent_model_meaning():
    unit = source("We discuss pronouns.")
    raw = candidate(unit.text)
    raw["meaning"] = "We discuss pronouns."
    draft = validate_draft(raw, unit, SignInventory.read(), {"ME", "STUDENT", "NOT"})
    assert any("pronouns" in risk for risk in semantic_review_risks(unit, draft, SignInventory.read()))


def test_category_denial_is_an_explicit_candidate_without_changing_number_or_unknown_concepts():
    inventory = SignInventory.read()
    assert [t.gloss for t in category_denial_candidate('“I’m not a student”.', inventory)] == ["ME", "STUDENT", "NOT"]
    assert [t.gloss for t in category_denial_candidate("We're not students.", inventory)] == ["WE", "STUDENTS", "NOT"]
    for text in ["I was not a student", "I am not a Canadian", "Are you not a student?",
                 "She says I'm not a student", "I'm not a student or teacher"]:
        assert category_denial_candidate(text, inventory) is None


def test_groq_generation_uses_strict_schema_and_bounded_completion_tokens(monkeypatch):
    model = GroqModel()
    calls = []
    def request(path, payload, **kwargs):
        calls.append((path, payload))
        return {"choices": [{"message": {"content": '{"test": true}'}, "finish_reason": "stop"}]}
    monkeypatch.setattr(model, "_request", request)
    assert model.generate([], {"type": "object", "properties": {}}) == {"test": True}
    path, payload = calls[0]
    assert path == "/chat/completions"
    assert payload["max_completion_tokens"] == 4096 and payload["stream"] is False
    assert payload["response_format"]["json_schema"]["strict"] is True
    assert payload["response_format"]["json_schema"]["schema"]["additionalProperties"] is False
    assert not {"keep_alive", "think", "options", "format"}.intersection(payload)


def test_groq_schema_closes_all_objects_and_makes_defaults_required():
    raw = TranslationDraft.model_json_schema()
    raw["$defs"]["SignToken"] = {"oneOf": [{"type": "object", "properties": {
        "gloss": {"enum": ["A"]}, "mode": {"const": "letter"}}, "required": ["gloss", "mode"]}]}
    adapted = groq_schema(raw)
    def check(node):
        if isinstance(node, list):
            for item in node: check(item)
        elif isinstance(node, dict):
            assert not {"oneOf", "const", "default", "minLength", "maxItems", "pattern"}.intersection(node)
            if node.get("type") == "object":
                assert set(node["required"]) == set(node.get("properties", {}))
                assert node["additionalProperties"] is False
            for value in node.values(): check(value)
    check(adapted)
    assert "introducedTerms" in adapted["required"]
    assert "kind" in adapted["$defs"]["IntroducedTerm"]["required"]
    assert "anyOf" in adapted["$defs"]["SignToken"]
    assert "oneOf" in raw["$defs"]["SignToken"]  # No mutation of local validation schema.


def test_cache_keys_include_provider_model_inventory_and_revalidate_output():
    first = FakeModel()
    translate_units([source()], model=first)
    second = FakeModel()
    report = translate_units([source()], model=second)
    assert len(first.calls) == 1 and not second.calls
    assert report["model"]["provider"] == "groq" and report["localOnly"] is False
    assert report["model"]["model"] == "test-groq"


def test_expired_hosted_cache_generates_again(monkeypatch):
    translate_units([source()], model=FakeModel())
    monkeypatch.setattr(settings, "translation_cache_ttl_seconds", 0)
    model = FakeModel()
    translate_units([source()], model=model)
    assert len(model.calls) == 1


def test_limit_marks_remaining_units_explicitly():
    report = translate_units([source(), source()], model=FakeModel(), limit=1)
    assert report["status"] == "partial"
    assert report["units"][1]["status"] == "not-processed"
    assert report["summary"]["unprocessedUnits"] == 1


def test_missing_groq_key_fails_without_making_a_request():
    with pytest.raises(ProviderError, match="GROQ_API_KEY"):
        GroqModel(api_key="")


@pytest.mark.parametrize("variable", ["GROQ_API_KEY", "SIGNSURE_GROQ_API_KEY"])
def test_groq_key_environment_aliases_are_secret_and_supported(variable, monkeypatch):
    from app.core.config import Settings
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("SIGNSURE_GROQ_API_KEY", raising=False)
    monkeypatch.setenv(variable, "environment-test-secret")
    config = Settings(_env_file=None)
    assert config.groq_api_key.get_secret_value() == "environment-test-secret"
    assert "environment-test-secret" not in repr(config)


def test_groq_readiness_checks_model_access_without_leaking_credentials(monkeypatch):
    model = GroqModel(api_key="test-secret-value")
    requests = []
    def open_request(req, timeout):
        requests.append(req)
        return io.BytesIO(json.dumps({"data": [{"id": model.model, "created": 321, "active": True}]}).encode())
    monkeypatch.setattr(model.opener, "open", open_request)
    result = model.ready()
    assert requests[0].full_url == "https://api.groq.com/openai/v1/models"
    assert requests[0].get_header("Authorization") == "Bearer test-secret-value"
    assert result["provider"] == "groq" and result["localOnly"] is False
    assert "test-secret-value" not in json.dumps(result)


def test_missing_groq_model_is_actionable(monkeypatch):
    model = GroqModel()
    monkeypatch.setattr(model, "_request_once", lambda *a: {"data": []})
    with pytest.raises(ProviderError, match="unavailable"):
        model.ready()


@pytest.mark.parametrize("status,expected", [(401, "API key"), (403, "access"), (429, "quota"),
                                              (400, "strict JSON Schema"), (503, "retry later")])
def test_groq_http_errors_are_actionable_without_echoing_remote_bodies(monkeypatch, status, expected):
    model = GroqModel(api_key="test-secret-value")
    def fail(*args, **kwargs):
        raise HTTPError("https://api.groq.com/openai/v1/models", status, "test-secret-value", {},
                        io.BytesIO(b"private subtitle text and test-secret-value"))
    monkeypatch.setattr(model.opener, "open", fail)
    with pytest.raises(ProviderError, match=expected) as error:
        model.ready()
    assert "test-secret-value" not in str(error.value) and "private subtitle" not in str(error.value)


def groq_error(status, body, headers=None):
    from email.message import Message
    message = Message()
    for key, value in (headers or {}).items():
        message[key] = value
    return HTTPError("https://api.groq.com/openai/v1/chat/completions", status, "error", message,
                     io.BytesIO(json.dumps({"error": body}).encode()))


def test_per_minute_rate_limit_waits_the_stated_time_then_continues(monkeypatch):
    import app.services.subtitle_translation_service as service
    model = GroqModel(api_key="test-secret-value")
    waits, responses = [], [
        groq_error(429, {"code": "rate_limit_exceeded", "message": "private text. Please try again in 1m6.45s."}),
        groq_error(429, {"code": "rate_limit_exceeded", "message": "Please try again in 490ms."}),
        groq_error(429, {"code": "rate_limit_exceeded", "message": "no stated time"}, {"retry-after": "7"}),
    ]
    def respond(*args, **kwargs):
        if responses:
            raise responses.pop(0)
        return io.BytesIO(b'{"data": []}')
    monkeypatch.setattr(model.opener, "open", respond)
    fake_clock(monkeypatch, waits)
    assert model._request("/models") == {"data": []}
    assert waits == pytest.approx([67.45, 1.49, 8.0])


def fake_clock(monkeypatch, waits):
    import app.services.subtitle_translation_service as service
    now = [1000.0]
    def sleep(seconds):
        waits.append(seconds)
        now[0] += seconds
    monkeypatch.setattr(service, "_sleep", sleep)
    monkeypatch.setattr(service, "_monotonic", lambda: now[0])


def keyed_model(monkeypatch, keys):
    for name, value in zip(("groq_api_key", "groq_api_key_2", "groq_api_key_3"), keys):
        monkeypatch.setattr(settings, name, SecretStr(value))
    return GroqModel()


def test_requests_rotate_across_keys_and_skip_a_rate_limited_key(monkeypatch):
    model = keyed_model(monkeypatch, ["key-one", "key-two", "key-three"])
    assert model.key_count == 3
    used, waits = [], []
    def respond(request, timeout=None):
        key = request.get_header("Authorization").split()[-1]
        used.append(key)
        if key == "key-two" and used.count("key-two") == 1:
            raise groq_error(429, {"code": "rate_limit_exceeded", "message": "Please try again in 30s."})
        return io.BytesIO(b'{"data": []}')
    monkeypatch.setattr(model.opener, "open", respond)
    fake_clock(monkeypatch, waits)
    for _ in range(4):
        model._request("/models")
    # key-two is limited, so its request moves straight to key-three with no waiting.
    assert used == ["key-one", "key-two", "key-three", "key-one", "key-three"]
    assert waits == []


def test_all_keys_limited_waits_for_the_first_to_free(monkeypatch):
    model = keyed_model(monkeypatch, ["key-one", "key-two", ""])
    assert model.key_count == 2
    limits = {"key-one": "Please try again in 20s.", "key-two": "Please try again in 5s."}
    used, waits = [], []
    def respond(request, timeout=None):
        key = request.get_header("Authorization").split()[-1]
        used.append(key)
        if limits.pop(key, None):
            raise groq_error(429, {"code": "rate_limit_exceeded", "message": "Please try again in "
                                   + ("20s." if key == "key-one" else "5s.")})
        return io.BytesIO(b'{"data": []}')
    monkeypatch.setattr(model.opener, "open", respond)
    fake_clock(monkeypatch, waits)
    model._request("/models")
    assert used == ["key-one", "key-two", "key-two"] and waits == pytest.approx([6.0])


def test_spent_key_is_dropped_and_bad_extra_key_is_named(monkeypatch):
    model = keyed_model(monkeypatch, ["key-one", "key-two", ""])
    def respond(request, timeout=None):
        key = request.get_header("Authorization").split()[-1]
        if key == "key-one":
            raise groq_error(429, {"code": "rate_limit_exceeded", "message": "Daily limit. Please try again in 9h."})
        return io.BytesIO(b'{"data": []}')
    monkeypatch.setattr(model.opener, "open", respond)
    fake_clock(monkeypatch, [])
    assert model._request("/models") == {"data": []}
    assert model._available_at[0] == float("inf")
    def reject(request, timeout=None):
        if request.get_header("Authorization").endswith("key-two"):
            raise groq_error(401, {"message": "secret body"})
        return io.BytesIO(json.dumps({"data": [{"id": model.model}]}).encode())
    monkeypatch.setattr(model.opener, "open", reject)
    with pytest.raises(ProviderError, match="GROQ_API_KEY_2") as error:
        model.ready()
    assert "key-two" not in str(error.value) and "secret body" not in str(error.value)


@pytest.mark.parametrize("message", ["Please try again in 15m0s.", "Daily token quota used."])
def test_long_or_unstated_rate_limit_stops_without_waiting(monkeypatch, message):
    import app.services.subtitle_translation_service as service
    model = GroqModel(api_key="test-secret-value")
    def fail(*a, **kw):
        raise groq_error(429, {"code": "rate_limit_exceeded", "message": message + " private subtitle"})
    monkeypatch.setattr(model.opener, "open", fail)
    monkeypatch.setattr(service, "_sleep", lambda s: pytest.fail("must not wait"))
    with pytest.raises(ProviderError, match="rate limit") as error:
        model._request("/models")
    assert "private subtitle" not in str(error.value)


def test_schema_mismatch_400_gets_the_one_correction_retry(monkeypatch):
    model = GroqModel(api_key="test-secret-value")
    def fail(*a, **kw):
        raise groq_error(400, {"code": "json_validate_failed", "message": "private subtitle"})
    monkeypatch.setattr(model.opener, "open", fail)
    with pytest.raises(TranslationError, match="did not match") as error:
        model._request("/chat/completions", {})
    assert not isinstance(error.value, ProviderError)
    # In the translation loop it becomes a visible validation issue, not an aborted run.
    fake = FakeModel([candidate()])
    calls = []
    def generate(messages, schema):
        calls.append(1)
        if len(calls) == 1:
            raise TranslationError("Groq's output did not match the translation schema")
        return candidate()
    fake.generate = generate
    row = translate_units([source()], model=fake)["units"][0]
    assert len(calls) == 2 and row["translationText"] == "ME STUDENT NOT"
    assert "did not match" in row["validationIssues"][0]


def test_refused_output_gets_a_specific_correction_or_is_accepted_when_valid():
    from app.services.subtitle_translation_service import SchemaMismatch
    bad = candidate()
    bad["clauses"][0]["signs"][1] = {"gloss": "PUPIL", "mode": "sign"}
    error = SchemaMismatch(json.dumps(bad))
    assert error.generation == bad
    model = FakeModel([candidate()])
    calls = []
    def generate(messages, schema):
        calls.append(copy.deepcopy(messages))
        if len(calls) == 1:
            raise error
        return candidate()
    model.generate = generate
    row = translate_units([source()], model=model)["units"][0]
    assert "Unknown or unprovided sign ID: PUPIL" in calls[1][-1]["content"]
    assert row["translationText"] == "ME STUDENT NOT"
    # Groq's strict check can refuse output our validator accepts; then no retry is spent.
    calls.clear()
    other = "Really, I am not a student."
    def refuse_valid(messages, schema):
        calls.append(1)
        raise SchemaMismatch(candidate(other))
    model.generate = refuse_valid
    row = translate_units([source(other)], model=model)["units"][0]
    assert len(calls) == 1 and row["translationText"] == "ME STUDENT NOT"
    assert "Accepted after local validation" in row["validationIssues"][0]


def test_library_forms_offer_other_inflections_but_not_synonyms():
    from app.services.subtitle_translation_service import library_forms
    forms = library_forms("The first letter is a vowel, these words are talking cars and consonants.",
                          SignInventory.read())
    assert forms == {"vowel": ["VOWELS"], "words": ["WORD"], "talking": ["TALK"], "cars": ["CAR"]}


def test_plural_signed_as_singular_needs_many_or_a_number():
    from app.services.subtitle_translation_service import plural_review_risks
    inventory = SignInventory.read()
    text = "Look at these words."
    assert "add MANY" in plural_review_risks(text, {"LOOK", "WORD"}, inventory)[0]
    assert plural_review_risks(text, {"LOOK", "WORD", "MANY"}, inventory) == []
    assert plural_review_risks("Five words.", {"5", "WORD"}, inventory) == []
    assert plural_review_risks("I have many students.", {"ME", "HAVE", "STUDENTS"}, inventory) == []
    raw = simple_draft(text, [{"gloss": "LOOK", "mode": "sign"}, {"gloss": "WORD", "mode": "sign"}])
    row = translate_units([source(text)], model=FakeModel([raw]))["units"][0]
    assert row["status"] == "needs-review" and any("plural" in r for r in row["reviewRisks"])


def test_network_failure_does_not_fall_back_to_another_provider(monkeypatch):
    model = GroqModel()
    def fail(*a, **kw): raise URLError("network unavailable")
    monkeypatch.setattr(model.opener, "open", fail)
    with pytest.raises(ProviderError, match="Cannot reach Groq"):
        model.ready()


def test_truncated_groq_response_remains_a_validation_issue(monkeypatch):
    model = GroqModel()
    monkeypatch.setattr(model, "_request", lambda *a, **kw: {
        "choices": [{"finish_reason": "length", "message": {"content": "{}"}}]})
    with pytest.raises(TranslationError, match="truncated"):
        model.generate([], {"type": "object"})


def test_readiness_reports_missing_key_without_echoing_secrets(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", SecretStr(""))
    result = endpoint.readiness()
    assert result["ready"] is False and result["provider"] == "groq"
    assert result["localOnly"] is False and "GROQ_API_KEY" in result["issue"]


def test_provider_failure_is_not_retried_as_a_linguistic_correction():
    model = FakeModel()
    def fail(*args):
        model.calls.append(args)
        raise ProviderError("Groq quota reached")
    model.generate = fail
    with pytest.raises(ProviderError, match="quota"):
        translate_units([source()], model=model)
    assert len(model.calls) == 1


def test_cli_marks_partial_checkpoint_failed_on_groq_failure(tmp_path, monkeypatch):
    from tools import translate_subtitles as cli
    input_path = tmp_path / "lesson.srt"
    input_path.write_text("input", encoding="utf-8")
    output_path = tmp_path / "result.json"
    def fail(filename, payload, **kwargs):
        kwargs["progress"]({"status": "processing", "totalUnits": 2, "units": [
            {"status": "machine-gloss-preview"}]})
        raise ProviderError("Groq quota reached")
    monkeypatch.setattr(cli, "translate_subtitles", fail)
    monkeypatch.setattr("sys.argv", ["translate_subtitles.py", str(input_path), "--output", str(output_path)])
    assert cli.main() == 1
    saved = json.loads(output_path.read_text())
    assert saved["status"] == "failed" and saved["error"] == "Groq quota reached"
    assert len(saved["units"]) == 1


def test_api_preserves_failures_as_a_visible_job(monkeypatch):
    app = FastAPI()
    app.include_router(endpoint.router)
    def fail(*args, **kwargs):
        raise TranslationError("Groq unavailable")
    monkeypatch.setattr(endpoint, "translate_units", fail)
    client = TestClient(app)
    payload = b"1\n00:00:01,000 --> 00:00:02,500\nHello.\nhello\n"
    response = client.post("/subtitle-translations", files={"subtitle": ("x.srt", payload)})
    result = client.get(f"/subtitle-translations/{response.json()['id']}").json()
    assert result["status"] == "failed" and "Groq unavailable" in result["error"]
    assert result["sourceFilename"] == "x.srt" and result["subtitleSha256"]


def test_api_accepts_subtitles_without_video_or_fbx_and_returns_readable_export(monkeypatch):
    app = FastAPI()
    app.include_router(endpoint.router)
    def run(job_id, units, limit, engine="groq"):
        try:
            report = translate_units(units, model=FakeModel(), limit=limit)
            endpoint._atomic_json(endpoint._path(job_id), {**report, "id": job_id})
        finally:
            endpoint._JOBS.release()
    monkeypatch.setattr(endpoint, "_run", run)
    client = TestClient(app)
    payload = b"1\n00:00:01,000 --> 00:00:02,500\nI am not a student.\ni m not student\n"
    response = client.post("/subtitle-translations", files={"subtitle": ("lesson.srt", payload)})
    assert response.status_code == 202
    job_id = response.json()["id"]
    result = client.get(f"/subtitle-translations/{job_id}").json()
    assert result["units"][0]["translationText"] == "ME STUDENT NOT"
    assert "ME STUDENT NOT" in client.get(f"/subtitle-translations/{job_id}/text").text
    assert client.get("/subtitle-translations/not-a-job").status_code == 404


def test_api_rejects_invalid_input_before_starting_model():
    app = FastAPI()
    app.include_router(endpoint.router)
    result = TestClient(app).post("/subtitle-translations", files={"subtitle": ("x.srt", b"broken")})
    assert result.status_code == 422


def test_greeting_drops_unnecessary_spelling_without_a_retry_or_losing_the_welcome():
    text = "Hi, everybody and welcome to this video."
    signs = [{"gloss": word, "mode": "sign"} for word in "HI EVERYBODY WELCOME THIS VIDEO".split()]
    bad = simple_draft(text, signs[:2] + [{"gloss": "AND", "mode": "fingerspell",
                                          "spellingPurpose": "essential-concept"}] + signs[2:])
    model = FakeModel([bad, simple_draft(text, signs)])
    row = translate_units([source(text)], model=model)["units"][0]
    assert len(model.calls) == 1
    assert row["translationText"] == "HI EVERYBODY WELCOME THIS VIDEO"
    assert row["fingerspelledWords"] == []
    assert any("AND" in r for r in row["autoRepairs"])


def test_connective_can_be_the_word_being_taught():
    text = "Spell the word ‘and’."
    raw = simple_draft(text, [{"gloss": "AND", "mode": "fingerspell", "spellingPurpose": "teaching-target"}])
    raw["metaLinguistic"] = True
    row = translate_units([source(text)], model=FakeModel([raw]))["units"][0]
    assert row["fingerspelledWords"] == ["AND"]


def test_proposal_that_drops_most_ideas_is_flagged():
    text = "And in the alphabet, there are five main vowels and one special vowel."
    raw = simple_draft(text, [{"gloss": "VOWELS", "mode": "sign"}, {"gloss": "VOWELS", "mode": "sign"}])
    row = translate_units([source(text)], model=FakeModel([raw]))["units"][0]
    assert row["status"] == "needs-review"
    assert any("ideas may have been dropped" in r for r in row["reviewRisks"])
    short = "Hi, everybody and welcome to this video."
    signs = [{"gloss": g, "mode": "sign"} for g in "HI EVERYBODY WELCOME THIS VIDEO".split()]
    row = translate_units([source(short)], model=FakeModel([simple_draft(short, signs)]))["units"][0]
    assert not any("dropped" in r for r in row["reviewRisks"])


def test_common_small_model_mistakes_are_repaired_by_the_same_rules():
    from app.services.subtitle_translation_service import repair_draft
    inventory = SignInventory.read()
    allowed = set(inventory.filenames) - {"AM", "I_M", "HE_S", "SHE_S", "THEY_RE", "YOU_RE"}
    text = "Now, in the English alphabet, there are twenty-six letters and one vowel. Let's look."
    raw = simple_draft(text, [
        {"gloss": "NOW", "mode": "sign"}, {"gloss": "ALPHABET", "mode": "sign"},
        {"gloss": "TWENTY-SIX", "mode": "fingerspell", "spellingPurpose": "essential-concept"},
        {"gloss": "ONE", "mode": "sign"}, {"gloss": "VOWEL", "mode": "fingerspell"},
        {"gloss": "LETS", "mode": "sign"}, {"gloss": "LOOK", "mode": "fingerspell"},
        {"gloss": "LETTERS", "mode": "fingerspell"}])
    fixed, repairs = repair_draft(raw, source(text), inventory, allowed)
    signs = fixed["clauses"][0]["signs"]
    assert [(s["gloss"], s["mode"]) for s in signs] == [
        ("NOW", "sign"), ("ALPHABET", "fingerspell"), ("2", "sign"), ("6", "sign"), ("1", "sign"),
        ("VOWELS", "sign"), ("LOOK", "sign"), ("LETTERS", "fingerspell")]
    assert all(s.get("spellingPurpose") == "essential-concept" for s in signs if s["mode"] == "fingerspell")
    assert len(repairs) == 6 and any("LETS" in r and "dropped" in r for r in repairs)
    row = translate_units([source(text)], model=FakeModel([raw]))["units"][0]
    assert row["autoRepairs"] == repairs and row.get("translationText")


def test_repair_keeps_quoted_teaching_targets_and_unknown_non_source_ids():
    from app.services.subtitle_translation_service import repair_draft
    inventory = SignInventory.read()
    text = "The word “there” is short."
    raw = simple_draft(text, [spell("THERE", "teaching-target"), {"gloss": "PUPIL", "mode": "sign"}])
    fixed, repairs = repair_draft(raw, source(text), inventory, set(inventory.filenames))
    assert fixed["clauses"][0]["signs"][0]["mode"] == "fingerspell"
    assert fixed["clauses"][0]["signs"][1] == {"gloss": "PUPIL", "mode": "sign"} and repairs == []
