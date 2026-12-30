"""Cogni. Ai Workforce - Flask backend (routes match static/js/app.js)."""
import html
import mimetypes
import os
import re
import secrets
import time
import uuid
from datetime import timedelta
from functools import wraps

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, jsonify, render_template, request, session  # noqa: E402
from werkzeug.exceptions import RequestEntityTooLarge  # noqa: E402
from werkzeug.security import check_password_hash, generate_password_hash  # noqa: E402
from werkzeug.utils import secure_filename  # noqa: E402

import email_audit  # noqa: E402
from google_services import GoogleWorkspaceDB, now_ist  # noqa: E402

IS_PROD = os.getenv("PRODUCTION", "").lower() == "true"
SECRET_KEY = os.getenv("SECRET_KEY", "").strip()
if not SECRET_KEY:
    SECRET_KEY = secrets.token_hex(32)
    print("[WARN] SECRET_KEY not set: random key in use (admin sessions reset on restart "
          "and will NOT work across gunicorn workers). Set SECRET_KEY.")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=IS_PROD,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=12 * 1024 * 1024,
)

ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
_pw_hash = os.getenv("ADMIN_PASSWORD_HASH", "").strip()
if not _pw_hash and os.getenv("ADMIN_PASSWORD"):
    _pw_hash = generate_password_hash(os.getenv("ADMIN_PASSWORD"))
CRON_SECRET = os.getenv("CRON_SECRET", "").strip()

db = GoogleWorkspaceDB()
for _w in email_audit.config_warnings():
    print(f"[WARN] {_w}")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
UPI_RE = re.compile(r"^[A-Za-z0-9.\-_]{2,256}@[A-Za-z][A-Za-z0-9]{1,63}$")  # e.g. name@okhdfcbank
PHONE_RE = re.compile(r"^\+?[0-9\s\-()]{7,20}$")
ALLOWED_EXT = {".pdf", ".doc", ".docx"}
STATUSES = ("OPEN", "UPCOMING", "CLOSED")


# ---------------- helpers ----------------
def clean(value, limit=200) -> str:
    """Single-line, trimmed, length-limited (also blocks email header injection)."""
    return re.sub(r"[\r\n\t]+", " ", str(value or "")).strip()[:limit]


def clean_text(value, limit=1500) -> str:
    return str(value or "").replace("\r", "").strip()[:limit]


def valid_url(u: str) -> bool:
    return not u or bool(re.match(r"^https?://\S+$", u))


def client_ip() -> str:
    return request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or request.remote_addr or "?"


_attempts: dict = {}


def too_many_attempts(ip: str) -> bool:
    now = time.time()
    _attempts[ip] = [t for t in _attempts.get(ip, []) if now - t < 900]
    return len(_attempts[ip]) >= 5


def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **k):
        if not session.get("admin"):
            return jsonify(error="Unauthorized"), 401
        return fn(*a, **k)
    return wrapper


def save_upload(f, prefix: str, folder_key: str):
    """Returns (url, error). error is None, a user message, or 'UPLOAD_FAILED'. Never raises."""
    if not f or not f.filename:
        return "", None
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in ALLOWED_EXT:
        return "", "Only PDF, DOC or DOCX files are allowed."
    data = f.read()
    if not data:
        return "", None
    name = f"{prefix}_{int(time.time())}_{secure_filename(f.filename) or 'file' + ext}"
    try:
        mime = f.mimetype or mimetypes.guess_type(name)[0] or "application/octet-stream"
        return db.upload_file_to_drive(data, name, mime, folder_key), None
    except Exception as exc:  # Drive quota/permission problems must not lose the submission
        print(f"[UPLOAD-ERROR] {exc}")
        return "", "UPLOAD_FAILED"


def next_project_id() -> str:
    nums = []
    for p in db.get_records("Projects"):
        m = re.match(r"PRJ-(\d+)$", str(p.get("id", "")))
        if m:
            nums.append(int(m.group(1)))
    return f"PRJ-{(max(nums) + 1) if nums else 101}"


# Sheets API allows ~60 reads/min; cache the public page data briefly
_cache = {"t": 0.0, "data": None}


def invalidate_cache():
    _cache["t"] = 0.0


def is_approved(f) -> bool:
    return str(f.get("approved", "")).strip().upper() == "TRUE"


# ---------------- pages ----------------
@app.route("/")
def index():
    return render_template("index.html", contact_email=os.getenv("ADMIN_NOTIFY_EMAIL", "").strip())


@app.route("/healthz")
def healthz():
    return "ok"


