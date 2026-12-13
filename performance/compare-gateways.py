"""Compare two Nginx configurations that proxy the same running backend."""

import argparse
import json
import os
import statistics
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def run(k6, output, variant, base_url, rate, duration, trial):
    name = f"{variant}-{trial}"
    report = output / f"{name}.json"
    script = Path(__file__).with_name("companies.js").resolve()
    environment = {**os.environ, "BASE_URL": base_url, "RATE": str(rate), "DURATION": duration,
                   "API_PATH": "/api/entreprise/all", "K6_ACCEPT_GZIP": "1", "SUMMARY_FILE": str(report)}
    started = datetime.now(timezone.utc)
    with (output / f"{name}.log").open("w", encoding="utf-8") as log:
        execution = subprocess.run([k6, "run", "--quiet", str(script)], env=environment, stdout=log,
                                   stderr=subprocess.STDOUT, timeout=180)
    if not report.is_file() or execution.returncode not in (0, 99):
        raise RuntimeError(f"{name} failed to produce a comparable k6 result (exit {execution.returncode})")
    data = json.loads(report.read_text(encoding="utf-8"))
    samples = data["requests"].get("count", 0)
    if samples <= 0:
        raise RuntimeError(f"{name} did not produce any HTTP measurements")
    result = {"variant": variant, "trial": trial, "startedAt": started.isoformat(),
              "p95Ms": data["durationMs"]["p(95)"], "requestRate": data["requests"]["rate"],
              "errorPercent": 100 * data["failures"]["rate"], "dropped": data["droppedIterations"],
              "bytesPerRequest": data["receivedBytes"] / samples,
              "thresholdsPassed": execution.returncode == 0}
    print(f"{name}: {result['requestRate']:.2f} req/s, p95 {result['p95Ms']:.2f} ms, dropped {result['dropped']}", flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k6", default="k6")
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--rate", type=int, default=50)
    parser.add_argument("--duration", default="35s")
    parser.add_argument("--change", required=True)
    args = parser.parse_args()
    if args.trials < 2 or args.rate < 1:
        parser.error("Provide at least two paired trials and a positive rate")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    routes = {"baseline": args.baseline, "candidate": args.candidate}
    for variant, base_url in routes.items():
        run(args.k6, output, variant, base_url, 5, "8s", "warmup")
    measurements = []
    for trial in range(1, args.trials + 1):
        variants = list(routes) if trial % 2 else list(reversed(routes))
        for variant in variants:
            measurements.append(run(args.k6, output, variant, routes[variant], args.rate, args.duration, trial))
    summary = {variant: {
        metric: statistics.median(item[metric] for item in measurements if item["variant"] == variant)
        for metric in ("p95Ms", "requestRate", "errorPercent", "dropped", "bytesPerRequest")
    } for variant in routes}
    result = {"change": args.change, "rate": args.rate, "duration": args.duration,
              "summary": summary, "measurements": measurements}
    (output / "comparison.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
