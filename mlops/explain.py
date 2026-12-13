import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from os.path import relpath
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from datasets import read_recovery


CHECKS = {
    "backend_readiness": ("Inspect backend pod readiness and restart history", "backend-readiness"),
    "api_route": ("Verify the companies API through the frontend route", "api-route"),
    "release_history": ("Compare deployment revisions and image digests", "release-history"),
}
DEFAULT_SELECTION = {"headline": "impact", "first_check": "backend_readiness"}
RUNBOOK = Path(__file__).resolve().with_name("runbook.md")


class LocalOnlyRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise URLError("The local Ollama endpoint redirected the request")


def utc_time(milliseconds):
    return datetime.fromtimestamp(milliseconds / 1000, timezone.utc).isoformat(timespec="milliseconds")


def collect_evidence(probe_csv, replay_summary, release_digest):
    scenario = read_recovery(probe_csv)
    start, stop = scenario.incident
    failed = scenario.probes[start:stop]
    recovered = scenario.probes[stop]
    digest = hashlib.sha256(probe_csv.read_bytes()).hexdigest()
    summary = json.loads(replay_summary.read_text(encoding="utf-8"))
    if summary["configuration"]["recovery_sha256"] != digest:
        raise ValueError("Replay summary and recovery CSV refer to different traces")

    delays = {}
    for method in ("rolling_mad", "isolation_forest"):
        entry = summary["results"][method][scenario.name]
        delay = entry["detection_delay_ms"]
        if entry["source"] != scenario.source or entry["probe_count"] != len(scenario.probes):
            raise ValueError(f"Replay metadata for {method} does not match the trace")
        if delay is not None and (type(delay) is not int or not 0 <= delay <=
                                  failed[-1].finished_ms - failed[0].started_ms):
            raise ValueError(f"Invalid detection delay for {method}")
        delays[method] = delay
    return {
        "context": "Controlled Kubernetes backend pod recovery drill",
        "trace_sha256": digest,
        "first_failed_probe_at": utc_time(failed[0].started_ms),
        "first_recovered_response_at": utc_time(recovered.finished_ms),
        "recovered_http_status": recovered.status,
        "failure_to_recovered_response_ms": recovered.finished_ms - failed[0].started_ms,
        "failed_probes": len(failed),
        "failed_probe_status_counts": dict(sorted(Counter(f"{probe.status:03d}" for probe in failed).items())),
        "replay_detection_delay_ms": delays,
        "operator_supplied_release_digest": release_digest,
    }


