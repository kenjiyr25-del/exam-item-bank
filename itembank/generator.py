"""Randomized test generation.

The TestGenerator turns a Table of Specifications (TOS) and the question
pool into several randomized test sets (Set A, Set B, ...). It uses the
`random` module with a seed so any test can be reproduced exactly.

Selection rules
---------------
1. Each TOS rule picks `count` questions matching its topic and difficulty.
2. Questions used in recent tests and questions used most often are
   pushed to the back of the line, so fresh items are picked first.
3. With `unique_sets=True`, different sets get different questions as far
   as the pool allows, so students in different sections see different
   items. If the pool is too small, items are reused and a warning is added.
4. Question order and multiple-choice option order are shuffled per set.
"""
from __future__ import annotations

import random
import string

from .models import (
    GeneratedTest,
    Question,
    TableOfSpecifications,
    TestItem,
    TestSet,
    TOSRule,
)


class InsufficientItemsError(Exception):
    """Raised when the bank does not hold enough items for the TOS."""

    def __init__(self, shortages: list[str]):
        self.shortages = shortages
        super().__init__("Not enough questions: " + "; ".join(shortages))


def matches(question: Question, rule: TOSRule) -> bool:
    if question.topic.lower() != rule.topic.lower():
        return False
    return rule.difficulty == "any" or question.difficulty == rule.difficulty


def check_feasibility(pool: list[Question], tos: TableOfSpecifications) -> list[str]:
    """Return a list of human readable shortages (empty list means OK)."""
    shortages = []
    for rule in tos.rules:
        available = sum(1 for q in pool if matches(q, rule))
        if available < rule.count:
            shortages.append(
                f"{rule.topic} / {rule.difficulty}: need {rule.count}, bank has {available}"
            )
    return shortages


def set_labels(n: int) -> list[str]:
    """['A', 'B', 'C', ...] for n sets."""
    return list(string.ascii_uppercase[:n])


class TestGenerator:
    """Builds randomized test sets from a question pool."""

    __test__ = False  # tell pytest this is not a test class

    MAX_SETS = 10

    def __init__(
        self,
        pool: list[Question],
        usage: dict[int, int] | None = None,
        recent: set[int] | None = None,
        seed: int | None = None,
    ):
        # Archived questions never go into a new test.
        self.pool = [q for q in pool if not q.archived]
        self.usage = usage or {}
        self.recent = recent or set()
        self.seed = seed if seed is not None else random.randrange(1, 10**9)
        self.rng = random.Random(self.seed)

    def _rank(self, candidates: list[Question], avoid: set[int]) -> list[Question]:
        """Shuffle candidates, then sort fresh items first.

        Shuffling first makes ties random; sorting is stable so the shuffle
        order is kept among items with the same priority.
        """
        shuffled = candidates[:]
        self.rng.shuffle(shuffled)
        return sorted(
            shuffled,
            key=lambda q: (q.id in avoid, q.id in self.recent, self.usage.get(q.id, 0)),
        )

    def _pick_for_rule(
        self, rule: TOSRule, taken_in_set: set[int], used_in_test: set[int], unique_sets: bool
    ) -> list[Question]:
        candidates = [q for q in self.pool if matches(q, rule) and q.id not in taken_in_set]
        if len(candidates) < rule.count:
            raise InsufficientItemsError(
                [f"{rule.topic} / {rule.difficulty}: need {rule.count}, only {len(candidates)} left"]
            )
        avoid = used_in_test if unique_sets else set()
        return self._rank(candidates, avoid)[: rule.count]

    def generate(
        self,
        tos: TableOfSpecifications,
        num_sets: int = 2,
        title: str = "Examination",
        course: str = "",
        unique_sets: bool = True,
        shuffle_choices: bool = True,
    ) -> GeneratedTest:
        tos.validate()
        if not 1 <= num_sets <= self.MAX_SETS:
            raise ValueError(f"Number of sets must be between 1 and {self.MAX_SETS}.")

        shortages = check_feasibility(self.pool, tos)
        if shortages:
            raise InsufficientItemsError(shortages)

        test = GeneratedTest(title=title, course=course, seed=self.seed, tos_name=tos.name)
        used_in_test: set[int] = set()
        reused: set[int] = set()

        for label in set_labels(num_sets):
            taken_in_set: set[int] = set()
            chosen: list[Question] = []
            for rule in tos.rules:
                picked = self._pick_for_rule(rule, taken_in_set, used_in_test, unique_sets)
                for q in picked:
                    taken_in_set.add(q.id)
                    if q.id in used_in_test:
                        reused.add(q.id)
                chosen.extend(picked)
            used_in_test |= taken_in_set

            # Shuffle the order of questions for this set.
            self.rng.shuffle(chosen)
            items = []
            for number, q in enumerate(chosen, start=1):
                choices = list(q.choices)
                if shuffle_choices and q.qtype == "mcq":
                    self.rng.shuffle(choices)
                items.append(TestItem(number=number, question=q, choices=choices))
            test.sets.append(TestSet(label=label, items=items))

        if unique_sets and reused and num_sets > 1:
            test.warnings.append(
                f"The bank is too small to make every set completely different: "
                f"{len(reused)} question(s) appear in more than one set. Add more questions "
                f"to the bank for fully separate sets."
            )
        return test


def overlap_report(test: GeneratedTest) -> dict[tuple[str, str], int]:
    """How many questions each pair of sets share: {('A','B'): 3, ...}."""
    report = {}
    sets = test.sets
    for i, first in enumerate(sets):
        for second in sets[i + 1:]:
            report[(first.label, second.label)] = len(first.question_ids & second.question_ids)
    return report
