# RFQ Engagement Agent Backend (Python)

## Setup

```bash
python -m venv .venv
. .venv/Scripts/activate  # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python run.py
```

## Key endpoints

- `GET /health`
- `GET /admin/transporters`
- `POST /admin/transporters`
- `POST /admin/transporters/{id}/start-call`
- `POST /admin/transporters/{id}/last-day-reminder`
- `POST /voice/start`
- `POST /voice/language`
- `POST /voice/interest`
- `POST /voice/no-reason`
- `POST /voice/status`
- `POST /whatsapp/inbound`

## Notes

- If Twilio credentials are blank, voice and WhatsApp calls return mock SIDs so you can still demo the workflow.
- Excel updates are optional. If the workbook path is invalid, the API still works.
- Replace `BASE_URL` with your ngrok URL before testing Twilio webhooks.
