# Property Rental & Tenant Management System

React (Vite + Tailwind) frontend, Flask backend, Neon PostgreSQL database.

**Status: all 5 phases complete.** Accounts, properties, tenants, agreements, rent, payments, receipts, repairs,
the security deposit, the owner dashboard, reports, notifications and deployment. See `DEPLOY.md` to publish it.

## What works now
- Owner sign-up, login, logout, change password, forgot/reset password, profile
- Roles (owner, tenant, admin) enforced on the server; an admin can activate or deactivate accounts
- Properties and units: add, edit, search, filter, archive, restore
- Every owner sees only their own data (other owners' records return 404)
- Tenants: add, edit, search, archive; one-time invite links so a tenant can create their own account
- Move-in: assign a tenant to an available unit (creates the tenancy, the agreement and the deposit record
  together; a unit can never be double-booked) and move-out (frees the unit, closes the agreement)
- Agreements: term, rent, due day, notice period, late-fee rules; renewal with the agreed yearly increase,
  history of earlier agreements, and an "expiring soon" list
- Tenant view: a tenant sees only their own tenancy and agreement
- Rent: monthly rent charges created automatically (idempotent), pro-rated first and last months, a chosen
  rent start date so existing tenants are not back-billed
- Payments: record cash, UPI, bank or cheque; partial payments; oldest-first allocation; advance credit;
  receipts with numbers; void with a reason (nothing is ever deleted)
- Overdue list with days overdue; late fees after the grace period, applied once per month
- Extra charges (utility, other) and waivers by voiding
- Move-out charges the last month by days and cancels later months
- Payments CSV export (protected against spreadsheet formula injection)
- Tenant sees their dues, payment history and receipts (read-only)
- Scheduled rent job: `POST /api/jobs/generate-rent` with the `X-Job-Token` header (set `JOB_TOKEN` in the environment)
- Vendors: add, edit, archive. A vendor is required before work starts
- Repairs: owner logs a repair, assigns a vendor, moves it through Open, Assigned, In progress, Resolved and Closed.
  Every change is recorded with its author. A closed repair can be reopened with a reason
- Tenant reports a problem for their home, follows progress, and confirms it is fixed or reports it still broken
  (within 14 days of resolution)
- Repair costs are recorded once and added to expenses; changing the cost updates the same expense
- Security deposit ledger: top-ups, proposed deductions (only after move-out), tenant disputes, apply or reject,
  refunds that cannot exceed the amount held or be paid while a deduction is still open
- Unpaid rent can be deducted from the deposit; this is recorded as a payment, so rent and deposit always agree
- Tenant sees their deposit and can dispute a proposed deduction
- Owner dashboard: occupancy, expected and collected rent, overdue, agreements ending in 60 days, open repairs,
  six-month chart, per-property table
- Reports: income by property for any month range (CSV), who owes rent (CSV), expenses (add, list, filter)
- Activity log: every change made from your account, read-only
- Notifications: in-app alerts for owners and tenants, plus email when an address and SMTP are set
- Daily job (`POST /api/jobs/daily`, `X-Job-Token`): creates due rent, reminds tenants 3 days before a due date,
  flags overdue rent (days 1, 7, 14, 30) and warns owners of agreements ending (60, 30, 7 days). Safe to run twice a day
- All 17 database tables are already created, with the constraints later phases need
  (one active tenancy per unit, one rent charge per month, positive money amounts)

## Try it with demo data
To see every feature without typing everything in, fill an owner account with example data (backend must be running):
```powershell
cd backend
python scripts\seed_demo.py --email you@example.com
```
It asks for your password (hidden, not saved), then adds properties of every type, tenants in different situations
(overdue, part-paid, advance credit, mid-month move-in, moved out, expiring agreement), payments by every method,
extra charges, a late fee, a voided payment, repairs in every status, vendors, expenses, a renewal, deposit
settlements and an invite link. Every record goes through the app's own validation. Running it again adds nothing.
All demo names start with "Demo".

## Design
The screens were checked in a real browser at desktop, laptop (1366 px) and phone (390 px) widths. Wide lists become cards on phones and tablets.
The interface uses a green-and-amber palette with rounded surfaces and soft shadows. Illustrations are built into the app (`frontend/src/art/illustrations.jsx`), so the site loads with no external images. Icons come from `lucide-react`. To use real property photos, add them to a folder and point `PROPERTY_ART` at them.

## Run it locally

### 1. Database (Neon)
1. In the Neon console, create a project and copy the **pooled** connection string.
2. Change the prefix to `postgresql+psycopg://` and keep `?sslmode=require` at the end.

### Updating to a newer phase
After replacing the project files, run `python -m flask --app wsgi db upgrade` again from `backend` to apply
any new database changes, then restart both servers.

### 2. Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
```
Edit `.env`: paste your Neon string into `DATABASE_URL` and generate the two secret keys with:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```
Then create the tables and start the server:
```bash
set FLASK_APP=wsgi.py           # macOS/Linux: export FLASK_APP=wsgi.py
flask db upgrade
flask run --port 5000
```
Create an admin (optional): `flask create-admin`

### 3. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. The dev server forwards `/api` calls to Flask on port 5000.

### 4. Tests
Tests need a **separate, empty** PostgreSQL database. They drop and recreate its tables, so never point
them at a database with real data. Set `TEST_DATABASE_URL` (for example a second Neon branch or a local
PostgreSQL), then:
```bash
cd backend
python -m pytest -q
```
124 tests cover authentication, roles, validation, owner data isolation, move-in/out rules, renewals, invites, rent,
payments, late fees, voids, repairs, deposits, dashboard, reports, notifications and database constraints.

## Notes
- **Neon free tier sleeps** when idle, so the first request can take a few seconds. `GET /api/health` wakes it.
- **Password-reset emails** are printed in the Flask console until you set the `SMTP_*` variables in `.env`.
- **Sessions:** access tokens last 30 minutes, refresh tokens 7 days. Tokens are kept in browser
  localStorage. For a hardened production setup, move them to httpOnly cookies with CSRF protection.
- Never commit `.env`. Rotate the Neon password if it is ever pasted somewhere public.

## Deployment (later)
Frontend on Vercel or Netlify (set `VITE_API_URL` to the backend URL), backend on Render
(`gunicorn wsgi:app`). Set `FLASK_ENV=production` and `CORS_ORIGINS` to the frontend URL.
