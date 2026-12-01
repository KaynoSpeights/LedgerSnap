# LedgerSnap

LedgerSnap is a Flask application for small-business transaction tracking, receipt review, inventory, budgets, analytics, and an optional AI assistant. It uses SQLite by default and stores amounts with SQL `NUMERIC` values and Python `Decimal` calculations.

## Run locally

Python 3.9 or newer is supported.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
flask --app app run
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). Tables are created automatically when the app starts. Use `flask --app app init-db` to initialize them explicitly.

Set `SECRET_KEY` to a unique random value before deployment. Set `SESSION_COOKIE_SECURE=true` when serving exclusively over HTTPS. `DATABASE_URL` can be a SQLAlchemy-compatible database URL; the default is a local SQLite database, and PostgreSQL is supported with the included driver. `GEMINI_API_KEY` is optional and enables the AI assistant, receipt image extraction, and voice/text transaction interpretation. Without it, the application and manual data features continue to work and AI actions show an actionable error. `GEMINI_MODEL` defaults to the currently documented stable Flash model `gemini-3.8-flash`. `UPLOAD_FOLDER` can point at a private persistent directory; uploaded receipts are limited to 10 MB.

The AI integration uses Google's `google-genai` SDK. Google’s current model documentation lists `gemini-3.8-flash` as a stable Flash model and does not list the requested `gemini-flash-latest` alias, so LedgerSnap defaults to the stable model.

## Features

- Account registration, login, password hashing, CSRF protection, and business-scoped data.
- Dashboard with database-derived current/previous month totals, cash-flow chart, category expenses, and inventory alerts.
- Transaction search, category/date filtering, create/edit/delete, CSV export, voice capture, and daily CSV upload with editable confirmation.
- Receipt image/PDF upload. Receipt images can be analyzed when Gemini is configured; PDF files are stored for audit, but automatic extraction is currently image-only. Nothing is saved as a transaction until the user confirms the review form.
- Inventory counts and purchase/sale/usage movements; purchases with a unit cost create expense transactions, and sales require proceeds and create income transactions.
- Monthly category budgets and spend/remaining calculations.
- Twelve-month analytics and CSV export.
- AI chat and transaction interpretation. The assistant receives financial context calculated from the signed-in business's records and has no access to other businesses.

## Test

```bash
pytest
```

Tests use an isolated in-memory SQLite database. AI calls are mocked; no API key or external AI service is needed.

To try Gemini locally, add your key as `GEMINI_API_KEY` in `.env` and optionally set `GEMINI_MODEL=gemini-3.8-flash`, then run:

```bash
python seed_demo.py
flask --app app run
```

Sign in or choose **Explore Demo Account**, then ask a question in the AI assistant. AI responses require an active Gemini API key; they are not mocked when using the running app.

## Demo account

Create the fictional Green Leaf Beauty Studio demo account and its sample transactions, receipts, budgets, and inventory with:

```bash
python seed_demo.py
```

The site root sends signed-out visitors to the login page, where **Explore Demo Account** is the final option at the bottom of the login card. The demo is a shared, writable fictional business: edits made by a visitor are saved and visible to other demo visitors. Running `python seed_demo.py` again leaves an existing demo workspace untouched; `python seed_demo.py --reset` restores its original sample data. Assistant example prompts are suggestions only; responses require `GEMINI_API_KEY` and are generated from the current demo database records. Demo chat history is isolated per browser session and removed when visitors log out or reset the demo. Seeded receipt entries are clearly identified as fictional samples and are not represented as AI-processed uploads.

Reset just the demo business to its baseline dataset with:

```bash
python seed_demo.py --reset
```

Resetting only changes the dedicated demo business and leaves all non-demo users and their records untouched. Initial seeding is repeatable and does not add duplicate sample records.

## Docker

```bash
docker build -t ledgersnap .
docker run --rm -p 8000:8000 \
  -e SECRET_KEY='replace-with-a-long-random-secret' \
  -e DATABASE_URL='sqlite:////app/instance/ledgersnap.db' \
  -v ledgersnap-data:/app/instance \
  ledgersnap
```

Then open [http://localhost:8000](http://localhost:8000). Provide `GEMINI_API_KEY` to turn on AI functions. For production, use a persistent volume or managed database, use TLS, keep uploaded files private, and set a strong secret.

## Deploying to Render

1. Push this project to a Git repository and create a Render **Web Service** using the Docker runtime (or Python runtime with `pip install -r requirements.txt` and `gunicorn wsgi:app`).
2. Set `SECRET_KEY` to a generated secret, set `DATABASE_URL` to a persistent managed database URL, and set `GEMINI_API_KEY`. Optionally set `GEMINI_MODEL` (defaults to `gemini-3.8-flash`).
3. Run `python seed_demo.py` once against the configured production database so the public demo button has an account to open. Use `python seed_demo.py --reset` only when intentionally restoring its baseline.
4. Configure health checks to use `/login`.
5. Configure persistent storage for `UPLOAD_FOLDER` or move receipt storage to a private object store before relying on uploaded files in a production deployment. The local filesystem on ephemeral web instances is not durable.
6. Apply an appropriate production database backup/retention policy and verify cookie/TLS settings after deployment.

The app does not bundle a payment service or cloud file-storage integration. SQLite and the local upload directory are suitable for development, not multi-instance production operation.
