"""Tests for the offline assistant chatbot: bank answers, how-to help, drafting, the route."""
import os

import pytest

from itembank import assistant, db, seed_sample
from itembank.models import Question
from itembank.starter_questions import STARTER_QUESTIONS


@pytest.fixture
def seeded(conn):
    seed_sample(conn)
    return conn


def ask(client, message, history=None):
    resp = client.post("/assistant/chat", json={"message": message, "history": history or []})
    assert resp.status_code == 200
    return resp.get_json()


# ------------------------------------------------------------------ offline mode

def test_offline_counts_per_topic(client, seeded):
    snap = assistant.bank_snapshot(seeded)
    row = snap["topics"]["Functions"]
    data = ask(client, "How many questions on Functions?")
    assert f"**{row['total']}**" in data["reply"] and "Functions" in data["reply"]
    data = ask(client, "how many hard questions on functions")
    assert f"**{row['hard']}** hard" in data["reply"]


def test_offline_partial_topic_name_and_totals(client, seeded):
    snap = assistant.bank_snapshot(seeded)
    data = ask(client, "how many items about dictionaries?")
    assert "Lists and Dictionaries" in data["reply"]
    data = ask(client, "How many questions are in the bank?")
    assert f"**{snap['total']}**" in data["reply"]
    data = ask(client, "how many easy questions do we have")
    assert f"**{snap['by_difficulty']['easy']}** easy" in data["reply"]


def test_offline_topics_tos_tests_unused(client, seeded):
    assert "topic(s)" in ask(client, "Which topics do we have?")["reply"]
    assert "Python Midterm (sample)" in ask(client, "Is my TOS ready?")["reply"]
    assert "0 test(s)" in ask(client, "how many tests were generated?")["reply"]
    assert "never been used" in ask(client, "how many questions are unused?")["reply"]


@pytest.mark.parametrize("question,expected", [
    ("How do I grade bubble sheets?", "bubble sheets"),
    ("how does the barcode scanner work", "Scan a paper"),
    ("how to import a csv", "Import questions"),
    ("how do I make a test", "Generate a test"),
    ("what is a table of specifications", "Table of Specifications"),
])
def test_offline_feature_help(client, seeded, question, expected):
    assert expected in ask(client, question)["reply"]


def test_offline_greeting_unknown_and_empty(client, seeded):
    assert "Try asking" in ask(client, "hello")["reply"]
    assert "didn't catch" in ask(client, "what is the weather in Manila")["reply"]
    assert "Try asking" in ask(client, "")["reply"]


def test_draft_by_topic_difficulty_and_count(client, seeded):
    data = ask(client, "Draft 2 medium questions on Functions")
    assert len(data["drafts"]) == 2
    assert all(d["topic"] == "Functions" and d["difficulty"] == "medium" for d in data["drafts"])
    assert "Review & save" in data["reply"]


def test_draft_type_alias_and_number_words(client, seeded):
    data = ask(client, "Write a true/false question about loops")
    assert len(data["drafts"]) == 1
    d = data["drafts"][0]
    assert d["topic"] == "Control Flow" and d["qtype"] == "tf" and d["answer"] in ("True", "False")
    data = ask(client, "give me three questions on file i/o")
    assert len(data["drafts"]) == 3 and {d["topic"] for d in data["drafts"]} == {"File I/O"}


def test_draft_skips_questions_already_in_bank(client, seeded):
    medium_fn = [q for q in STARTER_QUESTIONS if q[0] == "Functions" and q[1] == "medium"]
    for t, d, k, text, choices, ans in medium_fn[:-1]:
        db.add_question(seeded, Question(topic=t, difficulty=d, qtype=k, text=text, choices=choices, answer=ans))
    data = ask(client, "draft 5 medium questions on functions")
    assert [d["text"] for d in data["drafts"]] == [medium_fn[-1][3]]
    assert "all the new starter questions" in data["reply"]


def test_draft_template_for_unknown_topic(client, seeded):
    data = ask(client, "Draft 2 questions about Networking")
    assert len(data["drafts"]) == 2
    d = data["drafts"][0]
    assert d["template"] and d["topic"] == "Networking" and "[" in d["text"]
    assert "fill-in template" in data["reply"]


def test_draft_without_topic_asks_which(client, seeded):
    data = ask(client, "draft a question")
    assert "Which topic" in data["reply"] and not data["drafts"]


def test_how_to_add_is_not_a_draft(client, seeded):
    data = ask(client, "How do I add a question?")
    assert "Add a question" in data["reply"] and not data["drafts"]


def test_every_starter_question_is_valid_and_new():
    seen = set()
    for t, d, k, text, choices, ans in STARTER_QUESTIONS:
        q = Question(topic=t, difficulty=d, qtype=k, text=text, choices=list(choices), answer=ans)
        q.validate()
        assert text not in seen
        seen.add(text)
    csv_path = os.path.join(os.path.dirname(__file__), "..", "sample_data", "sample_questions.csv")
    with open(csv_path, encoding="utf-8") as fh:
        sample = fh.read()
    assert not [text for text in seen if text in sample]


def test_offline_empty_bank(client):
    assert "empty" in ask(client, "which topics?")["reply"]


# ------------------------------------------------------------------ route and page

def test_chat_requires_json(client):
    assert client.post("/assistant/chat", data={"message": "hi"}).status_code == 400


def test_chat_behind_password(app):
    app.config["APP_PASSWORD"] = "pw"
    c = app.test_client()
    resp = c.post("/assistant/chat", json={"message": "hi"})
    assert resp.status_code == 302 and "/login" in resp.headers["Location"]


def test_widget_on_pages(client, seeded):
    for url in ["/", "/questions", "/generate", "/scan", "/tos"]:
        html = client.get(url).get_data(as_text=True)
        assert 'id="chatbot"' in html and "Offline" in html, url


def test_question_form_prefilled_from_draft(client, seeded):
    resp = client.get("/questions/new", query_string={
        "from": "assistant", "topic": "Loops", "difficulty": "medium", "qtype": "mcq",
        "text": "Which loop runs at least once?", "answer": "none",
        "choice": ["for", "while", "none"]})
    html = resp.get_data(as_text=True)
    assert "Drafted by the assistant" in html
    assert "Which loop runs at least once?" in html
    assert "for\nwhile\nnone" in html
    assert '<option value="medium" selected' in html


# ------------------------------------------------------------------ helpers

GOOD_DRAFT = {"topic": "Loops", "difficulty": "easy", "qtype": "mcq",
              "text": "Which keyword starts a loop over a list?",
              "choices": ["for", "if", "def", "class"], "answer": "for"}
BAD_DRAFT = {"topic": "Loops", "difficulty": "easy", "qtype": "mcq", "text": "Broken?",
             "choices": ["a", "b"], "answer": "c"}


def test_clean_draft_rules():
    assert assistant.clean_draft(GOOD_DRAFT)["choices"] == GOOD_DRAFT["choices"]
    assert assistant.clean_draft(BAD_DRAFT) is None
    tf = assistant.clean_draft({"topic": "X", "difficulty": "hard", "qtype": "tf",
                                "text": "Lists are mutable.", "choices": [], "answer": "true"})
    assert tf["answer"] == "True" and tf["choices"] == []


def test_snapshot_counts_match_db(seeded):
    snap = assistant.bank_snapshot(seeded)
    assert snap["total"] == len(db.list_questions(seeded))
    assert sum(t["total"] for t in snap["topics"].values()) == snap["total"]
