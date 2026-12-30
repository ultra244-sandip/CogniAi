import html as _html
import os
import csv
import io
import smtplib
import threading
from collections import Counter
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def _provider() -> str:
    """'smtp' (default) or 'gmail_api'. Render FREE web services block SMTP ports 465/587,
    so use EMAIL_PROVIDER=gmail_api there (it sends over HTTPS)."""
    return "gmail_api" if os.getenv("EMAIL_PROVIDER", "").strip().lower() == "gmail_api" else "smtp"


def _sender_address() -> str:
    if _provider() == "gmail_api":
        return (os.getenv("GMAIL_SENDER") or os.getenv("SMTP_USER") or "").strip()
    return os.getenv("SMTP_USER", "").strip()


def config_warnings() -> list:
    """Human-readable hints about likely email problems (printed at startup)."""
    warnings = []
    user = _sender_address()
    if _provider() == "gmail_api":
        if not all(os.getenv(k, "").strip() for k in ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET", "GOOGLE_OAUTH_REFRESH_TOKEN")):
            warnings.append("EMAIL_PROVIDER=gmail_api needs the 3 GOOGLE_OAUTH_* values (refresh token must include the gmail.send scope).")
        if not user:
            warnings.append("EMAIL_PROVIDER=gmail_api needs GMAIL_SENDER (the Gmail address that authorised the token).")
    else:
        if not user:
            return ["SMTP_USER not set: emails are only printed to the console (dry run)."]
        if os.getenv("RENDER"):
            warnings.append("Running on Render with SMTP: FREE web services block ports 465/587. "
                            "Use EMAIL_PROVIDER=gmail_api or a paid instance.")
    if user and user.split("@")[-1].lower() not in ("gmail.com", "googlemail.com"):
        warnings.append(f"Sender is on the custom domain '{user.split('@')[-1]}'. Gmail bounces mail with "
                        f"'550 5.7.30 DKIM did not pass' unless DKIM is enabled for that domain "
                        f"(Workspace Admin > Gmail > Authenticate email) and SPF/DMARC DNS records exist.")
    return warnings


def _esc(rec: dict) -> dict:
    """HTML-escape user-supplied values before they go into email HTML."""
    return {k: _html.escape(str(v)) for k, v in rec.items()}


def _build_message(user: str, to_email: str, subject: str, html_body: str, attachment: tuple = None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr(("Cogni. Ai Workforce", user))  # properly quoted display name
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=user.split("@")[-1])
    if os.getenv("REPLY_TO", "").strip():
        msg["Reply-To"] = os.getenv("REPLY_TO").strip()
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content("Please view this email in an HTML-capable client.")
    msg.add_alternative(html_body, subtype="html")
    if attachment:
        filename, data_bytes, maintype, subtype = attachment
        msg.add_attachment(data_bytes, maintype=maintype, subtype=subtype, filename=filename)
    return msg


def _send_via_smtp(msg: EmailMessage, user: str, pwd: str):
    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    port = int(os.getenv("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=20) as server:
        server.starttls()
        server.login(user, pwd)
        server.send_message(msg)


def _send_via_gmail_api(msg: EmailMessage):
    """Sends over HTTPS (port 443) as the Gmail user who authorised the OAuth refresh token."""
    import base64
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    cid, secret, refresh = (os.getenv(k, "").strip() for k in
                            ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET", "GOOGLE_OAUTH_REFRESH_TOKEN"))
    if not (cid and secret and refresh):
        raise RuntimeError("GOOGLE_OAUTH_* values are missing")
    creds = Credentials(None, refresh_token=refresh, client_id=cid, client_secret=secret,
                        token_uri="https://oauth2.googleapis.com/token",
                        scopes=["https://www.googleapis.com/auth/gmail.send"])
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    service.users().messages().send(userId="me", body={"raw": raw}).execute()


def _send_email_sync(to_email: str, subject: str, html_body: str, attachment: tuple = None):
    provider = _provider()
    user = _sender_address()
    pwd = os.getenv("SMTP_PASSWORD", "").strip()

    if not user or not to_email or (provider == "smtp" and not pwd):
        print(f"[EMAIL-DRYRUN] To: {to_email} | Subject: {subject}")
        return

    try:
        msg = _build_message(user, to_email, subject, html_body, attachment)
        if provider == "gmail_api":
            _send_via_gmail_api(msg)
        else:
            _send_via_smtp(msg, user, pwd)
        print(f"[EMAIL-OK] via {provider} -> {to_email}")
    except Exception as exc:
        print(f"[EMAIL-ERROR] ({provider}) failed sending to {to_email}: {exc!r}")


def send_email_async(to_email: str, subject: str, html_body: str, attachment: tuple = None):
    threading.Thread(
        target=_send_email_sync,
        args=(to_email, subject, html_body, attachment),
        daemon=True,
    ).start()


def notify_enrollment(record: dict):
    raw = record
    record = _esc(record)
    admin_email = os.getenv("ADMIN_NOTIFY_EMAIL", os.getenv("ADMIN_EMAIL", ""))
    roles_text = record["roles"] or "Not specified"
    if record.get("other_role_details"):
        roles_text += f" (Other: {record['other_role_details']})"

    # 1. Alert Admin
    admin_html = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
      <div style="background:#0b2d8a;color:#fff;padding:16px 20px;">
        <h2 style="margin:0;">New Workforce Enrollment — {record['enroll_id']}</h2>
      </div>
      <div style="padding:20px;color:#1e293b;line-height:1.6;">
        <p><strong>Time (IST):</strong> {record['timestamp_ist']}</p>
        <p><strong>Name:</strong> {record['full_name']}</p>
        <p><strong>Email:</strong> {record['email']} | <strong>Phone:</strong> {record['phone']}</p>
        <p><strong>Roles:</strong> {roles_text}</p>
        <p><strong>Languages:</strong> {record['languages']}</p>
        <p><strong>Uploaded Resume (Drive):</strong> {record.get('resume_file_url') or 'Not provided'}</p>
        <p><strong>Drive Resume Link:</strong> {record.get('resume_drive_link') or 'Not provided'}</p>
      </div>
    </div>
    """
    send_email_async(admin_email, f"[Enroll] {raw['full_name']} ({raw['enroll_id']})", admin_html)

    # 2. Auto-Reply to User
    user_html = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
      <div style="background:#0b2d8a;color:#fff;padding:18px 20px;">
        <h2 style="margin:0;">Welcome to Cogni. Ai Workforce</h2>
        <p style="margin:4px 0 0;font-size:13px;color:#bae6fd;">AI Workforce Network | Discover. Connect. Contribute.</p>
      </div>
      <div style="padding:20px;color:#1e293b;line-height:1.6;">
        <p>Hi <strong>{record['full_name']}</strong>,</p>
        <p>Thank you for enrolling with <strong>Cogni. Ai Workforce</strong>. Your profile has been logged with ID <strong>{record['enroll_id']}</strong>.</p>
        <p><strong>Registered Specializations:</strong> {roles_text}<br/>
        <strong>Languages:</strong> {record['languages']}</p>
        <p>Our onboarding team will review your profile and reach out whenever matching projects open.</p>
        <p style="color:#64748b;font-size:13px;">— Team Cogni. Ai Workforce</p>
      </div>
    </div>
    """
    send_email_async(raw["email"], f"Enrollment Received ({record['enroll_id']}) — Cogni. Ai Workforce", user_html)


def notify_job_submission(record: dict):
    raw = record
    record = _esc(record)
    admin_email = os.getenv("ADMIN_NOTIFY_EMAIL", os.getenv("ADMIN_EMAIL", ""))

    # 1. Alert Admin
    admin_html = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
      <div style="background:#0b2d8a;color:#fff;padding:16px 20px;">
        <h2 style="margin:0;">New Job Submission — {record['sub_id']}</h2>
      </div>
      <div style="padding:20px;color:#1e293b;line-height:1.6;">
        <p><strong>Time (IST):</strong> {record['timestamp_ist']}</p>
        <p><strong>Project:</strong> {record['project_title']} ({record['project_id']})</p>
        <p><strong>Applicant:</strong> {record['applicant_name']} ({record['applicant_email']})</p>
        <p><strong>Uploaded File (Drive):</strong> {record.get('submission_file_url') or 'None'}</p>
        <p><strong>Submitted Doc/Drive Link:</strong> {record.get('submission_doc_link') or 'None'}</p>
        <p><strong>Portfolio (Optional):</strong> {record.get('portfolio_link') or 'Not provided'}</p>
        <p><strong>UPI ID (Optional):</strong> {record.get('upi_id') or 'Not provided'}</p>
        <p><strong>Summary Note (Optional):</strong> {record.get('summary_note') or 'Not provided'}</p>
      </div>
    </div>
    """
    send_email_async(admin_email, f"[Job Submission] {raw['project_title']} — {raw['applicant_name']}", admin_html)

    # 2. Auto-Reply to Applicant
    user_html = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
      <div style="background:#0b2d8a;color:#fff;padding:18px 20px;">
        <h2 style="margin:0;">Submission Confirmed — {record['sub_id']}</h2>
      </div>
      <div style="padding:20px;color:#1e293b;line-height:1.6;">
        <p>Hi <strong>{record['applicant_name']}</strong>,</p>
        <p>We received your submission for <strong>{record['project_title']}</strong> at {record['timestamp_ist']}.</p>
        <p>Your tracking ID is <strong>{record['sub_id']}</strong>. Our QC/Admin team will evaluate it and notify you by email.</p>
        <p style="color:#64748b;font-size:13px;">— Cogni. Ai Workforce</p>
      </div>
    </div>
    """
    send_email_async(raw["applicant_email"], f"Submission Received ({record['sub_id']}) — Cogni. Ai Workforce", user_html)


def notify_feedback(record: dict):
    raw = record
    record = _esc(record)
    admin_email = os.getenv("ADMIN_NOTIFY_EMAIL", os.getenv("ADMIN_EMAIL", ""))
    admin_html = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
      <div style="background:#0284c7;color:#fff;padding:16px 20px;">
        <h2 style="margin:0;">New Website Feedback — {record['rating']}/5 Stars</h2>
      </div>
      <div style="padding:20px;color:#1e293b;line-height:1.6;">
        <p><strong>Time (IST):</strong> {record['timestamp_ist']}</p>
        <p><strong>From:</strong> {record['name']} ({record['role']})</p>
        <p><strong>Rating:</strong> {'★' * int(raw['rating'])} ({record['rating']}/5)</p>
        <p><strong>Message:</strong> {record['message']}</p>
      </div>
    </div>
    """
    send_email_async(admin_email, f"[Feedback {raw['rating']}★] From {raw['name']}", admin_html)


def _parse_ist(ts_str: str):
    try:
        clean = str(ts_str).replace(" IST", "").strip()
        return datetime.strptime(clean, "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)
    except Exception:
        return None


def generate_monthly_audit_report(db, days: int = 30) -> dict:
    """Builds a 30-day audit report, uploads CSV to Google Drive, and emails Admin."""
    now = datetime.now(IST)
    cutoff = now - timedelta(days=days)
    period_label = f"{cutoff.strftime('%Y-%m-%d')} to {now.strftime('%Y-%m-%d')}"

    projects = db.get_records("Projects")
    enrollments = db.get_records("Enrollments")
    submissions = db.get_records("Job_Submissions")
    feedbacks = db.get_records("Feedbacks")
    audit_logs = db.get_records("Audit_Logs")

    def in_window(rows, col="timestamp_ist"):
        res = []
        for r in rows:
            dt = _parse_ist(r.get(col, ""))
            if dt and dt >= cutoff:
                res.append(r)
        return res

    recent_enrolls = in_window(enrollments)
    recent_subs = in_window(submissions)
    recent_fbs = in_window(feedbacks)
    recent_logs = in_window(audit_logs)

    open_projects = sum(1 for p in projects if str(p.get("status", "")).upper() == "OPEN")
    upcoming_projects = sum(1 for p in projects if str(p.get("status", "")).upper() == "UPCOMING")
    closed_projects = len(projects) - open_projects - upcoming_projects

    role_counts = Counter()
    lang_counts = Counter()
    for e in recent_enrolls:
        for r in str(e.get("roles", "")).split(","):
            if r.strip():
                role_counts[r.strip()] += 1
        for l in str(e.get("languages", "")).split(","):
            if l.strip():
                lang_counts[l.strip()] += 1

    avg_rating = (
        round(sum(float(f.get("rating", 0)) for f in recent_fbs) / len(recent_fbs), 2)
        if recent_fbs else 0.0
    )

    # Build CSV Audit Report
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Cogni. Ai Workforce — Monthly Audit Report"])
    writer.writerow(["Audit Period (IST)", period_label])
    writer.writerow(["Generated At (IST)", now.strftime("%Y-%m-%d %H:%M:%S IST")])
    writer.writerow([])
    writer.writerow(["KPI Summary", "Value"])
    writer.writerow(["Total Projects (Open / Upcoming / Closed)", f"{len(projects)} ({open_projects} Open / {upcoming_projects} Upcoming / {closed_projects} Closed)"])
    writer.writerow(["New Enrollments (Last 30 Days)", len(recent_enrolls)])
    writer.writerow(["New Job Submissions (Last 30 Days)", len(recent_subs)])
    writer.writerow(["New Feedbacks (Last 30 Days)", len(recent_fbs)])
    writer.writerow(["Average Feedback Rating (Last 30 Days)", avg_rating])
    writer.writerow(["Admin/System Audit Events", len(recent_logs)])
    writer.writerow([])
    writer.writerow(["Role Distribution (Enrollments)", "Count"])
    for k, v in role_counts.most_common():
        writer.writerow([k, v])
    writer.writerow([])
    writer.writerow(["Language Distribution (Enrollments)", "Count"])
    for k, v in lang_counts.most_common():
        writer.writerow([k, v])
    writer.writerow([])
    writer.writerow(["Recent Audit Logs", "Timestamp", "Actor", "Action", "Details"])
    for log in recent_logs[-100:]:
        writer.writerow(["", log.get("timestamp_ist"), log.get("actor"), log.get("action"), log.get("details")])

    csv_bytes = buf.getvalue().encode("utf-8")
    filename = f"CogniAI_Audit_Report_{now.strftime('%Y_%m_%d')}.csv"
    drive_url = db.upload_file_to_drive(csv_bytes, filename, "text/csv", "DRIVE_AUDITS_FOLDER_ID")

    summary = {
        "period": period_label,
        "generated_at": now.strftime("%Y-%m-%d %H:%M:%S IST"),
        "open_projects": open_projects,
        "upcoming_projects": upcoming_projects,
        "closed_projects": closed_projects,
        "new_enrollments": len(recent_enrolls),
        "new_submissions": len(recent_subs),
        "new_feedbacks": len(recent_fbs),
        "avg_rating": avg_rating,
        "top_roles": dict(role_counts.most_common(6)),
        "languages": dict(lang_counts),
        "drive_url": drive_url,
        "filename": filename,
    }

    admin_email = os.getenv("ADMIN_NOTIFY_EMAIL", os.getenv("ADMIN_EMAIL", ""))
    html = f"""
    <div style="font-family:Arial,sans-serif;max-width:620px;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
      <div style="background:#0b2d8a;color:#fff;padding:18px 20px;">
        <h2 style="margin:0;">Monthly Audit Report — Cogni. Ai Workforce</h2>
        <p style="margin:4px 0 0;color:#bae6fd;font-size:13px;">Cycle: {period_label}</p>
      </div>
      <div style="padding:20px;color:#1e293b;line-height:1.7;">
        <ul>
          <li><strong>Projects:</strong> {open_projects} Open / {upcoming_projects} Upcoming / {closed_projects} Closed</li>
          <li><strong>Enrollments (30d):</strong> {len(recent_enrolls)}</li>
          <li><strong>Job Submissions (30d):</strong> {len(recent_subs)}</li>
          <li><strong>Feedbacks (30d):</strong> {len(recent_fbs)} (Avg Rating: {avg_rating}/5)</li>
          <li><strong>Languages Breakdown:</strong> {_html.escape(str(summary['languages'] or 'No new enrollments'))}</li>
        </ul>
        <p><strong>Saved to Google Drive:</strong> <a href="{drive_url}">{filename}</a></p>
        <p style="font-size:12px;color:#64748b;">Full CSV audit log is attached to this email.</p>
      </div>
    </div>
    """
    send_email_async(
        admin_email,
        f"[Monthly Audit] Cogni. Ai Workforce ({now.strftime('%b %Y')})",
        html,
        attachment=(filename, csv_bytes, "text", "csv"),
    )
    db.log_audit("SYSTEM", "MONTHLY_AUDIT_GENERATED", f"Period: {period_label} | File: {filename}")
    return summary