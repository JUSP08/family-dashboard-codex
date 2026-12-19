from __future__ import annotations

import secrets
from datetime import timedelta
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from waitress import serve

from config import FRONTEND_DIST, PROJECT_ROOT, settings
from db import init_db, log_event
from services.health_service import build_status
from services.bus_alert_service import get_bus_status, start_bus_monitor
from services.morning_briefing_service import get_briefing, start_morning_briefing
from services.home_assistant_service import (
    HomeAssistantError,
    broadcast_google_message,
    get_smart_home_entities,
    run_smart_home_action,
    get_thermostats,
    set_heat_target,
)
from services.auth_service import is_admin, login_admin, logout_admin, require_admin, verify_admin_pin
from services.calendar_service import fetch_calendar_events
from services.notify_service import send_redemption_notification
from services.qustodio_exact import QustodioController
from services.qustodio_service import grant_tablet_time, refresh_qustodio_token
from services.queue_service import start_background_workers
from services.redemption_service import RedemptionError, redeem
from services.sparkle_service import (
    get_current_sparkle,
    get_next_sparkle,
    get_or_create_daily_sparkle,
)
from services.state_service import (
    StateConflictError,
    get_full_state,
    has_protected_state_changes,
    save_full_state,
)
from services.theme_service import get_theme_preview, get_theme_image_path


def _load_session_secret() -> str:
    if settings.dashboard_secret_key:
        return settings.dashboard_secret_key

    secret_path = Path(settings.sqlite_path).resolve().parent / ".dashboard-secret"
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    if secret_path.exists():
        return secret_path.read_text(encoding="utf-8").strip()

    secret = secrets.token_hex(32)
    secret_path.write_text(secret, encoding="utf-8")
    return secret


