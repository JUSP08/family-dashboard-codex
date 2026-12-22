import datetime
from zoneinfo import ZoneInfo
import json
from urllib.parse import urlparse

import requests
from dotenv import dotenv_values, set_key
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

from config import BACKEND_ROOT, settings


def screen_clock():
    return datetime.datetime.now(ZoneInfo(settings.dashboard_timezone))


def screen_free_sunday(now=None):
    return (now or screen_clock()).weekday() == 6


class QustodioController:
    def __init__(self):
        self.account_uid = settings.qustodio_account_uid
        self.base_url = "https://api.qustodio.com/v2"
        self.token = self._load_token()
        try:
            profiles = json.loads(settings.qustodio_profiles_json)
        except json.JSONDecodeError:
            profiles = {}
        self.kids = {
            str(name).lower(): str(uid)
            for name, uid in profiles.items()
            if name and uid
        } if isinstance(profiles, dict) else {}

    def get_auth_header(self):
        self.token = self._load_token()
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Qustodio-Client": "QustodioPARWeb/PAR-182.34.1-19-g8237c6af (p:browser)",
        }

    def _load_env_values(self):
        env_path = BACKEND_ROOT / ".env"
        return dotenv_values(env_path) if env_path.exists() else {}

    def _load_token(self):
        env_values = self._load_env_values()
        return (
            env_values.get("QUSTODIO_TOKEN")
            or env_values.get("TOKEN")
            or settings.qustodio_token
        )

    def _load_credentials(self):
        env_values = self._load_env_values()
        return (
            env_values.get("QUSTODIO_EMAIL") or settings.qustodio_email,
            env_values.get("QUSTODIO_PW") or settings.qustodio_password,
        )

    def refresh_token(self, headless=None):
        email, password = self._load_credentials()
        launch_headless = settings.qustodio_headless if headless is None else headless

        if not email or not password:
            print("Qustodio credentials are missing; cannot refresh token.")
            return None

        with sync_playwright() as p:
            print("Launching Qustodio login browser...")
            browser = p.chromium.launch(headless=launch_headless)
            scraped_token = {"value": None}
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/142.0.0.0 Safari/537.36"
                )
            )
            page = context.new_page()

            def capture_bearer_from_request(request):
                parsed = urlparse(request.url)
                if parsed.scheme != "https" or parsed.hostname != "api.qustodio.com":
                    return
                auth_header = request.headers.get("authorization", "")
                if auth_header.lower().startswith("bearer "):
                    scraped_token["value"] = auth_header.split(" ", 1)[1].strip()

            page.on("request", capture_bearer_from_request)

            stage = "loading_login_page"
            try:
                page.goto("https://family.qustodio.com/login")

                if "login" in page.url:
                    stage = "filling_login_form"
                    page.wait_for_selector("#form_email", timeout=10000)
                    page.fill("#form_email", email)
                    page.fill("#form_password", password)

                print("Monitoring network for the access token response...")

                token = None
                stage = "waiting_for_login_response"
                try:
                    with page.expect_response(
                        lambda response: (
                            urlparse(response.url).scheme == "https"
                            and urlparse(response.url).hostname == "api.qustodio.com"
                            and "oauth2/access_token" in urlparse(response.url).path
                        ),
                        timeout=30000,
                    ) as response_info:
                        page.click('button[type="submit"]')

                    try:
                        token_data = response_info.value.json()
                        token = token_data.get("access_token") if isinstance(token_data, dict) else None
                    except ValueError:
                        print("Login response was not JSON; checking captured API bearer.")
                except PlaywrightTimeoutError:
                    # A portal change can remove the expected OAuth response while
                    # authenticated API requests still carry the new bearer token.
                    print("Login response timeout; checking captured API bearer.")
                token = token or scraped_token["value"]

                if not token:
                    print("Token refresh failed: no token from OAuth response or Qustodio API requests. Login may require manual attention.")
                    return None

                stage = "saving_token"
                self._update_env(token)
                self.token = token
                print("SUCCESS: Token refreshed.")
                return self.token

            except Exception as exc:
                print(f"Token refresh failed at {stage}: {type(exc).__name__} (details withheld).")
                return None
            finally:
                browser.close()

    def _update_env(self, token):
        env_path = BACKEND_ROOT / ".env"
        env_path.touch(exist_ok=True)
        set_key(str(env_path), "QUSTODIO_TOKEN", token)
        set_key(str(env_path), "TOKEN", token)

    def add_time(self, name, minutes, uid=None):
        resolved_uid = uid or self.kids.get(name.lower())
        if not resolved_uid:
            print(f"Error: {name} not found in kids list.")
            return False

        if not self.token:
            print("Error: QUSTODIO_TOKEN is missing.")
            return False

        headers = self.get_auth_header()
        today = datetime.date.today().isoformat()

        usage_url = (
            f"{self.base_url}/accounts/{self.account_uid}/profiles/"
            f"{resolved_uid}/summary_hourly?date={today}"
        )
        usage_res = requests.get(
            usage_url,
            headers=headers,
            timeout=settings.qustodio_timeout_seconds,
        )

        if usage_res.status_code == 200:
            used_seconds = sum(
                item.get("screen_time_seconds", 0)
                for item in usage_res.json()
                if isinstance(item, dict)
            )
            print(f"{name.capitalize()} has used {used_seconds / 60:.1f}m today.")
        else:
            print("Could not fetch current usage, but continuing with time addition.")

        added_duration = int(minutes * 60)
        local_time = screen_clock()
        if screen_free_sunday(local_time):
            return False
        now_local = local_time.strftime("%Y%m%dT%H%M%S")

        payload = {
            "account_uid": self.account_uid,
            "profile_uid": resolved_uid,
            "restriction_type": 2,
            "usage_type": 0,
            "duration": added_duration,
            "rrule": f"DTSTART:{now_local}\nFREQ=DAILY;COUNT=1",
        }

        post_url = (
            f"{self.base_url}/accounts/{self.account_uid}/profiles/"
            f"{resolved_uid}/rules/calendar_restrictions"
        )
        res = requests.post(
            post_url,
            json=payload,
            headers=headers,
            timeout=settings.qustodio_timeout_seconds,
        )

        if res.status_code == 201:
            print(f"SUCCESS: Added {minutes}m block to {name.capitalize()}.")
            return True

        print(f"API Error: {res.status_code} - {res.text}")
        return False
