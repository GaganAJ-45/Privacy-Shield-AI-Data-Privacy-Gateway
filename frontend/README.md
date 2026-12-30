# Privacy Shield · React starter

Run from the project root in separate PowerShell terminals. Node 22.20.0 and npm
10.9.3 were used to verify this setup.

```powershell
.\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open http://127.0.0.1:5173/ for React. The Django dashboard remains at
http://127.0.0.1:8000/. Use the same hostname throughout to keep cookies
on the same origin. The theme selector defaults to dark. It saves only the chosen mode
under `privacy-shield-theme` when browser storage is available. System follows
the OS color preference. Reduced motion follows the browser setting.

## Authentication

Run both servers for authentication. Registration creates a real account in
the configured database. Use an isolated database and synthetic details for
testing. The legal dialogs contain draft copy.

1. Visit `/register`, complete both names and an unused email, enter the same
   password twice and accept the terms. A phone number is optional.
2. After Django returns 201, sign in at `/login` with that email and the exact
   password. Registration alone does not sign you in.
3. Check your initials at `/chat`, reload, and try `/login` while signed in.
   Both should return you to the temporary workspace.
4. Log out. Press Back or open `/chat`, `/settings` or `/dashboard` directly.
   Each requires a valid session. The home page is public.

Django limits registration and sign-in independently to five attempts per IP
per minute. React keeps the current profile in memory and checks
`/api/v1/auth/me/` at startup. An anonymous 401 is normal. A connectivity
failure shows a retry screen on guarded routes. Server permissions remain
authoritative. The chat interface and analytics are still placeholders.

Registration loads phone metadata from `libphonenumber-js/max` with India as
the default region. Its password checklist uses the default Django validators
as a guide. The strength meter adds no password requirements. Server-side
validation remains authoritative, especially for Unicode, phone numbering
updates and email uniqueness.

`src/data/common-passwords.txt` is the decompressed public reference list
from Django's `django/contrib/auth/common-passwords.txt.gz`, originally
compiled by Royce Williams. See `public/DJANGO-LICENSE.txt`. Refresh this
copy when the backend password list changes.

## Local API configuration

Defaults work without a frontend environment file. To override them, copy
`.env.example` to `.env.local` here and restart Vite. Keep all VITE_ values
public. Never copy Django's root .env into this directory.

The Vite proxy sends /api/ to Django with the original host. Verify the proxy at
http://127.0.0.1:5173/api/v1/health/. Use relative paths with the shared Axios
client in src/services/api.js. It uses /api/v1, a 45-second timeout, credentialed
requests and Django's csrftoken cookie and X-CSRFToken header. The auth
service initializes CSRF before POST and refreshes it after login. Only an
explicit 403 CSRF_FAILED is retried, once. The browser handles Django's
HttpOnly session cookie. Do not log credentials, cookies or Axios errors.
The proxy is for development only.

## Checks

```powershell
npm.cmd run lint
npm.cmd run build
npm.cmd run format
```

The build writes to dist. The formatter updates source files in place.
