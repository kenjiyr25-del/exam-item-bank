# Exam Item Bank and Randomized Test Generator

**CS-10 · ELEC4 (Python) Final Project**

**Problem.** Instructors reuse the same printed exams, so answers spread between sections.
**Users.** Instructors and the program chair.
**Solution.** A web app that stores questions in a bank organized by topic and difficulty, builds
tests from a Table of Specifications (TOS), produces several randomized sets (Set A, B, C...) with
answer keys, tracks how often each question was used, and exports printable exams.

Stack: Python 3.10+, Flask, SQLite, OpenCV (answer sheet reading), pytest, gunicorn. Deploy targets: **Render** (free, `render.yaml` Blueprint) or **Railway** (Pro plan, with a Volume so data is kept).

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
| Barcode + QR code on every printed set | Top of each printed exam: a Code 128 barcode, the paper code (for example `IB-12-A-P1`) and a QR code |
| Test paper scanner (webcam or phone camera) | **Scan paper** page: point the camera at a printed exam and it opens that test's set, answer key or reprint |
| Bubble answer sheets graded by camera | **Print answer sheets** on a test's page. Scanning a filled sheet finds it, straightens it, reads the shaded circles with OpenCV and scores it against that set's key |
| Review, fix and save scores | After a sheet is read: misreads are flagged, the teacher can tap a correction, type write-in answers, add the student's name and save |
| Results per test | Saved scores on the test page (average, delete), **Export CSV** with every answer |
| Quick check without a sheet | On any paper page: tap the student's answers and the app scores them |
| Optional password | Set `APP_PASSWORD` so answer keys are not public |
| Assistant chatbot (offline) | **Ask** button (bottom right of every page): answers questions about the bank, explains features and drafts new questions. Runs entirely on the server with no internet or API key |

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
│   ├── paper.py         # paper codes, barcode/QR drawing, quick-check scoring
│   ├── omr.py           # bubble answer sheet layout + OpenCV reader
│   ├── assistant.py     # offline chatbot: bank answers, how-to help, question drafts
│   ├── starter_questions.py  # built-in starter questions the chatbot drafts from
│   ├── routes.py        # Flask pages
│   ├── templates/       # HTML (Jinja2)
│   └── static/          # style.css, fonts/, vendor/ (barcode reader for the scanner)
├── sample_data/sample_questions.csv   # 40 Python questions, loaded on first run
├── tests/               # pytest (107 tests)
├── wsgi.py              # gunicorn entry point
├── render.yaml          # Render Blueprint (deployment settings)
├── .python-version      # Python version for Render and Railway
├── .env.example         # list of environment variables
└── requirements.txt
```

## Scanning printed papers

Every printed set now carries three things at the top of the page:

- a **Code 128 barcode** (the striped kind),
- the **paper code** in plain text, for example `IB-12-A-P1` (test 12, Set A, `P1` is a check value
  so a wrong or unrelated barcode is rejected),
- a **QR code** that holds a link to that paper (`https://your-site/s/IB-12-A-P1`).

**To scan:** open **Scan paper** in the sidebar, press **Start camera**, allow camera access, and hold
the top of the paper in front of the camera (15–30 cm away). Either code works. When it is read the
frame turns green, the phone vibrates, and the app opens what you picked under *After a scan, open*:

| Choice | Opens |
|---|---|
| Paper summary (default) | The set's details, buttons for its answer key and a reprint, and the **quick check** |
| Answer key | The printable answer key for just that set |
| Printable exam | The same set again, ready to reprint |
| Test page | The whole test with all its sets |

Untick *Open it automatically* to stay on the scanner and scan paper after paper. On a phone the
back camera is used; if the device has several cameras, a menu lets you switch.

**Other ways in:** *Scan from a photo* reads a picture you take or choose (works even where live
camera access is blocked), you can type the paper code, or you can point the phone's normal camera
app at the QR code, which opens the paper page directly (log in first if `APP_PASSWORD` is set).

**Quick check:** on the paper page, tap each answer the student wrote (letters for multiple choice,
T/F, or type short answers) and press **Check answers**. The app shows the score and, for each wrong
item, the correct answer. Nothing is saved; press *Clear for next student* for the next paper.

**Camera access needs HTTPS.** Browsers only allow the camera on `https://` sites or on
`localhost`. Render and Railway give you HTTPS automatically. If you open the app from a phone using
your laptop's local IP (`http://192.168...`), live scanning is blocked; use *Scan from a photo* there.

How it works: the barcode and QR code are drawn on the server as SVG by `segno` (QR) and
`python-barcode` (Code 128). The scanner page reads the camera with the browser's `getUserMedia`
and decodes frames at full resolution with ZXing compiled to WebAssembly
(`barcode-detector` + `zxing-wasm`, both MIT). Those two files are kept in `static/vendor/` so the
scanner does not depend on a CDN. The server only receives the code text (`/scan/resolve`), never
camera images.

## Grading bubble answer sheets

The camera can also **read the students' answers**, using a separate bubble answer sheet.

1. On a test's page press **Print answer sheets** (or **Sheet** next to one set). Each set gets its own
   sheet: four black corner squares, the set's barcode and QR code, and one row per item with circles
   A–D (up to F) or T/F. Short-answer items, and multiple choice with more than 6 choices, get a
   write-in line instead. Print at 100% scale ("Actual size"); one sheet holds up to 72 items.
