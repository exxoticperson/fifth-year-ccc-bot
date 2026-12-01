"""Deterministic Google Drive and Google Sheets operations via Service Account."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from config import Settings
from schemas import BotAction

T = TypeVar("T")


def _with_retry(fn: Callable[[], T], retries: int = 3, base_delay: float = 1.0) -> T:
    """Retry transient Google API 429/5xx errors with exponential backoff."""
    for attempt in range(retries):
        try:
            return fn()
        except HttpError as exc:
            status = getattr(exc.resp, "status", 0)
            if status in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(base_delay * (2**attempt))
                continue
            raise
    raise RuntimeError("Unreachable")

SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
]


def _escape_drive_q(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


class WorkspaceClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        if settings.service_account_json:
            info = json.loads(settings.service_account_json)
            creds = Credentials.from_service_account_info(info, scopes=SCOPES)
        else:
            creds = Credentials.from_service_account_file(
                str(settings.service_account_file), scopes=SCOPES
            )
        self.drive = build("drive", "v3", credentials=creds, cache_discovery=False)
        self.sheets = build("sheets", "v4", credentials=creds, cache_discovery=False)

    def verify_access(self) -> tuple[bool, str]:
        root_id = self.settings.registry["root_folder_id"]
        try:
            meta = (
                self.drive.files()
                .get(fileId=root_id, fields="id,name", supportsAllDrives=True)
                .execute()
            )
            return True, f"Connected to Drive folder: {meta.get('name')} ({meta.get('id')})"
        except Exception as exc:
            return False, str(exc)

    def _find_child_folder(self, parent_id: str, name: str) -> str | None:
        q = (
            f"'{parent_id}' in parents and "
            f"mimeType = 'application/vnd.google-apps.folder' and "
            f"name = '{_escape_drive_q(name)}' and trashed = false"
        )
        res = (
            self.drive.files()
            .list(q=q, fields="files(id,name)", supportsAllDrives=True, includeItemsFromAllDrives=True)
            .execute()
        )
        files = res.get("files", [])
        return files[0]["id"] if files else None

    def _create_folder(self, parent_id: str, name: str) -> str:
        body = {
            "name": name,
            "mimeType": "application/vnd.google-apps.folder",
            "parents": [parent_id],
        }
        created = (
            self.drive.files()
            .create(body=body, fields="id", supportsAllDrives=True)
            .execute()
        )
        return created["id"]

    def get_or_create_treatment_session(
        self, date_str: str, subject: str, tooth_area: str, procedure: str
    ) -> dict[str, str]:
        sessions_root = self.settings.registry["destinations"]["ccc_sessions"]
        folder_name = f"{date_str} — {subject} — {tooth_area} — {procedure}"
        session_id = self._find_child_folder(sessions_root, folder_name)
        if not session_id:
            session_id = self._create_folder(sessions_root, folder_name)

        photos_id = self._find_child_folder(session_id, "Photos")
        if not photos_id:
            photos_id = self._create_folder(session_id, "Photos")

        radiographs_id = self._find_child_folder(session_id, "Radiographs")
        if not radiographs_id:
            radiographs_id = self._create_folder(session_id, "Radiographs")

        return {
            "session_id": session_id,
            "session_name": folder_name,
            "session_url": f"https://drive.google.com/drive/folders/{session_id}",
            "photos_id": photos_id,
            "radiographs_id": radiographs_id,
        }

    def resolve_destination_folder(self, action: BotAction) -> tuple[str, str, str]:
        """Return (target_folder_id, display_label, session_url_or_folder_url)."""
        dests = self.settings.registry["destinations"]
        dest = action.destination

        if dest == "ccc_preop":
            fid = dests["ccc_preop"]
            return fid, "01 — CCC / Patient Photographs / 00 — Pre-operative", f"https://drive.google.com/drive/folders/{fid}"

        if dest == "ccc_cbct":
            fid = dests["ccc_cbct"]
            return fid, "01 — CCC / Patient Photographs / 02 — CBCT", f"https://drive.google.com/drive/folders/{fid}"

        if dest == "ccc_treatment_session":
            date_str = action.date or datetime.now().strftime("%Y-%m-%d")
            subject = action.subject or "General"
            tooth = action.tooth_area or "General"
            proc = action.procedure or "Clinical Session"
            sess = self.get_or_create_treatment_session(date_str, subject, tooth, proc)
            if action.media_role == "radiograph":
                return (
                    sess["radiographs_id"],
                    f"01 — CCC / Treatment Sessions / {sess['session_name']} / Radiographs",
                    sess["session_url"],
                )
            return (
                sess["photos_id"],
                f"01 — CCC / Treatment Sessions / {sess['session_name']} / Photos",
                sess["session_url"],
            )

        if dest and dest.startswith("portfolio_"):
            student = action.student
            if student not in ("Karim", "Hussein"):
                raise ValueError("Student must be specified for Academic Portfolio uploads.")
            p_key = "karim_portfolio" if student == "Karim" else "hussein_portfolio"
            sub_key = dest.replace("portfolio_", "")
            fid = dests[p_key][sub_key]
            return fid, f"{student} / Academic Portfolio / {sub_key}", f"https://drive.google.com/drive/folders/{fid}"

        if dest and dest.startswith("extras_"):
            sub_key = dest.replace("extras_", "")
            fid = dests["extras"][sub_key]
            return fid, f"04 — EXTRAS / {sub_key}", f"https://drive.google.com/drive/folders/{fid}"

        fid = dests["extras"]["to_be_sorted"]
        return fid, "04 — EXTRAS / 00 — To Be Sorted", f"https://drive.google.com/drive/folders/{fid}"

    def upload_file(
        self, local_path: Path, filename: str, mime_type: str | None, folder_id: str
    ) -> tuple[str, str]:
        meta = {"name": filename, "parents": [folder_id]}
        media = MediaFileUpload(
            str(local_path),
            mimetype=mime_type or "application/octet-stream",
            resumable=True,
        )
        uploaded = (
            self.drive.files()
            .create(body=meta, media_body=media, fields="id,webViewLink", supportsAllDrives=True)
            .execute()
        )
        return uploaded["id"], uploaded.get(
            "webViewLink", f"https://drive.google.com/file/d/{uploaded['id']}/view"
        )

    def _append_row(self, spreadsheet_id: str, range_name: str, values: list[Any]) -> None:
        _with_retry(
            lambda: self.sheets.spreadsheets()
            .values()
            .append(
                spreadsheetId=spreadsheet_id,
                range=range_name,
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": [values]},
            )
            .execute()
        )

    def get_live_summary(self) -> str:
        ccc_id = self.settings.registry["spreadsheets"]["ccc_tracker"]["id"]
        dash_id = self.settings.registry["spreadsheets"]["dashboard"]["id"]
        overview = _with_retry(
            lambda: self.sheets.spreadsheets()
            .values()
            .get(spreadsheetId=ccc_id, range="'Case Overview'!A10:B18")
            .execute()
        ).get("values", [])
        dash_snap = _with_retry(
            lambda: self.sheets.spreadsheets()
            .values()
            .get(spreadsheetId=dash_id, range="'Dashboard'!D5:E11")
            .execute()
        ).get("values", [])

        lines = ["*CCC & Fifth Year Live Summary*"]
        for row in overview:
            if len(row) >= 2:
                lines.append(f"• {row[0]}: `{row[1]}`")
        lines.append("")
        for row in dash_snap:
            if len(row) >= 2 and "Upcoming" in row[0]:
                lines.append(f"• {row[0]}: `{row[1]}`")
        return "\n".join(lines)

    def get_unsigned_procedures(self) -> str:
        ctx = self.read_records_context()
        unsigned = [
            r for r in ctx["ccc_treatment_log"]
            if r.get("Signature Status", "").strip().lower() == "pending"
        ]
        if not unsigned:
            return "All logged CCC procedures are signed!"
        lines = [f"*Unsigned CCC Procedures ({len(unsigned)}):*"]
        for r in unsigned[-10:]:
            lines.append(
                f"• {r.get('Date', '?')} | {r.get('Student', '?')} | "
                f"{r.get('Subject', '?')} — {r.get('Tooth / Area', '?')} ({r.get('Procedure', '?')})"
            )
        return "\n".join(lines)

    def get_upcoming_events(self) -> str:
        ctx = self.read_records_context()
        upcoming = [
            e for e in ctx["academic_events"]
            if e.get("Status", "").strip().lower() == "upcoming"
        ]
        if not upcoming:
            return "No upcoming academic events logged yet."
        lines = [f"*Upcoming Academic Events ({len(upcoming)}):*"]
        for e in upcoming[:10]:
            lines.append(
                f"• {e.get('Date', '?')} | {e.get('Type', '?')} | "
                f"{e.get('Subject', '?')}: {e.get('Title', '?')} ({e.get('Student', 'Both')})"
            )
        return "\n".join(lines)

    @staticmethod
    def new_record_id(prefix: str = "CCC") -> str:
        return f"{prefix}-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

    def append_treatment_log(
        self,
        record_id: str,
        date_str: str,
        student: str,
        subject: str,
        tooth_area: str,
        procedure: str,
        stage: str,
        supervisor: str,
        signature_status: str,
        notes: str,
        evidence_url: str,
    ) -> None:
        ccc_id = self.settings.registry["spreadsheets"]["ccc_tracker"]["id"]
        self._append_row(
            ccc_id,
            "'Treatment Log'!A:K",
            [
                record_id,
                date_str,
                student,
                subject,
                tooth_area,
                procedure,
                stage,
                supervisor,
                signature_status,
                notes,
                evidence_url,
            ],
        )

    def append_system_index(
        self,
        record_id: str,
        source: str,
        message_id: int,
        student: str,
        dest_type: str,
        folder_id: str,
        drive_file_id: str,
        status: str,
        notes: str,
    ) -> None:
        ccc_id = self.settings.registry["spreadsheets"]["ccc_tracker"]["id"]
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._append_row(
            ccc_id,
            "'_System_Index'!A:J",
            [
                record_id,
                ts,
                source,
                str(message_id),
                student,
                dest_type,
                folder_id,
                drive_file_id,
                status,
                notes,
            ],
        )

    def append_academic_event(
        self,
        event_id: str,
        date_str: str,
        subject: str,
        event_type: str,
        title: str,
        student: str,
        notes: str,
    ) -> None:
        dash_id = self.settings.registry["spreadsheets"]["dashboard"]["id"]
        self._append_row(
            dash_id,
            "'Academic Events'!A:H",
            [event_id, date_str, subject, event_type, title, student, "Upcoming", notes],
        )

    def update_signature_in_log(
        self, tooth_area: str | None, procedure: str | None, supervisor: str | None
    ) -> bool:
        ccc_id = self.settings.registry["spreadsheets"]["ccc_tracker"]["id"]
        res = (
            self.sheets.spreadsheets()
            .values()
            .get(spreadsheetId=ccc_id, range="'Treatment Log'!A4:K500")
            .execute()
        )
        rows = res.get("values", [])
        target_row_idx = None
        for idx in range(len(rows) - 1, -1, -1):
            row = rows[idx]
            r_tooth = row[4] if len(row) > 4 else ""
            r_proc = row[5] if len(row) > 5 else ""
            if tooth_area and tooth_area.lower() in r_tooth.lower():
                target_row_idx = idx + 4
                break
            if procedure and procedure.lower() in r_proc.lower():
                target_row_idx = idx + 4
                break
        if target_row_idx is None and rows:
            target_row_idx = len(rows) + 3

        if target_row_idx is None:
            return False

        updates = [
            {
                "range": f"'Treatment Log'!I{target_row_idx}",
                "values": [["Signed"]],
            }
        ]
        if supervisor:
            updates.append(
                {
                    "range": f"'Treatment Log'!H{target_row_idx}",
                    "values": [[supervisor]],
                }
            )
        self.sheets.spreadsheets().values().batchUpdate(
            spreadsheetId=ccc_id,
            body={"valueInputOption": "USER_ENTERED", "data": updates},
        ).execute()
        return True

    def read_records_context(self) -> dict[str, Any]:
        ccc_id = self.settings.registry["spreadsheets"]["ccc_tracker"]["id"]
        dash_id = self.settings.registry["spreadsheets"]["dashboard"]["id"]

        log_res = (
            self.sheets.spreadsheets()
            .values()
            .get(spreadsheetId=ccc_id, range="'Treatment Log'!A3:K200")
            .execute()
        ).get("values", [])

        ev_res = (
            self.sheets.spreadsheets()
            .values()
            .get(spreadsheetId=dash_id, range="'Academic Events'!A3:H100")
            .execute()
        ).get("values", [])

        def to_dicts(table: list[list[str]]) -> list[dict[str, str]]:
            if len(table) < 2:
                return []
            headers = table[0]
            out = []
            for row in table[1:]:
                if not any(cell.strip() for cell in row):
                    continue
                out.append({headers[i]: (row[i] if i < len(row) else "") for i in range(len(headers))})
            return out

        return {
            "ccc_treatment_log": to_dicts(log_res),
            "academic_events": to_dicts(ev_res),
        }
