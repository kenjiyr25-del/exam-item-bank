# Exam Item Bank and Randomized Test Generator

**CS-10 · ELEC4 (Python) Final Project**

**Problem.** Instructors reuse the same printed exams, so answers spread between sections.
**Users.** Instructors and the program chair.
**Solution.** A web app that stores questions in a bank organized by topic and difficulty, builds
tests from a Table of Specifications (TOS), produces several randomized sets (Set A, B, C...) with
answer keys, tracks how often each question was used, and exports printable exams.

Stack: Python 3.10+, Flask, SQLite, pytest, gunicorn. Deploy target: **Hostinger VPS** (Render config also included).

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
├── tests/               # pytest (46 tests)
├── wsgi.py              # gunicorn entry point
├── passenger_wsgi.py    # Passenger entry point (cPanel-style Python App hosting)
├── deploy/hostinger-vps/  # setup.sh, systemd service, nginx config
├── Dockerfile           # for Hostinger VPS Docker Manager (optional)
├── render.yaml, Procfile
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
| `DATABASE_PATH` | `data/itembank.db` | Where the SQLite file lives. |
| `EXPORT_DIR` | `data/exports` | Where `.txt` exports are written. |
| `SEED_SAMPLE` | `1` | Load sample questions when the database is empty. Set `0` for a blank bank. |

---

## Deploy on Hostinger

> **Which Hostinger plan?** Hostinger's regular Web/Cloud hosting plans run PHP sites and do not
> run Flask apps. Use a **Hostinger VPS** (KVM 1 is enough). Option A below is the recommended path.

### Option A: Hostinger VPS with the setup script (recommended, ~10 minutes)

1. **Buy/open a VPS** in hPanel → **VPS**. Choose the OS template **Ubuntu 24.04** (plain, no panel).
   Note the VPS **IP address** and set a **root password** (hPanel → VPS → Settings).
2. **Point your domain** (optional but needed for HTTPS): hPanel → **Domains → DNS / Nameservers**,
   add an **A record** for `@` (and `www`) pointing to the VPS IP. If you have no domain, you can use the IP.
3. **Upload the project.** From your computer:
   ```bash
   scp exam-item-bank.zip root@YOUR_VPS_IP:/root/
   ```
   (Or use hPanel → VPS → **Browser terminal** and `git clone` your repo.)
4. **SSH in and run the setup script:**
   ```bash
   ssh root@YOUR_VPS_IP
   apt-get update && apt-get install -y unzip
   unzip exam-item-bank.zip && cd exam-item-bank
   bash deploy/hostinger-vps/setup.sh yourdomain.com     # or your VPS IP
   ```
   The script installs Python, nginx and certbot, copies the app to `/var/www/exam-item-bank`,
   creates a virtualenv, installs requirements, writes `.env` with a random `SECRET_KEY`,
   starts the app with **gunicorn** under **systemd**, configures **nginx**, and requests a free
   **HTTPS** certificate.
5. **Set the password** so answer keys are private:
   ```bash
   nano /var/www/exam-item-bank/.env        # set APP_PASSWORD=...
   systemctl restart itembank
   ```
6. Open `https://yourdomain.com`. Done.

**Firewall:** if hPanel's VPS firewall is enabled, allow ports **80** and **443**.

**Updating later:** copy the new files over `/var/www/exam-item-bank` (keep `data/` and `.env`), then
```bash
cd /var/www/exam-item-bank && venv/bin/pip install -r requirements.txt && systemctl restart itembank
```

**Useful commands:** `systemctl status itembank`, `journalctl -u itembank -f` (logs), `nginx -t`.

**Backups:** the whole database is one file, `/var/www/exam-item-bank/data/itembank.db`. Copy it,
or use **Question Bank → Export CSV**.

### Option B: Hostinger VPS with Docker

If you chose the **Ubuntu with Docker** template (or use hPanel's Docker Manager):

```bash
cd exam-item-bank
docker build -t itembank .
docker run -d --name itembank --restart unless-stopped -p 80:8000 \
  -e SECRET_KEY=change-me -e APP_PASSWORD=your-password \
  -v itembank-data:/app/data itembank
```

### Option C: Hosts with "Setup Python App" (cPanel / Passenger)

Some hosting panels (cPanel with CloudLinux) have a **Setup Python App** tool. If yours does:
set **Application root** to the uploaded folder, **Application startup file** to `passenger_wsgi.py`,
**Application entry point** to `application`, click **Create**, then run
`pip install -r requirements.txt` from the app's virtualenv and add the environment variables above.

### Option D: Render (backup)

Push to GitHub, then on Render choose **New → Blueprint** and select the repo. `render.yaml`
configures everything. Note: Render's free plan has no persistent disk, so the SQLite file resets on
redeploy. Add a Render Disk mounted at `/opt/render/project/src/data` to keep data.

---

## Testing

46 pytest tests cover:

- **models**: validation of questions and TOS rules, answer letter after shuffling
- **generator**: TOS followed exactly, same seed gives same test, sets don't overlap when the bank
  allows, warning when it doesn't, shortage errors, prefers unused items, skips recent items,
  archived items excluded, choices shuffled with a correct key
- **file I/O**: CSV and JSON round trips, bad-row reporting, `.txt` export, safe filenames
- **web app**: every page loads, add/edit/import/export, full generate → print → download → history
  flow, archive instead of delete for used items, password gate

## Notes and limits

- One shared password (`APP_PASSWORD`) protects the app; there are no per-user accounts.
- SQLite fits a department-sized bank (thousands of questions). Keep one gunicorn server.
- For PDFs, open the printable page and choose **Save as PDF** in the print dialog.
