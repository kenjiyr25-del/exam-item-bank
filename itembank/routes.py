"""Flask routes (pages) for the item bank."""
from __future__ import annotations

import hmac
import io
from datetime import date

from flask import (
    Blueprint, Response, abort, current_app, flash, redirect, render_template,
    request, send_file, session, url_for,
)

from . import db
from .fileio import export_test_file, parse_csv, questions_to_csv
from .generator import InsufficientItemsError, TestGenerator, overlap_report
from .models import (
    DIFFICULTIES, QUESTION_TYPES, Question, TableOfSpecifications, TOSRule, ValidationError,
)

bp = Blueprint("main", __name__)


# ------------------------------------------------------------------ access gate

@bp.before_app_request
def require_password():
    password = current_app.config.get("APP_PASSWORD")
    if not password or session.get("authed"):
        return None
    if request.endpoint in ("main.login", "static", "main.health"):
        return None
    return redirect(url_for("main.login", next=request.full_path))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        given = request.form.get("password", "")
        if hmac.compare_digest(given, current_app.config.get("APP_PASSWORD", "")):
            session["authed"] = True
            target = request.args.get("next") or url_for("main.dashboard")
            if not target.startswith("/"):
                target = url_for("main.dashboard")
            return redirect(target)
        flash("Wrong password.", "error")
    return render_template("login.html")


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("main.login"))


@bp.route("/health")
def health():
    return {"status": "ok"}


@bp.app_context_processor
def inject_globals():
    nav_counts = None
    if request.endpoint not in (None, "main.login", "static"):
        conn = db.get_db()
        nav_counts = {
            "questions": conn.execute("SELECT COUNT(*) FROM questions WHERE archived=0").fetchone()[0],
            "tos": conn.execute("SELECT COUNT(*) FROM tos").fetchone()[0],
            "tests": conn.execute("SELECT COUNT(*) FROM tests").fetchone()[0],
        }
    return {"DIFFICULTIES": DIFFICULTIES, "QUESTION_TYPES": QUESTION_TYPES,
            "login_enabled": bool(current_app.config.get("APP_PASSWORD")),
            "nav_counts": nav_counts, "today": date.today()}


def tos_readiness(tos, matrix) -> dict:
    """How many of the items a TOS asks for the bank can supply right now."""
    available = 0
    short_rules = []
    for r in tos.rules:
        row = matrix.get(r.topic, {})
        have = sum(row.values()) if r.difficulty == "any" else row.get(r.difficulty, 0)
        available += min(have, r.count)
        if have < r.count:
            short_rules.append(r)
    total = tos.total_items or 0
    return {"tos": tos, "available": available, "total": total,
            "percent": int(available * 100 / total) if total else 0,
            "ready": not short_rules, "short_rules": short_rules}


# ------------------------------------------------------------------ dashboard

@bp.route("/")
def dashboard():
    conn = db.get_db()
    matrix = db.bank_matrix(conn)
    questions = db.list_questions(conn)
    totals = {d: sum(row.get(d, 0) for row in matrix.values()) for d in DIFFICULTIES}
    never_used = [q for q in questions if q.times_used == 0]
    most_used = sorted(questions, key=lambda q: q.times_used, reverse=True)[:5]
    all_tests = db.list_tests(conn)
    readiness = [tos_readiness(t, matrix) for t in db.list_tos(conn)]
    next_ready = next((r for r in readiness if r["ready"]), None)
    return render_template(
        "dashboard.html",
        matrix=matrix, totals=totals, total=len(questions),
        never_used=len(never_used), most_used=[q for q in most_used if q.times_used],
        tests=all_tests[:3], test_count=len(all_tests),
        printed_sets=sum(t["num_sets"] for t in all_tests),
        tos_count=len(readiness), readiness=readiness, next_ready=next_ready,
    )


# ------------------------------------------------------------------ questions

def _question_from_form(form, qid=None) -> Question:
    qtype = form.get("qtype", "mcq")
    choices = [line for line in form.get("choices", "").splitlines()]
    return Question(
        id=qid, topic=form.get("topic", ""), difficulty=form.get("difficulty", ""),
        qtype=qtype, text=form.get("text", ""), choices=choices,
        answer=form.get("answer", ""), author=form.get("author", ""),
    )