# ---------------- public API ----------------
@app.get("/api/public/overview")
def overview():
    if _cache["data"] and time.time() - _cache["t"] < 15:
        return jsonify(_cache["data"])
    projects = db.get_records("Projects")
    feedbacks = [f for f in db.get_records("Feedbacks") if is_approved(f)]
    members = len(db.get_records("Enrollments"))
    ratings = [float(f.get("rating") or 0) for f in feedbacks if f.get("rating") not in ("", None)]
    avg = round(sum(ratings) / len(ratings), 1) if ratings else 5.0
    data = {
        "projects": list(reversed(projects)),
        "feedbacks": list(reversed(feedbacks))[:30],
        "stats": {
            "open_projects": sum(1 for p in projects if str(p.get("status", "")).upper() == "OPEN"),
            "upcoming_projects": sum(1 for p in projects if str(p.get("status", "")).upper() == "UPCOMING"),
            "closed_projects": sum(1 for p in projects if str(p.get("status", "")).upper() == "CLOSED"),
            "community_reviews": len(feedbacks),
            "workforce_members": members,
            "avg_rating": avg,
        },
    }
    _cache.update(t=time.time(), data=data)
    return jsonify(data)


@app.post("/api/enroll")
def enroll():
    f = request.form
    name, email, phone = clean(f.get("full_name"), 100), clean(f.get("email"), 120).lower(), clean(f.get("phone"), 25)
    roles = [clean(r, 40) for r in f.getlist("roles") if r.strip()]
    langs = [clean(l, 30) for l in f.getlist("languages") if l.strip()]
    other = clean(f.get("other_role_details"), 150)
    drive_link = clean(f.get("resume_drive_link"), 500)

    if not name or not EMAIL_RE.match(email):
        return jsonify(error="Please enter a valid name and email."), 400
    if not PHONE_RE.match(phone):
        return jsonify(error="Please enter a valid phone number."), 400
    if not langs:
        return jsonify(error="Select at least one language."), 400
    if "Others" in roles and not other:
        return jsonify(error="Please specify your 'Others' role."), 400
    if not valid_url(drive_link):
        return jsonify(error="Resume link must start with http:// or https://"), 400

    enroll_id = f"ENR-{uuid.uuid4().hex[:8].upper()}"
    url, err = save_upload(request.files.get("resume_file"), enroll_id, "DRIVE_RESUMES_FOLDER_ID")
    if err and err != "UPLOAD_FAILED":
        return jsonify(error=err), 400

    record = {
        "enroll_id": enroll_id, "timestamp_ist": now_ist(), "full_name": name, "email": email,
        "phone": phone, "roles": ", ".join(roles), "other_role_details": other,
        "languages": ", ".join(langs), "resume_file_url": url, "resume_drive_link": drive_link,
        "status": "NEW",
    }
    db.append_record("Enrollments", record)
    db.log_audit("PUBLIC", "ENROLLMENT", f"{enroll_id} {name}")
    email_audit.notify_enrollment(record)
    invalidate_cache()
    msg = f"Enrollment received! ID {enroll_id}. A confirmation email is on its way."
    if err == "UPLOAD_FAILED":
        msg += " (Resume upload failed - please share a Drive link or email it to us.)"
    return jsonify(message=msg, enroll_id=enroll_id)


@app.post("/api/submit-job")
def submit_job():
    f = request.form
    pid = clean(f.get("project_id"), 30)
    name, email = clean(f.get("applicant_name"), 100), clean(f.get("applicant_email"), 120).lower()
    doc_link, portfolio = clean(f.get("submission_doc_link"), 500), clean(f.get("portfolio_link"), 500)
    note = clean_text(f.get("summary_note"))
    upi = clean(f.get("upi_id"), 100)  # optional payment detail

    project = next((p for p in db.get_records("Projects") if str(p.get("id")) == pid), None)
    if not project:
        return jsonify(error="Please select a project."), 400
    state = str(project.get("status", "")).upper()
    if state == "UPCOMING":  # enforced server-side
        return jsonify(error="This project has not opened yet. Please check back soon."), 400
    if state != "OPEN":
        return jsonify(error="This project is closed for submissions."), 400
    if not name or not EMAIL_RE.match(email):
        return jsonify(error="Please enter a valid name and email."), 400
    if not (valid_url(doc_link) and valid_url(portfolio)):
        return jsonify(error="Links must start with http:// or https://"), 400
    if upi and not UPI_RE.match(upi):
        return jsonify(error="Please enter a valid UPI ID (for example name@bank) or leave it empty."), 400

    sub_id = f"SUB-{uuid.uuid4().hex[:8].upper()}"
    url, err = save_upload(request.files.get("submission_file"), sub_id, "DRIVE_SUBMISSIONS_FOLDER_ID")
    if err and err != "UPLOAD_FAILED":
        return jsonify(error=err), 400
    if err == "UPLOAD_FAILED" and not doc_link:
        return jsonify(error="File upload failed. Please paste a Drive/Doc link instead."), 502
    if not url and not doc_link:
        return jsonify(error="Upload a file or paste a Drive/Doc link."), 400

    record = {
        "sub_id": sub_id, "timestamp_ist": now_ist(), "project_id": pid,
        "project_title": project.get("title", ""), "applicant_name": name, "applicant_email": email,
        "submission_file_url": url, "submission_doc_link": doc_link, "portfolio_link": portfolio,
        "summary_note": note, "status": "RECEIVED", "upi_id": upi,
    }
    db.append_record("Job_Submissions", record)
    db.log_audit("PUBLIC", "JOB_SUBMISSION", f"{sub_id} -> {pid}")
    email_audit.notify_job_submission(record)
    return jsonify(message=f"Submission received! Tracking ID {sub_id}.", sub_id=sub_id)


