from datetime import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from app.config import settings
from app.models.transporter import TransporterCreate
from app.services.workflow_service import (
    create_transporter,
    generate_report,
    list_transporters,
    trigger_initial_call,
    send_last_day_reminder,
    send_manual_whatsapp,
)

router = APIRouter(prefix="/admin", tags=["admin"])


def _normalize_call_stage(stage: str | None) -> str:
    if not stage:
        return "initial_contact"

    normalized = str(stage).strip().lower()
    stage_aliases = {
        "initial_contact": "initial_contact",
        "start_call": "initial_contact",
        "last_day_reminder": "last_day_reminder",
        # Keep backward compatibility for common typo seen in manual curl calls.
        "last_day_remin": "last_day_reminder",
    }

    if normalized not in stage_aliases:
        raise ValueError(
            "Invalid stage. Allowed values: initial_contact, start_call, last_day_reminder"
        )

    return stage_aliases[normalized]


class ManualWhatsappPayload(BaseModel):
    body: str


@router.get("/ratecard-deadline")
def get_ratecard_deadline():
    raw_deadline = (settings.ratecard_deadline or "").strip()
    if not raw_deadline:
        return {"deadline": None, "deadlineAt": None, "isPastDue": False}

    try:
        # Treat date-only deadlines as end-of-day for countdown UX.
        deadline_at = datetime.fromisoformat(f"{raw_deadline}T23:59:59")
        remaining_seconds = int((deadline_at - datetime.now()).total_seconds())
        return {
            "deadline": raw_deadline,
            "deadlineAt": deadline_at.isoformat(),
            "remainingSeconds": max(remaining_seconds, 0),
            "isPastDue": remaining_seconds <= 0,
        }
    except ValueError:
        return {"deadline": raw_deadline, "deadlineAt": None, "isPastDue": False}


@router.get("/report/excel")
def download_excel_report():
    """Download an Excel report of all transporter responses."""
    data = generate_report()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=transporter_responses.xlsx"},
    )


@router.get("/transporters")
def get_transporters(search: Optional[str] = Query(None, description="Filter by name or transporter ID")):
    return list_transporters(search=search)


@router.post("/transporters", status_code=201)
def create_transporter_route(payload: TransporterCreate):
    return create_transporter(payload.model_dump())


@router.post("/transporters/{transporter_id}/start-call")
def start_call(
    transporter_id: str,
    stage: str | None = Query(None, description="initial_contact | start_call | last_day_reminder"),
):
    try:
        call_stage = _normalize_call_stage(stage)
        if call_stage == "last_day_reminder":
            result = send_last_day_reminder(transporter_id)
            return {"ok": True, "stage": call_stage, "sid": result.get("sid") if result else None}

        result = trigger_initial_call(transporter_id)
        return {"ok": True, "stage": call_stage, **result}
    except ValueError as exc:
        message = str(exc)
        status = 404 if "not found" in message.lower() else 400
        raise HTTPException(status_code=status, detail=message) from exc


@router.post("/transporters/{transporter_id}/last-day-reminder")
def last_day_reminder(transporter_id: str):
    result = send_last_day_reminder(transporter_id)
    return {"ok": True, "sid": result.get("sid") if result else None}


@router.post("/transporters/{transporter_id}/send-whatsapp")
def send_whatsapp_route(transporter_id: str, payload: ManualWhatsappPayload):
    try:
        result = send_manual_whatsapp(transporter_id, payload.body)
        return {"ok": True, **result}
    except ValueError as exc:
        message = str(exc)
        status = 404 if "not found" in message.lower() else 400
        raise HTTPException(status_code=status, detail=message) from exc
