"""Telegram AI Assistant for Fifth Year Dental School (Karim & Hussein)."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import tempfile
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from ai_classifier import AIClassifier
from config import load_settings
from google_workspace import WorkspaceClient
from schemas import BotAction
from state_db import StateDB

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("fifth_year_bot")

SETTINGS = load_settings()
STATE_DB = StateDB(SETTINGS.state_db_path)
AI = AIClassifier(SETTINGS.gemini_api_key, model=SETTINGS.ai_model)
WORKSPACE = WorkspaceClient(SETTINGS)
STAGING_DIR = Path(tempfile.gettempdir()) / "fifth_year_bot_staging"
STAGING_DIR.mkdir(parents=True, exist_ok=True)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    student = SETTINGS.get_student_for_telegram_id(user.id)
    if not student:
        await update.message.reply_text(
            f"Unauthorized account.\nYour Telegram User ID is `{user.id}`.\n"
            "Ask Karim to add this ID to `.env` if you are Hussein.",
            parse_mode="Markdown",
        )
        return

    await update.message.reply_text(
        f"Welcome, {student}! Fifth Year Clinical Assistant is online.\n\n"
        "You can send:\n"
        "• Treatment updates (e.g. 'We did an RCT on upper 4 today, Karim performed it, supervisor signed')\n"
        "• Photos, radiographs, or CBCTs with a short caption\n"
        "• Academic screenshots, quizzes, grades, or exam dates\n"
        "• Questions (e.g. 'Which completed treatments are still unsigned?')\n\n"
        "Commands: /summary, /unsigned, /events, /status, /cancel",
    )


async def cmd_summary(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not SETTINGS.is_authorized(user.id):
        return
    await update.message.reply_text(WORKSPACE.get_live_summary(), parse_mode="Markdown")


async def cmd_unsigned(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not SETTINGS.is_authorized(user.id):
        return
    await update.message.reply_text(WORKSPACE.get_unsigned_procedures(), parse_mode="Markdown")


async def cmd_events(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not SETTINGS.is_authorized(user.id):
        return
    await update.message.reply_text(WORKSPACE.get_upcoming_events(), parse_mode="Markdown")


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not SETTINGS.is_authorized(user.id):
        return
    ok, msg = WORKSPACE.verify_access()
    state = "OK" if ok else f"ERROR ({msg})"
    await update.message.reply_text(f"Drive & Sheets Status: {state}\nAI Model: {SETTINGS.ai_model}")


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    user = update.effective_user
    if not chat or not user or not SETTINGS.is_authorized(user.id):
        return
    STATE_DB.clear_pending(chat.id)
    await update.message.reply_text("Pending clarification cleared.")


async def _download_telegram_media(update: Update) -> tuple[Path | None, str | None, str | None]:
    msg = update.message
    if not msg:
        return None, None, None

    if msg.document:
        tg_file = await msg.document.get_file()
        filename = msg.document.file_name or f"doc_{msg.message_id}"
        mime = msg.document.mime_type or "application/octet-stream"
    elif msg.photo:
        photo = msg.photo[-1]
        tg_file = await photo.get_file()
        filename = f"photo_{msg.message_id}.jpg"
        mime = "image/jpeg"
    elif msg.video:
        tg_file = await msg.video.get_file()
        filename = msg.video.file_name or f"video_{msg.message_id}.mp4"
        mime = msg.video.mime_type or "video/mp4"
    else:
        return None, None, None

    local_path = STAGING_DIR / f"{msg.message_id}_{filename}"
    await tg_file.download_to_drive(custom_path=str(local_path))
    return local_path, filename, mime


async def _execute_action(
    chat_id: int,
    message_id: int,
    sender_student: str,
    action: BotAction,
    media_path: Path | None,
    media_filename: str | None,
    media_mime: str | None,
    reply_fn,
) -> str | None:
    """Execute a validated BotAction deterministically. Returns record_id on completion."""
    today_str = action.date or date.today().isoformat()
    record_id = WORKSPACE.new_record_id("CCC")

    if action.intent == "greeting_or_help":
        await reply_fn(
            f"Hey {sender_student}! Ready when you are.\n\n"
            "Send me:\n"
            "• A procedure update (e.g. 'Karim did an RCT on upper 4 today, signed')\n"
            "• Photos/radiographs/CBCT (tip: send as File for full uncompressed quality)\n"
            "• Quizzes, grades, or exam dates\n"
            "• Or use /summary, /unsigned, /events"
        )
        return None

    if action.intent == "query_records":
        ctx = WORKSPACE.read_records_context()
        answer = AI.answer_query(action.query_question or "", ctx)
        await reply_fn(answer)
        return record_id

    if action.intent == "update_signature":
        updated = WORKSPACE.update_signature_in_log(
            action.tooth_area, action.procedure, action.supervisor
        )
        if updated:
            await reply_fn(
                f"Signature updated to Signed for {action.tooth_area or action.procedure or 'latest entry'}."
            )
        else:
            await reply_fn("Could not find a matching procedure in the Treatment Log to mark as Signed.")
        return record_id

    if action.intent == "log_academic_event":
        ev_id = WORKSPACE.new_record_id("EVT")
        WORKSPACE.append_academic_event(
            event_id=ev_id,
            date_str=today_str,
            subject=action.subject or "General",
            event_type=action.academic_event_type or "Announcement",
            title=action.academic_title or action.notes or "Academic Event",
            student=action.student or "Both",
            notes=action.notes or "",
        )
        await reply_fn(
            f"Academic event recorded:\n"
            f"• Type: {action.academic_event_type or 'Event'}\n"
            f"• Date: {today_str}\n"
            f"• Title: {action.academic_title or action.notes}"
        )
        return ev_id

    # Handle file upload (media or document)
    uploaded_file_id = ""
    uploaded_url = ""
    dest_folder_id = ""
    dest_label = ""
    session_url = ""

    if media_path and media_path.exists():
        if not action.destination:
            action.destination = "extras_to_be_sorted"
        dest_folder_id, dest_label, session_url = WORKSPACE.resolve_destination_folder(action)
        uploaded_file_id, uploaded_url = WORKSPACE.upload_file(
            media_path, media_filename or media_path.name, media_mime, dest_folder_id
        )
        try:
            media_path.unlink(missing_ok=True)
        except OSError:
            pass

    # Handle CCC treatment log entry
    if action.intent in ("log_ccc_procedure", "upload_ccc_media"):
        subject = action.subject or "General"
        tooth = action.tooth_area or "Unspecified"
        procedure = action.procedure or "Clinical Session"
        operator = action.student or sender_student
        stage = action.treatment_stage or "Ongoing"
        sig = action.signature_status or "Pending"
        supervisor = action.supervisor or ""

        if not session_url:
            sess = WORKSPACE.get_or_create_treatment_session(today_str, subject, tooth, procedure)
            session_url = sess["session_url"]
            dest_folder_id = sess["session_id"]
            dest_label = f"01 — CCC / Treatment Sessions / {sess['session_name']}"

        try:
            if action.intent == "log_ccc_procedure" or (action.procedure and action.tooth_area):
                WORKSPACE.append_treatment_log(
                    record_id=record_id,
                    date_str=today_str,
                    student=operator,
                    subject=subject,
                    tooth_area=tooth,
                    procedure=procedure,
                    stage=stage,
                    supervisor=supervisor,
                    signature_status=sig,
                    notes=action.notes or "",
                    evidence_url=session_url,
                )
            WORKSPACE.append_system_index(
                record_id=record_id,
                source="Telegram",
                message_id=message_id,
                student=operator,
                dest_type=action.destination or "ccc_treatment_session",
                folder_id=dest_folder_id,
                drive_file_id=uploaded_file_id,
                status="Success",
                notes=action.notes or procedure,
            )
        except Exception as exc:
            logger.exception("Sheets update failed after Drive operation")
            await reply_fn(
                f"Partial operation warning:\n"
                f"• Drive folder: {dest_label}\n"
                f"• Uploaded file: {uploaded_url or 'N/A'}\n"
                f"• Sheets update FAILED: {exc}\n"
                "Please retry or check Sheets permissions."
            )
            return None

        lines = [
            "Recorded successfully:",
            f"CCC -> {subject} -> {tooth}",
            f"Operator: {operator}",
            f"Procedure: {procedure} ({stage})",
            f"Supervisor signature: {sig}",
            f"Folder: {dest_label}",
        ]
        if uploaded_url:
            lines.append(f"File: {uploaded_url}")
        await reply_fn("\n".join(lines))
        return record_id

    # Academic document upload confirmation
    if uploaded_file_id:
        WORKSPACE.append_system_index(
            record_id=record_id,
            source="Telegram",
            message_id=message_id,
            student=action.student or sender_student,
            dest_type=action.destination or "extras",
            folder_id=dest_folder_id,
            drive_file_id=uploaded_file_id,
            status="Success",
            notes=action.academic_title or media_filename or "",
        )
        await reply_fn(
            f"Uploaded successfully:\n"
            f"• Student: {action.student or sender_student}\n"
            f"• Folder: {dest_label}\n"
            f"• File: {uploaded_url}"
        )
        return record_id

    await reply_fn("Nothing to record. Could you clarify what you'd like me to log or upload?")
    return None


async def _send_clarification(
    chat_id: int,
    user_id: int,
    text: str,
    media_path: Path | None,
    media_filename: str | None,
    media_mime: str | None,
    action: BotAction,
    reply_fn,
) -> None:
    STATE_DB.save_pending(
        chat_id=chat_id,
        user_id=user_id,
        original_text=text,
        media_path=str(media_path) if media_path else None,
        media_filename=media_filename,
        media_mime=media_mime,
        partial_action=action.model_dump(),
    )
    markup = None
    if action.clarification_options:
        buttons = [
            [InlineKeyboardButton(opt, callback_data=f"clarify:{opt}")]
            for opt in action.clarification_options[:4]
        ]
        markup = InlineKeyboardMarkup(buttons)
    await reply_fn(
        action.clarification_question or "Could you clarify the missing details?",
        reply_markup=markup,
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    msg = update.message
    if not user or not chat or not msg:
        return

    sender_student = SETTINGS.get_student_for_telegram_id(user.id)
    if not sender_student:
        await msg.reply_text(
            f"Access denied. Your Telegram ID `{user.id}` is not authorized.",
            parse_mode="Markdown",
        )
        return

    if STATE_DB.is_update_processed(update.update_id):
        logger.info("Duplicate update %s ignored.", update.update_id)
        return

    text = msg.text or msg.caption or ""
    is_compressed_photo = bool(msg.photo and not msg.document)
    media_path, media_filename, media_mime = await _download_telegram_media(update)

    # Fast-path for Telegram Media Groups (albums): reuse the first item's resolved folder
    if msg.media_group_id and not text:
        await asyncio.sleep(1.5)
        cached_group = STATE_DB.get_media_group(msg.media_group_id)
        if cached_group and media_path and media_path.exists():
            uploaded_id, uploaded_url = WORKSPACE.upload_file(
                media_path, media_filename or media_path.name, media_mime, cached_group["folder_id"]
            )
            media_path.unlink(missing_ok=True)
            rec_id = WORKSPACE.new_record_id("CCC")
            WORKSPACE.append_system_index(
                record_id=rec_id,
                source="Telegram",
                message_id=msg.message_id,
                student=cached_group["student"],
                dest_type=cached_group["dest_type"],
                folder_id=cached_group["folder_id"],
                drive_file_id=uploaded_id,
                status="Success",
                notes=f"Album item ({media_filename})",
            )
            STATE_DB.mark_update_processed(
                update.update_id, chat.id, msg.message_id, sender_student, rec_id
            )
            await msg.reply_text(f"Added `{media_filename}` to {cached_group['dest_label']}", parse_mode="Markdown")
            return

    pending = STATE_DB.get_pending(chat.id)
    prior_ctx = None
    if pending and not media_path:
        prior_ctx = (
            f"Original message: {pending['original_text']}\n"
            f"Previous partial parse: {pending['partial_action_json']}"
        )
        if pending["media_path"]:
            media_path = Path(pending["media_path"])
            media_filename = pending["media_filename"]
            media_mime = pending["media_mime"]
        STATE_DB.clear_pending(chat.id)
    else:
        recent_sess = STATE_DB.get_recent_session(chat.id)
        if recent_sess:
            prior_ctx = f"Recent session in this chat (last 2h): {recent_sess}"

    status_msg = await msg.reply_text("⏳ Processing...")
    action = AI.classify_message(
        text=text,
        sender_student=sender_student,
        has_media=media_path is not None,
        media_filename=media_filename,
        media_mime=media_mime,
        conversation_context=prior_ctx,
    )

    if action.intent == "clarify":
        await status_msg.delete()
        await _send_clarification(
            chat.id, user.id, text, media_path, media_filename, media_mime, action, msg.reply_text
        )
        return

    await status_msg.delete()
    # If part of a media group, cache destination folder for subsequent album items
    if msg.media_group_id and action.destination:
        try:
            f_id, f_label, s_url = WORKSPACE.resolve_destination_folder(action)
            STATE_DB.save_media_group(
                msg.media_group_id,
                f_id,
                f_label,
                s_url,
                action.student or sender_student,
                action.destination,
            )
        except Exception:
            pass

    rec_id = await _execute_action(
        chat.id,
        msg.message_id,
        sender_student,
        action,
        media_path,
        media_filename,
        media_mime,
        msg.reply_text,
    )
    if rec_id:
        if action.subject and action.tooth_area:
            STATE_DB.save_recent_session(
                chat.id,
                f"{action.date or date.today().isoformat()} | {action.student or sender_student} | {action.subject} | {action.tooth_area} | {action.procedure or ''}",
            )
        if is_compressed_photo and action.intent in ("upload_ccc_media", "log_ccc_procedure"):
            await msg.reply_text(
                "Tip: Next time, send clinical photos as a *File* in Telegram to preserve full uncompressed RAW/DNG quality.",
                parse_mode="Markdown",
            )
        STATE_DB.mark_update_processed(
            update.update_id, chat.id, msg.message_id, sender_student, rec_id
        )


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data or not query.from_user:
        return
    await query.answer()

    sender_student = SETTINGS.get_student_for_telegram_id(query.from_user.id)
    if not sender_student:
        return

    chat_id = query.message.chat_id
    pending = STATE_DB.get_pending(chat_id)
    if not pending:
        await query.edit_message_text("No pending clarification found.")
        return

    answer_text = query.data.replace("clarify:", "", 1)
    STATE_DB.clear_pending(chat_id)

    media_path = Path(pending["media_path"]) if pending["media_path"] else None
    prior_ctx = (
        f"Original message: {pending['original_text']}\n"
        f"Previous partial parse: {pending['partial_action_json']}"
    )

    action = AI.classify_message(
        text=answer_text,
        sender_student=sender_student,
        has_media=media_path is not None,
        media_filename=pending["media_filename"],
        media_mime=pending["media_mime"],
        conversation_context=prior_ctx,
    )

    if action.intent == "clarify":
        await _send_clarification(
            chat_id,
            query.from_user.id,
            f"{pending['original_text']} | {answer_text}",
            media_path,
            pending["media_filename"],
            pending["media_mime"],
            action,
            query.message.reply_text,
        )
        return

    rec_id = await _execute_action(
        chat_id,
        query.message.message_id,
        sender_student,
        action,
        media_path,
        pending["media_filename"],
        pending["media_mime"],
        query.message.reply_text,
    )
    if rec_id:
        STATE_DB.mark_update_processed(
            update.update_id, chat_id, query.message.message_id, sender_student, rec_id
        )


def _start_health_server_if_needed() -> None:
    port_str = os.getenv("PORT", "").strip()
    if not port_str:
        return
    port = int(port_str)

    class _HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")

        def log_message(self, format, *args):
            return

    server = HTTPServer(("0.0.0.0", port), _HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    logger.info("Health server listening on port %s", port)


def main() -> None:
    _start_health_server_if_needed()
    app = Application.builder().token(SETTINGS.telegram_bot_token).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("summary", cmd_summary))
    app.add_handler(CommandHandler("unsigned", cmd_unsigned))
    app.add_handler(CommandHandler("events", cmd_events))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("cancel", cmd_cancel))
    app.add_handler(CallbackQueryHandler(handle_callback, pattern=r"^clarify:"))
    app.add_handler(
        MessageHandler(
            filters.TEXT | filters.PHOTO | filters.Document.ALL | filters.VIDEO,
            handle_message,
        )
    )
    logger.info("Starting @khCCCbot polling...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
