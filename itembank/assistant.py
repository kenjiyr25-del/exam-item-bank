"""In-app assistant (chatbot) for instructors. Works fully offline.

A rule-based helper: it reads the database to answer questions about the bank
(counts per topic and difficulty, topics, TOS readiness, test history), explains
how to use each feature, and drafts new questions from a built-in starter
library (starter_questions.py) or a fill-in template. No internet, API key or
external service is needed.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from . import db
from .models import DIFFICULTIES, QUESTION_TYPES, Question, ValidationError
from .starter_questions import STARTER_QUESTIONS, TOPIC_ALIASES

MAX_MESSAGE_CHARS = 2000  # longest message accepted from the browser
MAX_DRAFTS = 5


@dataclass
class Reply:
    """What the chat endpoint sends back to the widget."""

    text: str
    drafts: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"reply": self.text, "drafts": self.drafts}


# ------------------------------------------------------------------ bank facts

def bank_snapshot(conn) -> dict:
    """Facts about the bank right now, shared by both modes."""
    from .routes import tos_readiness  # local import: routes imports this module

    matrix = db.bank_matrix(conn)
    questions = db.list_questions(conn)
    archived = conn.execute("SELECT COUNT(*) FROM questions WHERE archived=1").fetchone()[0]
    by_type = {t: 0 for t in QUESTION_TYPES}
    for q in questions:
        by_type[q.qtype] = by_type.get(q.qtype, 0) + 1
    tests = db.list_tests(conn)
    tos = []
    for t in db.list_tos(conn):
        r = tos_readiness(t, matrix)
        tos.append({
            "id": t.id, "name": t.name, "items": r["total"], "available": r["available"],
            "ready": r["ready"],
            "rules": [f"{x.topic} / {x.difficulty} x{x.count}" for x in t.rules],
            "short": [f"{x.topic} / {x.difficulty}" for x in r["short_rules"]],
        })
    return {
        "total": len(questions),
        "archived": archived,
        "by_difficulty": {d: sum(row.get(d, 0) for row in matrix.values()) for d in DIFFICULTIES},
        "by_type": by_type,
        "topics": {topic: dict(row) | {"total": sum(row.values())} for topic, row in sorted(matrix.items())},
        "never_used": sum(1 for q in questions if q.times_used == 0),
        "tos": tos,
        "tests": [{"id": t["id"], "title": t["title"], "sets": t["num_sets"], "created": t["created_at"]}
                  for t in tests[:10]],
        "test_count": len(tests),
    }


# ------------------------------------------------------------------ drafts

def clean_draft(raw: dict) -> dict | None:
    """Check a drafted question with the same rules as the Add question form.

    Returns a dict ready for the widget (with a link to the prefilled form) or
    None if the draft is not a valid question.
    """
    try:
        q = Question(
            topic=str(raw.get("topic", "")), difficulty=str(raw.get("difficulty", "")),
            qtype=str(raw.get("qtype", "mcq")), text=str(raw.get("text", "")),
            choices=[str(c) for c in raw.get("choices") or []], answer=str(raw.get("answer", "")),
        )
        q.validate()
    except (ValidationError, AttributeError, TypeError):
        return None
    return {"topic": q.topic, "difficulty": q.difficulty, "qtype": q.qtype, "text": q.text,
            "choices": q.choices if q.qtype == "mcq" else [], "answer": q.answer}


# ------------------------------------------------------------------ offline mode

FEATURE_HELP = {
    "generate": ("**Generate a test:** open *Generate test*, pick a Table of Specifications, the "
                 "number of sets (1-10), title and course, then press Generate. Each set gets "
                 "shuffled questions and choices plus its own answer key. Use the same seed to "
                 "get the same test again."),
    "tos": ("**Table of Specifications:** open *Table of specs* and add rules like "
            "\"Functions / medium x 3\". The list shows if the bank has enough items for every "
            "rule before you generate."),
    "import": ("**Import questions:** *Question bank* -> *Import CSV* (or the Import CSV button in "
               "the sidebar). Columns: topic, difficulty, qtype, text, choices (separated by |), "
               "answer, author. Duplicates are skipped and bad rows are listed."),
    "export": ("**Export:** the sidebar's *Export the current bank* downloads every question as "
               "CSV. A generated test can be printed (Save as PDF) or downloaded as .txt."),
    "add": ("**Add a question:** press the + button at the top right (or *Question bank* -> Add). "
            "For multiple choice, type one choice per line and the correct answer exactly as "
            "written. True/False takes True or False."),
    "print": ("**Print:** open a test from *Test history* and press *Print*. Every set prints with "
              "a barcode, a QR code and the paper code at the top, followed by the answer key."),
    "scan": ("**Scan a paper:** open *Scan paper* and point a webcam or phone camera at the "
             "barcode or QR code on a printed exam. It opens that set, its answer key or a reprint. "
             "You can also type the paper code (for example IB-12-A-P1)."),
    "omr": ("**Grade bubble sheets:** on a test's page press *Print answer sheets*. After the exam, "
            "open *Scan paper* -> answer sheet, take a photo of a filled sheet, review any flagged "
            "rows, add the student's name and save. Scores appear on the test page and export to CSV."),
    "archive": ("**Archive vs delete:** questions already used in a test are archived instead of "
                "deleted so old tests keep working. Archived questions are hidden from the generator."),
    "password": ("**Password:** set the APP_PASSWORD environment variable and every page asks for it "
                 "first, so answer keys stay private."),
    "seed": ("**Same test again:** every generated test stores its random seed. Generating again "
             "with the same seed and the same bank gives the same sets."),
}

_HELP_KEYWORDS = [
    ("omr", ("bubble", "answer sheet", "omr", "grade", "grading", "score", "checking", "check paper")),
    ("scan", ("scan", "barcode", "qr", "camera", "webcam")),
    ("import", ("import", "upload", "csv")),
    ("export", ("export", "download", "backup")),
    ("print", ("print", "pdf")),
    ("generate", ("generate", "make a test", "create a test", "make an exam", "create an exam",
                  "randomize", "random", "sets")),
    ("tos", ("table of spec", "tos", "specification")),
    ("archive", ("archive", "delete")),
    ("password", ("password", "login", "log in")),
    ("seed", ("seed", "same test", "reproduc")),
    ("add", ("add a question", "add question", "new question", "edit question")),
]

_DRAFT_RE = re.compile(
    r"\bdraft\b|\b(write|create|make|generate|give me|suggest|need|want)\b[^?]*\b(questions?|items?)\b"
    r"|\bnew (questions?|items?)\b")
_NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "some": 3, "few": 3}


def _wants_draft(low: str) -> bool:
    if re.search(r"how (do|can|to)|where", low) and not re.search(r"\bdraft\b", low):
        return False   # "how do I add a question" is a how-to question
    return bool(_DRAFT_RE.search(low))


def _draft_count(low: str) -> int:
    m = re.search(r"\b(\d+)\b", low)
    if m:
        return max(1, min(MAX_DRAFTS, int(m.group(1))))
    for w in re.findall(r"[a-z]+", low):
        if w in _NUMBER_WORDS:
            return _NUMBER_WORDS[w]
    return 1


def _draft_qtype(low: str) -> str | None:
    if re.search(r"true\s*(/|or|-)?\s*false|\btf\b|t/f", low):
        return "tf"
    if re.search(r"short answer|identification|fill in", low):
        return "short"
    if re.search(r"multiple choice|\bmcq\b", low):
        return "mcq"
    return None


def _draft_topic(message: str, bank_topics: list[str]) -> str | None:
    """Topic named in the request: a bank topic, a starter topic, an alias, or free text after 'on/about'."""
    starter_topics = sorted({q[0] for q in STARTER_QUESTIONS})
    found = _find_topic(message, bank_topics) or _find_topic(message, starter_topics)
    if found:
        return found
    low = message.lower()
    for word, topic in sorted(TOPIC_ALIASES.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(word)}\b", low):
            return topic
    m = re.search(r"\b(?:on|about|for|in|regarding)\s+([A-Za-z][\w /&+-]{1,40}?)\s*[.?!]*$", message.strip())
    if m:
        words = [w for w in m.group(1).split() if w.lower() not in DIFFICULTIES + ("questions", "question")]
        return " ".join(words).strip().title() or None
    return None


def _template_draft(topic: str, difficulty: str, qtype: str, n: int) -> dict:
    """A fill-in question skeleton for topics the starter library does not cover."""
    if qtype == "tf":
        return {"topic": topic, "difficulty": difficulty, "qtype": "tf", "template": True,
                "text": f"[Write a statement about {topic} that is either true or false.]",
                "choices": [], "answer": "True"}
    if qtype == "short":
        return {"topic": topic, "difficulty": difficulty, "qtype": "short", "template": True,
                "text": f"[Ask about one key term or fact in {topic}.]", "choices": [],
                "answer": "[expected answer]"}
    stems = [f"[Which of the following is true about {topic}?]",
             f"[Which statement correctly applies a {topic} concept?]",
             f"[What is the result in this {topic} example?]"]
    return {"topic": topic, "difficulty": difficulty, "qtype": "mcq", "template": True,
            "text": stems[(n - 1) % len(stems)],
            "choices": ["[correct answer]", "[wrong choice 1]", "[wrong choice 2]", "[wrong choice 3]"],
            "answer": "[correct answer]"}


def draft_questions(conn, message: str, snap: dict) -> Reply:
    """Draft questions offline: starter questions not yet in the bank, else fill-in templates."""
    low = message.lower()
    topic = _draft_topic(message, list(snap["topics"]))
    if not topic:
        topics = sorted({q[0] for q in STARTER_QUESTIONS})
        return Reply("Which topic should I draft for? For example: \"Draft 2 medium questions on "
                     "Functions\". I have starter questions for " + ", ".join(topics)
                     + ", and a fill-in template for any other topic.")
    diff = _find_difficulty(message)
    qtype = _draft_qtype(low)
    count = _draft_count(low)
    existing = {re.sub(r"\W+", " ", q.text.lower()).strip() for q in db.list_questions(conn, include_archived=True)}

    def fits(item, strict_diff=True):
        t, d, k, text = item[0], item[1], item[2], item[3]
        if t.lower() != topic.lower() or (qtype and k != qtype):
            return False
        if strict_diff and diff and d != diff:
            return False
        return re.sub(r"\W+", " ", text.lower()).strip() not in existing

    pool = [q for q in STARTER_QUESTIONS if fits(q)]
    relaxed = False
    if not pool and diff:
        pool = [q for q in STARTER_QUESTIONS if fits(q, strict_diff=False)]
        relaxed = bool(pool)
    random.shuffle(pool)
    drafts = []
    for t, d, k, text, choices, ans in pool[:count]:
        drafts.append(clean_draft({"topic": t, "difficulty": d, "qtype": k, "text": text,
                                   "choices": choices, "answer": ans}))
    drafts = [d for d in drafts if d]
    level = f" {diff}" if diff and not relaxed else ""

    if drafts:
        msg = (f"Here {'is' if len(drafts) == 1 else 'are'} **{len(drafts)}**{level} draft question"
               f"{'' if len(drafts) == 1 else 's'} on **{drafts[0]['topic']}** that "
               f"{'is' if len(drafts) == 1 else 'are'} not in your bank yet. Press **Review & save** to check "
               "and add one.")
        if relaxed:
            msg += f" I had no new {diff} ones left, so these are other difficulties."
        if len(drafts) < count:
            msg += f" That's all the new starter questions I have for this topic; ask again for a fill-in template."
        return Reply(msg, drafts=drafts)

    n = min(count, 3)
    templates = [_template_draft(topic, diff or "easy", qtype or "mcq", i + 1) for i in range(n)]
    return Reply(
        f"I don't have ready-made questions on **{topic}**{' left' if any(q[0].lower() == topic.lower() for q in STARTER_QUESTIONS) else ''}, "
        f"so here {'is a fill-in template' if n == 1 else f'are {n} fill-in templates'}. "
        "**Review & save** opens the form with the template; replace the parts in [brackets].",
        drafts=templates)


def _find_topic(message: str, topics: list[str]) -> str | None:
    low = message.lower()
    for t in sorted(topics, key=len, reverse=True):
        if t.lower() in low:
            return t
    # partial match on a meaningful word of the topic name ("dictionaries", "classes")
    words = set(re.findall(r"[a-z]{4,}", low))
    for t in topics:
        for w in re.findall(r"[a-z]{4,}", t.lower()):
            if w in words or w.rstrip("s") in {x.rstrip("s") for x in words}:
                return t
    return None


def _find_difficulty(message: str) -> str | None:
    low = message.lower()
    for d in DIFFICULTIES:
        if re.search(rf"\b{d}\b", low):
            return d
    return None


def offline_reply(message: str, snap: dict, conn=None) -> Reply:
    """Answer with simple rules. Good enough for counts and how-to questions."""
    low = message.lower().strip()
    topics = list(snap["topics"])
    topic = _find_topic(message, topics)
    diff = _find_difficulty(message)

    if not low or re.fullmatch(r"(hi|hello|hey|help|what can you do\??|good (morning|afternoon|evening))[!. ]*", low):
        return Reply(
            "Hi! I'm the item bank assistant. Try asking:\n"
            "- How many questions are in the bank?\n- How many hard questions on Functions?\n"
            "- Which topics do we have?\n- Is my TOS ready?\n- How do I grade bubble sheets?\n"
            "- Draft a question about Loops")

    if conn is not None and _wants_draft(low):
        return draft_questions(conn, message, snap)

    if topic and re.search(r"how many|count|number of|questions? (on|in|about|for)|items?", low):
        row = snap["topics"][topic]
        if diff:
            return Reply(f"**{topic}** has **{row.get(diff, 0)}** {diff} question(s).")
        return Reply(f"**{topic}** has **{row['total']}** active question(s): "
                     f"{row.get('easy', 0)} easy, {row.get('medium', 0)} medium, {row.get('hard', 0)} hard.")

    if re.search(r"\btopics?\b|subjects?|coverage", low):
        if not topics:
            return Reply("The bank is empty. Add questions or import a CSV to get started.")
        lines = [f"- {t}: {r['total']} ({r.get('easy', 0)} easy, {r.get('medium', 0)} medium, "
                 f"{r.get('hard', 0)} hard)" for t, r in snap["topics"].items()]
        weakest = min(snap["topics"].items(), key=lambda kv: kv[1]["total"])[0]
        return Reply(f"The bank has {len(topics)} topic(s):\n" + "\n".join(lines)
                     + f"\n\n**{weakest}** has the fewest questions.")

    if re.search(r"never used|unused|not used", low):
        return Reply(f"**{snap['never_used']}** of {snap['total']} active questions have never been used in a test.")

    if re.search(r"\bready\b|enough", low) or ("tos" in low and re.search(r"which|list|my|status", low)):
        if not snap["tos"]:
            return Reply("There is no Table of Specifications yet. " + FEATURE_HELP["tos"])
        lines = []
        for t in snap["tos"]:
            if t["ready"]:
                lines.append(f"- **{t['name']}**: ready ({t['items']} items)")
            else:
                lines.append(f"- **{t['name']}**: {t['available']}/{t['items']} items available, "
                             f"short on {', '.join(t['short'])}")
        return Reply("Table of Specifications status:\n" + "\n".join(lines))

    if re.search(r"how many|count|number of|total|size", low) and re.search(r"test|exam|history", low) \
            and not re.search(r"question|item", low):
        last = snap["tests"][0] if snap["tests"] else None
        extra = f" The latest is **{last['title']}** ({last['sets']} sets)." if last else ""
        return Reply(f"{snap['test_count']} test(s) have been generated.{extra}")

    if re.search(r"how many|count|number of|total|size|how big", low):
        if diff:
            return Reply(f"The bank has **{snap['by_difficulty'].get(diff, 0)}** {diff} question(s).")
        bd = snap["by_difficulty"]
        bt = snap["by_type"]
        return Reply(
            f"The bank has **{snap['total']}** active questions in {len(topics)} topic(s): "
            f"{bd['easy']} easy, {bd['medium']} medium, {bd['hard']} hard. By type: "
            f"{bt.get('mcq', 0)} multiple choice, {bt.get('tf', 0)} true/false, {bt.get('short', 0)} short answer."
            + (f" ({snap['archived']} archived.)" if snap["archived"] else ""))

    for key, words in _HELP_KEYWORDS:
        if any(w in low for w in words):
            return Reply(FEATURE_HELP[key])

    if topic:
        row = snap["topics"][topic]
        return Reply(f"**{topic}** has {row['total']} question(s): {row.get('easy', 0)} easy, "
                     f"{row.get('medium', 0)} medium, {row.get('hard', 0)} hard. Open *Question bank* "
                     "and filter by this topic to see them.")

    return Reply(
        "Sorry, I didn't catch that. I can answer counts (\"how many medium questions "
        "on Loops?\"), list topics, check TOS readiness and explain features (generate, import, print, "
        "scan, bubble sheets) and draft questions (\"draft 2 easy questions on Functions\").")


def answer(conn, message: str, history=None) -> Reply:
    """Entry point used by the /assistant/chat route. ``history`` is accepted for
    future use; the rule-based helper answers each message on its own."""
    message = (message or "").strip()[:MAX_MESSAGE_CHARS]
    return offline_reply(message, bank_snapshot(conn), conn)
