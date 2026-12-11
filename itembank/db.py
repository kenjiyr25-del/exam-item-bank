"""SQLite storage layer.

All SQL lives here. Functions take and return the domain classes from
models.py so the rest of the app never writes SQL directly.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime

from flask import current_app, g

from .models import GeneratedTest, Question, TableOfSpecifications, TOSRule

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    topic       TEXT NOT NULL,
    difficulty  TEXT NOT NULL CHECK (difficulty IN ('easy','medium','hard')),
    qtype       TEXT NOT NULL DEFAULT 'mcq',
    text        TEXT NOT NULL,
    choices     TEXT NOT NULL DEFAULT '[]',
    answer      TEXT NOT NULL,
    author      TEXT NOT NULL DEFAULT '',
    archived    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tos_rules (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tos_id      INTEGER NOT NULL REFERENCES tos(id) ON DELETE CASCADE,
    topic       TEXT NOT NULL,
    difficulty  TEXT NOT NULL,
    count       INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS tests (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    course      TEXT NOT NULL DEFAULT '',
    tos_name    TEXT NOT NULL DEFAULT '',
    seed        INTEGER NOT NULL,
    num_sets    INTEGER NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS test_items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    test_id      INTEGER NOT NULL REFERENCES tests(id) ON DELETE CASCADE,
    set_label    TEXT NOT NULL,
    position     INTEGER NOT NULL,
    question_id  INTEGER NOT NULL REFERENCES questions(id),
    choice_order TEXT NOT NULL DEFAULT '[]'
);

-- answer sheets read by the camera, waiting for the teacher to check and save
CREATE TABLE IF NOT EXISTS sheet_scans (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    test_id     INTEGER NOT NULL REFERENCES tests(id) ON DELETE CASCADE,
    set_label   TEXT NOT NULL,
    answers     TEXT NOT NULL DEFAULT '{}',
    flags       TEXT NOT NULL DEFAULT '{}',
    image       BLOB,
    created_at  TEXT NOT NULL
);

-- saved scores, one row per student paper
CREATE TABLE IF NOT EXISTS results (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    test_id     INTEGER NOT NULL REFERENCES tests(id) ON DELETE CASCADE,
    set_label   TEXT NOT NULL,
    student     TEXT NOT NULL DEFAULT '',
    answers     TEXT NOT NULL DEFAULT '{}',
    score       INTEGER NOT NULL,
    total       INTEGER NOT NULL,
    source      TEXT NOT NULL DEFAULT 'manual',
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_results_test ON results(test_id);
CREATE INDEX IF NOT EXISTS idx_items_question ON test_items(question_id);
CREATE INDEX IF NOT EXISTS idx_items_test ON test_items(test_id);
"""