@bp.route("/questions")
def questions():
    conn = db.get_db()
    topic = request.args.get("topic") or None
    difficulty = request.args.get("difficulty") or None
    search = request.args.get("q") or None
    show_archived = request.args.get("archived") == "1"
    items = db.list_questions(conn, topic, difficulty, search, include_archived=show_archived)
    return render_template(
        "questions.html", questions=items, topics=db.list_topics(conn),
        topic=topic, difficulty=difficulty, search=search or "", show_archived=show_archived,
    )


@bp.route("/questions/new", methods=["GET", "POST"])
def question_new():
    conn = db.get_db()
    q = Question(topic=request.args.get("topic", ""), difficulty="easy", text="", answer="")
    if request.method == "POST":
        q = _question_from_form(request.form)
        try:
            db.add_question(conn, q)
            flash("Question added.", "ok")
            if request.form.get("again"):
                return redirect(url_for("main.question_new", topic=q.topic))
            return redirect(url_for("main.questions", topic=q.topic))
        except ValidationError as exc:
            flash(str(exc), "error")
    return render_template("question_form.html", q=q, topics=db.list_topics(conn), editing=False)


@bp.route("/questions/<int:qid>")
def question_detail(qid):
    conn = db.get_db()
    q = db.get_question(conn, qid) or abort(404)
    return render_template("question_detail.html", q=q, history=db.question_history(conn, qid))


@bp.route("/questions/<int:qid>/edit", methods=["GET", "POST"])
def question_edit(qid):
    conn = db.get_db()
    q = db.get_question(conn, qid) or abort(404)
    if request.method == "POST":
        q = _question_from_form(request.form, qid)
        try:
            db.update_question(conn, q)
            flash("Question updated.", "ok")
            return redirect(url_for("main.question_detail", qid=qid))
        except ValidationError as exc:
            flash(str(exc), "error")
    return render_template("question_form.html", q=q, topics=db.list_topics(conn), editing=True)


@bp.post("/questions/<int:qid>/archive")
def question_archive(qid):
    archive = request.form.get("archive", "1") == "1"
    db.set_archived(db.get_db(), qid, archive)
    flash("Question archived." if archive else "Question restored.", "ok")
    return redirect(url_for("main.question_detail", qid=qid))


@bp.post("/questions/<int:qid>/delete")
def question_delete(qid):
    if db.delete_question(db.get_db(), qid):
        flash("Question deleted.", "ok")
        return redirect(url_for("main.questions"))
    flash("This question was used in a test, so it was archived instead of deleted "
          "(usage history is kept).", "error")
    db.set_archived(db.get_db(), qid, True)
    return redirect(url_for("main.question_detail", qid=qid))


@bp.route("/questions/import", methods=["GET", "POST"])
def question_import():
    if request.method == "POST":
        upload = request.files.get("file")
        if not upload or not upload.filename:
            flash("Choose a CSV file first.", "error")
            return redirect(request.url)
        text = upload.read().decode("utf-8-sig", errors="replace")
        items, errors = parse_csv(text)
        conn = db.get_db()
        existing = {(q.topic.lower(), q.text.lower()) for q in db.list_questions(conn, include_archived=True)}
        added = skipped = 0
        for q in items:
            key = (q.topic.lower(), q.text.lower())
            if key in existing:
                skipped += 1
                continue
            db.add_question(conn, q)
            existing.add(key)
            added += 1
        flash(f"Imported {added} question(s). Skipped {skipped} duplicate(s).", "ok")
        for err in errors[:20]:
            flash(err, "error")
        return redirect(url_for("main.questions"))
    return render_template("import.html")


