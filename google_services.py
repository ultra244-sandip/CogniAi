import functools
import io
import os
import re
import threading
import json
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import gspread
from google.oauth2.service_account import Credentials
from google.oauth2.credentials import Credentials as UserCredentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

IST = ZoneInfo("Asia/Kolkata")
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

SHEET_SCHEMAS = {
    "Projects": [
        "id", "title", "category", "payout", "status",
        "description", "created_at", "updated_at", "deadline", "requirements"
    ],
    "Enrollments": [
        "enroll_id", "timestamp_ist", "full_name", "email", "phone",
        "roles", "other_role_details", "languages", "resume_file_url",
        "resume_drive_link", "status"
    ],
    "Job_Submissions": [
        "sub_id", "timestamp_ist", "project_id", "project_title",
        "applicant_name", "applicant_email", "submission_file_url",
        "submission_doc_link", "portfolio_link", "summary_note", "status", "upi_id"
    ],
    "Feedbacks": [
        "feedback_id", "timestamp_ist", "name", "role",
        "rating", "message", "approved"
    ],
    "Audit_Logs": [
        "log_id", "timestamp_ist", "actor", "action", "details"
    ],
}

DEFAULT_PROJECTS = [
    {
        "id": "PRJ-101",
        "title": "Multilingual Audio Collection (Bengali & Hindi)",
        "category": "Recordist",
        "payout": "₹450 / Valid Hour",
        "status": "OPEN",
        "description": "Record clear conversational audio prompts in Bengali and Hindi for speech AI training.",
        "created_at": "2026-12-01 10:00:00 IST",
        "updated_at": "2026-12-01 10:00:00 IST",
        "deadline": "2026-12-31",
        "requirements": "Native or fluent speaker of Bengali and/or Hindi\nQuiet room and a decent headset or phone microphone\nRecord clear audio with no background noise\nFollow the prompt script exactly and deliver files within the deadline",
    },
    {
        "id": "PRJ-102",
        "title": "AI Video Sourcing & Metadata QA",
        "category": "Video Sourcing / QC",
        "payout": "₹300 / Approved Clip",
        "status": "OPEN",
        "description": "Source original real-world short clips and run QC/QA checks against quality guidelines.",
        "created_at": "2026-12-01 11:30:00 IST",
        "updated_at": "2026-12-01 11:30:00 IST",
        "deadline": "2027-01-15",
        "requirements": "Original footage only, no copyrighted or reposted clips\nClips must follow the resolution and length guidelines\nFill in the metadata sheet for every clip\nPrior QC/QA experience is a plus",
    },
    {
        "id": "PRJ-103",
        "title": "English-Bengali Technical Transcription",
        "category": "Transcription",
        "payout": "₹250 / Audio Min",
        "status": "CLOSED",
        "description": "Verbatim timestamped transcription of bilingual tech interviews.",
        "created_at": "2026-11-15 09:00:00 IST",
        "updated_at": "2026-11-28 18:00:00 IST",
        "deadline": "2026-11-28",
        "requirements": "Fluent in English and Bengali\nVerbatim transcription with timestamps\nProject completed - no longer accepting submissions",
    },
    {
        "id": "PRJ-104",
        "title": "Marathi & Gujarati Speech Collection",
        "category": "Recordist",
        "payout": "₹450 / Valid Hour",
        "status": "UPCOMING",
        "description": "Opening soon: record natural conversational prompts in Marathi and Gujarati for speech AI training.",
        "created_at": "2026-12-10 10:00:00 IST",
        "updated_at": "2026-12-10 10:00:00 IST",
        "deadline": "2027-03-15",
        "requirements": "Native Marathi or Gujarati speaker\nQuiet room and a decent headset or phone microphone\nThe full guidelines will be shared when the project opens",
    },
]


def extract_google_id(value: str) -> str:
    """Accepts a bare ID or a full Google Sheets / Drive folder URL and returns just the ID."""
    v = (value or "").strip().strip("\"'")
    m = re.search(r"/(?:d|folders)/([A-Za-z0-9_-]+)", v) or re.search(r"[?&]id=([A-Za-z0-9_-]+)", v)
    return m.group(1) if m else v


def now_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


