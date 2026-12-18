import argparse
import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from explain import explain_evidence


@dataclass(frozen=True)
class AlertRule:
    condition: str
    metric: str
    unit: str
    threshold: float
    first_check: str


RULES = {
    "BackendMetricsUnavailable": AlertRule("Prometheus could not scrape the backend", "up", "flag", 0,
                                           "backend_readiness"),
    "BackendHighErrorRate": AlertRule("The backend 5xx ratio exceeded 5%", "HTTP 5xx ratio", "ratio", 0.05,
                                      "release_history"),
    "BackendHighLatency": AlertRule("Backend p95 latency exceeded 500 ms", "Backend p95 latency", "seconds", 0.5,
                                    "api_route"),
}
RULES.update({
    "BackendErrorBudgetExhausted": AlertRule("Backend exceeded its five-minute error budget",
                                             "HTTP 5xx ratio", "ratio", 0.01, "release_history"),
    "ProjectsErrorBudgetExhausted": AlertRule("Projects exceeded its five-minute error budget",
                                              "HTTP 5xx ratio", "ratio", 0.01, "release_history"),
    "ProjectsMetricsUnavailable": AlertRule("Projects scrape unavailable", "up", "flag", 0, "backend_readiness"),
    "ProjectsHighErrorRate": AlertRule("Projects 5xx ratio exceeded 5%", "HTTP 5xx ratio", "ratio", 0.05, "release_history"),
    "ProjectsHighLatency": AlertRule("Projects p95 exceeded 500 ms", "Projects p95 latency", "seconds", 0.5, "api_route"),
})
MAX_BODY_BYTES = 128 * 1024


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Alert timestamp is missing a timezone")
    return parsed.astimezone(timezone.utc).isoformat()


def observed_metric(value, unit):
    try:
        observed = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(observed) or observed < 0 or (unit in ("flag", "ratio") and observed > 1):
        return None
    return observed


def parse_alerts(payload):
    if payload["version"] != "4" or not isinstance(payload["alerts"], list):
        raise ValueError("Expected Alertmanager webhook version 4")
    alerts = []
    for alert in payload["alerts"]:
        name = alert["labels"]["alertname"]
        if name not in RULES:
            continue
        rule = RULES[name]
        status = alert["status"]
        if status not in ("firing", "resolved"):
            raise ValueError("Unknown alert status")
        fingerprint = alert["fingerprint"]
        if not re.fullmatch(r"[0-9a-f]{16}", fingerprint):
            raise ValueError("Expected an Alertmanager fingerprint")
        start = timestamp(alert["startsAt"])
        end = timestamp(alert["endsAt"]) if status == "resolved" else None
        if end is not None and datetime.fromisoformat(end) < datetime.fromisoformat(start):
            raise ValueError("Resolved time precedes firing time")
        instance = alert["labels"].get("instance", "aggregate")
        if not re.fullmatch(r"[A-Za-z0-9._:\[\]-]{1,160}", instance):
            instance = "unavailable"
        observed = None
        if status == "firing":
            observed = observed_metric(alert.get("annotations", {}).get("observed_value"), rule.unit)
        alerts.append({
            "context": "Live Projects alert received from Alertmanager" if name.startswith("Projects") else "Live backend alert received from Alertmanager",
            "alertname": name, "status": status, "instance": instance, "fingerprint": fingerprint,
            "starts_at": start, "resolved_at": end, "metric": rule.metric, "unit": rule.unit,
            "observed_value": observed, "rule_threshold": rule.threshold,
        })
    return alerts


def metric_text(value, unit):
    if unit == "ratio":
        return f"{value:.2%}"
    if unit == "seconds":
        return f"{value * 1000:.1f} ms"
    return f"{value:g}"