@bp.route("/questions/export.csv")
def question_export():
    conn = db.get_db()
    data = questions_to_csv(db.list_questions(conn, include_archived=False))
    return Response(data, mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=item_bank.csv"})


# ------------------------------------------------------------------ TOS

def _tos_from_form(form, tos_id=None) -> TableOfSpecifications:
    topics = form.getlist("rule_topic")
    diffs = form.getlist("rule_difficulty")
    counts = form.getlist("rule_count")
    rules = [TOSRule(t, d, c) for t, d, c in zip(topics, diffs, counts) if t.strip()]
    return TableOfSpecifications(name=form.get("name", ""), rules=rules, id=tos_id)


@bp.route("/tos")
def tos_list():
    conn = db.get_db()
    matrix = db.bank_matrix(conn)
    items = db.list_tos(conn)
    return render_template("tos_list.html", items=items, matrix=matrix,
                           readiness={t.id: tos_readiness(t, matrix) for t in items})


@bp.route("/tos/new", methods=["GET", "POST"])
@bp.route("/tos/<int:tos_id>/edit", methods=["GET", "POST"])
def tos_form(tos_id=None):
    conn = db.get_db()
    tos = db.get_tos(conn, tos_id) if tos_id else TableOfSpecifications(name="", rules=[])
    if tos is None:
        abort(404)
    if request.method == "POST":
        tos = _tos_from_form(request.form, tos_id)
        try:
            db.save_tos(conn, tos)
            flash("Table of specifications saved.", "ok")
            return redirect(url_for("main.tos_list"))
        except ValidationError as exc:
            flash(str(exc), "error")
        except Exception as exc:  # e.g. duplicate name
            if "unique" in str(exc).lower():
                flash("A TOS with that name already exists.", "error")
            else:
                raise
    return render_template("tos_form.html", tos=tos, topics=db.list_topics(conn),
                           matrix=db.bank_matrix(conn))


@bp.post("/tos/<int:tos_id>/delete")
def tos_delete(tos_id):
    db.delete_tos(db.get_db(), tos_id)
    flash("TOS deleted.", "ok")
    return redirect(url_for("main.tos_list"))


# ------------------------------------------------------------------ generate

@bp.route("/generate", methods=["GET", "POST"])
def generate():
    conn = db.get_db()
    all_tos = db.list_tos(conn)
    if request.method == "POST":
        tos = db.get_tos(conn, request.form.get("tos_id", type=int) or 0)
        if not tos:
            flash("Pick a table of specifications.", "error")
            return redirect(url_for("main.generate"))
        seed = request.form.get("seed", type=int)
        avoid_recent = request.form.get("avoid_recent", type=int) or 0
        generator = TestGenerator(
            pool=db.list_questions(conn),
            usage=db.usage_counts(conn),
            recent=db.recently_used_ids(conn, avoid_recent),
            seed=seed,
        )
        try:
            test = generator.generate(
                tos,
                num_sets=request.form.get("num_sets", type=int) or 2,
                title=request.form.get("title", "").strip() or "Examination",
                course=request.form.get("course", "").strip(),
                unique_sets=bool(request.form.get("unique_sets")),
                shuffle_choices=bool(request.form.get("shuffle_choices")),
            )
        except InsufficientItemsError as exc:
            flash("The bank does not have enough questions for this TOS:", "error")
            for line in exc.shortages:
                flash(line, "error")
            return redirect(url_for("main.generate", tos_id=tos.id))
        except (ValueError, ValidationError) as exc:
            flash(str(exc), "error")
            return redirect(url_for("main.generate", tos_id=tos.id))
        db.save_test(conn, test)
        for warning in test.warnings:
            flash(warning, "warn")
        flash(f"Generated {len(test.sets)} set(s). Seed {test.seed} can reproduce this test.", "ok")
        return redirect(url_for("main.test_view", test_id=test.id))
    return render_template("generate.html", all_tos=all_tos,
                           selected=request.args.get("tos_id", type=int))


# ------------------------------------------------------------------ history / export

@bp.route("/tests")
def tests():
    return render_template("tests.html", tests=db.list_tests(db.get_db()))


@bp.route("/tests/<int:test_id>")
def test_view(test_id):
    test = db.get_test(db.get_db(), test_id) or abort(404)
    return render_template("test_view.html", test=test, overlap=overlap_report(test))


@bp.route("/tests/<int:test_id>/print")
def test_print(test_id):
    test = db.get_test(db.get_db(), test_id) or abort(404)
    label = request.args.get("set") or None
    mode = request.args.get("mode", "both")  # exam | key | both
    sets = [s for s in test.sets if not label or s.label == label]
    return render_template("print.html", test=test, sets=sets, mode=mode)


@bp.route("/tests/<int:test_id>/download.txt")
def test_download(test_id):
    test = db.get_test(db.get_db(), test_id) or abort(404)
    label = request.args.get("set") or None
    path = export_test_file(current_app.config["EXPORT_DIR"], test, label)
    with open(path, "rb") as fh:
        data = io.BytesIO(fh.read())
    return send_file(data, mimetype="text/plain", as_attachment=True,
                     download_name=path.replace("\\", "/").rsplit("/", 1)[-1])


@bp.post("/tests/<int:test_id>/delete")
def test_delete(test_id):
    db.delete_test(db.get_db(), test_id)
    flash("Test deleted from history.", "ok")
    return redirect(url_for("main.tests"))

