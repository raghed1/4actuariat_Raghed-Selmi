#!/bin/sh
set -eu

namespace=gestion-projets-release
host=canary.gestion-projets.test
endpoint=http://127.0.0.1:18083/api/entreprise/all
run_id="$(date -u +%Y%m%d%H%M%S)-$$"
quiet_revision="quiet-$run_id"
healthy_revision="healthy-$run_id"
fault_revision="fault-$run_id"
scratch=$(mktemp -d)
forward_pid=''
traffic_pid=''

cleanup() {
    if [ -n "$traffic_pid" ]; then kill "$traffic_pid" 2>/dev/null || true; fi
    if [ -n "$forward_pid" ]; then sudo -n kill "$forward_pid" 2>/dev/null || true; fi
    rm -f "$scratch/port-forward.log" "$scratch/traffic.json"
    rmdir "$scratch"
}
trap cleanup EXIT

kube() { sudo -n k3s kubectl --request-timeout=15s "$@"; }
release() { kube -n "$namespace" "$@"; }

phase() { release get rollout canary-api -o jsonpath='{.status.phase}'; }
current_hash() { release get rollout canary-api -o jsonpath='{.status.currentPodHash}'; }

wait_phase() {
    wanted=$1
    until_at=$(( $(date +%s) + 180 ))
    while [ "$(phase 2>/dev/null || true)" != "$wanted" ]; do
        if [ "$(date +%s)" -ge "$until_at" ]; then
            release get rollout canary-api -o yaml >&2
            return 1
        fi
        sleep 4
    done
}

update() {
    previous_hash=$(current_hash)
    release patch rollout canary-api --type=json -p "[
        {\"op\":\"replace\",\"path\":\"/spec/template/spec/containers/0/env/0/value\",\"value\":\"$1\"},
        {\"op\":\"replace\",\"path\":\"/spec/template/spec/containers/0/env/1/value\",\"value\":\"$2\"}
    ]" >&2
    for attempt in $(seq 1 25); do
        revision_hash=$(current_hash 2>/dev/null || true)
        if [ -n "$revision_hash" ] && [ "$previous_hash" != "$revision_hash" ]; then return 0; fi
        sleep 2
    done
    return 1
}

weight() {
    release get traefikservice canary-api-weighted -o jsonpath='{.spec.weighted.services[?(@.name=="canary-api-candidate")].weight}'
}

require_weight() {
    wanted=$1
    for attempt in $(seq 1 20); do
        if [ "$(weight)" = "$wanted" ]; then return 0; fi
        sleep 2
    done
    return 1
}

analysis_results() {
    release get analysisruns -o json | python3 -c '
import json
import sys

phase, metric, revision = sys.argv[1:]
runs = [r for r in json.load(sys.stdin)["items"]
        if r["metadata"].get("labels", {}).get("rollouts-pod-template-hash") == revision
        and any(o["name"] == "canary-api" for o in r["metadata"].get("ownerReferences", []))]
runs = [r for r in runs if any(m["name"] == metric for m in r.get("status", {}).get("metricResults", []))]
runs.sort(key=lambda r: (r["metadata"]["creationTimestamp"], r["metadata"]["name"]))
run = runs[-1]
assert run["status"]["phase"] == phase, run["status"]
results = run["status"]["metricResults"]
for result in results:
    print(result["name"], result["phase"], result["measurements"][-1].get("value", ""))
assert any(r["name"] == metric and r["phase"] == phase for r in results)
' "$1" "$2" "$revision_hash"
}

start_traffic() {
    python3 - "$endpoint" "$host" > "$scratch/traffic.json" <<'PY' &
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import sys
import time
from urllib import error, request

endpoint, hostname = sys.argv[1:]
deadline = time.monotonic() + 75

def send_requests():
    counts = Counter()
    while time.monotonic() < deadline:
        try:
            with request.urlopen(request.Request(endpoint, headers={"Host": hostname}), timeout=4) as response:
                key = f"{response.headers.get('X-Canary-Revision', 'unknown')}:{response.status}"
        except error.HTTPError as response:
            key = f"{response.headers.get('X-Canary-Revision', 'unknown')}:{response.code}"
            response.close()
        except (OSError, error.URLError):
            key = "transport-error"
        counts[key] += 1
        time.sleep(0.14)
    return counts

with ThreadPoolExecutor(max_workers=3) as pool:
    combined = sum(pool.map(lambda _: send_requests(), range(3)), Counter())
print(json.dumps(combined, sort_keys=True))
PY
    traffic_pid=$!
}

finish_traffic() {
    wait "$traffic_pid"
    traffic_pid=''
    python3 - "$scratch/traffic.json" "$1" <<'PY'
import json
import sys

with open(sys.argv[1]) as data:
    counts = json.load(data)
print(counts)
assert counts.get(sys.argv[2], 0) >= 20
PY
}

wait_phase Healthy
sudo -n k3s kubectl -n rollout-system port-forward --address 127.0.0.1 svc/canary-traefik 18083:80 > "$scratch/port-forward.log" 2>&1 &
forward_pid=$!
for attempt in $(seq 1 20); do
    if curl -fsS --max-time 5 -H "Host: $host" "$endpoint" -o /dev/null 2>/dev/null; then break; fi
    sleep 2
done
curl -fsS --max-time 10 -H "Host: $host" "$endpoint" -o /dev/null

update "$quiet_revision" pass
require_weight 25
for attempt in $(seq 1 40); do
    if analysis_results Inconclusive request-volume 2>/dev/null; then break; fi
    if [ "$attempt" -eq 40 ]; then analysis_results Inconclusive request-volume; fi
    sleep 4
done
wait_phase Paused

update "$healthy_revision" pass
require_weight 25
start_traffic
wait_phase Healthy
analysis_results Successful p95-latency
finish_traffic "$healthy_revision:200"

update "$fault_revision" fail
require_weight 25
start_traffic
wait_phase Degraded
analysis_results Failed http-5xx-ratio
require_weight 0
finish_traffic "$fault_revision:503"
for attempt in $(seq 1 6); do
    curl -fsS --max-time 10 -H "Host: $host" -D - "$endpoint" -o /dev/null |
        grep -iq "^X-Canary-Revision: $healthy_revision"
done
echo 'Traefik returned traffic to the healthy revision after the failed canary.'

update "$healthy_revision" pass
wait_phase Healthy