def create_app() -> Flask:
    static_folder = str(FRONTEND_DIST)
    app = Flask(__name__, static_folder=static_folder, static_url_path="")
    app.secret_key = _load_session_secret()
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/api/bus-alerts")
    def bus_alerts():
        response = jsonify(get_bus_status())
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get("/api/morning-briefing")
    def morning_briefing():
        try:
            response = jsonify(get_briefing(request.args.get('date')))
        except ValueError:
            return jsonify({'error':'Choose a valid date within the next seven days.'}), 400
        except Exception:
            return jsonify({'error':'Morning briefing is unavailable. No announcement was sent.'}), 503
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get("/status")
    def status():
        return jsonify(build_status())

    @app.post("/api/admin/login")
    def api_admin_login():
        payload = request.get_json(silent=True) if request.is_json else {}
        if not isinstance(payload, dict):
            return jsonify({"success": False, "error": "Invalid JSON payload"}), 400
        result, status_code = login_admin(str(payload.get("pin", "")))
        return jsonify(result), status_code

    @app.post("/api/admin/logout")
    def api_admin_logout():
        logout_admin()
        return jsonify({"success": True})

    @app.get("/api/admin/status")
    def api_admin_status():
        return jsonify({"success": True, "is_admin": is_admin()})

    @app.get("/api/state")
    def api_get_state():
        return jsonify(get_full_state())

    @app.get("/api/theme/today")
    def api_daily_theme():
        date_key = str(request.args.get("date", "")).strip() or None
        try:
            return jsonify(get_theme_preview(date_key))
        except ValueError:
            return jsonify({"success": False, "error": "Invalid theme date"}), 400

    @app.get("/api/theme/image/<date_key>")
    def api_daily_theme_image(date_key: str):
        image_path = get_theme_image_path(date_key)
        if not image_path:
            return jsonify({"success": False, "error": "Theme image not found"}), 404
        response = send_from_directory(image_path.parent, image_path.name)
        response.headers["Cache-Control"] = "public, max-age=3600"
        return response

    @app.get("/api/calendar/events")
    def api_calendar_events():
        result, status_code = fetch_calendar_events(
            calendar_id=str(request.args.get("calendarId", "")).strip(),
            time_min=str(request.args.get("timeMin", "")).strip(),
            time_max=str(request.args.get("timeMax", "")).strip(),
        )
        return jsonify(result), status_code

    @app.put("/api/state")
    def api_put_state():
        if not request.is_json:
            return jsonify({"success": False, "error": "Expected JSON body"}), 400

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"success": False, "error": "Invalid JSON payload"}), 400

        if has_protected_state_changes(payload) and not is_admin():
            return jsonify({"success": False, "error": "Admin access required for configuration changes"}), 401

        expected_revision = payload.pop("_revision", None)
        if expected_revision is not None:
            try:
                expected_revision = int(expected_revision)
            except (TypeError, ValueError):
                return jsonify({"success": False, "error": "Invalid revision"}), 400
        try:
            saved = save_full_state(payload, expected_revision=expected_revision)
        except StateConflictError as exc:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": str(exc),
                        "current_revision": exc.current_revision,
                    }
                ),
                409,
            )
        return jsonify({"success": True, "state": saved})

    @app.post("/api/notify")
    @require_admin
    def api_notify():
        if not request.is_json:
            return jsonify({"success": False, "error": "Expected JSON body"}), 400

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"success": False, "error": "Invalid JSON payload"}), 400

        child_name = str(payload.get("child_name", "")).strip()
        reward_type = str(payload.get("type", "")).strip()
        target = str(payload.get("target", "")).strip()
        amount = payload.get("amount", "")

        if not child_name or not reward_type or not target or amount in ("", None):
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "child_name, amount, type, and target are required",
                    }
                ),
                400,
            )

        result = send_redemption_notification(
            child_name=child_name,
            amount=amount,
            reward_type=reward_type,
            target=target,
        )
        return jsonify(result)

    @app.post("/api/qustodio")
    @require_admin
    def api_qustodio():
        if not request.is_json:
            return jsonify({"success": False, "error": "Expected JSON body"}), 400

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"success": False, "error": "Invalid JSON payload"}), 400

        uid = str(payload.get("uid", "")).strip()
        name = str(payload.get("name", "")).strip()
        child_id = str(payload.get("child_id", "")).strip() or None

        try:
            minutes = int(payload.get("minutes", 0))
        except (TypeError, ValueError):
            minutes = 0

        if not uid or not name or minutes <= 0:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "uid, name, and positive minutes are required",
                    }
                ),
                400,
            )

        result = grant_tablet_time(
            uid=uid,
            name=name,
            minutes=minutes,
            child_id=child_id,
        )
        return jsonify(result)

    @app.get("/api/qustodio/token")
    @require_admin
    def api_qustodio_get_token():
        token = QustodioController().token or ""
        return jsonify(
            {
                "success": True,
                "masked_token": f"{token[:8]}...{token[-4:]}" if len(token) > 12 else "configured",
                "present": bool(token),
            }
        )

    @app.post("/api/qustodio/token/refresh")
    @require_admin
    def api_qustodio_refresh_token():
        success, detail, captured_output = refresh_qustodio_token(
            reason="manual_system_config"
        )
        token = QustodioController().token or ""
        status_code = 200 if success else 503
        return (
            jsonify(
                {
                    "success": success,
                    "detail": detail,
                    "masked_token": f"{token[:8]}...{token[-4:]}" if len(token) > 12 else "configured",
                    "present": bool(token),
                    "captured_output": captured_output,
                }
            ),
            status_code,
        )

    @app.post("/api/sparkle")
    def api_sparkle():
        payload = request.get_json(silent=True) if request.is_json else {}
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return jsonify({"success": False, "error": "Invalid JSON payload"}), 400

        next_sparkle = bool(payload.get("nextSparkle", False))
        if payload.get("forceRefresh") and not next_sparkle and not is_admin():
            return jsonify({"success": False, "error": "Admin access required"}), 401

        today_key = str(payload.get("todayKey", "")).strip() or None
        if next_sparkle:
            result = get_next_sparkle(today_key=today_key)
        elif not payload.get("forceRefresh"):
            result = get_current_sparkle(today_key=today_key)
        else:
            result = get_or_create_daily_sparkle(
                force_refresh=bool(payload.get("forceRefresh", False)),
                today_key=today_key,
            )
        status_code = 200 if result.get("success") else 503
        return jsonify(result), status_code

    @app.get("/api/smart-home/thermostats")
    def thermostats():
        try:
            return jsonify(rooms=get_thermostats()), 200, {"Cache-Control": "no-store"}
        except HomeAssistantError:
            return jsonify(error="Cannot reach Home Assistant."), 503

    @app.post("/api/smart-home/thermostats")
    def change_temperature():
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("pin"), str):
            return jsonify(error="Admin PIN required."), 401
        result, status = verify_admin_pin(data["pin"])
        if status != 200:
            return jsonify(result), status
        try:
            set_heat_target(data.get("id"), data.get("target"), data.get("previous"))
            return jsonify(success=True)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except HomeAssistantError:
            return jsonify(error="Could not verify the change. Check the thermostat."), 503

    @app.get("/api/smart-home/entities")
    def api_smart_home_entities():
        try:
            return jsonify(get_smart_home_entities())
        except HomeAssistantError as exc:
            return jsonify({"success": False, "error": str(exc)}), 503

    @app.post("/api/smart-home/action")
    def api_smart_home_action():
        payload = request.get_json(silent=True) if request.is_json else None
        if not isinstance(payload, dict):
            return jsonify({"success": False, "error": "Expected JSON body"}), 400
        try:
            result = run_smart_home_action(
                entity_id=str(payload.get("entityId", "")).strip(),
                action=str(payload.get("action", "")).strip(),
                value=payload.get("value"),
            )
            return jsonify(result)
        except HomeAssistantError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400

    @app.post("/api/smart-home/broadcast")
    def api_smart_home_broadcast():
        payload = request.get_json(silent=True) if request.is_json else None
        if not isinstance(payload, dict):
            return jsonify({"success": False, "error": "Expected JSON body"}), 400
        targets = payload.get("targets", [])
        if not isinstance(targets, list):
            targets = []
        try:
            return jsonify(
                broadcast_google_message(str(payload.get("message", "")), targets)
            )
        except HomeAssistantError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400

    @app.post("/api/redemptions")
    def api_redemptions():
        if not request.is_json:
            return jsonify({"success": False, "error": "Expected JSON body"}), 400
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"success": False, "error": "Invalid JSON payload"}), 400

        try:
            result = redeem(
                redemption_id=str(payload.get("redemption_id", "")).strip(),
                child_id=str(payload.get("child_id", "")).strip(),
                child_name=str(payload.get("child_name", "")).strip(),
                reward_type=str(payload.get("type", "")).strip(),
                target=str(payload.get("target", "")).strip(),
                amount=payload.get("amount"),
            )
        except RedemptionError as exc:
            return jsonify({"success": False, "error": str(exc)}), exc.status_code
        return jsonify(result)

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def serve_frontend(path: str):
        dist_path = Path(app.static_folder or "")
        requested = dist_path / path

        if path and requested.exists() and requested.is_file():
            return send_from_directory(app.static_folder, path)

        index_file = dist_path / "index.html"
        if index_file.exists():
            return send_from_directory(app.static_folder, "index.html")

        return (
            jsonify(
                {
                    "success": False,
                    "error": "frontend/dist/index.html not found",
                    "hint": "Run npm run build in the frontend folder first.",
                }
            ),
            404,
        )

    return app


if __name__ == "__main__":
    init_db()
    start_background_workers()
    start_bus_monitor()
    start_morning_briefing()

    app = create_app()

    log_event(
        event_type="app_started",
        payload={"host": settings.app_host, "port": settings.app_port},
        status="success",
        entity_type="system",
        entity_id="startup",
    )

    print(f"Starting Family Dashboard Windows backend on {settings.app_host}:{settings.app_port}")
    print(f"Serving frontend from: {FRONTEND_DIST}")
    print(f"Project root: {PROJECT_ROOT}")

    serve(app, host=settings.app_host, port=settings.app_port)
