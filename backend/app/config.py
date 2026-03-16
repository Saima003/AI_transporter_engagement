import os
from pathlib import Path
from dotenv import load_dotenv

_BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _resolve_dotenv_path() -> Path:
    configured_dotenv_file = os.environ.get("DOTENV_FILE", "").strip()
    if configured_dotenv_file:
        configured_path = Path(configured_dotenv_file)
        if not configured_path.is_absolute():
            configured_path = _BACKEND_ROOT / configured_path
        return configured_path

    for filename in (".env", ".env.local", ".env.backend", ".env.example"):
        candidate = _BACKEND_ROOT / filename
        if candidate.exists():
            return candidate

    return _BACKEND_ROOT / ".env"


_DOTENV_PATH = _resolve_dotenv_path()
load_dotenv(dotenv_path=_DOTENV_PATH, override=True)


class Settings:
    port = int(os.environ.get("PORT", "3000"))
    base_url = os.environ.get("BASE_URL", "http://localhost:3000").rstrip("/")
    mongodb_uri = os.environ.get("MONGODB_URI", "")
    mongodb_db_name = os.environ.get("MONGODB_DB_NAME", "twilio-rfq-prototype")
    twilio_account_sid = os.environ.get("TWILIO_ACCOUNT_SID", "")
    twilio_auth_token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    twilio_voice_number = os.environ.get("TWILIO_VOICE_NUMBER", "")
    twilio_whatsapp_number = os.environ.get("TWILIO_WHATSAPP_NUMBER", "whatsapp:+14155238886")
    customer_success_number = os.environ.get("CUSTOMER_SUCCESS_NUMBER", "")
    ratecard_deadline = os.environ.get("RATECARD_DEADLINE", "2026-03-20")
    excel_template_path = os.environ.get("EXCEL_TEMPLATE_PATH", "")
    excel_output_path = os.environ.get("EXCEL_OUTPUT_PATH", "")
    default_country_code = os.environ.get("DEFAULT_COUNTRY_CODE", "+91")
    retry_interval_minutes = int(os.environ.get("RETRY_INTERVAL_MINUTES", "30"))
    max_call_attempts = int(os.environ.get("MAX_CALL_ATTEMPTS", "3"))


settings = Settings()
