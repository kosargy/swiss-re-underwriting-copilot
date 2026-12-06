"""Optional email notification for a new Streamlit session."""
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
import json
from urllib.request import HTTPRedirectHandler, Request, build_opener
import re

_STATE_KEY = "_visit_email_alert_attempted"
_MESSAGE = "New session opened: Swiss Real Estate Underwriting Copilot."
_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="visit-alert")
_SLOTS = BoundedSemaphore(8)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _send(api_key, recipient):
    try:
        request = Request(
            "https://api.resend.com/emails",
            data=json.dumps({
                "from": "Copilot Alerts <onboarding@resend.dev>",
                "to": [recipient],
                "subject": "New Copilot visit",
                "text": _MESSAGE,
            }).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "User-Agent": "copilot-visit-alerts/1.0",
            },
            method="POST",
        )
        with build_opener(_NoRedirect()).open(request, timeout=4):
            pass
    except Exception:
        # Delivery errors cannot break the app. Never log credentials.
        pass
    finally:
        _SLOTS.release()


def notify_visit_once(session_state, secrets):
    if session_state.get(_STATE_KEY):
        return
    session_state[_STATE_KEY] = True
    try:
        config = secrets["visit_alerts"]
        if config.get("enabled") is not True:
            return
        api_key = str(config["resend_api_key"]).strip()
        recipient = str(config["recipient_email"]).strip()
    except (FileNotFoundError, KeyError, TypeError, AttributeError):
        return

    if not re.fullmatch(r"re_[A-Za-z0-9_-]+", api_key):
        return
    if not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", recipient):
        return
    if not _SLOTS.acquire(blocking=False):
        return
    try:
        _EXECUTOR.submit(_send, api_key, recipient)
    except RuntimeError:
        _SLOTS.release()
