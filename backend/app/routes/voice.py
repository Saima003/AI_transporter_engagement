from fastapi import APIRouter, Form, Query
from fastapi.responses import Response
from typing import Optional
from twilio.twiml.voice_response import VoiceResponse, Gather
from app.db import get_db
from app.config import settings
from app.services.messages import get_text
from app.services.twilio_service import build_voice_url
from app.services.workflow_service import (
    get_transporter,
    log_interaction,
    set_language,
    handle_interest_yes,
    handle_interest_no,
    mark_call_answered,
    mark_call_no_answer,
)

router = APIRouter(prefix="/voice", tags=["voice"])


def _normalize_dial_number(number: str | None):
    if not number:
        return ""

    cleaned = "".join(ch for ch in str(number).strip() if ch.isdigit() or ch == "+")
    if not cleaned:
        return ""
    if cleaned.startswith("+"):
        return cleaned

    default_cc = str(settings.default_country_code or "").strip()
    if default_cc.startswith("+"):
        return f"{default_cc}{cleaned}"

    return f"+{cleaned}"


def response_with_gather(action_url: str, prompt: str) -> VoiceResponse:
    vr = VoiceResponse()
    gather = Gather(input="dtmf", num_digits=1, timeout=8, action=action_url, method="POST")
    gather.say(prompt, voice="alice")
    vr.append(gather)
    vr.redirect(action_url, method="POST")
    return vr


def transfer_to_customer_success(
    transporter: dict | None,
    transporter_id: str,
    language_value: str,
    stage: str,
    source_step: str,
    from_number: str | None,
    to_number: str | None,
):
    vr = VoiceResponse()
    support_number = _normalize_dial_number(
        settings.customer_success_number or settings.twilio_voice_number,
    )

    if support_number:
        vr.say(get_text(language_value, "transferToSupport"), voice="alice")
        vr.dial(support_number)
    else:
        vr.say(get_text(language_value, "supportUnavailable"), voice="alice")

    vr.hangup()

    if transporter:
        mark_call_answered(transporter_id)
        log_interaction(transporter, {
            "channel": "call",
            "eventType": "customer_success_transfer",
            "from": from_number,
            "to": support_number,
            "digits": "0",
            "meta": {
                "stage": stage,
                "sourceStep": source_step,
                "supportNumber": support_number,
            },
        })

    return Response(content=str(vr), media_type="text/xml")

@router.api_route("/start", methods=["GET", "POST"])
def voice_start(
    transporterId: Optional[str] = Query(None),
    pocIndex: int = Query(0),
    stage: str = Query("initial_contact"),
    CallSid: str = Form(None),
    From: str = Form(None),
    To: str = Form(None),
):
    
    # If transporterId not provided, try resolving by phone number
    if not transporterId and From:
        transporter = get_db()["Transporter"].find_one({
            "contact_information.contact_number": From
        })
        if transporter:
            transporterId = transporter["transporter_id"]

    transporter = get_transporter(transporterId) if transporterId else None

    if transporter:
        log_interaction(transporter, {
            "channel": "call",
            "eventType": "voice_start",
            "callSid": CallSid,
            "from": From,
            "to": To,
            "meta": {"stage": stage, "pocIndex": pocIndex},
        })

    if transporter and stage == "last_day_reminder":
        language_value = transporter.get("preferredLanguage") or transporter.get("language") or "en"

        if transporter.get("interested") == "yes":
            vr = VoiceResponse()
            vr.say(get_text(language_value, "finalReminder", deadline=settings.ratecard_deadline), voice="alice")
            vr.say(get_text(language_value, "goodbye"), voice="alice")
            vr.hangup()
            return Response(content=str(vr), media_type="text/xml")

        # For reminder-stage calls, reuse previously selected language and ask interest directly.
        vr = response_with_gather(
            build_voice_url(
                "/voice/interest",
                {"transporterId": transporterId, "pocIndex": pocIndex, "stage": stage},
            ),
            get_text(language_value, "askInterest"),
        )
        return Response(content=str(vr), media_type="text/xml")

    vr = response_with_gather(
        build_voice_url(
            "/voice/language",
            {"transporterId": transporterId, "pocIndex": pocIndex, "stage": stage},
        ),
        "Welcome to the LoRRI procurement call. For Hindi press 1. For English press 2. To connect with customer success, press 0.",
    )

    return Response(content=str(vr), media_type="text/xml")


