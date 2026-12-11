"""Paper codes (barcode / QR on printed sets), the scanner pages and the quick checker."""
import re

import pytest

from itembank import db, paper, seed_sample
from itembank.models import Question, TestItem, TestSet


# ------------------------------------------------------------------ codes

def test_code_round_trip():
    code = paper.make_code(12, "a")
    assert re.fullmatch(r"IB-12-A-[0-9A-Z]{2}", code)
    assert paper.parse_code(code) == paper.PaperCode(12, "A")
    assert paper.parse_code(code).code == code


def test_parse_accepts_links_and_lowercase():
    code = paper.make_code(7, "C")
    assert paper.parse_code(f"https://exam-item-bank.onrender.com/s/{code}") == paper.PaperCode(7, "C")
    assert paper.parse_code(f"http://localhost:5000/s/{code.lower()}/?x=1") == paper.PaperCode(7, "C")
    assert paper.parse_code(f"  {code}\n") == paper.PaperCode(7, "C")


@pytest.mark.parametrize("bad", [
    "", None, "hello", "4800123456789", "IB-12-A", "IB-X-A-00", "https://example.com/",
])
def test_parse_rejects_other_codes(bad):
    assert paper.parse_code(bad) is None


def test_parse_rejects_wrong_check_characters():
    code = paper.make_code(12, "A")
    # same check characters, different set: must not open Set B by mistake
    assert paper.parse_code(code.replace("-A-", "-B-")) is None
    other = "00" if not code.endswith("00") else "11"
    assert paper.parse_code(code[:-2] + other) is None


def test_svgs_are_inline_and_sized_by_css():
    code = paper.make_code(3, "B")
    bar = paper.barcode_svg(code)
    assert bar.startswith('<svg class="barcode"') and "<?xml" not in bar
    assert code in bar  # aria-label for screen readers
    qr = paper.qr_svg("https://x.test/s/" + code)
    assert qr.startswith("<svg") and 'class="qrcode"' in qr and "width=" not in qr.split(">")[0]


def _barcode_image(code, Image):
    modules = paper.barcode.Code128(code).build()[0]
    quiet, scale, h = 10, 3, 60
    img = Image.new("L", ((len(modules) + 2 * quiet) * scale, h), 255)
    for i, bit in enumerate(modules):
        if bit == "1":
            for x in range((quiet + i) * scale, (quiet + i + 1) * scale):
                for y in range(h):
                    img.putpixel((x, y), 0)
    return img


def test_printed_codes_really_decode():
    """Decode the generated barcode and QR with a real reader (ZXing), when installed."""
    zxingcpp = pytest.importorskip("zxingcpp")
    Image = pytest.importorskip("PIL.Image")
    import io

    code = paper.make_code(42, "D")
    found = zxingcpp.read_barcodes(_barcode_image(code, Image))
    assert [r.text for r in found] == [code]

    buf = io.BytesIO()
    paper.segno.make("https://x.test/s/" + code, error="m").save(buf, kind="png", scale=6, border=4)
    found = zxingcpp.read_barcodes(Image.open(io.BytesIO(buf.getvalue())))
    assert paper.parse_code(found[0].text) == paper.PaperCode(42, "D")


# ------------------------------------------------------------------ grading

def _set():
    q1 = Question(id=1, topic="T", difficulty="easy", qtype="mcq", text="?", choices=["x", "y", "z"], answer="z")
    q2 = Question(id=2, topic="T", difficulty="easy", qtype="tf", text="?", answer="True")
    q3 = Question(id=3, topic="T", difficulty="easy", qtype="identification", text="?", answer="List comprehension")
    return TestSet("A", [TestItem(1, q1, ["z", "x", "y"]), TestItem(2, q2, []), TestItem(3, q3, [])])


def test_grade_all_correct_with_loose_input():
    result = paper.grade_set(_set(), {1: "a", 2: "t", 3: "  list   COMPREHENSION "})
    assert (result["score"], result["total"], result["percent"]) == (3, 3, 100)


def test_grade_wrong_and_blank():
    result = paper.grade_set(_set(), {1: "C", 2: "False"})
    assert result["score"] == 0 and result["answered"] == 2
    assert [r["expected"] for r in result["rows"]] == ["A", "True", "List comprehension"]
    assert [r["ok"] for r in result["rows"]] == [False, False, False]


# ------------------------------------------------------------------ pages

@pytest.fixture
def made_test(client, conn):
    seed_sample(conn)
    tos = db.list_tos(conn)[0]
    client.post("/generate", data={"tos_id": tos.id, "num_sets": 2, "title": "Midterm",
                                   "unique_sets": "1", "seed": "5"})
    return db.get_test(conn, db.list_tests(conn)[0]["id"])


