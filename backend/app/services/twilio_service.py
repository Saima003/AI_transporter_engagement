from urllib.parse import urlencode
from twilio.rest import Client
from app.config import settings


client = Client(settings.twilio_account_sid, settings.twilio_auth_token) if settings.twilio_account_sid and settings.twilio_auth_token else None


def _validate_public_base_url():
    base = settings.base_url.lower().strip()
    local_hosts = ("localhost", "127.0.0.1", "0.0.0.0")
    if any(host in base for host in local_hosts):
        raise ValueError(
            "BASE_URL must be a public HTTPS URL for Twilio callbacks, not localhost/127.0.0.1/0.0.0.0"
        )
    if not base.startswith("https://"):
        raise ValueError("BASE_URL must start with https:// for Twilio callbacks")


def build_voice_url(path: str, params: dict | None = None) -> str:
    params = params or {}
    query = urlencode(params)
    return f"{settings.base_url}{path}" + (f"?{query}" if query else "")


def make_voice_call(to: str, transporter_id: str, poc_index: int = 0, stage: str = "initial_contact"):
    if client is None:
        return {"sid": "mock-call-sid", "mock": True}
    _validate_public_base_url()
    return client.calls.create(
        to=to,
        from_=settings.twilio_voice_number,
        url=build_voice_url("/voice/start", {
            "transporterId": transporter_id,
            "pocIndex": poc_index,
            "stage": stage,
        }),
        status_callback=build_voice_url("/voice/status", {
            "transporterId": transporter_id,
            "stage": stage,
        }),
        status_callback_method="POST",
        status_callback_event=["initiated", "ringing", "answered", "completed"],
        method="POST",
    )


def send_whatsapp(to: str, body: str):
    normalized_to = to if str(to).startswith("whatsapp:") else f"whatsapp:{to}"
    if client is None:
        return {"sid": "mock-message-sid", "mock": True}
    return client.messages.create(
        from_=settings.twilio_whatsapp_number,
        to=normalized_to,
        body=body,
    )
