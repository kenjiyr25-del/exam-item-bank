"""Paper codes: the barcode and QR code printed on each exam set, and quick checking.

Every printed set gets a short "paper code" such as ``IB-12-A-7Q``:

    IB   fixed prefix (Item Bank)
    12   the test id in the database
    A    the set label
    7Q   two check characters, so a misread or unrelated barcode is rejected

The code is printed twice on the paper:

* as a Code 128 barcode (the classic 1D barcode), holding just the code, and
* as a QR code, holding a full link (``https://<site>/s/IB-12-A-7Q``) so that a
  phone's normal camera app can open the test without the in-app scanner.

The in-app scanner page (/scan) reads either one with the device camera.
"""
from __future__ import annotations

import re
import zlib
from dataclasses import dataclass

import barcode
import segno

PREFIX = "IB"
_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_CODE_RE = re.compile(r"^IB-(\d{1,9})-([A-Z]{1,3})-([0-9A-Z]{2})$")


def _check(body: str) -> str:
    value = zlib.crc32(body.encode("ascii")) % (36 * 36)
    return _ALPHABET[value // 36] + _ALPHABET[value % 36]


def make_code(test_id: int, set_label: str) -> str:
    """Paper code for one set of one generated test, e.g. ``IB-12-A-7Q``."""
    body = f"{PREFIX}-{int(test_id)}-{set_label.upper()}"
    return f"{body}-{_check(body)}"


@dataclass(frozen=True)
class PaperCode:
    test_id: int
    set_label: str

    @property
    def code(self) -> str:
        return make_code(self.test_id, self.set_label)


def parse_code(text: str | None) -> PaperCode | None:
    """Read a scanned value. Accepts the bare code or a link ending in the code.

    Returns None for anything that is not a valid paper code (wrong format or
    wrong check characters).
    """
    if not text:
        return None
    value = text.strip()
    if "/" in value:  # a link from the QR code: take the last path part
        value = value.split("?", 1)[0].split("#", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    value = value.upper()
    match = _CODE_RE.match(value)
    if not match:
        return None
    test_id, label, check = match.groups()
    if _check(f"{PREFIX}-{int(test_id)}-{label}") != check:
        return None
    return PaperCode(int(test_id), label)


# ------------------------------------------------------------------ drawing

def barcode_svg(code: str, height: int = 40) -> str:
    """Code 128 barcode as an inline <svg>. Width comes from CSS (viewBox in modules)."""
    modules = barcode.Code128(code).build()[0]
    quiet = 10
    total = len(modules) + 2 * quiet
    bars = []
    i = 0
    while i < len(modules):
        if modules[i] == "1":
            start = i
            while i < len(modules) and modules[i] == "1":
                i += 1
            bars.append(f'<rect x="{quiet + start}" y="0" width="{i - start}" height="{height}"/>')
        else:
            i += 1
    return (
        f'<svg class="barcode" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {height}" '
        f'preserveAspectRatio="none" shape-rendering="crispEdges" role="img" aria-label="Barcode {code}">'
        f'<rect width="{total}" height="{height}" fill="#fff"/><g fill="#000">{"".join(bars)}</g></svg>'
    )


def qr_svg(data: str) -> str:
    """QR code as an inline <svg>, sized by CSS."""
    qr = segno.make(data, error="m", micro=False)
    return qr.svg_inline(border=2, omitsize=True, svgclass="qrcode", lineclass=None,
                         dark="#000", light="#fff")


# ------------------------------------------------------------------ quick check

_TRUE = {"T", "TRUE", "TAMA", "1", "Y", "YES"}
_FALSE = {"F", "FALSE", "MALI", "0", "N", "NO"}


def _normalize(qtype: str, value: str) -> str:
    value = " ".join((value or "").split()).upper()
    if qtype == "tf":
        if value in _TRUE:
            return "TRUE"
        if value in _FALSE:
            return "FALSE"
    if qtype == "mcq":
        return value.rstrip(".)")
    return value


def grade_set(test_set, responses: dict[int, str]) -> dict:
    """Score one student's answers against a set's key.

    ``responses`` maps item number to what the student wrote. MCQ answers are
    letters (A, B, ...), true/false accepts T/F/True/False, identification is
    compared without case or extra spaces. Blank answers count as wrong.
    """
    rows = []
    for item in test_set.items:
        given = (responses.get(item.number) or "").strip()
        expected = item.answer_label
        ok = bool(given) and _normalize(item.question.qtype, given) == _normalize(item.question.qtype, expected)
        rows.append({"number": item.number, "given": given, "expected": expected, "ok": ok})
    score = sum(1 for r in rows if r["ok"])
    total = len(rows)
    return {"rows": rows, "score": score, "total": total,
            "percent": round(score * 100 / total) if total else 0,
            "answered": sum(1 for r in rows if r["given"])}
