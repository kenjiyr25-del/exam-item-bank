import pytest

from itembank.models import Question, TableOfSpecifications, TestItem, TOSRule, ValidationError


def test_valid_mcq_passes():
    q = Question(topic=" Loops ", difficulty="EASY", text="Q?", answer="b", choices=["a", "b", ""])
    q.validate()
    assert q.topic == "Loops"
    assert q.difficulty == "easy"
    assert q.choices == ["a", "b"]


@pytest.mark.parametrize("kwargs, message", [
    (dict(topic="", difficulty="easy", text="Q", answer="a", choices=["a", "b"]), "Topic"),
    (dict(topic="T", difficulty="extreme", text="Q", answer="a", choices=["a", "b"]), "Difficulty"),
    (dict(topic="T", difficulty="easy", text="Q", answer="z", choices=["a", "b"]), "answer must match"),
    (dict(topic="T", difficulty="easy", text="Q", answer="a", choices=["a"]), "at least 2"),
    (dict(topic="T", difficulty="easy", text="Q", answer="a", choices=["a", "a"]), "unique"),
    (dict(topic="T", difficulty="easy", text="Q", answer="maybe", qtype="tf"), "True or False"),
])
def test_invalid_questions(kwargs, message):
    with pytest.raises(ValidationError, match=message):
        Question(**kwargs).validate()


def test_true_false_normalized():
    q = Question(topic="T", difficulty="easy", text="Q", answer="true", qtype="tf")
    q.validate()
    assert q.answer == "True"
    assert q.choices == ["True", "False"]


def test_short_answer_drops_choices():
    q = Question(topic="T", difficulty="hard", text="Q", answer="break", qtype="short", choices=["x"])
    q.validate()
    assert q.choices == []


def test_tos_rejects_duplicate_rules():
    tos = TableOfSpecifications("X", [TOSRule("A", "easy", 1), TOSRule("A", "easy", 2)])
    with pytest.raises(ValidationError, match="Duplicate"):
        tos.validate()


def test_tos_totals():
    tos = TableOfSpecifications("X", [TOSRule("A", "easy", 2), TOSRule("B", "easy", 3), TOSRule("B", "hard", 1)])
    tos.validate()
    assert tos.total_items == 6
    assert tos.summary_by_difficulty() == {"easy": 5, "hard": 1}


def test_tos_rule_count_must_be_positive():
    with pytest.raises(ValidationError):
        TOSRule("A", "easy", 0).validate()
    with pytest.raises(ValidationError):
        TOSRule("A", "easy", "abc").validate()


def test_answer_label_follows_shuffled_choices():
    q = Question(id=1, topic="T", difficulty="easy", text="Q", answer="c", choices=["a", "b", "c"])
    item = TestItem(1, q, ["c", "a", "b"])
    assert item.answer_label == "A"
    assert item.lettered_choices() == [("A", "c"), ("B", "a"), ("C", "b")]
