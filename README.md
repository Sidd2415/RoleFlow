# RoleFlow

RoleFlow is a job-search workspace that helps candidates tailor application materials to a role, review an ATS-style self-check, and keep their job applications organized.

## Features

- **Authentication:** Email and password, Google OAuth, or a six-digit email OTP. In local development, Google sign-in has a development fallback when OAuth credentials are not configured. OTPs can be shown as a local development hint when SMTP is not configured.
- **Master profile:** Save a headline, target roles, skills, resume text, projects, and work experience. The profile is used as the source for role-specific content.
- **Job analysis:** Submit a job description to get a match score, fit summary, missing keywords, tailored resume bullets, a tailored resume, and cold email and LinkedIn outreach drafts.
- **ATS self-check:** Review an estimated resume score, matched keywords, and audit notes. If the first score is below 80, the backend asks Gemini for a refinement pass.
- **PDF export:** Download a single-column, ATS-oriented PDF resume for a saved application.
- **Application tracker:** Save analyses and update their status (`Drafted`, `Applied`, `Interviewing`, or `Offer`), inspect results, or delete entries.
- **Account settings:** Switch between light and dark themes, review account information, and access profile and tracker shortcuts.

AI-generated scores and ATS checks are estimates, not guarantees of interview selection or compatibility with every applicant tracking system. Without `GEMINI_API_KEY`, the backend returns a mock analysis for development rather than calling Gemini.

## Tech stack

- **Frontend:** React, Vite, Tailwind CSS, and Lucide icons
- **Backend:** Python, FastAPI, Pydantic, and SQLModel
- **Database:** SQLite locally by default; PostgreSQL can be configured for deployment
- **AI:** Google Gemini through the `google-genai` SDK
- **Authentication:** JWT sessions, bcrypt password hashing, Google OAuth 2.0, and email OTP
- **PDF:** `fpdf2`

## Run locally

You need Python, Node.js, and npm installed. From the repository root, copy the example backend environment file:

```powershell
Copy-Item backend\.env.example backend\.env
```

The backend runs on `http://127.0.0.1:8000`; the Vite frontend runs on `http://127.0.0.1:5173` and proxies `/api` requests to the backend.

### Backend

In a terminal:

```powershell
cd backend
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

FastAPI's interactive API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). The health endpoint is [http://127.0.0.1:8000/](http://127.0.0.1:8000/).

### Frontend

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```

Then open [http://127.0.0.1:5173](http://127.0.0.1:5173).

For macOS/Linux, activate the backend environment with `source venv/bin/activate` instead of the PowerShell activation command.

## Configuration

Edit `backend/.env`. The example file documents the variables and safe local defaults.

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | Google AI Studio API key. Leave blank for mock development analysis. |
| `DATABASE_URL` | Optional SQLAlchemy database URL. Leave blank to use `backend/roleflow.db` locally. |
| `AUTH_SECRET_KEY` | Stable secret used to sign JWTs and OTP/OAuth state. Set a strong random value, especially for deployments. If omitted, the backend logs a warning and uses a per-process fallback; sessions may not survive process restarts. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT lifetime in minutes; defaults to `10080` (7 days). |
| `ENVIRONMENT` | Environment mode, typically `development` locally and `production` when deployed. |
| `FRONTEND_URL` | Optional frontend origin used for OAuth callback redirects; defaults to `http://localhost:5173` locally. |
| `CORS_ORIGINS` | Optional comma-separated list of additional allowed frontend origins. |
| `GOOGLE_CLIENT_ID` | Google OAuth web client ID. |
| `GOOGLE_CLIENT_SECRET` | Google OAuth web client secret. |
| `GOOGLE_REDIRECT_URI` | Optional exact Google callback URL. Locally, use `http://127.0.0.1:8000/api/auth/google/callback`. |
| `SMTP_HOST` | SMTP server hostname for real OTP email delivery. |
| `SMTP_PORT` | SMTP port; the example uses `587` with STARTTLS. |
| `SMTP_USER` | SMTP login username. |
| `SMTP_PASSWORD` | SMTP login password or provider app password. |
| `SMTP_FROM_EMAIL` | Sender address for OTP emails; can be the same as `SMTP_USER`. |

### Optional integrations

- **Gemini:** Set `GEMINI_API_KEY` to enable real job analysis and resume/outreach generation.
- **Google sign-in:** Create a Google OAuth 2.0 web client and add the callback URL to its authorized redirect URIs. For local development, the callback is `http://127.0.0.1:8000/api/auth/google/callback`. Set both `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
- **Email OTP:** Set the SMTP variables to send real verification codes. Without SMTP, local development logs the code and returns a development hint; production requests fail with a configuration error rather than sending a fake email.

## API overview

All application/profile routes require a bearer access token unless stated otherwise.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Backend health check |
| `GET` | `/api/auth/config` | Report enabled auth providers |
| `POST` | `/api/auth/register` | Register with email and password |
| `POST` | `/api/auth/login` | Sign in with email and password |
| `POST` | `/api/auth/otp/request` | Request an email OTP |
| `POST` | `/api/auth/otp/verify` | Verify an OTP and sign in |
| `GET` | `/api/auth/google/login` | Start Google OAuth |
| `GET` | `/api/auth/google/callback` | Handle Google's OAuth response |
| `POST` | `/api/auth/google/dev` | Local-only Google sign-in fallback |
| `GET` | `/api/auth/me` | Get the signed-in user |
| `GET`, `PUT` | `/api/profile` | Read or save the signed-in user's profile |
| `POST` | `/api/analyze` | Analyze a job and save the generated application |
| `GET` | `/api/applications` | List the signed-in user's applications |
| `PATCH` | `/api/applications/{app_id}/status` | Update an application status |
| `GET` | `/api/applications/{app_id}/resume-pdf` | Download a tailored PDF resume |
| `DELETE` | `/api/applications/{app_id}` | Delete an application |

## Data and deployment

Locally, the backend creates and uses `backend/roleflow.db` when `DATABASE_URL` is blank. For Vercel or another serverless deployment, configure `DATABASE_URL` to a hosted PostgreSQL database: local SQLite files are ephemeral in serverless environments.

The root `vercel.json` configures the frontend and backend as separate Vercel services and rewrites `/api/*` requests to FastAPI. OAuth callback and frontend URLs can be supplied explicitly with `GOOGLE_REDIRECT_URI` and `FRONTEND_URL`; otherwise the backend resolves the deployed origin from the request and Vercel environment.

Never commit `.env` files, API keys, OAuth secrets, SMTP credentials, or database credentials.

## Build and checks

From `frontend/`:

```powershell
npm run lint
npm run build
```

`backend/test_e2e.py` is a manual end-to-end QA script. Run it from `backend/` against a running local backend; its AI analysis checks expect a working `GEMINI_API_KEY`.

## Repository layout

```text
backend/
  ai_service.py       Gemini analysis, ATS scoring, and development fallback
  auth_service.py     Passwords, JWTs, OTP email, and Google OAuth
  database.py         SQLite/PostgreSQL engine and session setup
  main.py             FastAPI application and API routes
  models.py           Database models and API schemas
  pdf_service.py      ATS-oriented PDF resume generation
  test_e2e.py         Manual end-to-end QA script
frontend/
  src/
    components/       Login, onboarding, profile, autopilot, and tracker UI
    api.js            Frontend API client and token storage
    App.jsx           App state, navigation, and main workspace
vercel.json           Vercel frontend/backend services and API rewrites
```
