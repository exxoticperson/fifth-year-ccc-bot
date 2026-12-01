"""Configuration and deterministic Drive/Sheets registry loader."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BOT_DIR = Path(__file__).resolve().parent
load_dotenv(BOT_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    gemini_api_key: str
    ai_model: str
    karim_telegram_id: int | None
    hussein_telegram_id: int | None
    service_account_file: Path
    service_account_json: str | None
    registry_path: Path
    state_db_path: Path
    registry: dict[str, Any]

    def get_student_for_telegram_id(self, user_id: int) -> str | None:
        if self.karim_telegram_id and user_id == self.karim_telegram_id:
            return "Karim"
        if self.hussein_telegram_id and user_id == self.hussein_telegram_id:
            return "Hussein"
        return None

    def is_authorized(self, user_id: int) -> bool:
        return self.get_student_for_telegram_id(user_id) is not None


def _parse_optional_int(val: str | None) -> int | None:
    if not val or not val.strip():
        return None
    return int(val.strip())


def load_settings() -> Settings:
    sa_rel = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "service_account.json")
    reg_rel = os.getenv("DRIVE_REGISTRY_PATH", "../config/drive_registry.json")
    db_rel = os.getenv("STATE_DB_PATH", "bot_state.db")

    sa_path = (BOT_DIR / sa_rel).resolve()
    reg_path = (BOT_DIR / reg_rel).resolve()
    db_path = (BOT_DIR / db_rel).resolve()

    with open(reg_path, "r", encoding="utf-8") as f:
        registry = json.load(f)

    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        ai_model=os.getenv("AI_MODEL", "gemini-2.5-flash").strip(),
        karim_telegram_id=_parse_optional_int(os.getenv("KARIM_TELEGRAM_ID")),
        hussein_telegram_id=_parse_optional_int(os.getenv("HUSSEIN_TELEGRAM_ID")),
        service_account_file=sa_path,
        service_account_json=os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip() or None,
        registry_path=reg_path,
        state_db_path=db_path,
        registry=registry,
    )
