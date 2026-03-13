from datetime import datetime, timedelta, timezone
from bson import ObjectId
from app.config import settings
from app.db import get_db
from app.services.excel_logger import update_tracker
from app.services.messages import get_text
from app.services.twilio_service import make_voice_call, send_whatsapp

NO_REASON_MAP = {
    "1": "lane_issue",
    "2": "commercial_issue",
    "3": "capacity_unavailable",
    "4": "documents_or_emd_issue",
    "5": "other",
}


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def _add_minutes(minutes: int):
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def _safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _parse_iso_datetime(value: str | None):
    if not value:
        return None
    try:
        normalized = str(value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def _collection():
    return get_db()["Transporter"]


def _json_safe(value):
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def _business_id(transporter: dict):
    if not transporter:
        return None
    return str(
        transporter.get("transporter_id")
        or transporter.get("transporterCode")
        or transporter.get("_id")
    )


def _preferred_language(transporter: dict):
    # Do not rely on Mongo's reserved text-index language override field.
    return transporter.get("preferredLanguage") or transporter.get("language") or "en"


def _lookup_query(transporter_id: str):
    query_or = [
        {"transporter_id": transporter_id},
        {"transporterCode": transporter_id},
    ]
    if ObjectId.is_valid(transporter_id):
        query_or.append({"_id": ObjectId(transporter_id)})
    return {"$or": query_or}


def _normalize_phone(number: str | None):
    if not number:
        return None
    return str(number).replace("whatsapp:", "").strip()


def _contact_candidates(transporter: dict):
    contacts = []

    # Preferred shape used by the current app.
    for poc in transporter.get("pocs") or []:
        phone = _normalize_phone(poc.get("phone"))
        whatsapp = _normalize_phone(poc.get("whatsapp"))
        if phone or whatsapp:
            contacts.append({
                "name": poc.get("name"),
                "phone": phone,
                "whatsapp": whatsapp,
            })

    # Legacy/imported shape from transporter profile documents.
    for contact in transporter.get("contact_information") or []:
        phone = _normalize_phone(contact.get("contact_number"))
        if phone:
            contacts.append({
                "name": contact.get("name") or contact.get("poc"),
                "phone": phone,
                "whatsapp": phone,
            })

    return contacts


def serialize(doc):
    if not doc:
        return None
    safe = _json_safe(doc)
    mongo_id = safe.pop("_id", None)
    if mongo_id:
        safe["id"] = mongo_id

    # Keep API payload shape stable while supporting snake_case records.
    if "transporter_id" in safe and "transporterCode" not in safe:
        safe["transporterCode"] = safe["transporter_id"]
    if "transporterCode" in safe and "transporter_id" not in safe:
        safe["transporter_id"] = safe["transporterCode"]
    if "transporter_name" in safe and "transporterName" not in safe:
        safe["transporterName"] = safe["transporter_name"]
    if "transporterName" in safe and "transporter_name" not in safe:
        safe["transporter_name"] = safe["transporterName"]
    if "preferredLanguage" in safe and "language" not in safe:
        safe["language"] = safe["preferredLanguage"]
    return safe


def get_transporter(transporter_id: str):
    return _collection().find_one(_lookup_query(transporter_id))


def save_transporter(transporter: dict):
    _collection().replace_one({"_id": transporter["_id"]}, transporter)
    update_tracker(transporter)
    return transporter


def create_transporter(payload: dict):
    now = _now_iso()

    # Normalize key naming so writes can work with both camelCase and snake_case.
    if payload.get("transporter_id") and not payload.get("transporterCode"):
        payload["transporterCode"] = payload["transporter_id"]
    if payload.get("transporterCode") and not payload.get("transporter_id"):
        payload["transporter_id"] = payload["transporterCode"]
    if payload.get("transporter_name") and not payload.get("transporterName"):
        payload["transporterName"] = payload["transporter_name"]
    if payload.get("transporterName") and not payload.get("transporter_name"):
        payload["transporter_name"] = payload["transporterName"]

    # `language` conflicts with Mongo text-index language override semantics.
    if payload.get("language") and not payload.get("preferredLanguage"):
        payload["preferredLanguage"] = payload["language"]
    payload.pop("language", None)

    payload.setdefault("interested", "unknown")
    payload.setdefault("workflowStage", "initial_contact")
    payload.setdefault("activePocIndex", 0)
    payload.setdefault("callAttemptsOnCurrentPoc", 0)
    payload.setdefault("totalCallAttempts", 0)
    payload.setdefault("interactions", [])
    payload.setdefault("thankYouSent", False)
    payload.setdefault("rfqDocumentsSubmitted", False)
    payload.setdefault("extensionRequested", False)
    payload.setdefault("emdRolloverRequested", False)
    payload["createdAt"] = now
    payload["updatedAt"] = now
    inserted = _collection().insert_one(payload)
    transporter = _collection().find_one({"_id": inserted.inserted_id})
    update_tracker(transporter)
    return serialize(transporter)


def _report_contact(transporter: dict):
    answered_contact = _find_contact_by_phone(
        transporter,
        transporter.get("lastAnsweredPocPhone"),
    )
    if answered_contact:
        return answered_contact

    # Imported DB records often have the correct contact name only in
    # `contact_information`, while `pocs` may be incomplete or malformed.
    legacy_contacts = transporter.get("contact_information") or []
    if legacy_contacts:
        legacy = legacy_contacts[0] or {}
        return {
            "name": legacy.get("name") or legacy.get("poc") or "",
            "phone": _normalize_phone(legacy.get("contact_number")),
            "whatsapp": _normalize_phone(legacy.get("contact_number")),
        }

    current_poc = get_current_poc(transporter)
    if current_poc:
        return current_poc

    return {"name": "", "phone": "", "whatsapp": ""}


def _report_response_summary(transporter: dict):
    interested_value = str(transporter.get("interested") or "unknown").strip().lower()
    if interested_value not in {"yes", "no", "unknown"}:
        interested_value = "unknown"

    reason_code = transporter.get("notInterestedReasonCode") or ""
    reason_text = transporter.get("notInterestedReasonText") or ""

    # Show only the latest summary state. If the transporter is currently
    # interested or unknown, older not-interested reasons should not remain
    # visible in the report.
    if interested_value != "no":
        reason_code = ""
        reason_text = ""

    return {
        "interested": interested_value.capitalize(),
        "reason_code": reason_code,
        "reason_text": reason_text,
    }


def generate_report() -> bytes:
    """Return an Excel workbook (bytes) summarising every transporter's response."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    docs = list(_collection().find({}).sort([("updatedAt", -1), ("_id", -1)]))

    wb = Workbook()
    ws = wb.active
    ws.title = "Transporter Responses"

    headers = [
        "Transporter Code",
        "Transporter Name",
        "POC Name",
        "POC Phone",
        "Language",
        "Interested",
        "Not Interested Reason",
        "Not Interested Detail",
        "Workflow Stage",
        "Total Call Attempts",
        "Last Call At",
        "EMD Available",
        "EMD Waiver",
        "Ratecard Submitted",
        "Extension Requested",
        "Extension Till",
        "Updated At",
    ]

    # Header style
    header_fill = PatternFill("solid", fgColor="1F3864")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    thin = Side(style="thin", color="CCCCCC")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border

    ws.row_dimensions[1].height = 30

    # Alternate row fill
    light_fill = PatternFill("solid", fgColor="EEF2FF")

    NO_REASON_LABELS = {
        "lane_issue": "Lane Issue",
        "commercial_issue": "Commercial Issue",
        "capacity_unavailable": "Capacity Unavailable",
        "documents_or_emd_issue": "Documents/EMD Issue",
        "other": "Other",
    }

    for row_idx, doc in enumerate(docs, 2):
        poc = _report_contact(doc)
        response_summary = _report_response_summary(doc)

        code = doc.get("transporterCode") or doc.get("transporter_id") or ""
        name = doc.get("transporterName") or doc.get("transporter_name") or ""
        lang_raw = doc.get("preferredLanguage") or doc.get("language") or ""
        lang = "Hindi" if lang_raw == "hi" else ("English" if lang_raw == "en" else lang_raw)
        interested = response_summary["interested"]
        reason_code = response_summary["reason_code"]
        reason_label = NO_REASON_LABELS.get(reason_code, reason_code)
        reason_text = response_summary["reason_text"]

        row_data = [
            code,
            name,
            poc.get("name") or "",
            poc.get("phone") or "",
            lang,
            interested,
            reason_label,
            reason_text,
            doc.get("workflowStage") or "",
            doc.get("totalCallAttempts", 0),
            doc.get("lastCallAt") or "",
            "Yes" if doc.get("emdAvailable") else "No",
            "Yes" if doc.get("emdWaiverAvailable") else "No",
            "Yes" if doc.get("ratecardSubmitted") else "No",
            "Yes" if doc.get("extensionRequested") else "No",
            doc.get("extensionRequestedTill") or "",
            doc.get("updatedAt") or "",
        ]

        fill = light_fill if row_idx % 2 == 0 else None
        for col_idx, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = border
            cell.alignment = Alignment(vertical="center", wrap_text=False)
            if fill:
                cell.fill = fill

            # Colour-code the Interested column
            if col_idx == 6:
                if value == "Yes":
                    cell.font = Font(color="1A7A1A", bold=True)
                elif value == "No":
                    cell.font = Font(color="B22222", bold=True)

    # Auto-fit column widths (approximate)
    col_widths = [16, 30, 24, 18, 12, 12, 26, 30, 20, 10, 24, 14, 12, 16, 18, 22, 24]
    for col_idx, width in enumerate(col_widths, 1):
        ws.column_dimensions[ws.cell(1, col_idx).column_letter].width = width

    # Freeze header row
    ws.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


def list_transporters(search: str | None = None):
    if not search or not search.strip():
        return []

    query: dict = {}
    pattern = {"$regex": search.strip(), "$options": "i"}
    query["$or"] = [
        {"transporter_id": pattern},
        {"transporterCode": pattern},
        {"transporter_name": pattern},
        {"transporterName": pattern},
    ]
    docs = list(
        _collection().find(query).sort([
            ("updatedAt", -1),
            ("createdAt", -1),
            ("_id", -1),
        ]).limit(50)
    )
    return [serialize(doc) for doc in docs]


def get_current_poc(transporter: dict):
    pocs = _contact_candidates(transporter)
    idx = transporter.get("activePocIndex", 0)
    return pocs[idx] if 0 <= idx < len(pocs) else None


def _find_contact_by_phone(transporter: dict, number: str | None):
    normalized = _normalize_phone(number)
    if not normalized:
        return None
    for contact in _contact_candidates(transporter):
        if contact.get("phone") == normalized or contact.get("whatsapp") == normalized:
            return contact
    return None


def log_interaction(transporter: dict, interaction: dict):
    interaction.setdefault("createdAt", _now_iso())
    transporter.setdefault("interactions", []).append(interaction)
    transporter["updatedAt"] = _now_iso()
    save_transporter(transporter)


def trigger_initial_call(transporter_id: str):
    transporter = get_transporter(transporter_id)
    if not transporter:
        raise ValueError("Transporter not found")

    poc = get_current_poc(transporter)
    if not poc or not poc.get("phone"):
        raise ValueError("No active POC phone available")

    transporter["totalCallAttempts"] = _safe_int(transporter.get("totalCallAttempts"), 0) + 1
    transporter["callAttemptsOnCurrentPoc"] = _safe_int(transporter.get("callAttemptsOnCurrentPoc"), 0) + 1
    transporter["activePocIndex"] = _safe_int(transporter.get("activePocIndex"), 0)
    # Start a fresh no-answer retry sequence for this newly triggered call.
    transporter["retryAttemptCount"] = 0
    transporter["lastCallAt"] = _now_iso()
    transporter["nextCallDueAt"] = None
    transporter["updatedAt"] = _now_iso()
    save_transporter(transporter)

    call = make_voice_call(
        to=poc["phone"],
        transporter_id=_business_id(transporter),
        poc_index=transporter.get("activePocIndex", 0),
        stage=transporter.get("workflowStage", "initial_contact"),
    )
    sid = getattr(call, "sid", None) if not isinstance(call, dict) else call.get("sid")
    return {"sid": sid}


def mark_call_no_answer(transporter_id: str):
    transporter = get_transporter(transporter_id)
    if not transporter:
        return None

    contacts = _contact_candidates(transporter)
    active_idx = _safe_int(transporter.get("activePocIndex"), 0)
    retry_count = _safe_int(transporter.get("retryAttemptCount"), 0) + 1
    transporter["activePocIndex"] = active_idx
    transporter["retryAttemptCount"] = retry_count

    if retry_count < settings.max_call_attempts:
        transporter["nextCallDueAt"] = _add_minutes(settings.retry_interval_minutes)
    elif active_idx + 1 < len(contacts):
        transporter["activePocIndex"] = active_idx + 1
        transporter["callAttemptsOnCurrentPoc"] = 0
        transporter["retryAttemptCount"] = 0
        transporter["nextCallDueAt"] = _add_minutes(settings.retry_interval_minutes)
    else:
        transporter["nextCallDueAt"] = None

    transporter["updatedAt"] = _now_iso()
    save_transporter(transporter)
    return serialize(transporter)


def mark_call_answered(transporter_id: str):
    transporter = get_transporter(transporter_id)
    if not transporter:
        return None

    transporter["nextCallDueAt"] = None
    transporter["retryAttemptCount"] = 0
    transporter["updatedAt"] = _now_iso()
    save_transporter(transporter)
    return serialize(transporter)


def trigger_due_retry_calls(limit: int = 20):
    now = datetime.now(timezone.utc)
    docs = list(
        _collection().find({"nextCallDueAt": {"$ne": None}}).sort([
            ("nextCallDueAt", 1),
            ("updatedAt", 1),
        ]).limit(limit)
    )

    triggered = 0
    for transporter in docs:
        due_at = _parse_iso_datetime(transporter.get("nextCallDueAt"))
        if not due_at or due_at > now:
            continue

        poc = get_current_poc(transporter)
        if not poc or not poc.get("phone"):
            transporter["nextCallDueAt"] = None
            transporter["updatedAt"] = _now_iso()
            save_transporter(transporter)
            continue

        transporter["totalCallAttempts"] = transporter.get("totalCallAttempts", 0) + 1
        transporter["callAttemptsOnCurrentPoc"] = transporter.get("callAttemptsOnCurrentPoc", 0) + 1
        transporter["lastCallAt"] = _now_iso()
        # Clear immediately to avoid duplicate retries while Twilio callback is in-flight.
        transporter["nextCallDueAt"] = None
        transporter["updatedAt"] = _now_iso()
        save_transporter(transporter)

        call = make_voice_call(
            to=poc["phone"],
            transporter_id=_business_id(transporter),
            poc_index=transporter.get("activePocIndex", 0),
            stage=transporter.get("workflowStage", "initial_contact"),
        )
        sid = getattr(call, "sid", None) if not isinstance(call, dict) else call.get("sid")

        log_interaction(transporter, {
            "channel": "call",
            "eventType": "scheduled_retry_call",
            "to": poc.get("phone"),
            "callSid": sid,
            "meta": {"trigger": "auto_retry"},
        })
        triggered += 1

    return triggered


def set_language(transporter_id: str, language: str, answered_phone: str | None = None):
    transporter = get_transporter(transporter_id)
    if not transporter:
        raise ValueError("Transporter not found")
    transporter["preferredLanguage"] = language
    transporter.pop("language", None)
    if answered_phone:
        transporter["lastAnsweredPocPhone"] = answered_phone.replace("whatsapp:", "")
    transporter["updatedAt"] = _now_iso()
    save_transporter(transporter)
    return serialize(transporter)


def handle_interest_yes(transporter_id: str, answered_phone: str | None = None):
    transporter = get_transporter(transporter_id)
    transporter["interested"] = "yes"
    transporter["workflowStage"] = "awaiting_ratecard"
    if answered_phone:
        transporter["lastAnsweredPocPhone"] = answered_phone.replace("whatsapp:", "")
    transporter["updatedAt"] = _now_iso()
    save_transporter(transporter)

    poc = get_current_poc(transporter)
    if poc and (poc.get("whatsapp") or poc.get("phone")):
        send_whatsapp(
            to=poc.get("whatsapp") or poc.get("phone"),
            body=get_text(_preferred_language(transporter), "deadlineInfo", deadline=settings.ratecard_deadline),
        )
    return serialize(transporter)


def handle_interest_no(transporter_id: str, reason_digit: str, answered_phone: str | None = None):
    transporter = get_transporter(transporter_id)
    transporter["interested"] = "no"
    transporter["workflowStage"] = "closed_not_interested"
    transporter["notInterestedReasonCode"] = NO_REASON_MAP.get(reason_digit, "unknown")
    if answered_phone:
        transporter["lastAnsweredPocPhone"] = answered_phone.replace("whatsapp:", "")
    transporter["updatedAt"] = _now_iso()
    save_transporter(transporter)

    if reason_digit == "5":
        poc = get_current_poc(transporter)
        if poc and (poc.get("whatsapp") or poc.get("phone")):
            body = (
                "Aapne Other reason choose kiya tha. Agar aap reason share karna chahte hain to is WhatsApp par message bhejiye."
                if _preferred_language(transporter) == "hi"
                else "You selected Other reason. If you want to share the reason, please reply on this WhatsApp message."
            )
            send_whatsapp(to=poc.get("whatsapp") or poc.get("phone"), body=body)
    return serialize(transporter)


def process_whatsapp_reply(from_number: str, body: str):
    from_number = from_number.replace("whatsapp:", "")
    transporter = _collection().find_one({
        "$or": [
            {"pocs.whatsapp": from_number},
            {"pocs.phone": from_number},
            {"contact_information.contact_number": from_number},
        ]
    })
    if not transporter:
        return None

    clean = (body or "").strip()
    upper = clean.upper()

    if transporter.get("interested") == "no" and transporter.get("notInterestedReasonCode") == "other" and not transporter.get("notInterestedReasonText"):
        if upper not in {"NO", "N", "2"}:
            transporter["notInterestedReasonText"] = clean
    elif upper == "RATECARD SUBMITTED":
        transporter["ratecardSubmitted"] = True
        if transporter.get("incumbent"):
            transporter["workflowStage"] = "awaiting_emd_waiver"
        elif transporter.get("emdAvailable"):
            transporter["workflowStage"] = "awaiting_emd_rollover"
        else:
            transporter["workflowStage"] = "awaiting_emd_submission"
    elif upper == "RFQ DOCS SUBMITTED":
        transporter["rfqDocumentsSubmitted"] = True
        transporter["workflowStage"] = "completed"
        if not transporter.get("thankYouSent"):
            poc = get_current_poc(transporter)
            if poc:
                send_whatsapp(to=poc.get("whatsapp") or poc.get("phone"), body=get_text(_preferred_language(transporter), "thankYouComplete"))
            transporter["thankYouSent"] = True
    elif upper == "YES" and transporter.get("emdAvailable"):
        transporter["emdRolloverRequested"] = True
        transporter["workflowStage"] = "awaiting_rfq_docs"
    elif upper == "NO" and transporter.get("emdAvailable"):
        transporter["emdRolloverRequested"] = False
        transporter["workflowStage"] = "awaiting_emd_submission"
    elif clean and len(clean) >= 8 and clean.count("-") == 2:
        transporter["extensionRequested"] = True
        transporter["extensionRequestedTill"] = clean
        transporter["workflowStage"] = "awaiting_extension"

    transporter.setdefault("interactions", []).append({
        "channel": "whatsapp",
        "eventType": "inbound_reply",
        "from": from_number,
        "body": clean,
        "createdAt": _now_iso(),
    })
    transporter["updatedAt"] = _now_iso()
    save_transporter(transporter)
    return serialize(transporter)


def send_last_day_reminder(transporter_id: str):
    transporter = get_transporter(transporter_id)
    if not transporter or transporter.get("ratecardSubmitted") or transporter.get("interested") != "yes":
        return None

    transporter["activePocIndex"] = _safe_int(transporter.get("activePocIndex"), 0)
    transporter["retryAttemptCount"] = 0
    transporter["nextCallDueAt"] = None
    transporter["updatedAt"] = _now_iso()
    save_transporter(transporter)

    last_phone = transporter.get("lastAnsweredPocPhone")
    answered = _find_contact_by_phone(transporter, last_phone)
    fallback = answered or get_current_poc(transporter)
    if not fallback or not fallback.get("phone"):
        return None

    send_whatsapp(
        to=fallback.get("whatsapp") or fallback.get("phone"),
        body=get_text(_preferred_language(transporter), "finalReminder", deadline=settings.ratecard_deadline),
    )
    call = make_voice_call(
        to=fallback["phone"],
        transporter_id=_business_id(transporter),
        poc_index=transporter.get("activePocIndex", 0),
        stage="last_day_reminder",
    )
    sid = getattr(call, "sid", None) if not isinstance(call, dict) else call.get("sid")
    return {"sid": sid}


def send_manual_whatsapp(transporter_id: str, body: str):
    transporter = get_transporter(transporter_id)
    if not transporter:
        raise ValueError("Transporter not found")

    contact = get_current_poc(transporter)
    if not contact or not (contact.get("whatsapp") or contact.get("phone")):
        raise ValueError("No active contact number available")

    to_number = contact.get("whatsapp") or contact.get("phone")
    message = send_whatsapp(to=to_number, body=body)
    sid = getattr(message, "sid", None) if not isinstance(message, dict) else message.get("sid")

    log_interaction(transporter, {
        "channel": "whatsapp",
        "eventType": "outbound_manual",
        "to": _normalize_phone(to_number),
        "body": body,
        "messageSid": sid,
        "meta": {"trigger": "admin_manual"},
    })

    return {"sid": sid, "to": to_number, "transporterId": _business_id(transporter)}
