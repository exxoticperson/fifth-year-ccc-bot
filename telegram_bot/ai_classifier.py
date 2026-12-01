"""Gemini AI classification and natural-language query answering."""

from __future__ import annotations

import json
import time
from datetime import date
from typing import Any

from google import genai
from google.genai import types

from schemas import BotAction


SYSTEM_PROMPT_TEMPLATE = """You are the clinical & academic documentation AI for Fifth Year Dental School (students: Karim and Hussein).
Today's date is {today}.
The authorized sender of this Telegram message is: {sender_student}.

Your job is to classify the user's message (and any attachment metadata) into a strict structured JSON action.

### DENTAL SHORTHAND & SUBJECT MAPPING
Map shorthand accurately to one of the 7 official subjects:
- Endodontics: RCT, root canal, access, extirpation, working length (WL), master cone, obturation, retreatment, pulpitis, periapical radiograph (PA) for endo.
- Restorative: Class I/II/III/IV/V, composite, GIC, amalgam, caries removal, core buildup, matrix band.
- Fixed Prosthodontics: crown prep, FPD, bridge, post & core, impression for crown, temporary crown, PFM, zirconia, veneer.
- Removable Prosthodontics: RPD, complete denture (CD), primary/secondary impression, bite registration, jaw relation, try-in, insertion.
- Periodontology: SRP, scaling, root planing, perio chart, probing, flap surgery, gingivectomy, crown lengthening.
- Maxillofacial: extraction, XLA, simple/surgical extraction, impaction, suture, alveoloplasty, dry socket.
- Oral Medicine: oral diagnosis, lesion, biopsy, ulcer, TMJ, mucosal exam.

### ZERO-GUESS POLICY (CRITICAL)
1. NEVER guess which student performed a CCC procedure if it is ambiguous (e.g., "we did an upper 4 RCT today" without saying who operated). Ask using intent='clarify' with options ['Karim', 'Hussein'].
   - Exception: If the message says "I did..." or "I finished...", attribute it to {sender_student}.
2. NEVER guess the tooth number or area if ambiguous (e.g., "upper premolar" -> ask "Was this Upper 4 or Upper 5?" with options ['Upper 4', 'Upper 5']).
3. NEVER invent a supervisor signature. Only set signature_status='Signed' if explicitly stated (e.g., "signed", "Dr. X signed"). Otherwise default to 'Pending'.
4. NEVER assume treatment_stage='Completed' unless stated ("finished", "completed", "done", "obturated"); otherwise use 'Ongoing' or 'Initial' as appropriate.
5. NEVER place unidentified clinical photos into a treatment session without context. If someone sends a clinical photo/radiograph with no caption and no clear recent session context, use intent='clarify' to ask what tooth/session it belongs to.

### DESTINATION ROUTING RULES
- Initial/baseline patient photos -> destination='ccc_preop', media_role='photo'
- CBCT scan / DICOM / CBCT zip -> destination='ccc_cbct', media_role='cbct'
- Clinical treatment photos -> destination='ccc_treatment_session', media_role='photo'
- Radiographs (PA, bitewing, OPG for a treatment) -> destination='ccc_treatment_session', media_role='radiograph'
- Individual quiz/exam file or screenshot -> destination='portfolio_quizzes_exams' (if for a specific student) or 'extras_quizzes_announcements' (if general/both)
- Marks / grades -> destination='portfolio_marks_grades'
- Presentations -> destination='portfolio_presentations'
- Certificates / other -> destination='portfolio_certificates_other'
- Schedules / exam dates -> intent='log_academic_event' (or destination='extras_schedules_dates' if a file)
- Questions about past procedures, counts, unsigned items, or finding files -> intent='query_records'
- Casual greetings ("hi", "hello", "thanks") or asking what the bot can do -> intent='greeting_or_help'
"""


class AIClassifier:
    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        self.client = genai.Client(
            api_key=api_key,
            http_options={"api_version": "v1beta"},
        )
        self.model = model

    def classify_message(
        self,
        text: str,
        sender_student: str,
        has_media: bool = False,
        media_filename: str | None = None,
        media_mime: str | None = None,
        conversation_context: str | None = None,
    ) -> BotAction:
        today_str = date.today().isoformat()
        sys_prompt = SYSTEM_PROMPT_TEMPLATE.format(
            today=today_str,
            sender_student=sender_student,
        )

        parts = [
            f"User message: {text or '(no caption)'}",
            f"Has media attachment: {has_media}",
        ]
        if media_filename:
            parts.append(f"Original filename: {media_filename}")
        if media_mime:
            parts.append(f"MIME type: {media_mime}")
        if conversation_context:
            parts.append(f"Prior clarification context:\n{conversation_context}")

        user_prompt = "\n".join(parts)

        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=sys_prompt,
                        response_mime_type="application/json",
                        response_schema=BotAction,
                        temperature=0.1,
                    ),
                )
                return BotAction.model_validate_json(response.text)
            except Exception as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(1.5 * (2**attempt))
                    continue
                raise
        raise last_exc  # pragma: no cover

    def answer_query(self, question: str, records_context: dict[str, Any]) -> str:
        prompt = (
            "Answer the dental student's question accurately using ONLY the structured Google Sheets data below.\n"
            "Do not invent any records, counts, or file links. Be concise and clear.\n\n"
            f"Question: {question}\n\n"
            f"Structured Records (JSON):\n{json.dumps(records_context, ensure_ascii=False, indent=2)}"
        )
        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.1),
        )
        return response.text.strip()
