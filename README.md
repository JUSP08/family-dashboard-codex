# Family Dashboard

Develop and release from GitHub main. See [workflow](AGENTS.md) and [Ubuntu deployment](docs/UBUNTU_DEPLOY.md).

A React/Vite family command center with a Flask/Waitress backend. The dashboard
includes calendars, Daily Coach activities, gigs, balances, school menus,
suggestions, rewards, and Home Assistant smart-home controls.

## Runtime layout

- `frontend/` - React user interface built with Vite
- `backend/` - Flask API and Waitress production server
- `backend/data/family_dashboard.db` - default SQLite state database
- Backend port: `8099`

## Smart Home tab

The Smart Home tab connects to Home Assistant through the Flask backend. The
Home Assistant token stays on the server and is never sent to the browser.

Supported dashboard controls:

- Lights: on/off and 25%, 60%, or 100% brightness
- Switches, fans, and input booleans
- Media players and Google Cast speakers: play/pause, stop, volume, and mute
- Home Assistant scenes
- Google Assistant speaker announcements
- Climate status display
- Automatic state refresh every 15 seconds

The backend intentionally limits commands to a whitelist of supported entity
domains and actions.

### Home Assistant configuration

Create `backend/.env` from `backend/.env.example`, then configure:

```env
HA_URL=http://192.168.50.50:8123
HA_TOKEN=your-home-assistant-long-lived-access-token
```

Create the token in Home Assistant under **User profile > Security > Long-Lived
Access Tokens**. Home Assistant only displays the token once.

Never commit `backend/.env` or paste its token into chat, issues, logs, or
screenshots.

To display only selected devices, add a comma-separated allowlist:

```env
HA_ENTITY_ALLOWLIST=light.kitchen,light.living_room,media_player.kitchen_speaker
```

Leave `HA_ENTITY_ALLOWLIST` blank to show every supported Home Assistant entity.

Speaker announcements require Home Assistant's Google Assistant SDK integration
and its `notify.google_assistant_sdk` action. Speaker media controls require the
Google Cast or another compatible media-player integration.

### Smart Home API routes

- `GET /api/smart-home/entities` - sanitized supported entity states
- `POST /api/smart-home/action` - validated device actions
- `POST /api/smart-home/broadcast` - Google Assistant announcements

## Private configuration

Copy `backend/.env.example` to `backend/.env` and configure:

- A private four-digit `DASHBOARD_ADMIN_PIN` and long random `DASHBOARD_SECRET_KEY`
- Qustodio email, password, token, account UID, and child profile UID map
- `GOOGLE_API_KEY` for Google Calendar; the key remains on the backend
- Home Assistant URL, token, webhook IDs, and optional entity allowlist

Normal family interactions remain available on the trusted home network. Admin
configuration, direct notification/Qustodio calls, and token refresh require a
server-validated admin session. The Qustodio token is never returned to the
browser.

Redemptions use unique transaction IDs. Qustodio retries retain that ID, stop
after five attempts or 48 hours, and then require manual review. Daily rewards
are calculated once by the backend and catch up after downtime.

### Read-only Qustodio check (Ubuntu)

From the Ubuntu SSH session, run:

```bash
cd ~/family-dashboard-codex
backend/.venv/bin/python backend/scripts/check_qustodio.py --check-api
```

This prints configuration presence, token-name conflicts, an unverified JWT
expiry hint when available, and the HTTP status from one usage GET. It never
prints tokens/passwords, refreshes credentials, grants time, or retries queued
redemptions. HTTP 200 confirms access to that profile's usage; 401 means
authentication was rejected (possibly expired/revoked); 403 does not prove expiry.
Without `--check-api`, the check is offline only.
The profile is selected from saved `childrenData[].qustodioUid` in the database
(opened read-only), falling back to `QUSTODIO_PROFILES_JSON` if needed. An empty
environment profile map alone does not mean dashboard profile mappings are missing.

