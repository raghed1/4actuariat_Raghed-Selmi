#!/bin/sh
set -eu
umask 077

if [ "$#" -ne 1 ]; then
    echo 'Usage: sh recovery/pod-drill.sh NEW_RESULTS_DIRECTORY' >&2
    exit 2
fi

mkdir -- "$1"
results=$(CDPATH='' cd -- "$1" && pwd)
namespace=gestion-projets-release
backend=gestion-projets-backend
selector='app.kubernetes.io/instance=gestion-projets,app.kubernetes.io/component=backend'

kube() { sudo -n k3s kubectl --request-timeout=8s "$@"; }
release() { kube -n "$namespace" "$@"; }

ready_backend() {
    release get pods -l "$selector" -o json | python3 -c '
import json
import sys

pods = [p for p in json.load(sys.stdin)["items"]
        if "deletionTimestamp" not in p["metadata"]
        and any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", []))]
if len(pods) != 1:
    sys.exit(1)
pod = pods[0]["metadata"]
print(pod["name"], pod["uid"])
'
}

test "$(release get deployment "$backend" -o jsonpath='{.spec.replicas}')" = 1
kube wait --for=condition=Ready nodes --all --timeout=8s
record=$(ready_backend)
old_pod=${record%% *}
old_uid=${record#* }
frontend=$(release get svc gestion-projets-frontend -o jsonpath='{.spec.clusterIP}')
endpoint="http://$frontend/api/entreprise/all"
for attempt in $(seq 1 10); do
    before=$(curl -fsS --max-time 5 "$endpoint" -o /dev/null -w '%{http_code}' 2>/dev/null || true)
    if [ "$before" = 200 ]; then break; fi
    sleep 3
done
test "$before" = 200
test "$(ready_backend)" = "$record"

echo "Ready before drill: $old_pod ($old_uid)"
echo "Companies API before deletion: HTTP $before"
printf 'started_epoch_ms,finished_epoch_ms,http_status\n' > "$results/http-probes.csv"
(
    while :; do
        start_sample=$(date +%s%3N)
        code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 "$endpoint") || true
        printf '%s,%s,%s\n' "$start_sample" "$(date +%s%3N)" "${code:-000}" >> "$results/http-probes.csv"
        sleep 1
    done
) &
probes=$!
trap 'kill "$probes" 2>/dev/null || true' EXIT

started=$(date +%s%3N)
release delete pod "$old_pod" --wait=false
echo "Deletion requested at epoch milliseconds: $started"
deadline=$(( $(date +%s) + 300 ))
while [ "$(date +%s)" -lt "$deadline" ]; do
    if record=$(ready_backend 2>/dev/null) && [ "${record#* }" != "$old_uid" ]; then
        new_pod=${record%% *}
        new_uid=${record#* }
        ready_at=$(date +%s%3N)
        break
    fi
    sleep 2
done
if [ -z "${new_uid:-}" ]; then
    echo 'No ready replacement pod observed within 300 seconds.' >&2
    exit 1
fi

echo "Ready after drill: $new_pod ($new_uid)"
echo "Replacement ready in $((ready_at - started)) ms"
while [ "$(date +%s)" -lt "$deadline" ]; do
    recovered=$(awk -F, -v ready="$ready_at" '$1 >= ready && $3 == 200 { print $2; exit }' "$results/http-probes.csv")
    if [ -n "$recovered" ]; then break; fi
    sleep 1
done
test -n "${recovered:-}"
echo "Companies API after replacement: HTTP 200 in $((recovered - started)) ms from deletion request"
awk -F, -v start="$started" -v end="$recovered" '
    $1 >= start && $2 <= end && $3 != 200 { count++; if (!first) first=$2 }
    END {
        printf "Non-200 probes before recovery: %d\n", count
        if (first) printf "First observed non-200 to verified recovery: %.0f ms\n", end-first
    }
' "$results/http-probes.csv"
release get pod "$new_pod" -o wide
