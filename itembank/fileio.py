"""File input/output: CSV import/export of the bank, JSON backup, and
printable text exports of generated tests.

CSV columns: topic, difficulty, type, question, choices, answer, author
Choices are separated with a | (pipe) character, e.g.  "Lists|Tuples|Sets".
"""
from __future__ import annotations

import csv
import io
import json
import os
import re

from .models import GeneratedTest, Question, ValidationError

CSV_FIELDS = ["topic", "difficulty", "type", "question", "choices", "answer", "author"]
CHOICE_SEPARATOR = "|"


def question_to_csv_row(q: Question) -> dict:
    return {
        "topic": q.topic,
        "difficulty": q.difficulty,
        "type": q.qtype,
        "question": q.text,
        "choices": CHOICE_SEPARATOR.join(q.choices) if q.qtype == "mcq" else "",
        "answer": q.answer,
        "author": q.author,
    }


def csv_row_to_question(row: dict) -> Question:
    # Accept header names in any letter case and with stray spaces.
    clean = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
    qtype = clean.get("type") or "mcq"
    choices = [c for c in clean.get("choices", "").split(CHOICE_SEPARATOR) if c.strip()]
    q = Question(
        topic=clean.get("topic", ""),
        difficulty=clean.get("difficulty", ""),
        qtype=qtype,
        text=clean.get("question", ""),
        choices=choices,
        answer=clean.get("answer", ""),
        author=clean.get("author", ""),
    )
    q.validate()
    return q


def parse_csv(text: str) -> tuple[list[Question], list[str]]:
    """Read questions from CSV text.

    Returns (valid_questions, errors). Bad rows are skipped and reported with
    their line number so the instructor can fix them.
    """
    questions, errors = [], []
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    if not reader.fieldnames or "question" not in [f.strip().lower() for f in reader.fieldnames]:
        return [], ["The CSV must have a header row with at least: " + ", ".join(CSV_FIELDS)]
    for line_no, row in enumerate(reader, start=2):
        try:
            questions.append(csv_row_to_question(row))
        except ValidationError as exc:
            errors.append(f"Line {line_no}: {exc}")
    return questions, errors


def read_csv_file(path: str) -> tuple[list[Question], list[str]]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return parse_csv(fh.read())


def questions_to_csv(questions: list[Question]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS)
    writer.writeheader()
    for q in questions:
        writer.writerow(question_to_csv_row(q))
    return buffer.getvalue()


def write_csv_file(path: str, questions: list[Question]) -> str:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(questions_to_csv(questions))
    return path


def write_json_backup(path: str, questions: list[Question]) -> str:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump([q.to_dict() for q in questions], fh, indent=2, ensure_ascii=False)
    return path


def read_json_backup(path: str) -> list[Question]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    result = []
    for item in data:
        q = Question(
            topic=item["topic"], difficulty=item["difficulty"], qtype=item.get("qtype", "mcq"),
            text=item["text"], choices=item.get("choices", []), answer=item["answer"],
            author=item.get("author", ""),
        )
        q.validate()
        result.append(q)
    return result


# ------------------------------------------------------------ printable text

def render_test_text(test: GeneratedTest, set_label: str | None = None, with_key: bool = True) -> str:
    """Render one or all sets of a test as plain printable text."""
    lines: list[str] = []
    for test_set in test.sets:
        if set_label and test_set.label != set_label:
            continue
        lines.append("=" * 70)
        lines.append(f"{test.title}  -  SET {test_set.label}")
        if test.course:
            lines.append(test.course)
        lines.append("Name: ______________________   Section: ________   Date: __________")
        lines.append("=" * 70)
        lines.append("")
        for item in test_set.items:
            lines.append(f"{item.number}. {item.question.text}")
            if item.question.qtype == "mcq":
                for letter, choice in item.lettered_choices():
                    lines.append(f"     {letter}. {choice}")
            elif item.question.qtype == "tf":
                lines.append("     True / False")
            else:
                lines.append("     Answer: ________________________________")
            lines.append("")
        lines.append("\f")  # page break for printers
    if with_key:
        lines.append("=" * 70)
        lines.append(f"ANSWER KEY - {test.title}")
        lines.append("=" * 70)
        for test_set in test.sets:
            if set_label and test_set.label != set_label:
                continue
            lines.append(f"Set {test_set.label}:")
            for number, answer in test_set.answer_key():
                lines.append(f"  {number:>3}. {answer}")
            lines.append("")
    return "\n".join(lines)


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")
    return cleaned or "exam"


def export_test_file(folder: str, test: GeneratedTest, set_label: str | None = None) -> str:
    """Write a printable .txt export to disk and return its path."""
    os.makedirs(folder, exist_ok=True)
    suffix = f"_set{set_label}" if set_label else "_all_sets"
    path = os.path.join(folder, f"{safe_filename(test.title)}_{test.id}{suffix}.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(render_test_text(test, set_label))
    return path
