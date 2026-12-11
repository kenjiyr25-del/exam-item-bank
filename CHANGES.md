# PostgreSQL support

The app uses PostgreSQL when `DATABASE_URL` is set, and SQLite when it is not.

## Added
- `itembank/db.py`: PostgreSQL connection wrapper and schema differences.
- `requirements.txt`: `psycopg[binary]`.
- `.env.example`: `DATABASE_URL`.
- `tests/conftest.py`: `TEST_DATABASE_URL` runs the tests on PostgreSQL (wipes that database).

## Changed
- `itembank/db.py`: new IDs use `RETURNING id`; search, history and test list queries work on both.
- `itembank/__init__.py`: reads `DATABASE_URL` first.
- `itembank/routes.py`: duplicate TOS name detected on both databases.

## Removed
- Nothing.

The two databases are separate. Data is not copied between them.