def report_alert(evidence, args):
    name = evidence["alertname"]
    rule = RULES[name]
    if evidence["status"] == "firing":
        headlines = {"condition": f"{rule.condition}."}
        if evidence["observed_value"] is not None:
            measured = metric_text(evidence["observed_value"], rule.unit)
            headlines["measurement"] = f"Prometheus observed {rule.metric} at {measured} when {name} fired."
    else:
        headlines = {"condition": f"Alertmanager marked {name} resolved."}
    default = {"headline": "condition", "first_check": rule.first_check}
    return explain_evidence(evidence, headlines, args, default, "alert-fallback", args.runbook_link)


def render_report(report):
    evidence = report["evidence"]
    lines = [f"# {evidence['alertname']} · {evidence['status']}", "", report["headline"], "",
             f"Engine `{report['engine']}` · Requested model `{report['requested_model']}`", "",
             f"- Instance `{evidence['instance']}`", f"- Fingerprint `{evidence['fingerprint']}`",
             f"- Alert started `{evidence['starts_at']}`"]
    if evidence["resolved_at"]:
        lines.append(f"- Alert resolved `{evidence['resolved_at']}`")
    if evidence["observed_value"] is not None:
        unit = evidence["unit"]
        lines.append(f"- Observed {evidence['metric']} **{metric_text(evidence['observed_value'], unit)}**")
        lines.append(f"- Rule threshold **{metric_text(evidence['rule_threshold'], unit)}**")
    if report["fallback_reason"]:
        lines.extend(["", report["fallback_reason"]])
    lines.extend(["", "## Suggested checks", ""])
    lines.extend(f"{index}. [{check['description']}]({check['runbook']})"
                 for index, check in enumerate(report["recommended_checks"], start=1))
    return "\n".join(lines) + "\n"


def write_atomic(path, contents):
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(contents)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def record_alerts(alerts, args):
    created = 0
    for evidence in alerts:
        identity = json.dumps([evidence[key] for key in ("fingerprint", "starts_at", "status")])
        suffix = hashlib.sha256(identity.encode()).hexdigest()[:20]
        stem = f"{evidence['alertname']}-{evidence['status']}-{suffix}"
        record = args.output_dir / f"{stem}.json"
        if record.exists():
            continue
        report = report_alert(evidence, args)
        write_atomic(record.with_suffix(".md"), render_report(report))
        write_atomic(record, json.dumps(report, indent=2) + "\n")
        created += 1
    return {"created": created, "duplicate": len(alerts) - created}


class Receiver(BaseHTTPRequestHandler):
    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/healthz":
            self.reply(200, {"status": "ready"})
        else:
            self.reply(404, {"error": "Unknown endpoint"})

    def do_POST(self):
        if self.path != "/alerts":
            self.reply(404, {"error": "Unknown endpoint"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY_BYTES:
                raise ValueError("Invalid request size")
            self.connection.settimeout(5)
            alerts = parse_alerts(json.loads(self.rfile.read(length)))
        except (ValueError, TypeError, KeyError, AttributeError, TimeoutError):
            self.reply(400, {"error": "Invalid Alertmanager notification"})
            return
        if not self.server.delivery_lock.acquire(blocking=False):
            self.reply(503, {"error": "Receiver is processing another notification"})
            return
        try:
            result = record_alerts(alerts, self.server.options)
        except OSError:
            self.reply(503, {"error": "Unable to persist alert report"})
            return
        finally:
            self.server.delivery_lock.release()
        self.reply(200, result)


def main():
    parser = argparse.ArgumentParser(description="Receive Alertmanager notifications and save incident reports")
    parser.add_argument("--listen", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--runbook-link", help="Runbook location relative to the saved reports")
    parser.add_argument("--model", default="qwen2.5:0.5b")
    parser.add_argument("--ollama-port", type=int, default=11434)
    parser.add_argument("--timeout", type=int, default=12)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or not 1 <= args.ollama_port <= 65535 or args.timeout <= 0:
        parser.error("Provide valid port numbers and a positive Ollama timeout")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer((args.listen, args.port), Receiver) as server:
        server.options = args
        server.delivery_lock = Lock()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
