# Deploying Rental Manager

You need three free accounts: GitHub (code), Render (API and daily job) and Vercel (website). Your database stays on Neon.

## 1. Put the code on GitHub
Create a new repository, upload the project files (not `.env`, `.venv` or `node_modules`) and push.

## 2. Render: API and daily job
1. In Render choose **New > Blueprint** and select the repository. It reads `render.yaml`.
2. Fill the values marked as "sync: false":
   - `DATABASE_URL`: your Neon **pooled** string, written as `postgresql+psycopg://...?sslmode=require`.
   - `JOB_TOKEN`: a long random value. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Use the **same** value for the web service and the cron job.
   - `CORS_ORIGINS` and `FRONTEND_URL`: fill in after step 3 (your Vercel address).
   - `API_URL` (cron job): your web service address, e.g. `https://rental-manager-api.onrender.com`.
   - `SMTP_*` and `MAIL_FROM`: optional. Without them, emails are written to the logs instead of sent.
3. Deploy. The build runs the database migrations automatically. Check `https://YOUR-API/api/health` shows `{"status":"ok"}`.

Render's free web service sleeps when idle, so the first request after a pause is slow. The daily job wakes it once a day.

## 3. Vercel: website
1. In Vercel choose **Add New > Project**, select the repository and set **Root Directory** to `frontend`.
2. Add the environment variable `VITE_API_URL` with your Render address (no trailing slash).
3. Deploy. Copy the address Vercel gives you (e.g. `https://rental-manager.vercel.app`).
4. Go back to Render and set `CORS_ORIGINS` and `FRONTEND_URL` to that address. The API restarts automatically.

## 4. First use
- Open the Vercel address and register your owner account.
- Create an admin account from your computer if you need one (`flask create-admin` against the production database, with `DATABASE_URL` set to the Neon string).
- Test the daily job once: `curl -X POST -H "X-Job-Token: YOUR_TOKEN" https://YOUR-API/api/jobs/daily`.

## Keeping it safe
- Never commit `.env` files. Rotate a secret if it is ever pasted in chat, an issue or a screenshot.
- Keep the Neon database on a paid plan or enable its backups before you rely on it for real rent.
- Use HTTPS only (Render and Vercel do this by default).