def test_print_has_barcode_and_qr_for_each_set(client, made_test):
    page = client.get(f"/tests/{made_test.id}/print?mode=exam").data.decode()
    for s in made_test.sets:
        code = paper.make_code(made_test.id, s.label)
        assert f">{code}</span>" in page
        assert f'aria-label="Barcode {code}"' in page
    assert page.count('class="qrcode"') == len(made_test.sets)


def test_qr_link_uses_https_behind_proxy(app, monkeypatch):
    """On Render the app sits behind an HTTPS proxy; the QR link must start with https://."""
    captured = {}
    real = paper.qr_svg
    monkeypatch.setattr(paper, "qr_svg", lambda data: captured.setdefault("link", data) and real(data))
    c = app.test_client()
    conn = db.connect(app.config["DATABASE"])
    seed_sample(conn)
    c.post("/generate", data={"tos_id": db.list_tos(conn)[0].id, "num_sets": 1})
    test_id = db.list_tests(conn)[0]["id"]
    conn.close()
    resp = c.get(f"/tests/{test_id}/print", headers={"X-Forwarded-Proto": "https",
                                                     "X-Forwarded-Host": "bank.example.com"})
    assert resp.status_code == 200
    assert captured["link"] == f"https://bank.example.com/s/{paper.make_code(test_id, 'A')}"


def test_scan_page_loads_with_local_library(client):
    page = client.get("/scan")
    assert page.status_code == 200
    assert b"vendor/barcode-detector.min.js" in page.data and b"zxing_reader.wasm" in page.data
    assert client.get("/static/vendor/barcode-detector.min.js").status_code == 200
    wasm = client.get("/static/vendor/zxing_reader.wasm")
    assert wasm.status_code == 200 and wasm.data[:4] == b"\0asm"


def test_resolve_json(client, made_test):
    code = paper.make_code(made_test.id, "B")
    data = client.get(f"/scan/resolve?code=https://host/s/{code}").get_json()
    assert data["ok"] and data["set"] == "B" and data["test_id"] == made_test.id
    assert data["urls"]["key"].endswith(f"/tests/{made_test.id}/print?set=B&mode=key")
    assert data["urls"]["paper"] == f"/s/{code}"


def test_resolve_errors(client, made_test):
    assert client.get("/scan/resolve?code=nonsense").status_code == 404
    gone = client.get(f"/scan/resolve?code={paper.make_code(999, 'A')}")
    assert gone.status_code == 404 and "not in the history" in gone.get_json()["error"]
    no_set = client.get(f"/scan/resolve?code={paper.make_code(made_test.id, 'Z')}").get_json()
    assert "no Set Z" in no_set["error"]


def test_paper_page_and_open_shortcuts(client, made_test):
    code = paper.make_code(made_test.id, "A")
    page = client.get(f"/s/{code}")
    assert page.status_code == 200 and b"Quick check" in page.data and b"Midterm" in page.data
    assert client.get(f"/s/{code.lower()}").headers["Location"].endswith(f"/s/{code}")
    key = client.get(f"/s/{code}?open=key")
    assert key.headers["Location"].endswith(f"/tests/{made_test.id}/print?set=A&mode=key")
    bad = client.get("/s/IB-1-A-ZZ", follow_redirects=True)
    assert b"not an Item Bank paper code" in bad.data


def test_quick_check_scores_answers(client, made_test):
    s = made_test.sets[0]
    code = paper.make_code(made_test.id, s.label)
    answers = {f"a{n}": a for n, a in s.answer_key()}
    first = s.items[0]
    answers[f"a{first.number}"] = "WRONG"
    resp = client.post(f"/s/{code}", data={"student": "Juan", **answers})
    text = resp.data.decode()
    total = len(s.items)
    assert f"{total - 1} / {total}" in text and "Juan" in text


def test_typed_code_redirects(client, made_test):
    code = paper.make_code(made_test.id, "A")
    assert client.get(f"/scan/go?code={code.lower()}").headers["Location"].endswith(f"/s/{code}")
    assert b"not a valid paper code" in client.get("/scan/go?code=abc", follow_redirects=True).data


def test_scanner_respects_password(tmp_path):
    from itembank import create_app
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "x.db"),
                      "EXPORT_DIR": str(tmp_path / "e"), "SEED_SAMPLE": False, "APP_PASSWORD": "pw"})
    c = app.test_client()
    for url in ["/scan", "/scan/resolve?code=x", f"/s/{paper.make_code(1, 'A')}"]:
        assert c.get(url).status_code == 302, url
