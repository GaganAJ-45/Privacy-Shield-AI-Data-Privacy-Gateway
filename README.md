# Privacy Shield

Privacy Shield is a Django application that detects supported PII locally, replaces detected spans with placeholders, then sends only the validated redacted message to Gemini for a response. The original message and placeholder mapping are not stored.

## Requirements and installation

- Python 3.13 (the project has been developed with Python 3.13)
- The dependencies in `requirements.txt`
- A Gemini API key for live replies

From the project directory, activate the existing Windows virtual environment and install dependencies:

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks script activation, use the current terminal session only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
```

## Configure Gemini

Get a key in [Google AI Studio](https://aistudio.google.com/apikey). In the project root,
copy .env.example only if .env does not already exist. Edit the local file privately.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

```dotenv
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.8-flash
GEMINI_FALLBACK_MODEL=gemini-3.5-flash-lite
```

If 3.8 Flash times out or returns HTTP 503/504, the server tries Flash Lite once
with the same sanitized text. Each request has a 15-second timeout. Set
`GEMINI_FALLBACK_MODEL=` to disable this extra request. Authentication and quota
errors do not trigger fallback.

Environment variables take precedence. The server uses Google's Gen AI SDK with
the Interactions API and store=False. The model can be changed to another supported
text model. Keep credentials out of source control and the browser.
Without a key, the dashboard displays local results and a configuration message.
Only use synthetic data for verification. The detector can miss sensitive information.
When it finds no PII, Gemini receives the unchanged text if configured.

## Run the application

```powershell
python manage.py migrate
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. Submit a message in the dashboard. The server limits input to 2,000 characters, detects and redacts locally, validates the redaction, scans the result again, and only then submits the sanitized text to Gemini. The `/health/` endpoint remains available.

## Tests and checks

```powershell
python manage.py check
python manage.py test
```

All Gemini integration tests use a mocked client; they do not make live API requests.

