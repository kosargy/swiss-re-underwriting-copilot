import unittest
from unittest.mock import patch, MagicMock
import json
import visit_alerts as alerts

CONFIG = {"visit_alerts": {
    "enabled": True, "resend_api_key": "re_testTOKEN",
    "recipient_email": "owner@example.com",
}}


class VisitAlerts(unittest.TestCase):
    @patch("visit_alerts._EXECUTOR")
    @patch("visit_alerts._SLOTS")
    def test_one_alert_attempt_per_session(self, slots, executor):
        slots.acquire.return_value = True
        session = {}
        alerts.notify_visit_once(session, CONFIG)
        alerts.notify_visit_once(session, CONFIG)
        alerts.notify_visit_once({}, CONFIG)
        self.assertEqual(executor.submit.call_count, 2)
        executor.submit.assert_called_with(alerts._send, "re_testTOKEN", "owner@example.com")

    @patch("visit_alerts._EXECUTOR")
    def test_no_alert_without_valid_configuration(self, executor):
        alerts.notify_visit_once({}, {})
        alerts.notify_visit_once({}, {"visit_alerts": {"enabled": False}})
        alerts.notify_visit_once({}, {"visit_alerts": {**CONFIG["visit_alerts"],
                                                        "recipient_email": "bad-address"}})
        executor.submit.assert_not_called()

    @patch("visit_alerts.build_opener")
    @patch("visit_alerts._SLOTS")
    def test_only_fixed_visit_message_sent(self, slots, opener):
        opener.return_value.open.return_value = MagicMock()
        alerts._send("re_testTOKEN", "owner@example.com")
        kwargs = opener.return_value.open.call_args.kwargs
        req = opener.return_value.open.call_args.args[0]
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(kwargs["timeout"], 4)
        self.assertEqual(req.full_url, "https://api.resend.com/emails")
        self.assertEqual(req.get_header("Authorization"), "Bearer re_testTOKEN")
        self.assertEqual(json.loads(req.data), {
            "from": "Copilot Alerts <onboarding@resend.dev>",
            "to": ["owner@example.com"],
            "subject": "New Copilot visit",
            "text": alerts._MESSAGE,
        })
        slots.release.assert_called_once()

    @patch("visit_alerts.build_opener")
    @patch("visit_alerts._SLOTS")
    def test_delivery_failure_is_silent(self, slots, opener):
        opener.return_value.open.side_effect = TimeoutError
        alerts._send("re_testTOKEN", "owner@example.com")
        slots.release.assert_called_once()
