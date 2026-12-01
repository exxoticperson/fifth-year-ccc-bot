"""Verification tests for authorization, idempotency, routing, and AI classification."""

from __future__ import annotations

import sys
from pathlib import Path

BOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BOT_DIR))

from config import load_settings
from google_workspace import WorkspaceClient
from schemas import BotAction
from state_db import StateDB


def test_authorization():
    s = load_settings()
    if s.karim_telegram_id:
        assert s.get_student_for_telegram_id(s.karim_telegram_id) == "Karim"
        assert s.is_authorized(s.karim_telegram_id) is True
    if s.hussein_telegram_id:
        assert s.get_student_for_telegram_id(s.hussein_telegram_id) == "Hussein"
        assert s.is_authorized(s.hussein_telegram_id) is True
    assert s.get_student_for_telegram_id(999999999) is None
    assert s.is_authorized(999999999) is False


def test_live_drive_access():
    s = load_settings()
    ws = WorkspaceClient(s)
    ok, msg = ws.verify_access()
    assert ok is True, f"Service Account Drive access failed: {msg}"


def test_idempotency(tmp_path: Path):
    db = StateDB(tmp_path / "test_state.db")
    assert db.is_update_processed(101) is False
    db.mark_update_processed(101, chat_id=1, message_id=55, student="Karim", record_id="CCC-TEST-1")
    assert db.is_update_processed(101) is True


def test_allowlisted_destination_routing():
    s = load_settings()
    ws = WorkspaceClient(s)

    cbct_action = BotAction(intent="upload_ccc_media", destination="ccc_cbct", media_role="cbct")
    fid, label, _ = ws.resolve_destination_folder(cbct_action)
    assert fid == s.registry["destinations"]["ccc_cbct"]
    assert "CBCT" in label

    preop_action = BotAction(intent="upload_ccc_media", destination="ccc_preop", media_role="photo")
    fid2, label2, _ = ws.resolve_destination_folder(preop_action)
    assert fid2 == s.registry["destinations"]["ccc_preop"]
    assert "Pre-operative" in label2

    quiz_action = BotAction(
        intent="upload_academic_doc",
        student="Karim",
        destination="portfolio_quizzes_exams",
    )
    fid3, _, _ = ws.resolve_destination_folder(quiz_action)
    assert fid3 == s.registry["destinations"]["karim_portfolio"]["quizzes_exams"]