2. Students shade one circle per item with a dark pencil or pen.
3. Open **Scan paper**, keep **Grade a bubble answer sheet** selected and press **Start camera**. Hold
   the sheet flat with all four corner squares in view (or press **Scan from a photo** and take a
   picture with the phone). When the code is seen, the app sends one sharp frame to the server; if the
   code is too small for the browser to read, it still tries every few seconds, and **Read sheet now**
   forces a try.
4. The review page opens with the score, the wrong items, and a picture of the straightened sheet with
   the read answers circled (green = correct, red = wrong, blue = the right answer). Rows where two
   circles were shaded, or the mark was too light, are marked **check**. Tap a correction if needed,
   type any write-in answers and the student's name, and press **Save result**.
5. Saved results appear on the test page with the class average. **Export CSV** downloads them.

How the reader works (`omr.py`, OpenCV): find the four solid corner squares (adaptive threshold,
contours that are filled squares), warp the photo so the sheet becomes a flat rectangle (perspective
transform), turn it 180° if it was upside down, read the QR code in the header to confirm the test and
set, then measure how dark the inside of every circle is after evening out the lighting. The darkest
circle in a row wins if it is clearly darker than paper and than the next circle. The sheet layout and
the reader use the same millimetre numbers, so they always line up. The straightened picture of each
read is kept for two days for the review page; nothing else from the camera is stored.

Tips for good reads: even light without strong shadows, the sheet flat (not curled), all four corners
in view, and the corner squares not written on. A phone at 1080p reads a full sheet easily; a 720p
laptop webcam works when the sheet fills most of the picture.

## Assistant chatbot (offline)

Every page has an **Ask** button in the bottom-right corner. It opens a chat panel. The assistant
is rule-based and runs inside the app: no internet, no API key and no outside service, so it works
the same in class, in the panel demo and on Render.

What you can ask:

- **about the bank** (answers come straight from the database): "How many questions are in the
  bank?", "How many hard questions on Functions?", "Which topics do we have?", "Is my TOS ready?",
  "How many questions were never used?", "How many tests were generated?"
- **how to use the app**: "How do I grade bubble sheets?", "How does the scanner work?",
  "How do I import a CSV?", "How do I make a test?", "What is a table of specifications?"
- **to draft questions**: "Draft 2 medium questions on Functions", "Write a true/false question
  about loops", "Give me 3 questions on File I/O".

How drafting works: the app has a library of about 40 starter questions (`starter_questions.py`)
for the six sample topics (Data Types, Control Flow, Lists and Dictionaries, Functions, Classes and
Objects, File I/O). The assistant picks ones that match the topic, difficulty and type you asked
for and are **not already in your bank**. For any other topic (for example "Networking") it gives a
**fill-in template** with the parts to replace in [brackets]. Each draft is a card with
**Review & save**, which opens the normal *Add question* form already filled in. Nothing is added to
the bank until you press Save.

The chat endpoint (`POST /assistant/chat`) is behind the `APP_PASSWORD` login like every other page
and only accepts JSON. The chat log lives in the browser tab and is not saved in the database.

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

107 pytest tests cover:

- **models**: validation of questions and TOS rules, answer letter after shuffling
- **generator**: TOS followed exactly, same seed gives same test, sets don't overlap when the bank
  allows, warning when it doesn't, shortage errors, prefers unused items, skips recent items,
  archived items excluded, choices shuffled with a correct key
- **file I/O**: CSV and JSON round trips, bad-row reporting, `.txt` export, safe filenames
- **web app**: every page loads, add/edit/import/export, full generate → print → download → history
  flow, archive instead of delete for used items, password gate, Railway Volume path detection
- **paper codes and scanner**: code round trip and check characters, links from the QR accepted,
  foreign barcodes rejected, barcode and QR on every printed set, `https://` QR link behind Render's
  proxy, scanner lookup JSON and error cases, open-key/exam shortcuts, quick-check scoring, password
  gate on scanner pages. One test decodes the generated barcode and QR with a real ZXing reader; it
  runs when `pip install zxing-cpp pillow` is installed and is skipped otherwise.
- **answer sheets (OMR)**: sheet layout stays inside the corner squares, T/F and write-in rows,
  reading a tilted, noisy, unevenly lit photo (also upside down) with every answer correct, blank
  and double-shaded rows flagged, non-sheets rejected, the full upload → review → fix → save → CSV
  flow, using the typed code when the QR can't be read, and manual saving without a sheet.
- **assistant chatbot**: answers for counts per topic and difficulty, topics, TOS readiness, tests
  and how-to questions; drafting by topic, difficulty, type and count, skipping questions already
  in the bank, templates for unknown topics, every starter question passing validation; the JSON
  endpoint and password gate; the widget on every page; and the Add question form prefilled from
  a draft.

## Notes and limits

- One shared password (`APP_PASSWORD`) protects the app; there are no per-user accounts.
- SQLite fits a department-sized bank (thousands of questions). Keep one gunicorn worker (`--workers 1`), as both deploy guides do.
- On Render's free plan, data (including saved results) resets on every restart (see "About saving data on Render's free plan").
- For PDFs, open the printable page and choose **Save as PDF** in the print dialog.
- The camera reads shaded circles on the bubble answer sheet only, not answers written on the test
  paper or handwriting. Write-in items are typed in on the review page.
- Keep the codes and corner squares clean and print at 100% scale.
- Results are tied to a test: deleting a test from history deletes its saved results too.
