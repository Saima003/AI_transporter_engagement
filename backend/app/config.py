import os
from pathlib import Path
from dotenv import load_dotenv

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
_DOTENV_PATH = _BACKEND_ROOT / ".env.example"
load_dotenv(dotenv_path=_DOTENV_PATH, override=True)


class Settings:
    port = int(os.getenv("PORT", "3000"))
    base_url = os.getenv("BASE_URL", "http://localhost:3000").rstrip("/")
    mongodb_uri = os.getenv("MONGODB_URI", "")
    mongodb_db_name = os.getenv("MONGODB_DB_NAME", "twilio-rfq-prototype")
    twilio_account_sid = os.getenv("TWILIO_ACCOUNT_SID", "")
    twilio_auth_token = os.getenv("TWILIO_AUTH_TOKEN", "")
    twilio_voice_number = os.getenv("TWILIO_VOICE_NUMBER", "")
    twilio_whatsapp_number = os.getenv("TWILIO_WHATSAPP_NUMBER", "whatsapp:+14155238886")
    customer_success_number = os.getenv("CUSTOMER_SUCCESS_NUMBER", "")
    ratecard_deadline = os.getenv("RATECARD_DEADLINE", "2026-03-20")
    excel_template_path = os.getenv("EXCEL_TEMPLATE_PATH", "")
    excel_output_path = os.getenv("EXCEL_OUTPUT_PATH", "")
    default_country_code = os.getenv("DEFAULT_COUNTRY_CODE", "+91")
    retry_interval_minutes = int(os.getenv("RETRY_INTERVAL_MINUTES", "30"))
    max_call_attempts = int(os.getenv("MAX_CALL_ATTEMPTS", "3"))


settings = Settings()
