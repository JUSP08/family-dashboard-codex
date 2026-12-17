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
and runtime databases out of commits.

## Standing workflow for requested dashboard changes

The project owner authorizes the following steps for each requested implementation
without a separate request to commit, push, deploy or restart the dashboard.
Respect explicit limits such as preview only, local only or hold deployment.
Questions, investigations and reviews alone do not trigger a release.

1. Sync main with origin/main by fast-forward when safe. Preserve unrelated
   changes and resolve any deployment drift before releasing.
2. Implement the request and add relevant tests. Run the offline backend suite
   (`python backend/scripts/run_tests.py`), `node --test frontend/src/*.test.mjs ops/*.test.mjs`
   and `npm --prefix frontend run build` before publishing runtime changes.
   Use an isolated copy when needed. For documentation or instructions alone,
   review the diff and run `git diff --cached --check`.
3. Review staged content for scope and privacy. After checks pass, commit only
   the requested changes and push to GitHub main. Verify the remote commit.
4. Deploy the tested revision to Ubuntu using docs/UBUNTU_DEPLOY.md and the
   guarded updater. Confirm the target revision, service ownership, briefing
   window, bus readiness and backup protections. If the entire pending diff
   is documentation or instructions only, fast-forward the clean Ubuntu main
   checkout without rebuilding or restarting.
5. Verify the live revision, one systemd dashboard service, HTTP health,
   fresh bus heartbeat and applicable feature checks. Report the commit,
   test results and deployment status separately.

Fix failures and retry when safe. Never bypass a failed check, force-push,
overwrite unrelated work or deploy an untested revision. If blocked, report
which steps succeeded and what remains pending.

## Household operations

Keep the Ubuntu ChatGPT-authenticated Codex school worker as the only school
calendar writer after cutover. Never run the legacy scheduler alongside it.
Preserve manual calendar edits,
bus priority and once-daily briefing delivery. Never test by sending real alerts.
