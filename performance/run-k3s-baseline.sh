#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    echo 'Usage: sh performance/run-k3s-baseline.sh NEW_RESULTS_DIRECTORY' >&2
    exit 2
fi

namespace=gestion-projets-release
image=${K6_IMAGE:-grafana/k6:2.4.0@sha256:d41bb79cd8de5a7ad619b53570e3712633e8bff0937010a5c6c57a4747e7a276}
scripts=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
mkdir -m 700 -- "$1"
results=$(CDPATH='' cd -- "$1" && pwd)

kube() { sudo -n k3s kubectl --request-timeout=8s "$@"; }

frontend=$(kube -n "$namespace" get svc gestion-projets-frontend -o jsonpath='{.spec.clusterIP}')
backend=$(kube -n "$namespace" get svc gestion-projets-backend -o jsonpath='{.spec.clusterIP}')
front_url="http://$frontend"
back_url="http://$backend:8080"

for url in "$front_url/api/entreprise/all" "$back_url/entreprise/all"; do
    payload=$(curl -fsS --max-time 10 "$url")
    count=$(printf '%s' "$payload" | python3 -c 'import json,sys; data=json.load(sys.stdin); assert isinstance(data,list); print(len(data))')
    printf '%s returned %s company records\n' "$url" "$count" >> "$results/environment.txt"
done
{
    date -Is
    kube get nodes
    kube -n "$namespace" get deploy gestion-projets-frontend gestion-projets-backend \
        -o 'custom-columns=NAME:.metadata.name,IMAGE:.spec.template.spec.containers[0].image'
    docker image inspect "$image" --format 'k6 {{json .RepoDigests}}'
    nproc
    free -m
} >> "$results/environment.txt"

samples() {
    while :; do
        date -Is
        vmstat 1 2
        for ns in "$namespace" gestion-projets-data; do
            kube -n "$ns" top pods || true
        done
        sleep 8
    done
}

run() {
    name=$1
    url=$2
    path=$3
    rate=$4
    duration=$5
    status=0
    printf '%s start %s\n' "$(date -Is)" "$name" >> "$results/timeline.txt"
    docker run --rm --network host --cap-drop ALL --user "$(id -u):$(id -g)" \
        --mount "type=bind,source=$scripts,target=/scripts,readonly" \
        --mount "type=bind,source=$results,target=/results" \
        -e "BASE_URL=$url" -e "API_PATH=$path" -e "RATE=$rate" -e "DURATION=$duration" \
        -e "SUMMARY_FILE=/results/$name.json" "$image" run --quiet /scripts/companies.js \
        > "$results/$name.log" 2>&1 || status=$?
    cat "$results/$name.log"
    printf '%s end %s exit=%s\n' "$(date -Is)" "$name" "$status" >> "$results/timeline.txt"
    return "$status"
}

samples > "$results/resources.txt" 2>&1 &
sampler=$!
trap 'kill "$sampler" 2>/dev/null || true' EXIT

run warmup "$front_url" /api/entreprise/all 5 8s
failed=0
run gateway-20 "$front_url" /api/entreprise/all 20 35s || failed=1
run backend-20 "$back_url" /entreprise/all 20 35s || failed=1
run gateway-50 "$front_url" /api/entreprise/all 50 35s || failed=1
exit "$failed"