def select_with_ollama(evidence, headlines, model, port, timeout):
    options = {"headline": list(headlines), "first_check": list(CHECKS)}
    schema = {
        "type": "object",
        "required": list(options),
        "additionalProperties": False,
        "properties": {key: {"type": "string", "enum": values} for key, values in options.items()},
    }
    payload = {
        "model": model,
        "stream": False,
        "format": schema,
        "options": {"temperature": 0, "num_predict": 100},
        "messages": [
            {"role": "system", "content": "Triage the observed backend incident. Select the most "
             "informative headline and the first read-only check from the supplied options. Return only their "
             "keys in the JSON object. Use the schema and the observed evidence."},
            {"role": "user", "content": json.dumps({"evidence": evidence, "headlines": headlines,
                                                      "checks": {key: item[0] for key, item in CHECKS.items()},
                                                      "schema": schema})},
        ],
    }
    opener = build_opener(ProxyHandler({}), LocalOnlyRedirectHandler())
    request = Request(f"http://127.0.0.1:{port}/api/chat", data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    with opener.open(request, timeout=timeout) as response:
        body = response.read(65537)
    if len(body) > 65536:
        raise ValueError("Ollama response exceeded the report limit")
    result = json.loads(body)
    if result.get("done") is not True or result.get("done_reason") != "stop":
        raise ValueError("Ollama did not finish the structured response")
    selection = json.loads(result["message"]["content"])
    if not isinstance(selection, dict) or selection.keys() != options.keys() or any(
        selection[key] not in values for key, values in options.items()
    ):
        raise ValueError("Ollama selected an unknown headline or runbook check")
    return selection


def make_report(evidence, args):
    headlines = {
        "impact": f"The companies API failed {evidence['failed_probes']} consecutive probes during the pod recovery drill.",
        "recovery": f"The companies API returned HTTP {evidence['recovered_http_status']} after "
                    f"{evidence['failure_to_recovered_response_ms'] / 1000:.2f} seconds from the first failed probe.",
    }
    return explain_evidence(evidence, headlines, args, DEFAULT_SELECTION, "replay-fallback")


def explain_evidence(evidence, headlines, args, default_selection, fallback_engine, runbook_link=None):
    selection = default_selection
    engine = fallback_engine
    fallback_reason = None
    try:
        selection = select_with_ollama(evidence, headlines, args.model, args.ollama_port, args.timeout)
        engine = "ollama"
    except HTTPError as error:
        fallback_reason = f"Local Ollama returned HTTP {error.code}. Check the server and model."
    except (URLError, TimeoutError):
        fallback_reason = "Local Ollama request failed or timed out. Check the server and model download."
    except (KeyError, ValueError, TypeError, AttributeError):
        fallback_reason = "Local Ollama response failed validation."

    first_check = selection["first_check"]
    ordered_checks = [first_check, *(key for key in CHECKS if key != first_check)]
    if runbook_link is None:
        try:
            runbook_link = Path(relpath(RUNBOOK, args.output_dir.resolve())).as_posix()
        except ValueError:
            runbook_link = RUNBOOK.as_uri()
    return {
        "engine": engine,
        "requested_model": args.model,
        "fallback_reason": fallback_reason,
        "headline": headlines[selection["headline"]],
        "evidence": evidence,
        "recommended_checks": [
            {"description": CHECKS[key][0], "runbook": f"{runbook_link}#{CHECKS[key][1]}"}
            for key in ordered_checks
        ],
    }


def render_markdown(report):
    evidence = report["evidence"]
    delays = evidence["replay_detection_delay_ms"]
    lines = ["# API incident replay", "", report["headline"], "",
             f"Engine `{report['engine']}` · Requested model `{report['requested_model']}`"]
    if report["fallback_reason"]:
        lines.append(report["fallback_reason"])
    status_counts = ", ".join(f"{count} with HTTP {status}" if status != "000" else f"{count} without an HTTP response"
                              for status, count in evidence["failed_probe_status_counts"].items())
    lines.extend(["", "## Observed evidence", "",
                  f"- First failed probe at `{evidence['first_failed_probe_at']}`",
                  f"- First recovered response at `{evidence['first_recovered_response_at']}`",
                  f"- Failed probes **{evidence['failed_probes']}** ({status_counts})",
                  f"- First failure to recovered HTTP {evidence['recovered_http_status']} "
                  f"**{evidence['failure_to_recovered_response_ms'] / 1000:.2f} s**"])
    for method, delay in delays.items():
        result = "No confirmed alert during the incident" if delay is None else f"**{delay / 1000:.2f} s**"
        lines.append(f"- Replay detection delay for `{method}` {result}")
    release = evidence["operator_supplied_release_digest"]
    if release:
        lines.append(f"- Operator-supplied release digest `{release}`")
    lines.extend(["", "## Suggested checks", ""])
    lines.extend(f"{index}. [{check['description']}]({check['runbook']})"
                 for index, check in enumerate(report["recommended_checks"], start=1))
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Explain a recorded pod recovery anomaly with local Ollama")
    parser.add_argument("--probe-csv", type=Path, required=True)
    parser.add_argument("--replay-summary", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--release-digest", help="Optional backend image digest verified by the operator")
    parser.add_argument("--model", default="qwen2.5:0.5b")
    parser.add_argument("--ollama-port", type=int, default=11434)
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--require-model", action="store_true")
    args = parser.parse_args()
    if args.release_digest and not re.fullmatch(r"sha256:[0-9a-f]{64}", args.release_digest):
        parser.error("--release-digest must be an image digest of the form sha256:<64 lowercase hex characters>")
    if not 1 <= args.ollama_port <= 65535 or args.timeout <= 0:
        parser.error("Provide a valid Ollama port and a positive timeout")
    try:
        evidence = collect_evidence(args.probe_csv, args.replay_summary, args.release_digest)
        report = make_report(evidence, args)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "incident.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        (args.output_dir / "incident.md").write_text(render_markdown(report), encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(f"{report['engine']}: {args.output_dir / 'incident.md'}")
    return int(args.require_model and report["engine"] != "ollama")


if __name__ == "__main__":
    raise SystemExit(main())
