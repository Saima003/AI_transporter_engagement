from fastapi import APIRouter, Form
from fastapi.responses import Response
from twilio.twiml.messaging_response import MessagingResponse
from app.services.workflow_service import process_whatsapp_reply

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])


@router.post("/inbound")
def inbound_whatsapp(From: str = Form(...), Body: str = Form("")):
    transporter = process_whatsapp_reply(From, Body)
    response = MessagingResponse()
    if not transporter:
        response.message("Thanks. Your response was received.")
    elif transporter.get("workflowStage") == "completed":
        response.message("Dhanyavaad. Sabhi details note kar li gayi hain." if transporter.get("language") == "hi" else "Thank you. All details have been noted.")
    else:
        response.message("Dhanyavaad. Aapka response note kar liya gaya hai." if transporter.get("language") == "hi" else "Thank you. Your response has been noted.")
    return Response(content=str(response), media_type="text/xml")
