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

Open http://127.0.0.1:5173/ for React. Django serves backend endpoints on port 8000.
Use the same hostname throughout to keep cookies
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
   Both should return you to the workspace.
4. Open the sidebar profile menu and choose **Sign Out**. Press Back or
   open `/chat`, `/settings` or `/dashboard` directly.
   Each requires a valid session. The home page is public.

Django limits registration and sign-in independently to five attempts per IP
per minute. React keeps the current profile in memory and checks
`/api/v1/auth/me/` at startup. An anonymous 401 is normal. A connectivity
failure shows a retry screen on guarded routes. Server permissions remain
authoritative.

## Chat interface

The AI Chat composer accepts up to 2,000 Unicode code points, matching the
Django message limit. Shift+Enter inserts a newline. Enter or the send arrow
sends the current message to Django's authenticated `POST /api/v1/process/`.
Django performs detection, matching, redaction, privacy validation, Gemini
generation and local restoration. React renders the restored `data.response`
through the existing safe Markdown renderer. Previous messages are not sent;
the model has no conversation memory. A suggested prompt replaces the draft.

Messages move through pending, processing, completed, failed or cancelled states.
Stop aborts the browser request and ignores late responses; backend or Gemini
processing may continue. Failed messages can be manually retried. Regenerate
requires confirmation for a new AI request and preserves the old answer if it
fails. No processing request is automatically retried, even after CSRF failure.
Editing an earlier message requires confirmation before discarding its answer
and subsequent messages. Cancel editing restores the draft.

`src/services/chatService.js` uses the shared session/CSRF-aware Axios client,
validates the response envelope and retains the returned comparison stages and
approved request ID, entity count/types and processing duration metadata.
`src/hooks/useChat.js` manages request cancellation and message associations.
Authentication errors clear the conversation and redirect to login without
replaying messages. Network errors retain the message for manual recovery.

Each message pair has Original, Redacted, AI response and Final response tabs.
Final opens after success. Original comes from the exact submitted React string;
the other views come from the same API execution. Compare shows Original and
Redacted side by side or stacked on mobile. Arrow keys and Home/End navigate
available tabs. Copy uses the selected view's exact text and reports failure.
Missing stages remain disabled rather than being fabricated.

`components/privacy/HighlightedMessage.jsx` validates half-open Python Unicode
code-point spans and uses `Array.from` to render emoji correctly. Intersecting
spans are split at their boundaries so no characters are duplicated or dropped.
Invalid spans fall back to plain text with an explanation. The privacy report
separates detected spans and actual masked replacements. Neither count proves
complete protection. All intermediate results remain in React memory only.

The collapsed **Pipeline** trigger below the workspace header opens a separate
320px right panel reusing `ProcessingPipeline` and the observed backend outcomes.
Desktop hover previews the panel, crossing into it keeps it open, and leaving both
areas closes it after 240ms. Click pins it; Close or Escape dismisses it. Enter or
Space opens it for keyboard use, and focus inside keeps a hover preview open.
Keyboard dismissal returns focus to the trigger. Opening overlays the workspace
without resizing the chat. Mobile uses a tap-open modal drawer with backdrop,
focus containment, scroll locking and independently scrollable content.

The panel follows the latest started attempt by default, including retries of
older messages. Each result's **View pipeline** action pins its exact attempt.
That explicit selection is preserved when other requests finish or a newer retry
starts. **Follow latest request** returns to automatic selection. Metadata-only
snapshots stay in React memory and are cleared with New Chat, logout or account
changes. The message tabs, Compare, privacy report and original content remain
in the main chat. Keyboard-accessible stage explanations use native details controls.
Redaction encloses matching; the timeline preserves that entry order and explains
inclusive durations. Pending requests use only the existing general processing
indicator, with all individual outcomes unknown. Network failures, browser timeouts
and Stop show **Processing outcome unavailable**. Retry/regeneration clears old
attempt metadata while explicitly retaining any previous successful comparison.
`src/utils/pipeline.js` allowlists metadata from both success and error envelopes.
No timers, polling or server events simulate stage progress.

Temporary conversations and drafts stay in memory during workspace navigation.
Leaving the workspace, reloading, changing accounts or signing out clears that
memory. **Save this message and final reply** is off by default and must be chosen
for each Send or Submit edit. It saves only that submitted text and a successful
restored reply in MySQL, never previous temporary messages or comparison/pipeline
artifacts. Retry and Regenerate remain temporary. Saved text can contain personal
details; do not save passwords or tokens.

Recent Conversations loads your saved history, ordered by recent activity, with
pagination, rename/delete actions, loading states and retryable errors. Refresh
the page and select a saved conversation to retrieve its messages. Older messages
can be loaded separately. Original and Final text remain available after reload;
Redacted/AI views and diagnostics remain unavailable because they were not stored.
New Chat starts a separate temporary workspace without deleting saved history.
Deleting a saved conversation removes all of its stored messages. Editing does
not rewrite saved history; another approved submission appends a new pair.

No chat content is placed in localStorage, sessionStorage or URLs. The sidebar
saves only its expanded/collapsed preference under `privacy-shield-sidebar`.
Conversation endpoints are available under /api/v1/conversations/.
Dashboard and Settings remain placeholders.

### Development-only chat preview

Sign in on the Vite dev server and open `/dev/chat-preview` in a separate tab.
Choose **Load example** to inspect synthetic Markdown, code, tables and long
messages. Submit sample text to see the preview typing indicator and a fixed
synthetic reply. Regenerate repeats this preview. The isolated preview does
not send drafts to any service. New Chat returns to the normal workspace.
The preview route and fixture module are excluded from production builds.

The copy controls write selected message or code text to the system clipboard
on request. Clipboard permission can be denied by the browser.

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

`VITE_PROCESSING_TIMEOUT_MS` controls the processing POST timeout (90,000 ms
by default). It must be a positive integer. Configure Gemini credentials only
in Django's root `.env`; the browser never contacts Gemini. Provider quota or
configuration failures show safe messages and require manual recovery.

The Vite proxy sends /api/ to Django with the original host. Verify the proxy at
http://127.0.0.1:5173/api/v1/health/. Use relative paths with the shared Axios
client in src/services/api.js. It uses /api/v1, a 45-second timeout, credentialed
requests and Django's csrftoken cookie and X-CSRFToken header. The auth
service initializes CSRF before POST and refreshes it after login. Only an
explicit 403 CSRF_FAILED is retried, once. The browser handles Django's
HttpOnly session cookie. Do not log credentials, cookies or Axios errors.
The proxy is for development only.

## Settings

The authenticated `/settings` page is available from the existing sidebar. It
shows read-only account details, browser-local Light/Dark/System appearance,
privacy explanations and Sign Out using the existing session flow. Saving still
requires explicit approval for each Send or Submit edit; there is no automatic
saving setting.

## Checks

The sidebar Dashboard now loads owner-scoped analytics from
`GET /api/v1/analytics/summary/` using the existing session-aware Axios client.
It supports calendar filters, measured cards and accessible bar charts, with
loading/empty/error states. No sample statistics are used. Counts and outcomes
are stored independently of optional chat saving.

```powershell
npm.cmd run lint
npm.cmd run build
npm.cmd test
npm.cmd run format
```

The build writes to dist. The formatter updates source files in place.
