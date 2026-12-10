# SmartOps

AI-powered customer follow-up intelligence for African SMEs.

SmartOps answers one question for a business owner: **"Which customers have I
gone quiet on, and what should I say to them?"**

## The idea in plain English

1. The owner adds their customers and when they last spoke to each one.
2. SmartOps counts the days since last contact and sorts every customer by how quiet they have gone:

   | Shown as     | Quiet for     | What SmartOps does                          |
   |--------------|---------------|---------------------------------------------|
   | Gone quiet   | 14+ days      | Puts them at the top of the dashboard       |
   | Going quiet  | 7 to 13 days  | Recommends a follow-up                      |
   | Active       | under 7 days  | Leaves them alone                           |

   (Inside the code and the API these levels are still named HIGH, MEDIUM and HEALTHY.)

3. For anyone at risk, SmartOps writes a short message the owner can copy or
   open straight in WhatsApp.
4. The owner logs what happened. Logging a follow-up as **Completed** or
   **No Response** restarts that customer's quiet-days count.

## Run it on your computer

You need Python 3.10 or newer.

```bash
# 1. Make a private toolbox for this project, and switch it on
python -m venv venv
venv\Scripts\activate            # Windows
source venv/bin/activate         # Mac / Linux

# 2. Install what SmartOps needs
pip install -r requirements.txt

# 3. (Optional) Add demo customers so there is something to look at
python seed.py                   # login: demo / demo12345

# 4. Start the app, then open http://localhost:5000
python app.py
```

Copy `.env.example` to `.env` and set `SECRET_KEY` (any long random string) so
you stay logged in when the app restarts.

## What the AI does

1. **Writes the follow-up message** for each customer, in the tone you pick:
   friendly, formal, or Nigerian Pidgin.
2. **Writes today's briefing** on the dashboard: who to contact first, and why.

The quiet-days count itself is a simple rule, not AI. The AI handles the writing
and the summary. Both features fall back to ready-made text if no key is set.

## AI-written messages

Without any setup, SmartOps uses ready-made message templates. To have Claude
write a personal message for each customer, add this to `.env`:

```
ANTHROPIC_API_KEY=your-key-here
```

Only the customer's first name, what they bought, and the number of quiet days
are sent to the AI (for the briefing: the same facts for your most urgent customers). Phone numbers, emails, surnames and notes never are. If the
AI is unavailable, SmartOps quietly falls back to the templates.

## Run the tests

```bash
pytest
```

## How the files fit together

| File             | Its one job                                                       |
|------------------|-------------------------------------------------------------------|
| `app.py`         | Starts the app, loads settings, connects everything               |
| `models.py`      | The three database tables: User, Customer, FollowUp               |
| `risk.py`        | The risk engine (days quiet -> HIGH / MEDIUM / HEALTHY)           |
| `ai.py`          | Writes follow-up messages (Claude, with a template fallback)      |
| `validators.py`  | Checks everything that comes in from forms and the API            |
| `services.py`    | The actions: add customer, log follow-up, build the dashboard     |
| `web.py`         | The pages people see in the browser                               |
| `api.py`         | The JSON API (13 endpoints)                                       |
| `templates/`     | The HTML pages                                                    |
| `static/`        | The stylesheet                                                    |
| `tests/`         | Automated checks that the above all behave                        |
| `seed.py`        | Demo data for local use                                           |

Both `web.py` and `api.py` call `services.py`, so a rule like "Completed
restarts the clock" exists in exactly one place.

## The JSON API

Log in first (`POST /api/auth/login`); the response sets a secure session
cookie. Send JSON bodies with `Content-Type: application/json`.

| Method | Endpoint                          | Does                                    |
|--------|-----------------------------------|-----------------------------------------|
| POST   | `/api/auth/register`              | Create an account (and log in)          |
| POST   | `/api/auth/login`                 | Log in                                  |
| POST   | `/api/auth/logout`                | Log out                                 |
| GET    | `/api/customers`                  | List customers (`?risk=HIGH`, `?q=`)    |
| POST   | `/api/customers`                  | Add a customer                          |
| GET    | `/api/customers/<id>`             | One customer, with follow-up history    |
| PUT    | `/api/customers/<id>`             | Update a customer                       |
| DELETE | `/api/customers/<id>`             | Delete a customer                       |
| POST   | `/api/customers/<id>/suggest`     | Get a follow-up message                 |
| GET    | `/api/followups`                  | List follow-ups (`?customer_id=`, `?status=`) |
| GET    | `/api/followups/due`              | Customers who need a follow-up now      |
| POST   | `/api/followups`                  | Log a follow-up                         |
| PUT    | `/api/followups/<id>`             | Change a follow-up's status or notes    |
| GET    | `/api/dashboard/summary`          | Counts for the dashboard                |

## Save it to GitHub (so it is never lost again)

```bash
git init
git add .
git commit -m "SmartOps MVP"
# create an empty repository on github.com, then:
git remote add origin https://github.com/<your-username>/smartops.git
git branch -M main
git push -u origin main
```

`.gitignore` already keeps your `.env` secrets and local database out of GitHub.

## Get a live link (Render, free)

1. Push the project to GitHub (see above).
2. On render.com: **New > PostgreSQL**, plan Free. Copy its **Internal Database URL**.
3. **New > Web Service**, pick your `smartops` repo, and set:
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn "app:create_app()"`
   - Plan: Free
4. Under **Environment**, add: `SECRET_KEY` (long random string), `SMARTOPS_ENV=production`,
   `DATABASE_URL` (the Internal Database URL), `PYTHON_VERSION=3.12.3`, and optionally `ANTHROPIC_API_KEY`.
5. Deploy. Your link will look like `https://smartops-xxxx.onrender.com`.

Free-plan notes: the app goes to sleep after 15 minutes idle and takes about a minute to wake,
so open the link a few minutes before any demo. Free Postgres databases expire after 30 days.
Do not rely on SQLite on Render: its files are wiped on every restart.

## Before real customers use it

- Move from SQLite to PostgreSQL (set `DATABASE_URL`). SQLite is fine for one
  user, not for many at once.
- Set `SMARTOPS_ENV=production` and a real `SECRET_KEY`; serve with
  `gunicorn "app:create_app()"` on Render or Railway (HTTPS comes with them).
- Add a login attempt limit and a data retention policy.
- Get the NDPR points in the project report reviewed by a data protection
  professional.

## Where it goes next (from the roadmap)

V2: email/SMS reminders and per-business thresholds. V3: multiple businesses
and payments. V4: automated outreach. V5: WhatsApp and Paystack.