class GoogleWorkspaceDB:
    """Google Sheets + Google Drive backend with seamless local JSON fallback."""

    def __init__(self):
        self._lock = threading.RLock()
        self.sheet_id = extract_google_id(os.getenv("GOOGLE_SHEET_ID", ""))
        self.sa_json = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
        self.local_db_path = os.path.join(os.path.dirname(__file__), "local_fallback_db.json")
        self.cloud_enabled = bool(self.sheet_id and self.sa_json)
        self.gc = None
        self.drive = None
        self.spreadsheet = None
        self.drive_mode = "none"

        if self.cloud_enabled:
            try:
                info = json.loads(self.sa_json)
                creds = Credentials.from_service_account_info(info, scopes=SCOPES)
                self.gc = gspread.authorize(creds)
                self.drive, self.drive_mode = self._build_drive(creds)
                self.spreadsheet = self.gc.open_by_key(self.sheet_id)
                self._ensure_tabs()
            except Exception as exc:
                print(f"[WARN] Google Workspace init failed ({type(exc).__name__}): {exc!r}")
                try:
                    sa_email = json.loads(self.sa_json).get("client_email")
                except Exception:
                    sa_email = None
                if type(exc).__name__ == "SpreadsheetNotFound":
                    print(f"[HINT] Sheet not found. Check GOOGLE_SHEET_ID ({self.sheet_id!r}) and share that Sheet "
                          f"with {sa_email} as Editor. Run: python check_google.py")
                else:
                    print("[HINT] Run: python check_google.py for a step-by-step diagnosis.")
                self.cloud_enabled = False

        if not self.cloud_enabled:
            self._init_local_db()

    # ---------- Initialization ----------
    @staticmethod
    def _build_drive(sa_creds):
        """Drive client. Service accounts have NO storage quota, so uploads to a normal
        (My Drive) folder fail with 403 storageQuotaExceeded. If OAuth env vars are set,
        files are uploaded as the real Google user instead (uses that user's quota)."""
        cid = os.getenv("GOOGLE_OAUTH_CLIENT_ID", "").strip()
        secret = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "").strip()
        refresh = os.getenv("GOOGLE_OAUTH_REFRESH_TOKEN", "").strip()
        if cid and secret and refresh:
            user_creds = UserCredentials(
                None, refresh_token=refresh, client_id=cid, client_secret=secret,
                token_uri="https://oauth2.googleapis.com/token",
                scopes=["https://www.googleapis.com/auth/drive"],
            )
            print("[INFO] Google Drive uploads: OAuth user mode")
            return build("drive", "v3", credentials=user_creds, cache_discovery=False), "oauth"
        print("[WARN] Google Drive uploads: service-account mode. This only works with a Shared Drive; "
              "for a normal Drive set GOOGLE_OAUTH_CLIENT_ID / _CLIENT_SECRET / _REFRESH_TOKEN.")
        return build("drive", "v3", credentials=sa_creds, cache_discovery=False), "service-account"

    def _ensure_tabs(self):
        existing = {ws.title: ws for ws in self.spreadsheet.worksheets()}
        for tab, headers in SHEET_SCHEMAS.items():
            if tab in existing:
                ws0 = existing[tab]
                current = ws0.row_values(1)
                if not current:
                    ws0.insert_row(headers, 1)
                elif len(current) < len(headers) and current == headers[:len(current)]:
                    if ws0.col_count < len(headers):
                        ws0.add_cols(len(headers) - ws0.col_count)
                    for idx in range(len(current), len(headers)):
                        ws0.update_cell(1, idx + 1, headers[idx])
                continue
            if tab not in existing:
                ws = self.spreadsheet.add_worksheet(title=tab, rows=500, cols=len(headers))
                ws.append_row(headers)
                if tab == "Projects":
                    for p in DEFAULT_PROJECTS:
                        ws.append_row([p.get(h, "") for h in headers])

    def _init_local_db(self):
        if not os.path.exists(self.local_db_path):
            seed = {k: [] for k in SHEET_SCHEMAS}
            seed["Projects"] = DEFAULT_PROJECTS
            seed["Feedbacks"] = [
                {
                    "feedback_id": "FB-1001",
                    "timestamp_ist": now_ist(),
                    "name": "Ananya Roy",
                    "role": "Transcription & QC/QA",
                    "rating": 5,
                    "message": "Clear guidelines, fast review cycles, and transparent payouts.",
                    "approved": "TRUE",
                }
            ]
            with open(self.local_db_path, "w", encoding="utf-8") as f:
                json.dump(seed, f, indent=2)

    def _read_local(self) -> dict:
        with open(self.local_db_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _write_local(self, data: dict):
        with open(self.local_db_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    # ---------- Generic CRUD ----------
    def get_records(self, tab: str) -> list:
        if self.cloud_enabled:
            ws = self.spreadsheet.worksheet(tab)
            return ws.get_all_records()
        return self._read_local().get(tab, [])

    def append_record(self, tab: str, record: dict) -> dict:
        headers = SHEET_SCHEMAS[tab]
        if self.cloud_enabled:
            ws = self.spreadsheet.worksheet(tab)
            ws.append_row([str(record.get(h, "")) for h in headers], value_input_option="RAW")
        else:
            db = self._read_local()
            db.setdefault(tab, []).append(record)
            self._write_local(db)
        return record

    def update_cell_by_id(self, tab: str, id_col: str, target_id: str, updates: dict) -> bool:
        if self.cloud_enabled:
            ws = self.spreadsheet.worksheet(tab)
            rows = ws.get_all_records()
            headers = SHEET_SCHEMAS[tab]
            for idx, row in enumerate(rows, start=2):
                if str(row.get(id_col)) == str(target_id):
                    cells = [gspread.Cell(idx, headers.index(k) + 1, str(v)) for k, v in updates.items() if k in headers]
                    if cells:  # ONE API call, written as plain text (no formula parsing)
                        ws.update_cells(cells, value_input_option="RAW")
                    return True
            return False
        else:
            db = self._read_local()
            for row in db.get(tab, []):
                if str(row.get(id_col)) == str(target_id):
                    row.update(updates)
                    self._write_local(db)
                    return True
            return False

    def delete_by_id(self, tab: str, id_col: str, target_id: str) -> bool:
        if self.cloud_enabled:
            ws = self.spreadsheet.worksheet(tab)
            rows = ws.get_all_records()
            for idx, row in enumerate(rows, start=2):
                if str(row.get(id_col)) == str(target_id):
                    ws.delete_rows(idx)
                    return True
            return False
        else:
            db = self._read_local()
            orig = len(db.get(tab, []))
            db[tab] = [r for r in db.get(tab, []) if str(r.get(id_col)) != str(target_id)]
            self._write_local(db)
            return len(db[tab]) < orig

    def log_audit(self, actor: str, action: str, details: str):
        self.append_record("Audit_Logs", {
            "log_id": f"LOG-{uuid.uuid4().hex[:8].upper()}",
            "timestamp_ist": now_ist(),
            "actor": actor,
            "action": action,
            "details": details,
        })

    # ---------- Google Drive File Upload ----------
    def upload_file_to_drive(self, file_bytes: bytes, filename: str, mimetype: str, folder_env_key: str) -> str:
        """Uploads PDF/DOC/CSV files into the specified Google Drive folder and returns view URL."""
        folder_id = extract_google_id(os.getenv(folder_env_key, ""))

        if self.cloud_enabled and self.drive and folder_id:
            metadata = {"name": filename, "parents": [folder_id]}
            media = MediaIoBaseUpload(io.BytesIO(file_bytes), mimetype=mimetype, resumable=True)
            uploaded = self.drive.files().create(
                body=metadata,
                media_body=media,
                fields="id, webViewLink",
                supportsAllDrives=True,
            ).execute()
            return uploaded.get("webViewLink", f"https://drive.google.com/file/d/{uploaded['id']}/view")

        # Local dev fallback
        local_dir = os.path.join(os.path.dirname(__file__), "local_uploads", folder_env_key.lower())
        os.makedirs(local_dir, exist_ok=True)
        path = os.path.join(local_dir, filename)
        with open(path, "wb") as f:
            f.write(file_bytes)
        return f"local://{folder_env_key.lower()}/{filename}"

def _locked(fn):
    @functools.wraps(fn)
    def wrapper(self, *a, **k):
        with self._lock:
            return fn(self, *a, **k)
    return wrapper


# gspread's HTTP session is not thread-safe; gunicorn runs --threads 4
for _name in ("get_records", "append_record", "update_cell_by_id", "delete_by_id"):
    setattr(GoogleWorkspaceDB, _name, _locked(getattr(GoogleWorkspaceDB, _name)))
