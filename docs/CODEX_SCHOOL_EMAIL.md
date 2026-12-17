# Ubuntu school email ownership

The dashboard user timer dashboard-school.timer invokes dashboard-school.service every 15 minutes. The worker uses the Ubuntu user's ChatGPT-authenticated Codex CLI. The local reader is read-only. Only changed, filtered messages and scheduling context are interpreted. The model receives short batch IDs, school text, dates and relevant profile details through stdin. Keep login files and private configuration outside the checkout. Avoid logging input or model output. Review provider retention and account limits separately. Filters reduce exposure but cannot recognize every sensitive passage.

The model proposes JSON. The Python worker verifies sources, evidence and family policy before reconciling dashboard custom events. It preserves manual edits and checks the calendar revision before writing. No direct Google Calendar writes, speaker calls or device controls are part of the job. The shared lock, state filename, ownership tags and snapshots retain legacy names for continuity. The preview writes only private diagnostics and extraction cache. Failed jobs do not advance message fingerprints on inference failure. Monitor the systemd result and feed age. Never enable a second writer to compensate for a failure.

## Migration and rollback

1. Deploy the tested revision with the old owner still selected. Run the synthetic check from backend using .venv/bin/python ../ops/codex-school-job.py --self-test. Verify ChatGPT login and confirm data permissions before processing real school notices.
2. Check the bus and briefing window. Pause the legacy school cron job, drain in-flight work using the shared lock and back up the school directory, private environment, scheduler metadata, dashboard database and delivery history. Verify backup integrity. Keep the backup owner-only.
3. Set SCHOOL_EMAIL_OWNER=codex in the private backend environment while holding the lock. Both named owners suppress the local fallback. Each job rechecks the file under the same lock. Link the two ops/dashboard-school units into the user systemd directory and reload the user manager.
4. Run the entry point with --preview and review counts before applying. Start the service once, verify the feed processing marker codex-chatgpt and check the legacy job remains paused. Enable the timer and verify its next trigger, health monitor, single dashboard service, bus heartbeat and delivery history.
5. To roll back, disable the timer, let any active job finish and acquire the lock. Set the owner back to hermes and resume only the paused school cron job. Keep the current shared state and newer manual edits. Verify the next feed and update the health monitor. Never restore an old database over newer activity.

The earlier comparison trials were read-only and cannot publish. Their findings after the ownership change do not measure Hermes.

## Reviewed calendar corrections

Preserve reviewed dashboard entries and manual overrides. The school worker checks saved exclusions by source, date, kind, title and start before replaying cached proposals. Prefer a timed school session to an all-day recap. Do not merge conflicting times, different schools, separate grades or preparation tasks solely on a shared label.

Codex distinguishes travel, setup and arrival from a competition or performance start. The validator holds apparent logistics times for review. A clear homeroom math workbook instruction can survive an unrelated review flag when the child, consecutive pages, return date and weekday agree. Verified calendar tasks take precedence over matching feed reminders. Private sections stay excluded except for narrowly recognized public schedule headings. Keep team access codes out of inference.
