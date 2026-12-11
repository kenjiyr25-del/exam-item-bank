"""Bubble answer sheets: the printed layout and the camera reader (OMR).

The answer sheet is drawn from the layout below (all sizes in millimetres),
and the reader uses the very same numbers, so the two always agree.

Reading a photo of a sheet:

1. find the four solid black corner squares,
2. warp the photo so the sheet becomes a flat, upright rectangle
   (perspective correction, and a 180° turn if the sheet was upside down),
3. read the QR code in the header to know which test and set it is,
4. measure how dark the inside of every bubble is and pick the shaded one.

Items that cannot be bubbled (identification, or more than 6 choices) are
left for the teacher to type in on the review page.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

import cv2
import numpy as np

from .models import LETTERS

# ------------------------------------------------------------------ layout (mm)

SHEET_W, SHEET_H = 180.0, 245.0        # outer edges of the corner squares
MARK = 8.0                              # corner square size
MARKERS = [(MARK / 2, MARK / 2), (SHEET_W - MARK / 2, MARK / 2),
           (SHEET_W - MARK / 2, SHEET_H - MARK / 2), (MARK / 2, SHEET_H - MARK / 2)]  # TL TR BR BL
GRID_TOP = 66.0
ROW_H = 7.0
ROWS_PER_COL = 24
COL_X = (6.0, 63.0, 120.0)
NUM_W = 9.0
BUBBLE_D = 4.8
PITCH = 7.5
MAX_OPTIONS = 6
MAX_ITEMS = ROWS_PER_COL * len(COL_X)  # 72
QR_BOX = (138.0, 12.0, 34.0, 34.0)     # x, y, w, h of the QR code in the header

PX_PER_MM = 8                          # resolution of the flattened sheet


@dataclass
class SheetRow:
    number: int
    kind: str                 # "bubbles" or "write"
    options: list[str]        # bubble labels (A, B, ... or T, F)
    values: list[str]         # what each bubble means for grading (A.. or True/False)
    x: float                  # mm, left of the row
    y: float                  # mm, top of the row
    bubbles: list[tuple[float, float]]  # bubble centres (mm)


def sheet_rows(test_set) -> list[SheetRow]:
    """Where every item of a set goes on the answer sheet."""
    rows = []
    for index, item in enumerate(test_set.items[:MAX_ITEMS]):
        col, r = divmod(index, ROWS_PER_COL)
        x, y = COL_X[col], GRID_TOP + r * ROW_H
        qtype = item.question.qtype
        if qtype == "mcq" and len(item.choices) <= MAX_OPTIONS:
            options = list(LETTERS[: len(item.choices)])
            values = options
        elif qtype == "tf":
            options, values = ["T", "F"], ["True", "False"]
        else:
            options, values = [], []
        cy = y + ROW_H / 2
        bubbles = [(x + NUM_W + BUBBLE_D / 2 + j * PITCH, cy) for j in range(len(options))]
        rows.append(SheetRow(item.number, "bubbles" if options else "write", options, values, x, y, bubbles))
    return rows


# ------------------------------------------------------------------ reading

class SheetError(ValueError):
    """The photo could not be read as an answer sheet."""


@dataclass
class Reading:
    answers: dict[int, str]      # item number -> value ("A", "True", ...); missing = blank
    flags: dict[int, str]        # item number -> "blank" | "multiple" | "unsure"
    darkness: dict[int, list[float]]
    qr_text: str | None
    warped: np.ndarray           # flattened sheet (BGR)


def load_image(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise SheetError("That file is not a picture the app can open.")
    return img


def _order(points: np.ndarray) -> np.ndarray:
    """Order four points as top-left, top-right, bottom-right, bottom-left."""
    pts = points[np.argsort(points[:, 1])]
    top = pts[:2][np.argsort(pts[:2, 0])]
    bottom = pts[2:][np.argsort(pts[2:, 0])]
    return np.array([top[0], top[1], bottom[1], bottom[0]], dtype=np.float32)


def _marker_candidates(gray: np.ndarray) -> list[tuple[float, np.ndarray]]:
    h, w = gray.shape
    block = max(31, (min(h, w) // 12) | 1)
    binary = cv2.adaptiveThreshold(cv2.GaussianBlur(gray, (5, 5), 0), 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                   cv2.THRESH_BINARY_INV, block, 12)
    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    min_area = (min(h, w) * 0.012) ** 2
    found = []
    for c in contours:
        area = cv2.contourArea(c)
        if area < min_area or area > h * w * 0.05:
            continue
        approx = cv2.approxPolyDP(c, 0.06 * cv2.arcLength(c, True), True)
        if len(approx) != 4 or not cv2.isContourConvex(approx):
            continue
        x, y, bw, bh = cv2.boundingRect(approx)
        if not 0.55 < bw / bh < 1.8:
            continue
        hull = cv2.contourArea(cv2.convexHull(c))
        if hull <= 0 or area / hull < 0.9:
            continue
        mask = np.zeros((bh, bw), np.uint8)
        cv2.drawContours(mask, [approx - [x, y]], -1, 255, -1)
        inside = binary[y:y + bh, x:x + bw][mask > 0]
        if inside.size == 0 or inside.mean() / 255 < 0.85:   # must be solid (QR finders are not)
            continue
        m = cv2.moments(c)
        found.append((area, np.array([m["m10"] / m["m00"], m["m01"] / m["m00"]], np.float32)))
    # one contour per blob (RETR_LIST can return inner+outer of the same square)
    unique: list[tuple[float, np.ndarray]] = []
    for area, centre in sorted(found, key=lambda f: -f[0]):
        if all(np.linalg.norm(centre - u[1]) > np.sqrt(area) * 0.5 for u in unique):
            unique.append((area, centre))
    return unique[:14]


def find_markers(gray: np.ndarray) -> list[np.ndarray]:
    """Possible corner-square centres (TL, TR, BR, BL), most likely first."""
    candidates = _marker_candidates(gray)
    if len(candidates) < 4:
        raise SheetError("Could not find the 4 black corner squares. Hold the whole answer sheet in view, flat and well lit.")
    want = (SHEET_W - MARK) / (SHEET_H - MARK)
    ranked = []
    img_area = gray.shape[0] * gray.shape[1]
    for combo in itertools.combinations(candidates, 4):
        areas = [a for a, _ in combo]
        if max(areas) / min(areas) > 3.0:
            continue
        quad = _order(np.array([p for _, p in combo]))
        if not cv2.isContourConvex(quad.reshape(-1, 1, 2).astype(np.int32)):
            continue
        top, bottom = np.linalg.norm(quad[1] - quad[0]), np.linalg.norm(quad[2] - quad[3])
        left, right = np.linalg.norm(quad[3] - quad[0]), np.linalg.norm(quad[2] - quad[1])
        if min(top, bottom, left, right) < 1:
            continue
        ratio = (top + bottom) / (left + right)
        score = abs(np.log(ratio / want))
        if score > 0.4:
            continue
        # the squares should be about MARK/SHEET_W of the sheet width
        side = np.sqrt(np.mean(areas))
        size_ratio = side / ((top + bottom) / 2) / (MARK / (SHEET_W - MARK))
        if not 0.5 < size_ratio < 2.0:
            continue
        score += 0.3 * np.log(max(areas) / min(areas)) + abs(np.log(size_ratio)) * 0.5
        score -= 0.5 * cv2.contourArea(quad) / img_area
        ranked.append((score, quad))
    if not ranked:
        raise SheetError(NOT_A_SHEET)
    ranked.sort(key=lambda r: r[0])
    return [quad for _, quad in ranked[:12]]


NOT_A_SHEET = "Found dark squares but not an answer sheet. Hold the whole sheet in view, upright."


def _darkness(gray: np.ndarray) -> np.ndarray:
    """0 = paper white, 1 = black, corrected for uneven light."""
    k = PX_PER_MM * 7
    background = cv2.GaussianBlur(cv2.dilate(gray, np.ones((k, k), np.uint8)), (k | 1, k | 1), 0)
    norm = gray.astype(np.float32) / np.maximum(background.astype(np.float32), 1)
    return np.clip(1.0 - norm, 0, 1)


def _region_mean(dark: np.ndarray, x: float, y: float, w: float, h: float) -> float:
    s = PX_PER_MM
    return float(dark[int(y * s):int((y + h) * s), int(x * s):int((x + w) * s)].mean())


def flatten(img: np.ndarray) -> np.ndarray:
    """Find the sheet in a photo and return it flat and upright."""
    scale = 1.0
    longest = max(img.shape[:2])
    if longest > 2200:
        scale = 2200 / longest
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    for src in find_markers(gray):
        warped = _warp(img, src)
        if warped is not None:
            return warped
    raise SheetError(NOT_A_SHEET)


def _warp(img: np.ndarray, src: np.ndarray) -> np.ndarray | None:
    """Flatten using four marker centres; None if the result does not look like a sheet."""
    s = PX_PER_MM
    dst = np.array(MARKERS, np.float32) * s
    size = (int(SHEET_W * s), int(SHEET_H * s))
    matrix = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(img, matrix, size, flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))
    # upside down? the QR code (top right) is much darker than the same spot turned 180°
    dark = _darkness(cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY))
    qx, qy, qw, qh = QR_BOX
    here = _region_mean(dark, qx, qy, qw, qh)
    turned = _region_mean(dark, SHEET_W - qx - qw, SHEET_H - qy - qh, qw, qh)
    if turned > here * 1.5 and turned > 0.12:
        warped = cv2.rotate(warped, cv2.ROTATE_180)
        dark = cv2.rotate(dark, cv2.ROTATE_180)
    # sanity check: after flattening, all four corners must be solid black squares
    inset = 1.5
    for mx, my in MARKERS:
        side = MARK - 2 * inset
        if _region_mean(dark, mx - side / 2, my - side / 2, side, side) < 0.45:
            return None
    # ...with white paper just inside them (rules out QR-code finder squares)
    if _region_mean(dark, MARK + 2, 1, SHEET_W - 2 * MARK - 4, MARK - 2) > 0.2:
        return None
    return warped


def read_qr(warped: np.ndarray) -> str | None:
    s = PX_PER_MM
    qx, qy, qw, qh = QR_BOX
    pad = 4
    crop = warped[int((qy - pad) * s):int((qy + qh + pad) * s), int((qx - pad) * s):int((qx + qw + pad) * s)]
    detector = cv2.QRCodeDetector()
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    _, sharp = cv2.threshold(cv2.GaussianBlur(gray, (3, 3), 0), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    for img in (crop, sharp, cv2.resize(crop, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)):
        try:
            text, _, _ = detector.detectAndDecode(img)
        except cv2.error:
            text = ""
        if text:
            return text
    return None


def read_bubbles(warped: np.ndarray, rows: list[SheetRow]):
    dark = _darkness(cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY))
    s = PX_PER_MM
    r = int((BUBBLE_D / 2 - 0.7) * s)
    disk = np.zeros((2 * r + 1, 2 * r + 1), np.uint8)
    cv2.circle(disk, (r, r), r, 1, -1)
    disk = disk.astype(bool)

    levels: dict[int, list[float]] = {}
    for row in rows:
        values = []
        for cx, cy in row.bubbles:
            px, py = int(round(cx * s)), int(round(cy * s))
            # allow a little misplacement: take the darkest of a few nearby positions
            best = 0.0
            for dx, dy in ((0, 0), (-3, 0), (3, 0), (0, -3), (0, 3)):
                patch = dark[py + dy - r:py + dy + r + 1, px + dx - r:px + dx + r + 1]
                if patch.shape == disk.shape:
                    best = max(best, float(patch[disk].mean()))
            values.append(best)
        levels[row.number] = values

    every = [v for vals in levels.values() for v in vals]
    paper = float(np.percentile(every, 30)) if every else 0.0   # most bubbles are empty
    answers, flags = {}, {}
    for row in rows:
        vals = levels.get(row.number)
        if not vals:
            continue
        lifted = [v - paper for v in vals]
        order = sorted(range(len(vals)), key=lambda j: -lifted[j])
        top = lifted[order[0]]
        second = lifted[order[1]] if len(order) > 1 else 0.0
        if top < 0.12:
            flags[row.number] = "blank"
        elif second >= 0.18 and second > top * 0.6:
            flags[row.number] = "multiple"
        else:
            answers[row.number] = row.values[order[0]]
            if top < 0.2 or top - second < 0.1:
                flags[row.number] = "unsure"
    return answers, flags, levels


def read_sheet(img: np.ndarray, test_set=None) -> Reading:
    """Flatten a photo of an answer sheet and read it. Without ``test_set`` only the QR is read."""
    warped = flatten(img)
    qr = read_qr(warped)
    answers, flags, levels = ({}, {}, {})
    if test_set is not None:
        answers, flags, levels = read_bubbles(warped, sheet_rows(test_set))
    return Reading(answers, flags, levels, qr, warped)


def annotate(reading: Reading, test_set, width: int = 900) -> bytes:
    """JPEG of the flattened sheet with what was read drawn on top."""
    img = reading.warped.copy()
    s = PX_PER_MM
    key = {item.number: item.answer_label for item in test_set.items}
    for row in sheet_rows(test_set):
        flag = reading.flags.get(row.number)
        given = reading.answers.get(row.number)
        for (cx, cy), value in zip(row.bubbles, row.values):
            centre = (int(cx * s), int(cy * s))
            radius = int(BUBBLE_D / 2 * s) + 5
            if value == given:
                colour = (60, 160, 40) if value == key.get(row.number) else (60, 50, 210)
                cv2.circle(img, centre, radius, colour, 4)
            elif value == key.get(row.number) and given is not None:
                cv2.circle(img, centre, radius, (200, 120, 40), 2)
        if flag in ("multiple", "unsure", "blank"):
            x, y = int(row.x * s), int(row.y * s)
            cv2.rectangle(img, (x, y + 2), (x + int(56 * s) - 4, y + int(ROW_H * s) - 2), (30, 150, 240), 3)
    h = int(img.shape[0] * width / img.shape[1])
    img = cv2.resize(img, (width, h), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 72])
    return buf.tobytes()


# ------------------------------------------------------------------ test helper

def render_sheet(test_set, answers: dict[int, str] | None = None, px_per_mm: int = 6,
                 qr_text: str | None = None) -> np.ndarray:
    """Draw a sheet (with optional shaded answers and QR code) as an image. Used by the tests."""
    s = px_per_mm
    margin = 15
    w, h = int((SHEET_W + 2 * margin) * s), int((SHEET_H + 2 * margin) * s)
    img = np.full((h, w, 3), 255, np.uint8)

    def pt(x, y):
        return int((x + margin) * s), int((y + margin) * s)

    for mx, my in MARKERS:
        cv2.rectangle(img, pt(mx - MARK / 2, my - MARK / 2), pt(mx + MARK / 2, my + MARK / 2), (0, 0, 0), -1)
    if qr_text:
        import segno
        matrix = np.array(list(segno.make(qr_text, error="m", micro=False).matrix_iter(border=2)), bool)
        qx, qy, qw, _ = QR_BOX
        cell = qw / matrix.shape[0]
        for (j, i) in zip(*np.nonzero(matrix)):
            cv2.rectangle(img, pt(qx + i * cell, qy + j * cell), pt(qx + (i + 1) * cell, qy + (j + 1) * cell), (0, 0, 0), -1)
    answers = answers or {}
    for row in sheet_rows(test_set):
        cv2.putText(img, str(row.number), pt(row.x + 1, row.y + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.35 * s / 4, (0, 0, 0), 1)
        for (cx, cy), label, value in zip(row.bubbles, row.options, row.values):
            cv2.circle(img, pt(cx, cy), int(BUBBLE_D / 2 * s), (0, 0, 0), 1, cv2.LINE_AA)
            cv2.putText(img, label, pt(cx - 1, cy + 1), cv2.FONT_HERSHEY_SIMPLEX, 0.25 * s / 4, (170, 170, 170), 1)
            if answers.get(row.number) == value:
                cv2.circle(img, pt(cx, cy), int((BUBBLE_D / 2 - 0.4) * s), (70, 70, 70), -1, cv2.LINE_AA)
    return img
