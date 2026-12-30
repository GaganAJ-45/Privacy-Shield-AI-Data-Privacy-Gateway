# Privacy Shield

Privacy Shield is a Django application that detects supported PII locally, replaces detected spans with placeholders, then sends only the validated redacted message to Gemini for a response. The original message and placeholder mapping are not stored.

## Requirements and installation

- Python 3.13 (the project has been developed with Python 3.13)
- MySQL Server and the pinned mysqlclient Python driver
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

## Configure MySQL

Create the local file with `Copy-Item .env.example .env` only if `.env` does
not already exist. Keep the existing Gemini settings. Replace the DB_USER and
DB_PASSWORD placeholders privately. Use a MySQL account with schema migration
rights on `privacy_shield` and permission to create, use and drop the separate
`test_privacy_shield` database. Do not grant global privileges for this project.
Environment variables override the local file. Restart Django after changing them.

The default endpoint is 127.0.0.1 on port 3306. For a new installation, run
this in MySQL Workbench before migrating.

```sql
CREATE DATABASE IF NOT EXISTS privacy_shield CHARACTER SET utf8mb4;
```

Run the following in the activated environment.

```powershell
python manage.py check
python manage.py migrate
python manage.py showmigrations
python manage.py test
```

Keep the test schema reserved for automated tests. Django deletes it after
the run. Never approve overwriting a pre-existing database containing data.

The original ignored SQLite file is a backup. At cutover it held 18 migration
records, 6 content types and 24 permissions, with no users, groups, sessions,
admin log entries or application data to transfer. Django recreates those
framework records during migration. There is no automatic SQLite fallback.

## Step 14.2 · Email identities and profiles

Django's built-in `auth.User` retains names, email, password hash, active status
and join date. `accounts.UserProfile` adds an optional phone number and consent
and audit timestamps. The reverse lookup is `user.profile`. Django cascades
profile deletion when a user is deleted through the ORM.

Use `accounts.services.user_service.create_user_with_profile` for application
accounts. It accepts keyword arguments `email`, `password`, optional `first_name`,
`last_name`, `phone_number` and `terms_accepted`, and returns the saved User.
Only explicit boolean True records acceptance. The service validates password
policy, hashes with Django and saves both rows in one transaction. No signals
create extra profiles. No password confirmation is stored.

Login calls `normalize_email_identity` before email/password authentication.
The service trims outer whitespace, applies Django username normalization
(NFKC) and case-folds the entire address. Both email and username receive that
value. The normalized address must pass Django email and username validators
and fit the 150-character username column. Some otherwise valid addresses,
including addresses containing an apostrophe, are therefore unsupported.
The MySQL username collation may treat additional spelling variants as equal.

Concurrent service calls contend on the unique username index. The losing
insert raises `DuplicateEmailError` without returning database diagnostics.
Existing admin emails are also checked. Django's email column itself is not
unique. Direct ORM writes and admin edits can bypass this convention, so
reserve those paths for administration and keep both identity fields aligned.
Ordinary admin-created users can exist without profiles. An authorized admin
can attach one manually.

## Step 14.3 · Local user registration

POST JSON to `http://127.0.0.1:8000/api/v1/auth/register/` from a local
client. Anonymous access is allowed. Get a CSRF cookie and send X-CSRFToken
even before signing in. Registration does not sign the user in.
Only the fields shown here are accepted. Only phone_number is optional.

```json
{
  "first_name": "Vinay",
  "last_name": "Jayappa",
  "email": "vinay@example.com",
  "password": "Sample-only-7!Qm",
  "confirm_password": "Sample-only-7!Qm",
  "phone_number": "+1 202-555-0142",
  "terms_accepted": true
}
```

Use a unique private password for a real account. Password whitespace is
preserved and Django checks the password policy. Consent must be boolean true.
Phone input accepts up to 20 characters, including common separators. Use a
leading + and country code internationally. National numbers default to India.
Valid numbers are stored in E.164 format. This does not verify ownership.