@app.post("/api/feedback")
def feedback():
    j = request.get_json(silent=True) or {}
    name, role = clean(j.get("name"), 80), clean(j.get("role"), 80) or "Workforce Member"
    message = clean_text(j.get("message"), 600)
    try:
        rating = int(j.get("rating", 5))
    except (TypeError, ValueError):
        rating = 0
    if not name or not message or not 1 <= rating <= 5:
        return jsonify(error="Name, message and a 1-5 rating are required."), 400
    record = {
        "feedback_id": f"FB-{uuid.uuid4().hex[:8].upper()}", "timestamp_ist": now_ist(),
        "name": name, "role": role, "rating": rating, "message": message,
        "approved": "TRUE",  # shown immediately; admin can delete
    }
    db.append_record("Feedbacks", record)
    email_audit.notify_feedback(record)
    invalidate_cache()
    return jsonify(message="Thanks for your feedback!")


# ---------------- admin API ----------------
@app.get("/api/admin/session")
def admin_session():
    return jsonify(authenticated=bool(session.get("admin")))


@app.post("/api/admin/login")
def admin_login():
    ip = client_ip()
    if too_many_attempts(ip):
        return jsonify(error="Too many attempts. Try again in 15 minutes."), 429
    if not ADMIN_EMAIL or not _pw_hash:
        return jsonify(error="Admin login is not configured (set ADMIN_EMAIL and ADMIN_PASSWORD)."), 503
    j = request.get_json(silent=True) or {}
    ok_email = secrets.compare_digest(clean(j.get("email")).lower(), ADMIN_EMAIL)
    ok_pass = check_password_hash(_pw_hash, str(j.get("password", "")))
    if not (ok_email and ok_pass):
        _attempts.setdefault(ip, []).append(time.time())
        return jsonify(error="Invalid email or password."), 401
    _attempts.pop(ip, None)
    session.clear()
    session["admin"] = True
    session.permanent = True
    db.log_audit(ADMIN_EMAIL, "ADMIN_LOGIN", ip)
    return jsonify(message="ok")


@app.post("/api/admin/logout")
def admin_logout():
    session.clear()
    return jsonify(message="ok")


@app.get("/api/admin/dashboard")
@admin_required
def admin_dashboard():
    rev = lambda tab: list(reversed(db.get_records(tab)))  # noqa: E731
    return jsonify(
        projects=rev("Projects"), enrollments=rev("Enrollments"), submissions=rev("Job_Submissions"),
        feedbacks=rev("Feedbacks"), audit_logs=rev("Audit_Logs")[:100],
    )


def project_fields(j: dict, partial: bool = False):
    """Validate/clean project input. Returns (fields, error). partial=True only checks keys that are present."""
    f, has = {}, (lambda k: (not partial) or (k in j))
    if has("title"):
        f["title"] = clean(j.get("title"), 150)
        if not f["title"]:
            return None, "Title is required."
    if has("category"):
        f["category"] = clean(j.get("category"), 80)
        if not f["category"]:
            return None, "Category is required."
    if has("status"):
        f["status"] = str(j.get("status", "OPEN")).upper()
        if f["status"] not in STATUSES:
            return None, "Status must be OPEN, UPCOMING or CLOSED."
    if has("deadline"):
        f["deadline"] = clean(j.get("deadline"), 10)
        if f["deadline"] and not re.match(r"^\d{4}-\d{2}-\d{2}$", f["deadline"]):
            return None, "Deadline must be a valid date (YYYY-MM-DD)."
    if has("payout"):
        f["payout"] = clean(j.get("payout"), 60)
    if has("description"):
        f["description"] = clean_text(j.get("description"), 1000)
    if has("requirements"):
        f["requirements"] = clean_text(j.get("requirements"), 3000)
    return f, None


