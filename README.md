# Exam Item Bank and Randomized Test Generator

**CS-10 · ELEC4 (Python) Final Project**

**Problem.** Instructors reuse the same printed exams, so answers spread between sections.
**Users.** Instructors and the program chair.
**Solution.** A web app that stores questions in a bank organized by topic and difficulty, builds
tests from a Table of Specifications (TOS), produces several randomized sets (Set A, B, C...) with
answer keys, tracks how often each question was used, and exports printable exams.

Stack: Python 3.10+, Flask, SQLite, pytest, gunicorn. Deploy targets: **Render** (free, `render.yaml` Blueprint) or **Railway** (Pro plan, with a Volume so data is kept).

---

## Features

| Feature | Where |
|---|---|
| Question bank by topic and difficulty (multiple choice, true/false, short answer) | **Question Bank** page, add, edit, search, filter, archive |
| CSV import and export of questions | **Question Bank → Import CSV / Export CSV** |
| Table of Specifications rules (topic × difficulty × number of items) | **Table of Specs** page, shows if the bank has enough items for each rule |
| Randomized test sets with answer keys | **Generate Test**: 1–10 sets, shuffled question order, shuffled choices, different questions per set when the bank allows |
| Item usage history | Each question shows which tests used it. Generator prefers least-used items and can skip items used in the last N tests |
| Export to printable format | Print-ready page per set + answer key (use "Save as PDF"), and `.txt` download |
| Reproducible tests | Every test stores its random seed. Same seed + same bank = same test |
| Program chair view | **Dashboard**: coverage matrix by topic/difficulty, most-used items, never-used items, recent tests |
| Optional password | Set `APP_PASSWORD` so answer keys are not public |

## Required Python concepts (where to find them)

| Concept | Where it's used |
|---|---|
| **Lists** | Question choices, TOS rules, test sets, the question pool (`models.py`, `generator.py`) |
| **Dictionaries** | Bank coverage matrix `{topic: {difficulty: count}}`, usage counts `{question_id: times}`, CSV rows (`db.py`, `fileio.py`) |
| **Sets** | Prevent duplicate questions in a set, keep sets different from each other, recently used ids, overlap report via set intersection (`generator.py`) |
| **random module** | `random.Random(seed)`, `shuffle()` for question and choice order, `randrange()` for seeds (`generator.py`) |
| **Functions** | `check_feasibility`, `parse_csv`, `render_test_text`, `overlap_report`, all DB helpers |
| **Classes** | `Question`, `TOSRule`, `TableOfSpecifications`, `TestItem`, `TestSet`, `GeneratedTest`, `TestGenerator`, `ValidationError`, `InsufficientItemsError` |
| **File I/O** | CSV import/export, JSON backup, `.txt` exam export written to `data/exports/` (`fileio.py`) |

## How the generator works

1. For every TOS rule, find active (not archived) questions with that topic and difficulty. If any rule
   has too few, stop and list the shortages.
2. Shuffle the candidates, then sort so that items not yet used in this test, not used in the last N
   tests, and used least often come first. Pick the number the rule asks for.
3. Shuffle the question order and the multiple-choice options for each set. The answer key is
   computed from the shuffled order.
4. Save the test and every item (set, position, choice order) so the exact test can be reprinted later
   and usage history stays correct.

A question that was used in a test can't be deleted (it is archived instead) so history stays accurate.

## Project structure

```
exam-item-bank/
├── itembank/
│   ├── __init__.py      # create_app(), config, sample data seeding
│   ├── models.py        # classes: Question, TOSRule, TableOfSpecifications, TestSet, ...
│   ├── generator.py     # TestGenerator (random), feasibility check, overlap report
│   ├── db.py            # SQLite schema and queries
│   ├── fileio.py        # CSV/JSON import/export, printable .txt export
│   ├── routes.py        # Flask pages
│   ├── templates/       # HTML (Jinja2)
│   └── static/style.css
├── sample_data/sample_questions.csv   # 40 Python questions, loaded on first run
├── tests/               # pytest (48 tests)
├── wsgi.py              # gunicorn entry point
├── render.yaml          # Render Blueprint (deployment settings)
├── .python-version      # Python version for Render and Railway
├── .env.example         # list of environment variables
└── requirements.txt
```

## Run locally

```bash
python -m venv venv
# Windows: venv\Scripts\activate     macOS/Linux: source venv/bin/activate
pip install -r requirements-dev.txt
python wsgi.py
```

Open http://127.0.0.1:5000. The first run creates `data/itembank.db` and loads 40 sample
questions plus a sample TOS, so you can click **Generate Test** right away.

Run the tests:

```bash
pytest -v
```

## Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | `dev-change-me` | Flask session key. **Set a long random value in production.** |
| `APP_PASSWORD` | empty (no login) | If set, every page asks for this password first. |
| `DATABASE_PATH` | `data/itembank.db` | Where the SQLite file lives. On Railway, if a Volume is attached and this is not set, the app uses `<volume>/itembank.db` automatically (from `RAILWAY_VOLUME_MOUNT_PATH`). |
| `EXPORT_DIR` | `data/exports` | Where `.txt` exports are written. |
| `SEED_SAMPLE` | `1` | Load sample questions when the database is empty. Set `0` for a blank bank. |

---

## Deploy on Render

[Render](https://render.com) runs the app straight from a GitHub repository. The file
`render.yaml` in this folder (a "Blueprint") already tells Render how to install and start it,
so you mostly click through. It takes about 10 minutes the first time.

### What you need

- A free **GitHub** account: https://github.com
- A free **Render** account: https://render.com (choose **Sign in with GitHub**, it makes step 3 easier)
- Git installed on your computer (`git --version` to check), or GitHub Desktop

### Step 1. Put the project on GitHub

1. On GitHub, click **+ → New repository**. Name it `exam-item-bank`. Leave
   "Add a README" unchecked. It can be **Private** or **Public**. Click **Create repository**.
2. On your computer, open a terminal **inside the project folder** (the one that contains
   `render.yaml` and `wsgi.py`) and run, replacing `YOUR-USERNAME`:
   ```bash
   git init
   git add .
   git commit -m "Exam Item Bank"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/exam-item-bank.git
   git push -u origin main
   ```
   Refresh the GitHub page. You should see `render.yaml` at the top level of the repository.
   (If it is inside another folder, Render won't find it. Push from the folder that holds it.)

### Step 2. Create the service on Render (Blueprint, recommended)

1. In the Render Dashboard, click **New + → Blueprint**.
2. Click **Connect GitHub** if asked, allow access to the `exam-item-bank` repository, then
   select it.
3. Render reads `render.yaml` and shows one web service, `exam-item-bank`, on the **Free** plan.
   Give the Blueprint any name.
4. Render asks for a value for **`APP_PASSWORD`**. Type the password instructors will use to
   log in (this keeps answer keys private). `SECRET_KEY` is filled in automatically with a random
   value, so you don't type it.
5. Click **Deploy Blueprint** (or **Apply**). Watch the log. The build runs
   `pip install -r requirements.txt` and then starts gunicorn. When it says **Live**, you're done.
6. Open the URL shown at the top of the service page, like
   `https://exam-item-bank-xxxx.onrender.com`. Log in with your `APP_PASSWORD`.
   The bank already has 40 sample questions and a sample TOS, so try **Generate Test**.

### Step 2 (alternative). Create a Web Service by hand

Use this only if you don't want the Blueprint. Click **New + → Web Service**, pick the repository,
and fill in:

| Field | Value |
|---|---|
| Language / Runtime | **Python 3** |
| Branch | `main` |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 60` |
| Instance Type | **Free** |

Under **Environment Variables** add:

| Key | Value |
|---|---|
| `SECRET_KEY` | click **Generate** (or paste any long random text) |
| `APP_PASSWORD` | the instructors' password |
| `SEED_SAMPLE` | `1` |
| `PYTHON_VERSION` | `3.12.7` |

Under **Advanced**, set **Health Check Path** to `/health`. Click **Create Web Service**.

### Step 3. Changing settings and updating the app

- **Change the password:** service page → **Environment** → edit `APP_PASSWORD` → **Save changes**.
  Render restarts the app with the new value.
- **Deploy new code:** commit and `git push`. Render redeploys automatically.
- **Logs:** service page → **Logs**. If a deploy fails, the error is at the bottom.

### About saving data on Render's free plan (read this)

The free plan has **no permanent storage**. The SQLite file (`data/itembank.db`) lives on the
service's temporary disk, which is wiped every time the app **redeploys or restarts**. A free
service also goes to sleep after about 15 minutes with no visitors (the next visit takes up to a
minute to wake it), and waking up counts as a restart.

What this project does about it:

- `SEED_SAMPLE=1` is set in `render.yaml`, so every time the app starts with an empty database it
  reloads the **40 sample questions and the sample TOS**. The app is never empty, which is fine for
  a demo or a class presentation.
- Questions, TOS rules and test history you **add** on the free plan will disappear at the next
  restart. Before that, use **Question Bank → Export CSV** to keep a copy, and
  **Import CSV** to load it back.

**To keep data permanently**, upgrade the service to a paid instance (for example **Starter**) and
attach a Render **Persistent Disk**. In `render.yaml`, change `plan: free` to `plan: starter` and
uncomment the `disk:` lines (mount path `/opt/render/project/src/data`, 1 GB is plenty), then push.
Render does not allow disks on free services. With a disk you can keep `SEED_SAMPLE=1`: the
samples only load when the database is empty, so they won't be added twice.

---

## Deploy on Railway (Pro plan)

[Railway](https://railway.com) also runs the app from GitHub. Unlike Render's free plan, Railway
lets you attach a **Volume** (a permanent disk), so questions, TOS rules and test history are
**kept** across redeploys and restarts. These steps assume your Railway workspace is on the
**Pro** plan. They take about 10–15 minutes.

> **Why there is no `railway.json` file.** Railway stopped reading `railway.json` /
> `railway.toml` on 1 December 2026. Its replacement (`.railway/railway.ts`) needs Node.js and the
> Railway CLI, which is a lot of extra setup for a Python project. Instead, you enter the few
> settings below once in the Railway dashboard. The app itself is already Railway-ready: Railway
> detects Python from `requirements.txt`, reads the version from `.python-version`, and the app
> finds the Volume on its own.

### Step 1. Put the project on GitHub

Same as **Step 1** in the Render guide above. If you already pushed it, skip this.

### Step 2. Create the project on Railway

1. Go to https://railway.com and log in (use **Login with GitHub**).
2. Make sure the workspace selected at the top left is your **Pro** workspace.
3. Click **New Project → Deploy from GitHub repo**. If asked, click **Configure GitHub App** and
   give Railway access to the `exam-item-bank` repository. Then select it.
4. Railway creates a service and starts a first build. It's fine if this first deploy fails or
   looks unfinished; you'll add the settings next.

### Step 3. Set the start command and health check

Click the service box, then the **Settings** tab, and scroll to **Deploy**:

| Setting | Value |
|---|---|
| Custom Start Command | `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 60` |
| Healthcheck Path | `/health` |

Keep `--workers 1`: SQLite should be used by one process. The 8 threads still let many people use
the app at once.

### Step 4. Add a Volume (this is what keeps your data)

1. On the project canvas (the page with the service box), click **+ Create** (or right-click an
   empty spot, or press `Ctrl/Cmd + K`) and choose **Volume**.
2. Attach it to the `exam-item-bank` service.
3. Set **Mount path** to `/data`.

The database file will live at `/data/itembank.db` on the Volume.

### Step 5. Add the environment variables

Click the service, open the **Variables** tab, and add (use **+ New Variable**, or **Raw Editor**
to paste them all at once):

| Variable | Value |
|---|---|
| `SECRET_KEY` | a long random string. Make one with `python -c "import secrets; print(secrets.token_hex(32))"` and paste the result. |
| `APP_PASSWORD` | the password instructors will use to log in |
| `DATABASE_PATH` | `/data/itembank.db` |
| `SEED_SAMPLE` | `1` (loads the 40 sample questions only the very first time, when the Volume is empty) |

Raw Editor version (replace the two values):

```
SECRET_KEY=paste-your-long-random-string
APP_PASSWORD=your-instructor-password
DATABASE_PATH=/data/itembank.db
SEED_SAMPLE=1
```

### Step 6. Deploy

Railway collects your changes as "staged changes". Click the purple **Deploy** button at the top
of the canvas to apply them. Open the **Deployments** tab and wait until the newest deployment
shows **Active** (green). In **View logs** you should see gunicorn say `Listening at: http://0.0.0.0:...`.

### Step 7. Get a public web address

Service → **Settings → Networking → Generate Domain**. If Railway asks for a port, enter the port
from the log line above (Railway usually uses `8080`). You get an address like
`https://exam-item-bank-production.up.railway.app`. Open it and log in with your `APP_PASSWORD`.

### Check that data is really saved

Add a test question, then click the service's **⋮ → Redeploy**. After it's Active again, the
question should still be there. If it disappeared, check that the Volume is attached to this
service with mount path `/data` and that `DATABASE_PATH` is `/data/itembank.db`.

### Updating and maintenance

- **Deploy new code:** `git push`. Railway rebuilds automatically. The Volume is not touched.
- **Change the password:** **Variables** tab → edit `APP_PASSWORD` → **Deploy**.
- **Backups:** use **Question Bank → Export CSV** regularly. If your Volume shows a **Backups**
  tab, you can also schedule Volume backups there.
- With a Volume attached, a redeploy has a few seconds of downtime while the old copy stops and
  the new one starts. This is normal.

---

## Testing

48 pytest tests cover:

- **models**: validation of questions and TOS rules, answer letter after shuffling
- **generator**: TOS followed exactly, same seed gives same test, sets don't overlap when the bank
  allows, warning when it doesn't, shortage errors, prefers unused items, skips recent items,
  archived items excluded, choices shuffled with a correct key
- **file I/O**: CSV and JSON round trips, bad-row reporting, `.txt` export, safe filenames
- **web app**: every page loads, add/edit/import/export, full generate → print → download → history
  flow, archive instead of delete for used items, password gate, Railway Volume path detection

## Notes and limits

- One shared password (`APP_PASSWORD`) protects the app; there are no per-user accounts.
- SQLite fits a department-sized bank (thousands of questions). Keep one gunicorn worker (`--workers 1`), as both deploy guides do.
- On Render's free plan, data resets on every restart (see "About saving data on Render's free plan").
- For PDFs, open the printable page and choose **Save as PDF** in the print dialog.