Follow the Swagger or Postman session workflow below. A successful manual POST writes
to the configured database. To avoid persistent accounts run
`python manage.py test accounts.test_registration` instead.

HTTP 201 returns the request ID, success message and public user fields only.
HTTP 400 includes a safe error code. A duplicate uses REGISTRATION_FAILED.
Five POST attempts per client IP per fixed minute are allowed, including
invalid requests. HTTP 429 includes Retry-After. The current local-memory
cache is per process. Use a shared atomic cache and gateway limits before
public deployment. Avoid storing request bodies in client logs or history.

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

## Step 12 · Local JSON API

Start the same Django server on 127.0.0.1. Keep the trailing slash on every URL.
The dashboard is public. Its CSRF-protected form at `/process/` requires a signed-in session.
The REST API shares its local privacy pipeline, request IDs and aggregate counts.
Dataset evaluation remains a separate offline command, `python manage.py evaluate_pii`.

| Method | Path | Purpose and access |
| --- | --- | --- |
| GET | /api/v1/health/ | Anonymous liveness check without database or AI calls |
| GET | /api/v1/auth/csrf/ | Public token initialization |
| POST | /api/v1/auth/register/ | Local anonymous account creation |
| POST | /api/v1/auth/login/ | Public email/password login with CSRF |
| GET | /api/v1/auth/me/ | Current session owner only |
| POST | /api/v1/auth/logout/ | Invalidate current session with CSRF |
| POST | /api/v1/process/ | Local authenticated processing, JSON only |
| GET | /api/schema/ | Local OpenAPI document, YAML by default |
| GET | /api/docs/ | Local Swagger UI |
| GET | /api/redoc/ | Local ReDoc |

## Steps 14.4–14.7 · Session authentication

Use one origin throughout. The database stores Django sessions. The browser
stores the HttpOnly sessionid cookie. Do not put session identifiers into JSON,
URLs, browser storage or logs. Login rotates session and CSRF credentials.
Logout deletes the current session and expires its cookie. Other sessions stay
active. The existing JSON processing endpoint also accepts local Basic Auth.
Use No Auth in Postman to test genuine session behavior, especially after logout.
Basic credentials alone cannot access me or logout.

Optional .env settings for local HTTP development follow. Restart the server
after changes. For HTTPS deployment set SECURE_COOKIES=true for both cookies.
Both cookies use SameSite=Lax. The age is in seconds and is not renewed on
ordinary read-only requests.

```dotenv
SESSION_COOKIE_AGE=3600
SECURE_COOKIES=false
```

For a future same-origin browser client, use fetch with credentials set to
`same-origin`, retain the masked CSRF token in memory and send it in X-CSRFToken
on unsafe requests. Refresh it after login. No cross-origin access was enabled.

### Swagger UI and ReDoc

Use http://127.0.0.1:8000/api/docs/ for Swagger or /api/redoc/ for reference.
Leave Basic authorization unset. Select **Try it out** and **Execute** for
the CSRF GET, optional registration and login. The browser retains cookies.
Reload Swagger after login so its embedded CSRF token is current. Then try
me, process and logout. Reload the dashboard in the same browser after login
to use the new CSRF token. No login page is included.

### Complete Postman session workflow

Use base URL `http://127.0.0.1:8000/api/v1`, No Auth and the cookie jar enabled.
Use raw JSON and Content-Type application/json for JSON bodies. Avoid syncing
credentials, cookies and message history. Manual registration creates a real
database row. A valid process request can incur Gemini charges.

1. GET `/auth/csrf/`. Keep the csrftoken cookie and copy the JSON csrf_token
   into the X-CSRFToken header of each POST. Use the same Postman cookie jar.
2. POST `/auth/register/` once using the synthetic example above. Expect 201.
3. POST `/auth/login/` with the matching credentials. Example body follows.

