#!/bin/sh
set -eu

if [ "$#" -ne 3 ]; then
    echo 'Usage: sh infra/kyverno/check-release-admission.sh SIGNATURE_PROOF_DIRECTORY UNSIGNED_BACKEND_REFERENCE SIGNED_RELEASE_TAG' >&2
    exit 2
fi

backend=$(cat "$1/backend.digest.txt")
frontend=$(cat "$1/frontend.digest.txt")
unsigned=$2

admit() {
    python3 - "$1" "$2" "${3:-}" <<'PY' | sudo -n k3s kubectl create --dry-run=server -f -
import json
import sys

name, image, init_image = sys.argv[1:]

def container(name, image):
    return {
        "name": name,
        "image": image,
        "securityContext": {
            "allowPrivilegeEscalation": False,
            "capabilities": {"drop": ["ALL"]},
        },
    }

spec = {
    "automountServiceAccountToken": False,
    "securityContext": {"runAsNonRoot": True, "seccompProfile": {"type": "RuntimeDefault"}},
    "containers": [container("app", image)],
}
if init_image:
    spec["initContainers"] = [container("init", init_image)]

print(json.dumps({
    "apiVersion": "v1",
    "kind": "Pod",
    "metadata": {"name": name, "namespace": "gestion-projets-release"},
    "spec": spec,
}))
PY
}

reject() {
    expected_policy=$1
    shift
    if output=$(admit "$@" 2>&1); then
        echo "Expected $1 to be rejected by $expected_policy." >&2
        exit 1
    fi
    printf '%s\n' "$output"
    printf '%s\n' "$output" | grep -Fq "$expected_policy"
}

admit signed-backend "$backend"
admit signed-frontend "$frontend"
if [ -f "$1/projects.digest.txt" ]; then
    admit signed-projects "$(cat "$1/projects.digest.txt")"
fi
reject gestion-projets-release-digests tagged "${backend%@*}:$3"
reject gestion-projets-release-digests other-repository "127.0.0.1:5000/other/backend@${backend#*@}"
reject gestion-projets-release-signatures unsigned "$unsigned"
reject gestion-projets-release-signatures unsigned-init "$backend" "$unsigned"
