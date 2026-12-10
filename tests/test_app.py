import io
import re

from itembank import db, seed_sample
from itembank.models import TableOfSpecifications, TOSRule


def add_q(client, **overrides):
    data = {"topic": "Loops", "difficulty": "easy", "qtype": "mcq", "text": "Q?",
            "choices": "for\nwhile\nloop", "answer": "for", "author": "Prof"}
    data.update(overrides)
    return client.post("/questions/new", data=data, follow_redirects=True)


def test_pages_load(client):
    for url in ["/", "/questions", "/questions/new", "/questions/import", "/tos", "/tos/new",
                "/generate", "/tests", "/health"]:
        assert client.get(url).status_code == 200, url


def test_add_and_edit_question(client, conn):
    resp = add_q(client)
    assert b"Question added" in resp.data
    q = db.list_questions(conn)[0]
    resp = client.post(f"/questions/{q.id}/edit", data={
        "topic": "Loops", "difficulty": "hard", "qtype": "tf", "text": "Loops loop.",
        "choices": "", "answer": "true", "author": "",
    }, follow_redirects=True)
    assert b"Question updated" in resp.data
    q = db.get_question(conn, q.id)
    assert (q.difficulty, q.qtype, q.answer) == ("hard", "tf", "True")


def test_add_invalid_question_shows_error(client, conn):
    resp = add_q(client, answer="nope")
    assert b"must match one of the choices" in resp.data
    assert db.list_questions(conn) == []


def test_import_csv_skips_duplicates(client, conn):
    csv_text = ("topic,difficulty,type,question,choices,answer,author\n"
                "Loops,easy,mcq,Which loop?,for|while,for,\n"
                "Loops,easy,mcq,Which loop?,for|while,for,\n"
                "Loops,bad,mcq,Broken,for|while,for,\n")
    resp = client.post("/questions/import", data={"file": (io.BytesIO(csv_text.encode()), "q.csv")},
                       content_type="multipart/form-data", follow_redirects=True)
    assert b"Imported 1 question" in resp.data
    assert b"Line 4" in resp.data
    assert len(db.list_questions(conn)) == 1


def test_export_csv(client):
    add_q(client)
    resp = client.get("/questions/export.csv")
    assert resp.mimetype == "text/csv"
    assert b"Loops,easy,mcq,Q?,for|while|loop,for,Prof" in resp.data


def test_full_flow_generate_print_history(client, conn):
    seed_sample(conn)
    tos = db.list_tos(conn)[0]
    resp = client.post("/generate", data={
        "tos_id": tos.id, "num_sets": 2, "title": "Midterm", "course": "ELEC4",
        "unique_sets": "1", "shuffle_choices": "1", "avoid_recent": "1", "seed": "123",
    }, follow_redirects=True)
    assert b"Generated 2 set(s)" in resp.data
    test_id = db.list_tests(conn)[0]["id"]

    test = db.get_test(conn, test_id)
    assert [s.label for s in test.sets] == ["A", "B"]
    assert all(len(s.items) == tos.total_items for s in test.sets)

    printable = client.get(f"/tests/{test_id}/print?mode=both")
    assert b"SET A" in printable.data and b"ANSWER KEY" in printable.data

    txt = client.get(f"/tests/{test_id}/download.txt?set=A")
    assert txt.mimetype == "text/plain"
    assert b"SET A" in txt.data and b"SET B" not in txt.data

    # usage history is recorded on each question
    used_id = test.sets[0].items[0].question.id
    assert db.get_question(conn, used_id).times_used == 1
    detail = client.get(f"/questions/{used_id}")
    assert b"Midterm" in detail.data


def test_generate_reports_shortage(client, conn):
    add_q(client)
    db.save_tos(conn, TableOfSpecifications("Too big", [TOSRule("Loops", "easy", 5)]))
    tos_id = db.list_tos(conn)[0].id
    resp = client.post("/generate", data={"tos_id": tos_id, "num_sets": 1}, follow_redirects=True)
    assert b"need 5, bank has 1" in resp.data


def test_used_question_is_archived_not_deleted(client, conn):
    seed_sample(conn)
    tos = db.list_tos(conn)[0]
    client.post("/generate", data={"tos_id": tos.id, "num_sets": 1})
    used_id = db.get_test(conn, db.list_tests(conn)[0]["id"]).sets[0].items[0].question.id
    resp = client.post(f"/questions/{used_id}/delete", follow_redirects=True)
    assert b"archived instead" in resp.data
    assert db.get_question(conn, used_id).archived


def test_unused_question_can_be_deleted(client, conn):
    add_q(client)
    qid = db.list_questions(conn)[0].id
    client.post(f"/questions/{qid}/delete")
    assert db.get_question(conn, qid) is None


def test_tos_form_saves_rules(client, conn):
    resp = client.post("/tos/new", data={
        "name": "Final", "rule_topic": ["Loops", "Functions", ""],
        "rule_difficulty": ["easy", "hard", "easy"], "rule_count": ["3", "2", "1"],
    }, follow_redirects=True)
    assert b"saved" in resp.data
    tos = db.list_tos(conn)[0]
    assert [(r.topic, r.difficulty, r.count) for r in tos.rules] == [("Loops", "easy", 3), ("Functions", "hard", 2)]


def test_password_gate(tmp_path):
    from itembank import create_app
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "x.db"),
                      "EXPORT_DIR": str(tmp_path / "e"), "SEED_SAMPLE": False, "APP_PASSWORD": "s3cret"})
    client = app.test_client()
    assert client.get("/").status_code == 302
    assert client.get("/health").status_code == 200
    assert b"Wrong password" in client.post("/login", data={"password": "no"}, follow_redirects=True).data
    resp = client.post("/login?next=/questions", data={"password": "s3cret"})
    assert resp.headers["Location"].endswith("/questions")
    assert client.get("/").status_code == 200


def test_seeded_app_has_sample_data(tmp_path):
    from itembank import create_app
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "s.db"),
                      "EXPORT_DIR": str(tmp_path / "e"), "SEED_SAMPLE": True, "APP_PASSWORD": ""})
    page = app.test_client().get("/").data.decode()
    assert re.search(r"Active questions</small><b>40</b>", page)


def test_railway_volume_path_is_used(tmp_path, monkeypatch):
    from itembank import create_app
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.delenv("EXPORT_DIR", raising=False)
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path / "vol"))
    app = create_app({"TESTING": True, "SEED_SAMPLE": False})
    assert app.config["DATABASE"] == str(tmp_path / "vol" / "itembank.db")
    assert app.config["EXPORT_DIR"] == str(tmp_path / "vol" / "exports")


def test_database_path_wins_over_railway_volume(tmp_path, monkeypatch):
    from itembank import create_app
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path / "vol"))
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "custom.db"))
    app = create_app({"TESTING": True, "SEED_SAMPLE": False})
    assert app.config["DATABASE"] == str(tmp_path / "custom.db")