@app.post("/api/admin/projects")
@admin_required
def admin_add_project():
    f, err = project_fields(request.get_json(silent=True) or {})
    if err:
        return jsonify(error=err), 400
    ts, pid = now_ist(), next_project_id()
    db.append_record("Projects", {"id": pid, "created_at": ts, "updated_at": ts, **f})
    db.log_audit(ADMIN_EMAIL, "PROJECT_CREATED", f"{pid} {f['title']} [{f['status']}]")
    invalidate_cache()
    return jsonify(message="Project added.", id=pid)


@app.patch("/api/admin/projects/<pid>")
@admin_required
def admin_edit_project(pid):
    f, err = project_fields(request.get_json(silent=True) or {}, partial=True)
    if err:
        return jsonify(error=err), 400
    if not f:
        return jsonify(error="Nothing to update."), 400
    if not db.update_cell_by_id("Projects", "id", pid, {**f, "updated_at": now_ist()}):
        return jsonify(error="Project not found."), 404
    db.log_audit(ADMIN_EMAIL, "PROJECT_EDITED", f"{pid} fields: {', '.join(sorted(f))}")
    invalidate_cache()
    return jsonify(message=f"{pid} updated.")


@app.delete("/api/admin/projects/<pid>")
@admin_required
def admin_delete_project(pid):
    project = next((p for p in db.get_records("Projects") if str(p.get("id")) == pid), None)
    if not project or not db.delete_by_id("Projects", "id", pid):
        return jsonify(error="Project not found."), 404
    db.log_audit(ADMIN_EMAIL, "PROJECT_DELETED", f"{pid} {project.get('title', '')}")
    invalidate_cache()
    return jsonify(message=f"{pid} deleted.")


@app.patch("/api/admin/projects/<pid>/toggle")
@admin_required
def admin_toggle_project(pid):
    status = str((request.get_json(silent=True) or {}).get("status", "")).upper()
    if status not in STATUSES:
        return jsonify(error="Status must be OPEN, UPCOMING or CLOSED."), 400
    if not db.update_cell_by_id("Projects", "id", pid, {"status": status, "updated_at": now_ist()}):
        return jsonify(error="Project not found."), 404
    db.log_audit(ADMIN_EMAIL, "PROJECT_STATUS", f"{pid} -> {status}")
    invalidate_cache()
    return jsonify(message=f"{pid} is now {status}.")


@app.delete("/api/admin/feedback/<fid>")
@admin_required
def admin_delete_feedback(fid):
    if not db.delete_by_id("Feedbacks", "feedback_id", fid):
        return jsonify(error="Feedback not found."), 404
    db.log_audit(ADMIN_EMAIL, "FEEDBACK_DELETED", fid)
    invalidate_cache()
    return jsonify(message="Deleted.")


@app.post("/api/admin/reply-email")
@admin_required
def admin_reply_email():
    j = request.get_json(silent=True) or {}
    to, subject, body = clean(j.get("to_email"), 120), clean(j.get("subject"), 150), clean_text(j.get("body"), 5000)
    if not EMAIL_RE.match(to) or not body:
        return jsonify(error="Valid recipient and message are required."), 400
    body_html = ('<div style="font-family:Arial,sans-serif;line-height:1.6;color:#1e293b">'
                 + html.escape(body).replace("\n", "<br>")
                 + '<p style="color:#64748b;font-size:13px">- Team Cogni. Ai Workforce</p></div>')
    email_audit.send_email_async(to, subject or "Update from Cogni. Ai Workforce", body_html)
    db.log_audit(ADMIN_EMAIL, "EMAIL_REPLY", to)
    return jsonify(message=f"Reply queued to {to}.")


@app.post("/api/admin/audit-report")
@admin_required
def admin_audit_report():
    try:
        summary = email_audit.generate_monthly_audit_report(db)
    except Exception as exc:
        print(f"[AUDIT-ERROR] {exc}")
        return jsonify(error=f"Audit failed: {exc}"), 500
    return jsonify(message="Audit report generated and emailed.", summary=summary)


@app.post("/api/cron/monthly-audit")
def cron_monthly_audit():
    sent = request.headers.get("X-Cron-Secret", "")
    if not CRON_SECRET or not secrets.compare_digest(sent, CRON_SECRET):
        return jsonify(error="Forbidden"), 403
    return jsonify(email_audit.generate_monthly_audit_report(db))


# ---------------- error handlers ----------------
@app.errorhandler(RequestEntityTooLarge)
def too_large(_):
    return jsonify(error="File too large (max 12 MB total)."), 413


@app.errorhandler(500)
def server_error(_):
    if request.path.startswith("/api/"):
        return jsonify(error="Server error. Please try again."), 500
    return "Server error", 500


if __name__ == "__main__":
    app.run(debug=not IS_PROD, port=int(os.getenv("PORT", 5000)))