@router.post("/language")
def language(
    transporterId: Optional[str] = Query(None),
    pocIndex: int = Query(0),
    stage: str = Query("initial_contact"),
    Digits: str = Form(None),
    From: str = Form(None),
):
    if not transporterId:
        transporterId = "demo_transporter"

    if Digits == "0":
        transporter = get_transporter(transporterId)
        return transfer_to_customer_success(
            transporter=transporter,
            transporter_id=transporterId,
            language_value="en",
            stage=stage,
            source_step="language",
            from_number=From,
            to_number=settings.twilio_voice_number,
        )

    language_value = "hi" if Digits == "1" else "en"
    set_language(transporterId, language_value, From)

    vr = response_with_gather(
        build_voice_url("/voice/interest", {"transporterId": transporterId, "pocIndex": pocIndex, "stage": stage}),
        get_text(language_value, "askInterest"),
    )

    return Response(content=str(vr), media_type="text/xml")


@router.post("/interest")
def interest(
    transporterId: Optional[str] = Query(None),
    pocIndex: int = Query(0),
    stage: str = Query("initial_contact"),
    Digits: str = Form(None),
    From: str = Form(None),
):
    if not transporterId:
        transporterId = "demo_transporter"

    transporter = get_transporter(transporterId)
    language_value = (transporter or {}).get("preferredLanguage") or (transporter or {}).get("language") or "en"

    vr = VoiceResponse()

    if Digits == "0":
        return transfer_to_customer_success(
            transporter=transporter,
            transporter_id=transporterId,
            language_value=language_value,
            stage=stage,
            source_step="interest",
            from_number=From,
            to_number=settings.twilio_voice_number,
        )

    if Digits == "1":
        handle_interest_yes(transporterId, From)

        key = "finalReminder" if stage == "last_day_reminder" else "deadlineInfo"

        vr.say(get_text(language_value, key, deadline=settings.ratecard_deadline), voice="alice")
        vr.say(get_text(language_value, "goodbye"), voice="alice")
        vr.hangup()

    elif Digits == "2":
        gather = Gather(
            input="dtmf",
            num_digits=1,
            timeout=8,
            action=build_voice_url("/voice/no-reason", {"transporterId": transporterId, "pocIndex": pocIndex, "stage": stage}),
            method="POST",
        )

        gather.say(get_text(language_value, "askNoReason"), voice="alice")
        vr.append(gather)

    else:
        vr.say(get_text(language_value, "invalid"), voice="alice")
        vr.redirect(build_voice_url("/voice/start", {"transporterId": transporterId, "pocIndex": pocIndex, "stage": stage}), method="POST")

    return Response(content=str(vr), media_type="text/xml")


@router.post("/no-reason")
def no_reason(
    transporterId: Optional[str] = Query(None),
    pocIndex: int = Query(0),
    stage: str = Query("initial_contact"),
    Digits: str = Form(None),
    From: str = Form(None),
):
    if not transporterId:
        transporterId = "demo_transporter"

    transporter = get_transporter(transporterId)
    language_value = (transporter or {}).get("preferredLanguage") or (transporter or {}).get("language") or "en"

    vr = VoiceResponse()

    if Digits == "0":
        return transfer_to_customer_success(
            transporter=transporter,
            transporter_id=transporterId,
            language_value=language_value,
            stage=stage,
            source_step="no_reason",
            from_number=From,
            to_number=settings.twilio_voice_number,
        )

    handle_interest_no(transporterId, Digits, From)

    if Digits == "5":
        vr.say(get_text(language_value, "otherReasonWhatsapp"), voice="alice")
    else:
        vr.say(get_text(language_value, "goodbye"), voice="alice")

    vr.hangup()

    return Response(content=str(vr), media_type="text/xml")


@router.post("/status")
def status_callback(
    transporterId: Optional[str] = Query(None),
    stage: str = Query("initial_contact"),
    CallSid: str = Form(None),
    CallStatus: str = Form(None),
    CallDuration: str = Form(None),
    From: str = Form(None),
    To: str = Form(None),
):
    if not transporterId:
        transporterId = "demo_transporter"

    transporter = get_transporter(transporterId)

    if transporter:
        log_interaction(transporter, {
            "channel": "call",
            "eventType": f"status_{CallStatus}",
            "callSid": CallSid,
            "from": From,
            "to": To,
            "body": CallStatus,
            "meta": {"stage": stage, "callDuration": CallDuration},
        })

    call_duration_seconds = int(CallDuration) if (CallDuration or "").isdigit() else 0
    is_unanswered_completion = CallStatus == "completed" and call_duration_seconds == 0

    if CallStatus in {"no-answer", "busy", "failed"} or is_unanswered_completion:
        mark_call_no_answer(transporterId)
    elif CallStatus == "answered" or (CallStatus == "completed" and call_duration_seconds > 0):
        mark_call_answered(transporterId)

    return Response(status_code=200)