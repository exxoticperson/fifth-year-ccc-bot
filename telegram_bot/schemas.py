"""Strict Pydantic schemas for deterministic AI classification."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


SubjectType = Literal[
    "Restorative",
    "Endodontics",
    "Fixed Prosthodontics",
    "Removable Prosthodontics",
    "Periodontology",
    "Maxillofacial",
    "Oral Medicine",
]

StudentType = Literal["Karim", "Hussein"]
StageType = Literal["Initial", "Ongoing", "Completed"]
SignatureType = Literal["Pending", "Signed"]

DestinationType = Literal[
    "ccc_treatment_session",
    "ccc_preop",
    "ccc_cbct",
    "portfolio_quizzes_exams",
    "portfolio_marks_grades",
    "portfolio_presentations",
    "portfolio_certificates_other",
    "extras_quizzes_announcements",
    "extras_schedules_dates",
    "extras_general_info",
    "extras_to_be_sorted",
]

IntentType = Literal[
    "log_ccc_procedure",
    "upload_ccc_media",
    "upload_academic_doc",
    "log_academic_event",
    "update_signature",
    "query_records",
    "clarify",
    "greeting_or_help",
]


class BotAction(BaseModel):
    intent: IntentType = Field(
        description="Primary action to execute. Use 'clarify' whenever any required detail is missing or ambiguous."
    )
    student: StudentType | None = Field(
        default=None,
        description="Operating or owning student ('Karim' or 'Hussein'). Never guess if ambiguous.",
    )
    subject: SubjectType | None = Field(
        default=None,
        description="Official dental specialty. Must be one of the 7 allowed subjects if clinical/academic.",
    )
    date: str | None = Field(
        default=None,
        description="YYYY-MM-DD date. Use today's date only if implied ('today') or explicitly stated.",
    )
    tooth_area: str | None = Field(
        default=None,
        description="Tooth or anatomical area (e.g., 'Upper 4', '14', 'Lower 6'). Never guess between teeth.",
    )
    procedure: str | None = Field(
        default=None,
        description="Concise standardized clinical procedure name (e.g., 'Root Canal Treatment', 'Class II Composite').",
    )
    treatment_stage: StageType | None = Field(
        default=None,
        description="'Initial', 'Ongoing', or 'Completed'. Do not assume Completed unless stated.",
    )
    signature_status: SignatureType | None = Field(
        default=None,
        description="'Signed' only if explicitly stated supervisor signed; otherwise 'Pending'.",
    )
    supervisor: str | None = Field(
        default=None,
        description="Supervising clinician name if mentioned.",
    )
    notes: str | None = Field(
        default=None,
        description="Additional clinical or academic notes.",
    )
    destination: DestinationType | None = Field(
        default=None,
        description="Allowlisted destination folder key for media/document uploads.",
    )
    media_role: Literal["photo", "radiograph", "cbct", "document"] | None = Field(
        default=None,
        description="For CCC treatment sessions, distinguishes 'photo' (Photos/) vs 'radiograph' (Radiographs/).",
    )
    academic_event_type: Literal["Quiz", "Exam", "Presentation", "Deadline", "Announcement"] | None = Field(
        default=None,
        description="Type of academic event if intent is 'log_academic_event'.",
    )
    academic_title: str | None = Field(
        default=None,
        description="Short title for academic file or event (e.g., 'Restorative Quiz 01').",
    )
    query_question: str | None = Field(
        default=None,
        description="User's question if intent is 'query_records'.",
    )
    clarification_question: str | None = Field(
        default=None,
        description="Concise 1-sentence question if intent is 'clarify'.",
    )
    clarification_options: list[str] = Field(
        default_factory=list,
        description="2-4 short button labels for the user to tap if intent is 'clarify' (e.g., ['Upper 4', 'Upper 5']).",
    )
