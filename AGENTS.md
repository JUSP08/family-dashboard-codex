# Family dashboard development

Use JUSP08/family-dashboard-codex on GitHub as the source of truth. Integrate
changes on main. Start by checking status, fetching origin and comparing main
with origin/main. Preserve local edits. Bring any deployment drift back here
for review before updating the server. Keep dashboard code, tests, deployment
scripts and documentation together in this repo.

The Hermes project is for operations and private configuration. Treat old
patches, export folders and bundles as historical material. Do not build
another dashboard there or develop directly in the Ubuntu deployment.

This repository is public. Stage reviewed paths only. Use synthetic fixtures.
Keep names, household profiles, mail, calendar data, credentials, logs, backups
and runtime databases out of commits. Run the offline backend suite, Node tests
and frontend build before publishing. Follow docs/UBUNTU_DEPLOY.md for authorized
deployments. Verify one systemd service, HTTP health and a fresh bus heartbeat.
Keep Hermes as the only school calendar writer. Preserve manual calendar edits,
bus priority and once-daily briefing delivery. Never test by sending real alerts.
