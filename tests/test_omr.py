"""Bubble answer sheets: layout, the OpenCV reader, and the scan -> review -> save flow."""
import io
import random

import cv2
import numpy as np
import pytest

from itembank import db, omr, paper, seed_sample
from itembank.models import Question, TestItem, TestSet


def make_set(n=30):
    items = []
    for i in range(1, n + 1):
        if i % 7 == 0:
            q = Question(id=i, topic="T", difficulty="easy", qtype="tf", text="?", answer="True")
        elif i % 10 == 0:
            q = Question(id=i, topic="T", difficulty="easy", qtype="short", text="?", answer="loop")
        else:
            q = Question(id=i, topic="T", difficulty="easy", qtype="mcq", text="?",
                         choices=["a", "b", "c", "d"], answer="a")
        q.validate()
        items.append(TestItem(i, q, list(q.choices)))
    return TestSet("A", items)


def photo(sheet_img, rotate=False, size=(1800, 1400)):
    """Put a sheet image on a dark desk, in perspective, with noise and uneven light."""
    h, w = sheet_img.shape[:2]
    W, H = size
    desk = np.full((H, W, 3), (60, 70, 80), np.uint8)
    dst = np.float32([[420, 120], [1350, 180], [1420, 1300], [330, 1250]])
    matrix = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), dst)
    out = cv2.warpPerspective(sheet_img, matrix, (W, H), dst=desk, borderMode=cv2.BORDER_TRANSPARENT)
    out = out * np.linspace(0.75, 1.05, W)[None, :, None] + np.random.default_rng(0).normal(0, 7, out.shape)
    out = cv2.GaussianBlur(np.clip(out, 0, 255).astype(np.uint8), (3, 3), 0)
    return cv2.rotate(out, cv2.ROTATE_180) if rotate else out


def shaded_answers(test_set, seed=1):
    rng = random.Random(seed)
    return {r.number: rng.choice(r.values) for r in omr.sheet_rows(test_set) if r.values and rng.random() > 0.1}


# ------------------------------------------------------------------ layout

def test_layout_fits_between_the_corner_squares():
    rows = omr.sheet_rows(make_set(omr.MAX_ITEMS + 5))
    assert len(rows) == omr.MAX_ITEMS
    for r in rows:
        for cx, cy in r.bubbles:
            assert omr.MARK < cx + omr.BUBBLE_D / 2 < omr.SHEET_W - 1
            assert omr.GRID_TOP <= cy <= omr.SHEET_H - omr.MARK - omr.BUBBLE_D / 2
    # bubbles of neighbouring columns never overlap
    last_x = max(cx for r in rows if r.x == omr.COL_X[0] for cx, _ in r.bubbles)
    assert last_x + omr.BUBBLE_D / 2 < omr.COL_X[1]


def test_row_kinds():
    rows = {r.number: r for r in omr.sheet_rows(make_set(10))}
    assert rows[1].options == ["A", "B", "C", "D"] and rows[1].kind == "bubbles"
    assert rows[7].options == ["T", "F"] and rows[7].values == ["True", "False"]
    assert rows[10].kind == "write" and rows[10].bubbles == []


def test_too_many_choices_becomes_write_in():
    q = Question(id=1, topic="T", difficulty="easy", qtype="mcq", text="?",
                 choices=list("abcdefg"), answer="a")
    row = omr.sheet_rows(TestSet("A", [TestItem(1, q, q.choices)]))[0]
    assert row.kind == "write"


# ------------------------------------------------------------------ reader

@pytest.mark.parametrize("rotate", [False, True])
def test_reads_a_tilted_noisy_photo(rotate):
    ts = make_set()
    truth = shaded_answers(ts)
    img = omr.render_sheet(ts, truth, qr_text="IB-1-A-SJ")
    reading = omr.read_sheet(photo(img, rotate=rotate), ts)
    assert reading.answers == truth
    assert reading.qr_text == "IB-1-A-SJ"
    blanks = {r.number for r in omr.sheet_rows(ts) if r.values and r.number not in truth}
    assert {n for n, f in reading.flags.items() if f == "blank"} == blanks


def test_two_shaded_circles_are_flagged():
    ts = make_set(4)
    img = omr.render_sheet(ts, {1: "B", 2: "C"}, qr_text="x")
    # shade a second circle in item 2 by hand
    row = omr.sheet_rows(ts)[1]
    s, margin = 6, 15
    cx, cy = row.bubbles[0]
    cv2.circle(img, (int((cx + margin) * s), int((cy + margin) * s)), int((omr.BUBBLE_D / 2 - 0.4) * s), (70, 70, 70), -1)
    reading = omr.read_sheet(photo(img), ts)
    assert reading.answers.get(1) == "B"
    assert reading.flags.get(2) == "multiple" and 2 not in reading.answers


