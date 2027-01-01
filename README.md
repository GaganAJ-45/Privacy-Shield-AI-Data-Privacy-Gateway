# Privacy Shield

Privacy Shield detects PII locally, matches entities, redacts and validates messages,
sends sanitized text to Gemini, then restores the reply locally. Each request is
independent. Saving requires per-submission consent. Analytics stores metadata.

## Windows development

Python 3.13, Node 22 and MySQL are required. Preserve your existing .env.

~~~powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
~~~

In another terminal:

~~~powershell
cd frontend
npm ci
npm run dev
~~~

Open http://127.0.0.1:5173. The Vite proxy forwards /api to Django.
Local defaults allow loopback requests. Use the existing DB_* and GEMINI_* values.
If SECRET_KEY is absent locally, Django generates .local-secret-key once; it is
excluded from Git and Docker. Existing sessions will expire when the secret changes.

## Same-origin production

Docker builds React and installs the pinned Python dependencies, mysqlclient
system libraries and en_core_web_sm language model. Gunicorn listens on
0.0.0.0:$PORT (8000 default), with one worker and two threads to limit NLP memory
and retain a single-process throttle cache. Size the service for the NLP model.

Django serves the built React routes /, /chat, /dashboard, /settings, /login and
/register, including refresh navigation. WhiteNoise serves assets and collected
admin/documentation static files. /api/, /admin/, /health/ and the authenticated
legacy /process/ endpoint remain available.

Set these variables on the Railway application service:

| Variable | Production value |
| --- | --- |
| PRODUCTION | true |
| SECRET_KEY | A unique randomly generated secret |
| DEBUG | false |
| ALLOWED_HOSTS | your-app.up.railway.app, optional custom hostname |
| CSRF_TRUSTED_ORIGINS | https://your-app.up.railway.app, optional HTTPS custom origin |
| LOCAL_ONLY | false |
| TRUST_PROXY | true |
| SECURE_SSL_REDIRECT | true |
| SECURE_COOKIES | true |
| SESSION_COOKIE_AGE | 3600 |
| DB_HOST | ${{MySQL.MYSQLHOST}} |
| DB_PORT | ${{MySQL.MYSQLPORT}} |
| DB_NAME | ${{MySQL.MYSQLDATABASE}} |
| DB_USER | ${{MySQL.MYSQLUSER}} |
| DB_PASSWORD | ${{MySQL.MYSQLPASSWORD}} |
| GEMINI_API_KEY | Your existing key, entered privately |
| GEMINI_MODEL | Your configured supported Gemini model |
| GEMINI_FALLBACK_MODEL | Your configured fallback, or blank to disable |

Replace MySQL in references with the actual Railway service name. Native MYSQL*
variables are also accepted when DB_* overrides are absent. Keep MySQL on Railway's
private network. ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS use comma-separated entries.
Railway supplies PORT. No VITE_* credentials belong in the build.

TRUST_PROXY accepts X-Forwarded-Proto from the deployment proxy. Enable it only
behind a trusted proxy that sets this header. Production must use HTTPS.
The existing registration/login rate limiter uses process-local memory and the
direct peer address. Behind Railway, users may share a proxy quota; multi-worker
or multi-replica scaling requires a separate shared-throttling design.

Create a Railway application service from this GitHub repository with the root
Dockerfile. Add/link its MySQL service and set the variables above. Configure:

- Pre-deploy command: python manage.py migrate --noinput
- Health path: /health/
- Start command: leave unset to use the backend entrypoint and Docker CMD
- Generate the HTTPS application domain and use it in the host/origin variables.

The backend entrypoint runs migrations and collects static files, then execs Gunicorn. Migrations run in Railway's
pre-deploy container with database connectivity. They are deliberately separate
from image building and web-worker startup.

Official references: [Railway migrations](https://docs.railway.com/deployments/pre-deploy-command),
[MySQL variables](https://docs.railway.com/databases/mysql),
[Docker start commands](https://docs.railway.com/deployments/start-command).

Migrations preserve existing records; take a database backup before production
schema changes. Connecting to a new Railway database creates the schema there;
it does not transfer existing local users or chats. Data transfer requires a
separate intentional backup/import. Do not reset migrations or delete volumes.

## Three-service Docker Compose

Compose runs separate `frontend`, `backend` and `db` services. The frontend builds
React with Node and serves it through Nginx on port 5173. Nginx proxies `/api`,
`/admin` and `/health` to Django. The backend installs Python dependencies and
the spaCy model, then runs Gunicorn on port 8000. MySQL uses `mysql:8.4` and is
reachable by the backend at hostname `db`.

Create the Docker environment file first. `.env` is for normal local development,
while `.env.docker` is used only by Compose. Replace its placeholder Gemini key
and passwords privately.

~~~powershell
Copy-Item .env.docker.example .env.docker
docker compose --env-file .env.docker up --build
~~~

Linux/macOS uses `cp .env.docker.example .env.docker`. Open
http://localhost:5173. Run migrations from another terminal:

~~~powershell
docker compose --env-file .env.docker logs
docker compose --env-file .env.docker down
~~~

Migrations and static collection run automatically before Gunicorn starts. If
either command fails, the backend exits and does not serve requests. MySQL is
published on host port `3307` by default through `MYSQL_HOST_PORT`, while the
container remains on internal port `3306`. `DB_HOST=db`
works because `db` is the Compose service name. The browser uses
`VITE_API_BASE_URL=http://localhost:8000` for backend access. `docker compose down`
keeps the named `mysql_data` volume. Do not add `-v` unless you intentionally
want to delete Docker MySQL data. Real `.env` and `.env.docker` files must never
be committed. The example files contain placeholders only. The stack does not
use `host.docker.internal` for database access. Windows development continues to use the existing venv,
Vite server and local MySQL configuration.

## Push to GitHub

Create an empty private GitHub repository, then run from the project root:

~~~powershell
git init
git add .
git diff --cached --stat
git commit -m "Prepare Privacy Shield for Railway"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/privacy-shield.git
git push -u origin main
~~~

If origin already exists, use git remote set-url origin with the intended URL.
.env, local keys, databases, logs, virtual environments and generated assets are
ignored. Ignore rules do not remove files already tracked by Git; remove any
previously tracked secret file from the index before committing. Never commit
actual credentials. Docker excludes local secrets and database backups.

## Operational notes

Manual testing examples are documented in [TEST_EXAMPLES.md](TEST_EXAMPLES.md).

The React production build was requested as part of this setup. No separate
verification suite, container build, push or deployment was performed.
The first Railway build must resolve the existing pinned packages and NLP model.
The image uses ephemeral local log files; arrange persistent log collection and
retention for deployment. /health/ is liveness only, not a database/provider probe.
Keep MySQL backups enabled. Browser cancellation cannot guarantee cancellation
of server or provider processing. Detection remains probabilistic.
