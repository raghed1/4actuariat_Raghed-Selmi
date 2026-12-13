import io
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import URLError

from explain import make_report


class ExplanationTests(unittest.TestCase):
    def setUp(self):
        self.evidence = {"failed_probes": 3, "recovered_http_status": 200,
                         "failure_to_recovered_response_ms": 4500}
        self.args = SimpleNamespace(model="qwen2.5:0.5b", ollama_port=11434, timeout=2,
                                    output_dir=Path("backend/target/anomaly/incident"))

    @patch("explain.build_opener")
    def test_valid_selection_uses_recorded_evidence(self, build_opener):
        response = self.response("recovery", "api_route")
        build_opener.return_value.open.return_value = response

        report = make_report(self.evidence, self.args)

        request = build_opener.return_value.open.call_args.args[0]
        schema = json.loads(request.data)["format"]
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/chat")
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(report["engine"], "ollama")
        self.assertIn("HTTP 200 after 4.50 seconds", report["headline"])
        self.assertTrue(report["recommended_checks"][0]["runbook"].endswith("#api-route"))

    @patch("explain.build_opener")
    def test_unknown_check_uses_fallback(self, build_opener):
        build_opener.return_value.open.return_value = self.response("impact", "unknown_check")

        report = make_report(self.evidence, self.args)

        self.assertEqual(report["engine"], "replay-fallback")
        self.assertIn("failed validation", report["fallback_reason"])
        self.assertTrue(report["recommended_checks"][0]["runbook"].endswith("#backend-readiness"))

    @patch("explain.build_opener")
    def test_unavailable_model_keeps_report(self, build_opener):
        build_opener.return_value.open.side_effect = URLError("offline")

        report = make_report(self.evidence, self.args)

        self.assertEqual(report["engine"], "replay-fallback")
        self.assertIn("3 consecutive probes", report["headline"])

    @staticmethod
    def response(headline, check):
        selection = json.dumps({"headline": headline, "first_check": check})
        return io.BytesIO(json.dumps({"done": True, "done_reason": "stop",
                                      "message": {"content": selection}}).encode())