def test_not_a_sheet_is_rejected():
    blank = np.full((900, 1200, 3), 255, np.uint8)
    cv2.putText(blank, "hello", (100, 400), cv2.FONT_HERSHEY_SIMPLEX, 4, (0, 0, 0), 8)
    with pytest.raises(omr.SheetError):
        omr.read_sheet(blank)
    with pytest.raises(omr.SheetError):
        omr.load_image(b"not an image")


def test_annotate_returns_jpeg():
    ts = make_set(6)
    reading = omr.read_sheet(photo(omr.render_sheet(ts, {1: "A", 2: "B"}, qr_text="x")), ts)
    assert omr.annotate(reading, ts)[:2] == b"\xff\xd8"


# ------------------------------------------------------------------ web flow

@pytest.fixture
def made_test(client, conn):
    seed_sample(conn)
    tos = db.list_tos(conn)[0]
    client.post("/generate", data={"tos_id": tos.id, "num_sets": 2, "title": "Midterm",
                                   "unique_sets": "1", "seed": "5"})
    return db.get_test(conn, db.list_tests(conn)[0]["id"])


def _jpeg(img):
    return io.BytesIO(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes())


def test_answer_sheet_page(client, made_test):
    page = client.get(f"/tests/{made_test.id}/sheets?set=B").data.decode()
    code = paper.make_code(made_test.id, "B")
    assert f'aria-label="Barcode {code}"' in page and "SET B" in page
    rows = omr.sheet_rows(made_test.sets[1])
    assert page.count('class="abs b"') == sum(len(r.bubbles) for r in rows)
    assert page.count('class="mk"') == 4


def test_scan_review_save_flow(client, conn, made_test):
    s = made_test.sets[0]
    code = paper.make_code(made_test.id, s.label)
    key = {item.number: item.answer_label for item in s.items}
    shaded = {n: v for n, v in key.items() if v in ("A", "B", "C", "D", "E", "F", "True", "False")}
    first = next(iter(shaded))
    wrong_value = next(v for v in omr.sheet_rows(s)[first - 1].values if v != shaded[first])
    shaded[first] = wrong_value
    img = photo(omr.render_sheet(s, shaded, qr_text=code))

    resp = client.post("/omr/read", data={"image": (_jpeg(img), "sheet.jpg")},
                       content_type="multipart/form-data")
    data = resp.get_json()
    assert data["ok"], data
    assert data["code"] == code and data["read"] == len(shaded)
    bubbled = sum(1 for r in omr.sheet_rows(s) if r.kind == "bubbles")
    assert data["score"] == bubbled - 1

    review = client.get(data["url"]).data.decode()
    assert "What the camera read" in review and f'value="{wrong_value}" checked' in review
    assert client.get(f"/scans/{data['scan_id']}.jpg").mimetype == "image/jpeg"

    # teacher fixes the misread item and types the write-in answers, then saves
    form = {"scan": data["scan_id"], "student": "Ana", "action": "save"}
    form.update({f"a{n}": v for n, v in key.items()})
    saved = client.post(f"/s/{code}", data=form, follow_redirects=True)
    assert b"Saved Ana" in saved.data
    results = db.list_results(conn, made_test.id)
    assert results[0]["score"] == results[0]["total"] == len(s.items)
    assert results[0]["source"] == "camera"

    csv_text = client.get(f"/tests/{made_test.id}/results.csv").data.decode()
    assert csv_text.splitlines()[1].startswith(f"Ana,{s.label},{len(s.items)},{len(s.items)},100,camera")
    assert b"Ana" in client.get(f"/tests/{made_test.id}").data

    client.post(f"/results/{results[0]['id']}/delete")
    assert db.list_results(conn, made_test.id) == []


def test_code_hint_used_when_qr_is_unreadable(client, made_test):
    s = made_test.sets[1]
    code = paper.make_code(made_test.id, s.label)
    img = photo(omr.render_sheet(s, {}, qr_text=None))
    no_hint = client.post("/omr/read", data={"image": (_jpeg(img), "s.jpg")}, content_type="multipart/form-data")
    assert no_hint.status_code == 422 and no_hint.get_json()["stage"] == "code"
    hinted = client.post("/omr/read", data={"image": (_jpeg(img), "s.jpg"), "code": code},
                         content_type="multipart/form-data").get_json()
    assert hinted["ok"] and hinted["set"] == s.label


def test_omr_errors(client, made_test):
    blank = np.full((800, 600, 3), 255, np.uint8)
    resp = client.post("/omr/read", data={"image": (_jpeg(blank), "x.jpg")}, content_type="multipart/form-data")
    assert resp.status_code == 422 and "corner squares" in resp.get_json()["error"]
    assert client.post("/omr/read").status_code == 400


def test_manual_save_without_scan(client, conn, made_test):
    s = made_test.sets[0]
    code = paper.make_code(made_test.id, s.label)
    client.post(f"/s/{code}", data={"student": "Ben", "action": "save", "a1": "Z"})
    r = db.list_results(conn, made_test.id)[0]
    assert (r["student"], r["score"], r["source"]) == ("Ben", 0, "manual")
