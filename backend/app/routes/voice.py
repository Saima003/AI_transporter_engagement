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
    mark_call_no_answer,
)

router = APIRouter(prefix="/voice", tags=["voice"])


def response_with_gather(action_url: str, prompt: str) -> VoiceResponse:
    vr = VoiceResponse()
    gather = Gather(input="dtmf", num_digits=1, timeout=8, action=action_url, method="POST")
    gather.say(prompt, voice="alice")
    vr.append(gather)
    vr.redirect(action_url, method="POST")
    return vr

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
        "Welcome to the LoRRI procurement call. For Hindi press 1. For English press 2.",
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

    handle_interest_no(transporterId, Digits, From)

    vr = VoiceResponse()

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

    if CallStatus in {"no-answer", "busy", "failed"}:
        mark_call_no_answer(transporterId)

    return Response(status_code=200)