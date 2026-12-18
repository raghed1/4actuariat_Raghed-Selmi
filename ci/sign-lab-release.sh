#!/bin/sh
set -eu

if [ "$#" -ne 3 ]; then
    echo 'Usage: sh ci/sign-lab-release.sh RELEASE_IMAGES_DIRECTORY JENKINS_BUILD_NUMBER PROOF_DIRECTORY' >&2
    exit 2
fi
case "$2" in
    ''|*[!0-9]*) echo 'Expected a numeric Jenkins build number.' >&2; exit 2 ;;
esac

scripts=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
bundle=$(CDPATH='' cd -- "$1" && pwd)
registry=127.0.0.1:5000
cosign='ghcr.io/sigstore/cosign/cosign@sha256:7d08ec40d6f6fd9ced81a498c367ee6d4dd90d73218f58a791f78661bdbef769'
keys="$HOME/.local/share/devops-raghd-release-keys"
tag="jenkins-$2"
proof=$3

curl -fsS --max-time 10 "http://$registry/v2/" >/dev/null
if [ ! -s "$keys/cosign.key" ] || [ ! -s "$keys/cosign.pub" ] || [ ! -s "$keys/password" ]; then
    echo "Cosign key pair and password are required in $keys." >&2
    exit 1
fi
if [ -e "$proof" ]; then
    echo "The proof directory already exists: $proof" >&2
    exit 1
fi
images=$(sh "$scripts/load-release-images.sh" "$bundle")
staging=$(mktemp -d -- "$proof.tmp.XXXXXXXX")
trap 'rm -f -- "$staging/backend.cosign.json" "$staging/backend.digest.txt" "$staging/frontend.cosign.json" "$staging/frontend.digest.txt" "$staging/projects.cosign.json" "$staging/projects.digest.txt" "$staging/cosign.pub" "$staging/signing-config.json"; rmdir -- "$staging"' EXIT
docker run --rm --network none --user "$(id -u):$(id -g)" \
    --mount "type=bind,source=$staging,target=/proof" "$cosign" \
    signing-config create --out /proof/signing-config.json

run_cosign() {
    docker run --rm --network host --user "$(id -u):$(id -g)" -e COSIGN_PASSWORD \
        --mount "type=bind,source=$keys,target=/keys,readonly" \
        --mount "type=bind,source=$staging,target=/proof,readonly" "$cosign" "$@"
}

while read -r service image_id _; do
    repository="gestion-projets/$service"
    destination="$registry/$repository:$tag"
    archive_digest=$(tar -xOf "$bundle/$service.tar" index.json | python3 -c '
import json
import sys

descriptor, = json.load(sys.stdin)["manifests"]
print(descriptor["digest"])
')
    docker image tag "$image_id" "$destination"
    if ! push_log=$(docker image push "$destination" 2>&1); then
        printf '%s\n' "$push_log" >&2
        exit 1
    fi
    digest=$(printf '%s\n' "$push_log" | awk -v tag="$tag:" '$1 == tag && $2 == "digest:" {print $3}')
    if [ "$digest" != "$archive_digest" ]; then
        echo "The registry digest for $service does not match the OCI archive descriptor." >&2
        exit 1
    fi
    reference="$registry/$repository@$digest"

    COSIGN_PASSWORD=$(cat "$keys/password") run_cosign sign --key /keys/cosign.key \
        --signing-config /proof/signing-config.json --allow-http-registry "$reference"
    run_cosign verify --key /keys/cosign.pub --insecure-ignore-tlog --allow-http-registry \
        "$reference" > "$staging/$service.cosign.json"
    printf '%s\n' "$reference" > "$staging/$service.digest.txt"
    printf '%s %s\n' "$service" "$reference"
done <<EOF
$images
EOF

cp -- "$keys/cosign.pub" "$staging/cosign.pub"
mv -T -- "$staging" "$proof"
trap - EXIT
