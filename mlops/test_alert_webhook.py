import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import URLError

from alert_webhook import parse_alerts, record_alerts


def delivery(status="firing"):
    return {"version": "4", "alerts": [{
        "status": status, "labels": {"alertname": "BackendMetricsUnavailable", "instance": "backend:8082"},
        "annotations": {"observed_value": "0.000000", "description": "UNTRUSTED TEXT"},
        "startsAt": "2026-12-13T12:00:00Z", "endsAt": "2026-12-13T12:01:00Z",
        "fingerprint": "1234567890abcdef",
    }]}


class AlertWebhookTests(unittest.TestCase):
    def test_budget_alerts_preserve_service_and_ratio(self):
        for service in ("Backend", "Projects"):
            item = delivery()
            item["alerts"][0]["labels"]["alertname"] = service + "ErrorBudgetExhausted"
            item["alerts"][0]["annotations"]["observed_value"] = "0.025"
            report, = parse_alerts(item)
            self.assertIn(service.lower(), report["context"].lower())
            self.assertEqual(report["observed_value"], 0.025)
            self.assertEqual(report["rule_threshold"], 0.01)

    def test_only_known_evidence_reaches_the_report(self):
        firing, = parse_alerts(delivery())
        self.assertEqual(firing["observed_value"], 0)
        self.assertIsNone(firing["resolved_at"])
        self.assertNotIn("UNTRUSTED TEXT", json.dumps(firing))
        invalid = delivery()
        invalid["alerts"][0]["annotations"]["observed_value"] = "NaN"
        self.assertIsNone(parse_alerts(invalid)[0]["observed_value"])
        invalid["alerts"][0]["fingerprint"] = "../../outside"
        with self.assertRaises(ValueError):
            parse_alerts(invalid)

    @patch("explain.select_with_ollama", side_effect=URLError("offline"))
    def test_retry_keeps_one_report_and_resolution_keeps_a_separate_report(self, model):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            args = SimpleNamespace(output_dir=output, model="qwen2.5:0.5b", ollama_port=11434,
                                   timeout=1, runbook_link="runbook.md")
            firing = parse_alerts(delivery())
            self.assertEqual(record_alerts(firing, args), {"created": 1, "duplicate": 0})
            self.assertEqual(record_alerts(firing, args), {"created": 0, "duplicate": 1})
            self.assertEqual(record_alerts(parse_alerts(delivery("resolved")), args), {"created": 1, "duplicate": 0})
            records = [json.loads(path.read_text(encoding="utf-8")) for path in output.glob("*.json")]
            self.assertEqual(model.call_count, 2)
            self.assertEqual(len(list(output.glob("*.md"))), 2)
            self.assertEqual({item["engine"] for item in records}, {"alert-fallback"})
            self.assertEqual({item["evidence"]["status"] for item in records}, {"firing", "resolved"})
            resolved = next(item for item in records if item["evidence"]["status"] == "resolved")
            self.assertIsNone(resolved["evidence"]["observed_value"])
