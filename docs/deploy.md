# Deploy to Render + Neon

Back to [README](../README.md) · Design: [design.md](design.md)

The app runs as a free **Render** web service with a free **Neon** PostgreSQL database. The service is configured by hand in the Render dashboard (no Blueprint). The Neon connection string lives only in Render: never put it in the repository, `.env.example`, chat or tickets.

## Current setup

| | Value |
|---|---|
| Neon project | `project-web`, Postgres 17, AWS Europe Central 1 (Frankfurt), branch `production`, database `neondb`, direct connection (no pooling) |
| Public URL | <https://project-web-ansc.onrender.com> · health check: <https://project-web-ansc.onrender.com/api/health> |
| Render service | `project-web`, Web Service, Python 3, Frankfurt, Free |
| Branch deployed | `main`, auto-deploy on every merge (temporarily `feat/auth-pages` until the auth PRs are merged) |

## What the start command does

```sh
alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips "*"
```

1. `alembic upgrade head` brings the Neon schema up to date. If a migration fails, the new version does not start and Render keeps the previous one running.
2. `uvicorn` listens on the port Render gives in `$PORT`. `--proxy-headers` makes it trust Render's `X-Forwarded-*` headers, because Render terminates HTTPS in front of the app.

## Set it up from scratch

### 1. Neon

1. Sign in at <https://console.neon.tech> with GitHub (no card needed).
2. **New project**: name `project-web`, Postgres **17**, region **AWS Europe Central 1 (Frankfurt)**. Neon creates a branch called `production` and a database called `neondb`.
3. On the project dashboard click **Connect**: branch `production`, database `neondb`, the default role, connection pooling **off** (the host must not contain `-pooler`). Copy the `postgresql://…?sslmode=require` string and keep it only in the clipboard.

### 2. Render

1. Sign in at <https://dashboard.render.com> with GitHub and give Render access to the `Project-Web` repository.
2. **+ New → Web Service**, pick the repository and fill in:

   | Field | Value |
   |---|---|
   | Name | `project-web` |
   | Language | `Python 3` |
   | Branch | `main` |
   | Region | `Frankfurt (EU Central)` |
   | Root Directory | *(empty)* |
   | Build Command | `pip install -r requirements.txt` |
   | Start Command | `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips "*"` |
   | Instance Type | `Free` |
   | Health Check Path (Advanced) | `/api/health` |

3. **Environment Variables**:

   | Name | Value |
   |---|---|
   | `DATABASE_URL` | the Neon connection string |
   | `SESSION_SECRET` | **Generate**, or the output of `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` |
   | `ENV` | `production` (the session cookie gets the `Secure` flag) |
   | `PYTHON_VERSION` | `3.13.5` |

   The app accepts Neon's `postgresql://` URL as is; `app/db.py` switches it to the psycopg 3 driver.

4. **Deploy Web Service**. The logs should show `Running upgrade -> 37448afc5c3b, create users table`, then `Uvicorn running on http://0.0.0.0:10000`, and the status turns **Live**.

### 3. Check

Use the URL shown under the service name in Render:

```sh
curl -i https://<service-url>/api/health
```

It returns HTTP 200 with `{"status":"ok"}` over HTTPS. Then open `/register` in the browser, create an account, and check that you land on the protected page. In Neon, **Tables → users** shows the new row.

## Troubleshooting

| In the Render logs | Cause |
|---|---|
| `alembic: command not found` | The deployed branch does not have the database code yet (for example an old `main`). Check **Settings → Build & Deploy → Branch**. |
| `DATABASE_URL is required but not set` | Add it in **Environment**. |
| `connection refused` or an SSL error | Wrong URL, or `?sslmode=require` is missing. |

## Good to know

- **Free plan sleeps** after 15 minutes without traffic; the first request then takes about a minute. Before a demo, open `/api/health` to wake it. An uptime monitor can check `/api/health` with `GET` or `HEAD`.
- **Security headers** (`app/security.py`): every response sends `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options` and a `Content-Security-Policy` (only anti-framing on `/docs`); `Strict-Transport-Security` is sent only with `ENV=production`.
- **Changing `SESSION_SECRET`** logs everyone out (all session cookies become invalid).
- **Neon free plan** suspends the database when idle; the first query after that takes a moment longer. `pool_pre_ping` in `app/db.py` replaces connections the database has closed.
- **Running a migration by hand** against Neon from a laptop: `DATABASE_URL='<neon url>' alembic upgrade head`. Do not save the URL in files that could be shared.