Both `QUSTODIO_TOKEN` and legacy `TOKEN` are supported. If both are present in
`backend/.env`, `QUSTODIO_TOKEN` wins. Settings' **Refresh Token** uses the configured
Qustodio email/password and Playwright, and saves the result under both names.
The scheduled refresh interval is 30 days, not the token's expiry claim.
After refreshing on a running server, its background worker may retry pending
time grants. Review outstanding redemptions before refreshing.

Do not use `test_qustodio_exact.py` or `verify_qustodio_effect.py` as health
checks: these older scripts actually attempt to add five minutes of screen time.

## Build and run

Build the frontend:

```bash
cd frontend
npm ci
npm run build
```

Run the backend from the repository root on Linux:

```bash
./backend/.venv/bin/python backend/app.py
```

Run it on Windows PowerShell:

```powershell
.\backend\.venv\Scripts\python.exe .\backend\app.py
```

The backend serves the production frontend from `frontend/dist`.

Daily Sparkles use a persistent collection of 60 offline cards, with no paid
generation or network calls. The refresh button advances to the next card.
Cards do not repeat within a cycle; after exhaustion, the least recently shown
cards become available again. This does not enforce a 30-day no-repeat window.

The server-side Gemini key creates one original 16:9 dashboard
background per local date. Theme concepts rotate through sports, dance,
creator, creature-adventure, toy, maker, arcade, music, and meme-inspired
directions, plus smiley faces, rainbows, hearts, space, galaxies, constellations,
sea, abyss, beach, and snow day, without requesting branded characters or logos.
The worker prepares today and tomorrow independently. The header shows tomorrow's
theme to the right of today's, with artwork thumbnails when ready. Generated artwork
is cached under `backend/data/themes`; the deterministic gradient theme remains
available whenever generation is delayed or unavailable.

Child-facing screens use larger wall-screen text, high-contrast reading
surfaces, and locally bundled Lexend and Atkinson Hyperlegible fonts alongside
Verdana. Readable fonts rotate with the daily theme; the font selector and
per-browser overrides have been removed. Home leaves open background space
around readable, translucent sections and opens a three-day
agenda with Week and Month still available. Desktop uses left navigation, a wide
center calendar, and a right weather/Sparkle pane. Week event titles wrap fully;
busy days scroll independently with visible scrollbars and keyboard access.
Bus monitoring and the daily digest open from labeled buttons in System Config;
an active bus arrival
still shows a prominent banner. Coach supports an individual-child
filter and roomier scrollable task rows. Speaker buttons read tasks and Sparkle
using the browser's available speech voices; voice availability depends on the
device. Font license files are included under `frontend/public/fonts`.

Calendar display copies are collapsed across sources when their normalized
titles, dates and times match. Common school-closure wording is normalized,
and multi-day closures still appear once on every applicable date. Different
times or conflicting locations remain distinct. Event details retain source
calendar labels; removing a combined entry hides all its feed copies from the
dashboard without changing the source calendars.

## Data, backups, and deployment

Persistent family data is stored in `backend/data/family_dashboard.db`.
Database and environment files are excluded from Git. Generated theme images
are also excluded, but are a disposable cache and regenerate automatically.
Before updating, stop the dashboard and copy the database plus `backend/.env`
to encrypted storage.

On Ubuntu, routine updates are handled by the guarded deployment script:

```bash
cd ~/family-dashboard-codex
./ops/update-dashboard.sh
```

From Windows, double-click `DeployToUbuntu.bat` to perform the same guarded
update, build, restart, and health check over SSH.

See [`docs/UBUNTU_DEPLOY.md`](docs/UBUNTU_DEPLOY.md) for the full update,
verification, one-time history migration, and rollback instructions.

On Windows, `RunScript.bat` rebuilds the latest frontend and starts the backend.
Restoring consists of replacing the stopped dashboard's database and `.env`
with the backed-up copies before restarting.

## Smart Home validation status

The Smart Home implementation was checked with:

- Vite production build
- Python bytecode compilation
- Flask endpoint setup-state test
- Browser navigation and visual verification

Live entity discovery and device actions require a valid `HA_TOKEN` on the
deployment host.
