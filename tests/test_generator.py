import pytest

from itembank.generator import (
    InsufficientItemsError, TestGenerator, check_feasibility, overlap_report, set_labels,
)
from itembank.models import TableOfSpecifications, TOSRule


def test_follows_tos_exactly(pool, tos):
    test = TestGenerator(pool, seed=1).generate(tos, num_sets=3)
    assert [s.label for s in test.sets] == ["A", "B", "C"]
    for s in test.sets:
        assert len(s.items) == tos.total_items
        counts = {}
        for it in s.items:
            key = (it.question.topic, it.question.difficulty)
            counts[key] = counts.get(key, 0) + 1
        assert counts == {("Loops", "easy"): 2, ("Functions", "medium"): 1, ("Functions", "hard"): 1}
        # numbering is 1..n and no duplicate question inside a set
        assert [it.number for it in s.items] == list(range(1, tos.total_items + 1))
        assert len(s.question_ids) == len(s.items)


def test_same_seed_same_test(pool, tos):
    a = TestGenerator(pool, seed=42).generate(tos, num_sets=2)
    b = TestGenerator(pool, seed=42).generate(tos, num_sets=2)
    for sa, sb in zip(a.sets, b.sets):
        assert [(i.question.id, i.choices) for i in sa.items] == [(i.question.id, i.choices) for i in sb.items]


def test_different_seeds_usually_differ(pool, tos):
    results = {
        tuple(i.question.id for i in TestGenerator(pool, seed=s).generate(tos, 1).sets[0].items)
        for s in range(10)
    }
    assert len(results) > 1


def test_unique_sets_do_not_overlap_when_pool_allows(pool, tos):
    # pool has 4 per cell; TOS needs 2 Loops/easy per set -> 2 sets fit with no overlap
    test = TestGenerator(pool, seed=7).generate(tos, num_sets=2, unique_sets=True)
    assert overlap_report(test) == {("A", "B"): 0}
    assert test.warnings == []


def test_reuse_with_warning_when_pool_too_small(pool, tos):
    test = TestGenerator(pool, seed=7).generate(tos, num_sets=3, unique_sets=True)
    assert test.warnings
    assert all(len(s.items) == tos.total_items for s in test.sets)


def test_insufficient_items_raises(pool):
    big = TableOfSpecifications("Big", [TOSRule("Loops", "easy", 99), TOSRule("Nope", "easy", 1)])
    with pytest.raises(InsufficientItemsError) as exc:
        TestGenerator(pool, seed=1).generate(big)
    assert len(exc.value.shortages) == 2
    assert check_feasibility(pool, big) == exc.value.shortages


def test_prefers_unused_items(pool):
    tos = TableOfSpecifications("One", [TOSRule("Loops", "easy", 1)])
    loops_easy = [q.id for q in pool if q.topic == "Loops" and q.difficulty == "easy"]
    fresh = loops_easy[-1]
    usage = {qid: 5 for qid in loops_easy if qid != fresh}
    for seed in range(20):
        test = TestGenerator(pool, usage=usage, seed=seed).generate(tos, 1)
        assert test.sets[0].items[0].question.id == fresh


def test_avoids_recent_items(pool):
    tos = TableOfSpecifications("One", [TOSRule("Loops", "easy", 2)])
    loops_easy = [q.id for q in pool if q.topic == "Loops" and q.difficulty == "easy"]
    recent = set(loops_easy[:2])
    for seed in range(20):
        ids = TestGenerator(pool, recent=recent, seed=seed).generate(tos, 1).sets[0].question_ids
        assert ids.isdisjoint(recent)


def test_archived_questions_excluded(pool):
    for q in pool:
        if q.topic == "Loops" and q.difficulty == "easy":
            q.archived = True
    tos = TableOfSpecifications("One", [TOSRule("Loops", "easy", 1)])
    with pytest.raises(InsufficientItemsError):
        TestGenerator(pool, seed=1).generate(tos)


def test_any_difficulty_rule(pool):
    tos = TableOfSpecifications("Any", [TOSRule("Functions", "any", 10)])
    test = TestGenerator(pool, seed=3).generate(tos, 1)
    assert {i.question.topic for i in test.sets[0].items} == {"Functions"}


def test_choices_are_shuffled_and_key_is_correct(pool, tos):
    test = TestGenerator(pool, seed=11).generate(tos, num_sets=2, shuffle_choices=True)
    orders = set()
    for s in test.sets:
        for it in s.items:
            assert sorted(it.choices) == sorted(it.question.choices)
            assert it.choices[ord(it.answer_label) - ord("A")] == it.question.answer
            orders.add(tuple(it.choices))
    assert len(orders) > 1


def test_no_shuffle_keeps_choice_order(pool, tos):
    test = TestGenerator(pool, seed=11).generate(tos, 1, shuffle_choices=False)
    for it in test.sets[0].items:
        assert it.choices == it.question.choices


def test_num_sets_bounds(pool, tos):
    with pytest.raises(ValueError):
        TestGenerator(pool).generate(tos, num_sets=0)
    with pytest.raises(ValueError):
        TestGenerator(pool).generate(tos, num_sets=11)


def test_set_labels():
    assert set_labels(4) == ["A", "B", "C", "D"]
