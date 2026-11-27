from itembank.fileio import (
    export_test_file, parse_csv, questions_to_csv, read_csv_file, read_json_backup,
    render_test_text, safe_filename, write_csv_file, write_json_backup,
)
from itembank.generator import TestGenerator


def test_csv_round_trip(tmp_path, pool):
    path = tmp_path / "bank.csv"
    write_csv_file(str(path), pool)
    loaded, errors = read_csv_file(str(path))
    assert errors == []
    assert [q.to_dict() | {"id": None} for q in loaded] == [q.to_dict() | {"id": None} for q in pool]


def test_csv_reports_bad_rows():
    text = (
        "Topic,Difficulty,Type,Question,Choices,Answer,Author\n"
        "Loops,easy,mcq,Good?,a|b,a,\n"
        "Loops,impossible,mcq,Bad difficulty?,a|b,a,\n"
        "Loops,easy,mcq,Bad answer?,a|b,z,\n"
        "Loops,easy,tf,Is it?,,true,\n"
    )
    questions, errors = parse_csv(text)
    assert len(questions) == 2
    assert len(errors) == 2
    assert errors[0].startswith("Line 3")


def test_csv_requires_header():
    questions, errors = parse_csv("just,some,text\n1,2,3\n")
    assert questions == [] and errors


def test_json_backup_round_trip(tmp_path, pool):
    path = tmp_path / "backup.json"
    write_json_backup(str(path), pool)
    loaded = read_json_backup(str(path))
    assert len(loaded) == len(pool)
    assert loaded[0].text == pool[0].text


def test_export_text_file(tmp_path, pool, tos):
    test = TestGenerator(pool, seed=5).generate(tos, num_sets=2, title="Midterm: Exam/1")
    test.id = 9
    path = export_test_file(str(tmp_path), test, "B")
    content = open(path, encoding="utf-8").read()
    assert path.endswith("Midterm_Exam_1_9_setB.txt")
    assert "SET B" in content and "SET A" not in content
    assert "ANSWER KEY" in content
    full = render_test_text(test)
    assert "SET A" in full and "SET B" in full


def test_questions_to_csv_header(pool):
    assert questions_to_csv(pool[:1]).splitlines()[0] == "topic,difficulty,type,question,choices,answer,author"


def test_safe_filename():
    assert safe_filename("../../etc/passwd") == "etc_passwd"
    assert safe_filename("???") == "exam"
