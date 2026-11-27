"""Domain classes for the Exam Item Bank.

These plain Python classes hold the data the app works with. They are
independent of Flask so they can be unit tested on their own.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

# A tuple of allowed values, used for validation.
DIFFICULTIES = ("easy", "medium", "hard")
QUESTION_TYPES = ("mcq", "tf", "short")
LETTERS = "ABCDEFGHIJ"


class ValidationError(ValueError):
    """Raised when user-supplied data is not valid."""


@dataclass
class Question:
    """One exam item stored in the bank."""

    topic: str
    difficulty: str
    text: str
    answer: str
    qtype: str = "mcq"
    choices: list[str] = field(default_factory=list)
    author: str = ""
    id: int | None = None
    archived: bool = False
    times_used: int = 0
    last_used: str | None = None

    def validate(self) -> None:
        """Check the question and raise ValidationError if something is wrong."""
        self.topic = (self.topic or "").strip()
        self.text = (self.text or "").strip()
        self.answer = (self.answer or "").strip()
        self.difficulty = (self.difficulty or "").strip().lower()
        self.qtype = (self.qtype or "mcq").strip().lower()
        self.choices = [c.strip() for c in self.choices if c and c.strip()]

        if not self.topic:
            raise ValidationError("Topic is required.")
        if not self.text:
            raise ValidationError("Question text is required.")
        if self.difficulty not in DIFFICULTIES:
            raise ValidationError(f"Difficulty must be one of {', '.join(DIFFICULTIES)}.")
        if self.qtype not in QUESTION_TYPES:
            raise ValidationError(f"Type must be one of {', '.join(QUESTION_TYPES)}.")
        if not self.answer:
            raise ValidationError("Answer is required.")

        if self.qtype == "mcq":
            if len(self.choices) < 2:
                raise ValidationError("Multiple choice needs at least 2 choices.")
            if len(set(self.choices)) != len(self.choices):
                raise ValidationError("Choices must be unique.")
            if self.answer not in self.choices:
                raise ValidationError("The answer must match one of the choices exactly.")
        elif self.qtype == "tf":
            self.choices = ["True", "False"]
            if self.answer.lower() not in ("true", "false"):
                raise ValidationError("True/False answer must be True or False.")
            self.answer = self.answer.capitalize()
        else:
            self.choices = []

    @property
    def choices_json(self) -> str:
        return json.dumps(self.choices)

    @classmethod
    def from_row(cls, row) -> "Question":
        """Build a Question from a sqlite3.Row (or dict)."""
        keys = row.keys()
        return cls(
            id=row["id"],
            topic=row["topic"],
            difficulty=row["difficulty"],
            qtype=row["qtype"],
            text=row["text"],
            choices=json.loads(row["choices"] or "[]"),
            answer=row["answer"],
            author=row["author"] or "",
            archived=bool(row["archived"]),
            times_used=row["times_used"] if "times_used" in keys else 0,
            last_used=row["last_used"] if "last_used" in keys else None,
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "topic": self.topic,
            "difficulty": self.difficulty,
            "qtype": self.qtype,
            "text": self.text,
            "choices": list(self.choices),
            "answer": self.answer,
            "author": self.author,
        }


@dataclass
class TOSRule:
    """One row of a Table of Specifications: how many items of a topic/difficulty."""

    topic: str
    difficulty: str
    count: int

    def validate(self) -> None:
        self.topic = (self.topic or "").strip()
        self.difficulty = (self.difficulty or "").strip().lower()
        if not self.topic:
            raise ValidationError("Every TOS rule needs a topic.")
        if self.difficulty not in DIFFICULTIES + ("any",):
            raise ValidationError(f"Bad difficulty in TOS rule: {self.difficulty!r}")
        try:
            self.count = int(self.count)
        except (TypeError, ValueError):
            raise ValidationError("TOS item count must be a whole number.") from None
        if self.count < 1:
            raise ValidationError("TOS item count must be at least 1.")

    @property
    def key(self) -> tuple[str, str]:
        return (self.topic, self.difficulty)


@dataclass
class TableOfSpecifications:
    """A named collection of TOS rules."""

    name: str
    rules: list[TOSRule] = field(default_factory=list)
    id: int | None = None

    def validate(self) -> None:
        self.name = (self.name or "").strip()
        if not self.name:
            raise ValidationError("TOS name is required.")
        if not self.rules:
            raise ValidationError("Add at least one TOS rule.")
        seen: set[tuple[str, str]] = set()
        for rule in self.rules:
            rule.validate()
            if rule.key in seen:
                raise ValidationError(
                    f"Duplicate rule for {rule.topic} / {rule.difficulty}. Merge them into one row."
                )
            seen.add(rule.key)

    @property
    def total_items(self) -> int:
        return sum(rule.count for rule in self.rules)

    def summary_by_difficulty(self) -> dict[str, int]:
        totals: dict[str, int] = {}
        for rule in self.rules:
            totals[rule.difficulty] = totals.get(rule.difficulty, 0) + rule.count
        return totals


@dataclass
class TestItem:
    """A question as it appears in one generated set (with shuffled choices)."""

    __test__ = False

    number: int
    question: Question
    choices: list[str]

    @property
    def answer_label(self) -> str:
        """The answer written the way it goes on the answer key (A, B, True, ...)."""
        if self.question.qtype == "mcq":
            index = self.choices.index(self.question.answer)
            return LETTERS[index]
        return self.question.answer

    def lettered_choices(self) -> list[tuple[str, str]]:
        if self.question.qtype == "mcq":
            return list(zip(LETTERS, self.choices))
        return []


@dataclass
class TestSet:
    """One version (Set A, Set B, ...) of a generated test."""

    __test__ = False

    label: str
    items: list[TestItem] = field(default_factory=list)

    def answer_key(self) -> list[tuple[int, str]]:
        return [(item.number, item.answer_label) for item in self.items]

    @property
    def question_ids(self) -> set[int]:
        return {item.question.id for item in self.items}


@dataclass
class GeneratedTest:
    """A full generated test: header info plus several randomized sets."""

    __test__ = False

    title: str
    course: str
    seed: int
    sets: list[TestSet] = field(default_factory=list)
    id: int | None = None
    created_at: str | None = None
    tos_name: str = ""
    warnings: list[str] = field(default_factory=list)
