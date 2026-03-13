# RFQ Agent - Python + React

This package contains:

- `backend/` - FastAPI backend for Twilio Voice, WhatsApp, MongoDB, and Excel logging
- `frontend/` - React dashboard for transporter creation and trigger actions

## Backend quick start

```bash
cd backend
python -m venv .venv
. .venv/Scripts/activate
pip install -r requirements.txt
copy .env.example .env
python run.py
```

## Frontend quick start

```bash
cd frontend
npm install
copy .env.example .env
npm run dev
```

## Twilio webhook mapping

- Voice webhook: `POST {BASE_URL}/voice/start?transporterId=...`
- Voice status callback: configured automatically by backend when call is triggered
- WhatsApp inbound webhook: `POST {BASE_URL}/whatsapp/inbound`

## Current flow implemented

- Language choice: 1 Hindi / 2 English
- Interest capture: 1 Yes / 2 No
- Not interested reasons: 1-5
- Reason 5 triggers WhatsApp follow-up
- Retry and next POC state tracking fields
- Last-day reminder for rate card submission
- Excel tracker update hooks
- React admin dashboard
