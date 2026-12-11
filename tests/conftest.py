import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from itembank import create_app, db  # noqa: E402
from itembank.models import Question, TableOfSpecifications, TOSRule  # noqa: E402


@pytest.fixture
def app(tmp_path):
    # Set TEST_DATABASE_URL to run the tests on PostgreSQL. It WIPES that database.
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        c = db.connect(url)
        c.execute("DROP TABLE IF EXISTS test_items, tests, tos_rules, tos, questions CASCADE")
        c.commit()
        c.close()
    app = create_app({
        "TESTING": True,
        "DATABASE": url or str(tmp_path / "test.db"),
        "EXPORT_DIR": str(tmp_path / "exports"),
        "SEED_SAMPLE": False,
        "APP_PASSWORD": "",
    })
    return app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def conn(app):
    c = db.connect(app.config["DATABASE"])
    yield c
    c.close()


def make_pool(per_cell=4):
    """Build an in-memory pool: 2 topics x 3 difficulties x per_cell questions."""
    pool, next_id = [], 1
    for topic in ("Loops", "Functions"):
        for diff in ("easy", "medium", "hard"):
            for i in range(per_cell):
                pool.append(Question(
                    id=next_id, topic=topic, difficulty=diff, qtype="mcq",
                    text=f"{topic} {diff} question {i}?", choices=["A1", "B1", "C1", "D1"],
                    answer="C1",
                ))
                next_id += 1
    return pool


@pytest.fixture
def pool():
    return make_pool()


@pytest.fixture
def tos():
    return TableOfSpecifications(name="Quiz", rules=[
        TOSRule("Loops", "easy", 2),
        TOSRule("Functions", "medium", 1),
        TOSRule("Functions", "hard", 1),
    ])
