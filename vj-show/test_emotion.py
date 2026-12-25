import pytest

import emotion
from emotion import State, decide, estimate

LINES = ["you lied to me and I know it", "all the times you lied to me", "so this is the end for you and me",
         "I can not stay in the house", "we are not the same"]
CUE = {"lyrics": [[float(i), text] for i, text in enumerate(LINES)], "sections": [[0, "groove"], [32, "drop"]]}
NO_LABELS = {label: 0.0 for labels in emotion.LABELS.values() for label in labels}


@pytest.mark.parametrize("scores, part, expected", [
    ({"love": 0.5, "joy": 0.1}, "groove", ("love", 0.5)),
    ({"joy": 0.5}, "drop", ("euphoria", 0.5)),
    ({"love": 0.5}, "drop", ("love", 0.5)),
    ({"love": 0.1}, "groove", ("none", 0.0)),                  # weak
    ({"love": 0.4, "melancholy": 0.3}, "groove", ("none", 0.0)),      # divided
    ({}, "groove", ("none", 0.0)),
])
def test_estimate(scores, part, expected):
    assert estimate(scores, part) == expected


@pytest.mark.parametrize("state, section, scores, choice, expected", [
    (State(), 1, {"love": 0.5}, None, State("love", 0.5, 1)),
    (State("love", 0.5, 1), 1, {"anger": 0.9}, None, State("love", 0.5, 1)),      # no change inside a section
    (State("love", 0.5, 1), 2, {"anger": 0.9}, None, State("anger", 0.9, 2)),
    (State("love", 0.5, 1), 2, {}, None, State("none", 0.0, 2)),
    (State(), 1, None, None, State()),                                             # not prepared yet
    (State("love", 0.5, 1), 1, {"love": 0.5}, "betrayal", State("betrayal", 1.0)),
    (State("love", 0.5, 1), 1, {"love": 0.5}, "none", State("none", 1.0)),
    (State("betrayal", 1.0), 1, {"love": 0.5}, None, State("love", 0.5, 1)),      # operator lets go
    (State("betrayal", 1.0), None, {}, None, State("none", 0.0)),                 # also on an unknown song
])
def test_decide(state, section, scores, choice, expected):
    assert decide(state, section, "groove", scores, choice) == expected


@pytest.mark.parametrize("beat, expected", [(0, (("s", 1), "groove")), (40, (("s", 2), "drop"))])
def test_section_of(beat, expected):
    assert emotion.section_of("s", CUE, beat) == expected


@pytest.mark.parametrize("lines, readable", [
    (LINES, True),
    (LINES[:2], False),                                        # a hook alone
    (["uma palavra escrita", "uma palavra maldita", "como gravata", "como goiaba", "muito gostosa"], False),
])
def test_readable(lines, readable):
    assert emotion.readable(lines) == readable


def test_phrases_need_two_lines():
    assert emotion.scores_of(LINES, NO_LABELS)["betrayal"] == pytest.approx(0.8)
    assert emotion.scores_of(LINES[1:], NO_LABELS)["betrayal"] == 0.0


@pytest.mark.parametrize("cue, before, after", [
    (CUE, None, "betrayal"),
    ({"lyrics": []}, {}, "none"),
    ({}, {}, "none"),
])
def test_cache(tmp_path, cue, before, after):
    assert emotion.read(cue, tmp_path) == before
    scores = emotion.prepare(cue, tmp_path, lambda lines: NO_LABELS)
    assert emotion.read(cue, tmp_path) == scores
    assert estimate(scores, "groove")[0] == after


@pytest.mark.skipif(not emotion.MODEL.exists(), reason="run vj-show/setup.sh install")
@pytest.mark.parametrize("line, expected", [
    ("I love you, you are the love of my life", "love"),
    ("I am so sad and I cry because you are gone", "melancholy"),
    ("I hate you, you make me so angry", "anger"),
])
def test_text_model(line, expected):
    scores = emotion.scores_of([line], emotion.text_model()([line]))
    assert estimate(scores, "groove")[0] == expected