# Usage statistics are computed with a sub-query so every question query
# also knows how many distinct tests used it and when it was last used.
_QUESTION_SELECT = """
SELECT q.*,
       COALESCE(u.times_used, 0) AS times_used,
       u.last_used AS last_used
FROM questions q
LEFT JOIN (
    SELECT ti.question_id,
           COUNT(DISTINCT ti.test_id) AS times_used,
           MAX(t.created_at) AS last_used
    FROM test_items ti JOIN tests t ON t.id = ti.test_id
    GROUP BY ti.question_id
) u ON u.question_id = q.id
"""


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db() -> sqlite3.Connection:
    """Return the connection for this request, opening it if needed."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


# ---------------------------------------------------------------- questions

def add_question(conn, q: Question) -> int:
    q.validate()
    cur = conn.execute(
        "INSERT INTO questions (topic, difficulty, qtype, text, choices, answer, author, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (q.topic, q.difficulty, q.qtype, q.text, q.choices_json, q.answer, q.author, now()),
    )
    conn.commit()
    q.id = cur.lastrowid
    return q.id


def update_question(conn, q: Question) -> None:
    q.validate()
    conn.execute(
        "UPDATE questions SET topic=?, difficulty=?, qtype=?, text=?, choices=?, answer=?, author=?"
        " WHERE id=?",
        (q.topic, q.difficulty, q.qtype, q.text, q.choices_json, q.answer, q.author, q.id),
    )
    conn.commit()


def set_archived(conn, qid: int, archived: bool) -> None:
    conn.execute("UPDATE questions SET archived=? WHERE id=?", (int(archived), qid))
    conn.commit()


def delete_question(conn, qid: int) -> bool:
    """Delete a question only if it was never used; otherwise it must be archived.

    Returns True when deleted. Used questions are kept so history stays correct.
    """
    used = conn.execute("SELECT 1 FROM test_items WHERE question_id=? LIMIT 1", (qid,)).fetchone()
    if used:
        return False
    conn.execute("DELETE FROM questions WHERE id=?", (qid,))
    conn.commit()
    return True


def get_question(conn, qid: int) -> Question | None:
    row = conn.execute(_QUESTION_SELECT + " WHERE q.id = ?", (qid,)).fetchone()
    return Question.from_row(row) if row else None


def list_questions(conn, topic=None, difficulty=None, search=None, include_archived=False):
    clauses, params = [], []
    if not include_archived:
        clauses.append("q.archived = 0")
    if topic:
        clauses.append("q.topic = ?")
        params.append(topic)
    if difficulty:
        clauses.append("q.difficulty = ?")
        params.append(difficulty)
    if search:
        clauses.append("q.text LIKE ?")
        params.append(f"%{search}%")
    sql = _QUESTION_SELECT
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY q.topic, CASE q.difficulty WHEN 'easy' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, q.id"
    return [Question.from_row(r) for r in conn.execute(sql, params).fetchall()]


def list_topics(conn) -> list[str]:
    rows = conn.execute("SELECT DISTINCT topic FROM questions WHERE archived=0 ORDER BY topic")
    return [r["topic"] for r in rows]


def bank_matrix(conn) -> dict[str, dict[str, int]]:
    """Count active questions per topic and difficulty: {topic: {difficulty: n}}."""
    matrix: dict[str, dict[str, int]] = {}
    rows = conn.execute(
        "SELECT topic, difficulty, COUNT(*) AS n FROM questions WHERE archived=0"
        " GROUP BY topic, difficulty"
    )
    for r in rows:
        matrix.setdefault(r["topic"], {"easy": 0, "medium": 0, "hard": 0})[r["difficulty"]] = r["n"]
    return matrix


# ---------------------------------------------------------------- TOS

def save_tos(conn, tos: TableOfSpecifications) -> int:
    tos.validate()
    if tos.id:
        conn.execute("UPDATE tos SET name=? WHERE id=?", (tos.name, tos.id))
        conn.execute("DELETE FROM tos_rules WHERE tos_id=?", (tos.id,))
    else:
        cur = conn.execute("INSERT INTO tos (name, created_at) VALUES (?, ?)", (tos.name, now()))
        tos.id = cur.lastrowid
    conn.executemany(
        "INSERT INTO tos_rules (tos_id, topic, difficulty, count) VALUES (?, ?, ?, ?)",
        [(tos.id, r.topic, r.difficulty, r.count) for r in tos.rules],
    )
    conn.commit()
    return tos.id


def get_tos(conn, tos_id: int) -> TableOfSpecifications | None:
    row = conn.execute("SELECT * FROM tos WHERE id=?", (tos_id,)).fetchone()
    if not row:
        return None
    rules = [
        TOSRule(r["topic"], r["difficulty"], r["count"])
        for r in conn.execute("SELECT * FROM tos_rules WHERE tos_id=? ORDER BY id", (tos_id,))
    ]
    return TableOfSpecifications(name=row["name"], rules=rules, id=row["id"])


def list_tos(conn) -> list[TableOfSpecifications]:
    ids = [r["id"] for r in conn.execute("SELECT id FROM tos ORDER BY name")]
    return [get_tos(conn, i) for i in ids]


def delete_tos(conn, tos_id: int) -> None:
    conn.execute("DELETE FROM tos WHERE id=?", (tos_id,))
    conn.commit()


# ---------------------------------------------------------------- tests / history

def save_test(conn, test: GeneratedTest) -> int:
    test.created_at = now()
    cur = conn.execute(
        "INSERT INTO tests (title, course, tos_name, seed, num_sets, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (test.title, test.course, test.tos_name, test.seed, len(test.sets), test.created_at),
    )
    test.id = cur.lastrowid
    rows = []
    for test_set in test.sets:
        for item in test_set.items:
            rows.append(
                (test.id, test_set.label, item.number, item.question.id, json.dumps(item.choices))
            )
    conn.executemany(
        "INSERT INTO test_items (test_id, set_label, position, question_id, choice_order)"
        " VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    return test.id


def get_test(conn, test_id: int) -> GeneratedTest | None:
    """Rebuild a saved test exactly as it was generated (same order, same choices)."""
    from .models import TestItem, TestSet

    row = conn.execute("SELECT * FROM tests WHERE id=?", (test_id,)).fetchone()
    if not row:
        return None
    test = GeneratedTest(
        title=row["title"], course=row["course"], seed=row["seed"],
        id=row["id"], created_at=row["created_at"], tos_name=row["tos_name"],
    )
    sets: dict[str, TestSet] = {}
    items = conn.execute(
        "SELECT * FROM test_items WHERE test_id=? ORDER BY set_label, position", (test_id,)
    ).fetchall()
    cache: dict[int, Question] = {}
    for it in items:
        qid = it["question_id"]
        if qid not in cache:
            cache[qid] = get_question(conn, qid)
        test_set = sets.setdefault(it["set_label"], TestSet(label=it["set_label"]))
        test_set.items.append(TestItem(it["position"], cache[qid], json.loads(it["choice_order"])))
    test.sets = list(sets.values())
    return test


def list_tests(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT t.*, COUNT(DISTINCT ti.question_id) AS unique_items,"
        " COUNT(ti.id) / MAX(t.num_sets, 1) AS items_per_set"
        " FROM tests t LEFT JOIN test_items ti ON ti.test_id = t.id"
        " GROUP BY t.id ORDER BY t.id DESC"
    )
    return [dict(r) for r in rows]


def delete_test(conn, test_id: int) -> None:
    conn.execute("DELETE FROM tests WHERE id=?", (test_id,))
    conn.commit()


def question_history(conn, qid: int) -> list[dict]:
    rows = conn.execute(
        "SELECT t.id, t.title, t.course, t.created_at, GROUP_CONCAT(ti.set_label, ', ') AS sets"
        " FROM test_items ti JOIN tests t ON t.id = ti.test_id"
        " WHERE ti.question_id=? GROUP BY t.id ORDER BY t.id DESC",
        (qid,),
    )
    return [dict(r) for r in rows]


def usage_counts(conn) -> dict[int, int]:
    """{question_id: number of distinct tests that used it}."""
    rows = conn.execute(
        "SELECT question_id, COUNT(DISTINCT test_id) AS n FROM test_items GROUP BY question_id"
    )
    return {r["question_id"]: r["n"] for r in rows}


def recently_used_ids(conn, last_n_tests: int) -> set[int]:
    """Question ids used in the most recent N tests."""
    if last_n_tests <= 0:
        return set()
    rows = conn.execute(
        "SELECT DISTINCT question_id FROM test_items WHERE test_id IN"
        " (SELECT id FROM tests ORDER BY id DESC LIMIT ?)",
        (last_n_tests,),
    )
    return {r["question_id"] for r in rows}


# ---------------------------------------------------------------- sheet scans and results

def save_scan(conn, test_id: int, set_label: str, answers: dict, flags: dict, image: bytes) -> int:
    # keep only recent unsaved scans (they hold a picture each)
    conn.execute("DELETE FROM sheet_scans WHERE created_at < datetime('now', 'localtime', '-2 days')")
    cur = conn.execute(
        "INSERT INTO sheet_scans (test_id, set_label, answers, flags, image, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (test_id, set_label, json.dumps({str(k): v for k, v in answers.items()}),
         json.dumps({str(k): v for k, v in flags.items()}), image, now()),
    )
    conn.commit()
    return cur.lastrowid


def get_scan(conn, scan_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM sheet_scans WHERE id=?", (scan_id,)).fetchone()
    if not row:
        return None
    data = dict(row)
    data["answers"] = {int(k): v for k, v in json.loads(row["answers"]).items()}
    data["flags"] = {int(k): v for k, v in json.loads(row["flags"]).items()}
    return data


def save_result(conn, test_id: int, set_label: str, student: str, answers: dict,
                score: int, total: int, source: str) -> int:
    cur = conn.execute(
        "INSERT INTO results (test_id, set_label, student, answers, score, total, source, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (test_id, set_label, student.strip(), json.dumps({str(k): v for k, v in answers.items()}),
         score, total, source, now()),
    )
    conn.commit()
    return cur.lastrowid


def list_results(conn, test_id: int) -> list[dict]:
    rows = conn.execute("SELECT * FROM results WHERE test_id=? ORDER BY id DESC", (test_id,))
    out = []
    for r in rows:
        d = dict(r)
        d["answers"] = {int(k): v for k, v in json.loads(r["answers"]).items()}
        d["percent"] = round(d["score"] * 100 / d["total"]) if d["total"] else 0
        out.append(d)
    return out


def delete_result(conn, result_id: int) -> int | None:
    row = conn.execute("SELECT test_id FROM results WHERE id=?", (result_id,)).fetchone()
    conn.execute("DELETE FROM results WHERE id=?", (result_id,))
    conn.commit()
    return row["test_id"] if row else None
