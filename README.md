<div align="center">

<img src="static/images/logo2.jpg" alt="Cogni. Ai Workforce logo" width="120" />

# Cogni. Ai Workforce

**AI Workforce Network — Discover. Connect. Contribute.**

A full-stack web platform where contributors enroll, find open AI-data projects, apply with their work, and share feedback — while admins manage everything from a secure dashboard backed by **Google Sheets** and **Google Drive**.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white)
![Google Sheets](https://img.shields.io/badge/Database-Google%20Sheets-34A853?logo=googlesheets&logoColor=white)
![Google Drive](https://img.shields.io/badge/Storage-Google%20Drive-4285F4?logo=googledrive&logoColor=white)
![Render](https://img.shields.io/badge/Deploy-Render-46E3B7?logo=render&logoColor=black)

**[Live site](https://YOUR-APP.onrender.com)** · **[Features](#-features)** · **[Quick start](#-quick-start)** · **[Deploy](#-deploy-on-render-free-plan)** · **[API](#-api-reference)**

<img src="docs/screenshots/home-dark.jpg" alt="Home page, dark mode" width="900" />

</div>

---

## 📸 Screenshots

| Projects with full requirements (dark) | Projects (light mode) |
|:---:|:---:|
| <img src="docs/screenshots/projects-dark.jpg" width="440" /> | <img src="docs/screenshots/projects-light.jpg" width="440" /> |

| Enrollment form with language picker | Admin: edit a project |
|:---:|:---:|
| <img src="docs/screenshots/enroll-form.jpg" width="440" /> | <img src="docs/screenshots/admin-edit.jpg" width="440" /> |

<details>
<summary><b>Mobile layout</b> (Projects → Apply &amp; Submission form → Feedback)</summary>
<br />
<img src="docs/screenshots/mobile.jpg" alt="Mobile layout" width="300" />
</details>

## ✨ Features

### For visitors and contributors
- **Live project board** — every project shows its ID, role, payout, **deadline** (with “days left”), a short description and an expandable **View Full Requirements** panel. Search and filter by All / Open / Closed.
- **Workforce enrollment** — name, email, phone, optional roles, a searchable **multi-select dropdown of 26 languages** (English + 25 Indian languages), and resume upload (PDF/DOC/DOCX) or a Drive link. An automatic welcome email is sent.
- **Job Apply & Submission form** — apply to an **open** project by uploading a file or pasting a Drive/Doc link, plus optional portfolio and note. A tracking ID is emailed. Closed projects are rejected on the server, not just hidden in the UI.
- **Community feedback** — 1–5 star reviews appear on the home page instantly.
- **Dark / light theme** switch (remembered in the browser), smooth animations (respects *reduced motion*), and a fully **responsive** layout. On phones the order is *Projects → Apply & Submission → Feedback*.

### For admins
- **Secure admin portal** — hashed password, HttpOnly session cookie, 8-hour sessions and login rate limiting (5 attempts / 15 min).
- **Project management** — **add, edit, delete** and **open/close** projects (title, role, payout, deadline, description, full requirements).
- **Enrollments, submissions and feedback** tables, with one-click **email reply** to contributors and feedback moderation.
- **1-Month Audit** — generates a CSV report (KPIs, role/language distribution, audit trail), saves it to Google Drive and emails it to you. A scheduled run happens automatically on the 1st of every month.
- **Audit trail** of admin and system actions.

### Under the hood
- **Google Sheets as the database** (tabs are created automatically) and **Google Drive** for uploaded files — with a **local JSON fallback** for development.
- Email through **SMTP** *or* the **Gmail API** (HTTPS) — the latter works on Render’s free plan, which blocks SMTP ports.
- Safe by default: HTML-escaped emails, formula-injection-proof sheet writes, upload type/size limits, header-injection cleaning, constant-time secret comparison.

## 🧱 Tech stack

| Layer | Tools |
|---|---|
| Backend | Python 3.12, Flask, Gunicorn |
| Frontend | HTML, CSS (custom design system), vanilla JavaScript, Font Awesome, Inter font |
| Data | Google Sheets (`gspread`), Google Drive API |
| Email | SMTP or Gmail API (`google-api-python-client`) |
| Hosting | Render (web service), GitHub Actions (monthly audit) |

## 🗺️ Architecture

```mermaid
flowchart LR
    V[Visitor / Contributor] -->|HTML · JS · JSON| F[Flask app on Render]
    A[Admin] -->|session cookie| F
    F -->|gspread| S[(Google Sheets<br/>Projects · Enrollments · Job_Submissions<br/>Feedbacks · Audit_Logs)]
    F -->|Drive API · OAuth| D[(Google Drive<br/>Resumes · Submissions · Audits)]
    F -->|Gmail API or SMTP| M[Applicant & admin emails]
    G[GitHub Actions<br/>1st of every month] -->|POST /api/cron/monthly-audit| F
```

## 📁 Project structure

```
cogniai/
├── app.py                  # Flask app: pages, public API, admin API, cron endpoint
├── google_services.py      # Google Sheets + Drive layer (with local JSON fallback)
├── email_audit.py          # Email sending (SMTP / Gmail API) + monthly audit report
├── requirements.txt
├── render.yaml             # Render Blueprint (free web service)
├── .github/workflows/monthly-audit.yml
├── templates/index.html
├── static/{css/style.css, js/app.js, images/}
```



Without Google credentials, data is stored in `local_fallback_db.json` and emails are printed to the terminal — perfect for development.

## ⚙️ Configuration

Copy `.env.example` to `.env` (local) or add the same names under **Environment** in Render. **Never commit `.env` or any key file.**

| Variable | Required | Purpose |
|---|:---:|---|
| `SECRET_KEY` | ✅ | Signs session cookies (use the same value on every instance) |
| `ADMIN_EMAIL` | ✅ | Admin login email |
| `ADMIN_PASSWORD` / `ADMIN_PASSWORD_HASH` | ✅ | Admin password (plain for local use, **hash for production**) |
| `PRODUCTION` | prod | `true` enables Secure cookies and disables debug |
| `ADMIN_NOTIFY_EMAIL` | – | Receives enrollment / submission / feedback / audit emails; shown in the footer |
| `CRON_SECRET` | prod | Protects `/api/cron/monthly-audit` |
| `GOOGLE_SHEET_ID` | cloud | Spreadsheet ID (the part of the URL between `/d/` and `/edit`) |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | cloud | Service-account key as **one line** of JSON |
| `DRIVE_RESUMES_FOLDER_ID`, `DRIVE_SUBMISSIONS_FOLDER_ID`, `DRIVE_AUDITS_FOLDER_ID` | cloud | Drive folder IDs |
| `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REFRESH_TOKEN` | cloud | Upload to Drive (and send via Gmail API) as a real user |
| `EMAIL_PROVIDER` | – | `smtp` (default) or `gmail_api` |
| `GMAIL_SENDER` | gmail_api | Gmail address that authorised the token |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` | smtp | SMTP settings (Gmail needs an *App Password*) |
| `REPLY_TO` | – | Reply-To address for outgoing mail |

Generate a production password hash:

```bash
python -c "from werkzeug.security import generate_password_hash as g; print(g('your-password'))"
```

<details>
<summary><b>☁️ Google setup, step by step</b></summary>

1. **Google Cloud project** → enable **Google Sheets API**, **Google Drive API** and **Gmail API**.
2. **Service account** (IAM & Admin → Service Accounts) → create a JSON key. Make it one line:
   `python -c "import json;print(json.dumps(json.load(open('key.json'))))"` → `GOOGLE_SERVICE_ACCOUNT_JSON`.
3. **Google Sheet** → create a blank sheet, **share it (Editor) with the service-account email**, copy its ID → `GOOGLE_SHEET_ID`. The tabs are created automatically.
4. **Drive folders** → create *Resumes*, *Job_Submissions* and *Monthly_Audit_Reports*; copy each folder ID.
5. **OAuth client** (Google Auth Platform → *Personal* mode is simplest) → create a **Desktop app** client, save it as `client_secret.json`, then:
   ```bash
   pip install google-auth-oauthlib
   python get_drive_token.py client_secret.json
   ```
   Paste the three printed `GOOGLE_OAUTH_*` lines into `.env`.
6. **Email** → either SMTP (Gmail address + App Password) or `EMAIL_PROVIDER=gmail_api` with `GMAIL_SENDER`.
7. **Verify**
   ```bash
   python check_google.py                       # Sheets, Drive folders, test upload
   python test_email.py another@gmail.com       # then Gmail ⋮ → Show original → DKIM: PASS
   ```
</details>


## 🔌 API reference

| Method | Endpoint | Auth | Description |
|---|---|:---:|---|
| `GET` | `/` · `/healthz` | – | Website · health check |
| `GET` | `/api/public/overview` | – | Projects, approved feedback and stats |
| `POST` | `/api/enroll` | – | Enroll (multipart: fields + optional `resume_file`) |
| `POST` | `/api/submit-job` | – | Apply / submit work to an **open** project |
| `POST` | `/api/feedback` | – | Post feedback (JSON) |
| `POST` | `/api/admin/login` · `/logout` | – / ✅ | Admin session |
| `GET` | `/api/admin/session` · `/dashboard` | ✅ | Session check · all admin data |
| `POST` | `/api/admin/projects` | ✅ | Create a project |
| `PATCH` | `/api/admin/projects/<id>` | ✅ | **Edit** project fields |
| `PATCH` | `/api/admin/projects/<id>/toggle` | ✅ | Set `OPEN` / `CLOSED` |
| `DELETE` | `/api/admin/projects/<id>` | ✅ | **Delete** a project |
| `DELETE` | `/api/admin/feedback/<id>` | ✅ | Remove a feedback entry |
| `POST` | `/api/admin/reply-email` | ✅ | Email a contributor |
| `POST` | `/api/admin/audit-report` | ✅ | Generate and email the audit now |
| `POST` | `/api/cron/monthly-audit` | `X-Cron-Secret` | Scheduled audit trigger |

## 🔒 Security notes

- Passwords are verified against a salted hash; production should use `ADMIN_PASSWORD_HASH`.
- Session cookies are `HttpOnly`, `SameSite=Lax` and `Secure` in production.
- All user text placed in emails is HTML-escaped; Sheet writes use `RAW` mode so input such as `=IMPORTXML(...)` stays plain text.
- Uploads are limited to PDF/DOC/DOCX and 12 MB in total.
- Keep `.env`, `client_secret.json` and service-account keys out of Git. If a secret is ever exposed, revoke and recreate it.


## 🧭 Roadmap ideas

Applicant status updates with automatic emails · CSV export from the dashboard · CAPTCHA on public forms · multi-admin accounts · project categories and pagination.

## 📄 License

© 2026 Cogni. Ai Workforce. All rights reserved. 
