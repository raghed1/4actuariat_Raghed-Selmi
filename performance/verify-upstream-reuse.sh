#!/bin/sh
set -eu

if [ "$#" -ne 5 ]; then
    echo 'Usage: sh performance/verify-upstream-reuse.sh BASELINE_CONTAINER CANDIDATE_CONTAINER BACKEND_CONTAINER BASELINE_URL CANDIDATE_URL' >&2
    exit 2
fi

image_ip=$(docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$3")
printf '%s\n' "$image_ip" | grep -Eq '^[0-9]+([.][0-9]+){3}$'

retained() {
    pid=$(docker inspect --format '{{.State.Pid}}' "$1")
    test "$pid" -gt 1
    for request in 1 2 3 4 5 6 7 8; do
        curl -fsS --max-time 4 -o /dev/null "$2/api/entreprise/all"
    done
    sockets=$(sudo -n nsenter -t "$pid" -n ss -Hnt state established dst "$image_ip:8080")
    printf '%s\n' "$sockets" | awk 'NF { count++ } END { print count + 0 }'
}

baseline=$(retained "$1" "$4")
candidate=$(retained "$2" "$5")
printf 'Baseline retained backend connections: %s\nCandidate retained backend connections: %s\n' "$baseline" "$candidate"
test "$baseline" -eq 0
test "$candidate" -gt 0