```json
{"email":"vinay@example.com","password":"Sample-only-7!Qm"}
```

4. Expect 200 and new sessionid and csrftoken cookies. GET `/auth/csrf/` again.
   Replace the header with the new masked token. Never copy the session ID.
5. GET `/auth/me/`. Expect only the current account's ID, names, email,
   phone number (empty if unavailable) and date joined, plus envelope metadata.
6. POST `/process/` with the synthetic message below. Expect a restored reply.
7. POST `/auth/logout/` with no body and the updated X-CSRFToken. Expect 200
   and an expired session cookie. GET `/auth/me/` and POST `/process/` now
   return 401. Responses include X-Request-ID. Inspect X-Error-Code on errors.

Missing or malformed credentials return 400 INVALID_INPUT. Unknown accounts,
bad passwords and inactive users share 401 INVALID_CREDENTIALS. An absent
session returns AUTHENTICATION_REQUIRED. A stale cookie can return SESSION_EXPIRED.
CSRF_FAILED is 403. Login has its own five-attempt per IP per fixed minute
budget. RATE_LIMIT_EXCEEDED returns 429 and Retry-After. Use the isolated
tests below for a full workflow without a real AI request or permanent user.

### Processing request and response

```json
{"message":"Contact demo@example.com."}
```

The following response is illustrative. Only the restored reply is included.
Entity counts include occurrences. Types are distinct. The timer covers JSON
parsing through restoration, excluding authentication and network transport.

```json
{
  "success": true,
  "request_id": "6b6f71a5-73ea-45a7-8263-f6e401328a9e",
  "data": {
    "response": "Please contact demo@example.com.",
    "entities_detected": 1,
    "entity_types": ["EMAIL_ADDRESS"],
    "processing_time_ms": 1250
  }
}
```

Use a nonblank string of at most 2,000 characters, including whitespace. Numbers,
booleans and null are rejected. For example, whitespace-only input returns HTTP 400.

```json
{
  "success": false,
  "request_id": "6b6f71a5-73ea-45a7-8263-f6e401328a9e",
  "error": {"code":"INVALID_INPUT","message":"Enter a message before processing."}
}
```

The error code also appears in X-Error-Code. See Swagger for the complete status
list including 401/403 for access, 413 for length, 415 for content type, 429 for
quota, 500 for local blocking and 502/503 for restoration or provider failures.

### Windows PowerShell

Run this in another window. A valid POST uses the configured Gemini account
and may incur charges. Automated tests below use a disconnected SDK instead.

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
Invoke-RestMethod "$base/health/"
$credential = Get-Credential -Message 'Local Django account (normalized email)'
Invoke-RestMethod "$base/process/" -Method Post -Credential $credential -ContentType 'application/json' -Body (@{message='Contact demo@example.com.'} | ConvertTo-Json) | ConvertTo-Json -Depth 5
```

On PowerShell 7 add `-Authentication Basic -AllowUnencryptedAuthentication` to the
POST command **only for this loopback URL**. Never use plain HTTP credentials
over a network. In Swagger use Authorize and Basic authentication. Use synthetic
inputs only. The detector may miss information, and the restored reply can contain PII.

```powershell
python manage.py check
python manage.py test accounts.test_sessions
python manage.py spectacular --validate --fail-on-warn --file NUL
python manage.py test
```

### Deployment boundary

Processing (form and API), schema and documentation require a direct loopback
peer. Forwarded requests with Forwarded, X-Forwarded-For or X-Real-IP are denied.
Keep the server bound to loopback. A local reverse proxy can appear as a local
caller. Do not publish it through a proxy or tunnel. Before public deployment
configure TLS, secure cookies, shared rate and spend limits, a trusted proxy policy, production
secrets and host configuration, protected or disabled documentation and safe
infrastructure logging. No unrestricted CORS policy is configured.

