#!/bin/sh
set -eu
umask 077

if [ "$#" -ne 4 ] || ! printf '%s\n' "$2" | grep -Eq '^[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*$' ||
    ! printf '%s\n' "$3" | grep -Eq '^jenkins-[0-9]+-[0-9a-f]{40}$'; then
    echo 'Usage: sh ci/publish-docker-hub.sh BUNDLE ACCOUNT/REPOSITORY jenkins-BUILD-COMMIT NEW_PROOF_DIRECTORY' >&2
    exit 2
fi
: "${DOCKERHUB_USERNAME:?Missing Docker Hub username}"
: "${DOCKERHUB_TOKEN:?Missing Docker Hub token}"
: "${COSIGN_PASSWORD:?Missing Cosign password}"
: "${COSIGN_PRIVATE_KEY:?Missing Cosign signing key file}"
: "${COSIGN_PUBLIC_KEY:?Missing Cosign verification key file}"
test -s "$COSIGN_PRIVATE_KEY"
test -s "$COSIGN_PUBLIC_KEY"

scripts=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
bundle=$(CDPATH='' cd -- "$1" && pwd)
# Historic two-image archives can still be inspected, never published as a split release.
for component in backend frontend projects; do
    for artifact in "$component.tar" "$component.image.txt"; do
        if [ ! -s "$bundle/$artifact" ]; then
            echo "Incomplete release: missing or empty $artifact" >&2
            exit 1
        fi
    done
done
proof=$4
test ! -e "$proof"
work=$(mktemp -d -- "$proof.tmp.XXXXXXXX")
work=$(CDPATH='' cd -- "$work" && pwd)
mkdir "$work/docker" "$work/proof"
export DOCKER_CONFIG="$work/docker"
trap 'rm -f "$DOCKER_CONFIG/config.json" "$work/signing-config.json" "$work/proof/backend.cosign.json" "$work/proof/frontend.cosign.json" "$work/proof/projects.cosign.json" "$work/proof/images.tsv"; rmdir "$work/proof" "$work/docker" "$work" 2>/dev/null || true' EXIT

images=$(sh "$scripts/load-release-images.sh" "$bundle")
printf '%s\n' "$DOCKERHUB_TOKEN" | docker login docker.io --username "$DOCKERHUB_USERNAME" --password-stdin
cosign='ghcr.io/sigstore/cosign/cosign@sha256:7d08ec40d6f6fd9ced81a498c367ee6d4dd90d73218f58a791f78661bdbef769'
docker run --rm --network none --user "$(id -u):$(id -g)" \
    --mount "type=bind,source=$work,target=/work" "$cosign" signing-config create --out /work/signing-config.json

run_cosign() {
    docker run --rm --user "$(id -u):$(id -g)" -e COSIGN_PASSWORD -e DOCKER_CONFIG=/registry \
        --mount "type=bind,source=$DOCKER_CONFIG,target=/registry,readonly" \
        --mount "type=bind,source=$COSIGN_PRIVATE_KEY,target=/signing.key,readonly" \
        --mount "type=bind,source=$COSIGN_PUBLIC_KEY,target=/signing.pub,readonly" \
        --mount "type=bind,source=$work/signing-config.json,target=/signing-config.json,readonly" \
        "$cosign" "$@"
}

while read -r service image_id _; do
    component=$service
    if [ "$service" = backend ]; then component=organisations; fi
    repository="docker.io/$2"
    tag="$component-$3"
    reference="$repository:$tag"
    expected=$(tar -xOf "$bundle/$service.tar" index.json | python3 -c 'import json,sys; manifest,=json.load(sys.stdin)["manifests"]; print(manifest["digest"])')
    docker image tag "$image_id" "$reference"
    if ! push_log=$(docker image push "$reference" 2>&1); then
        printf '%s\n' "$push_log" >&2
        exit 1
    fi
    actual=$(printf '%s\n' "$push_log" | awk -v tag="$tag:" '$1 == tag && $2 == "digest:" {print $3}')
    if [ "$actual" != "$expected" ] || ! printf '%s\n' "$actual" | grep -Eq '^sha256:[0-9a-f]{64}$'; then
        echo "Published $service manifest does not match the scanned OCI archive." >&2
        exit 1
    fi
    immutable="$repository@$actual"
    run_cosign sign --key /signing.key --signing-config /signing-config.json "$immutable"
    run_cosign verify --key /signing.pub --insecure-ignore-tlog "$immutable" > "$work/proof/$service.cosign.json"
    printf '%s\t%s\n' "$service" "$immutable" >> "$work/proof/images.tsv"
done <<EOF
$images
EOF

mv -T -- "$work/proof" "$proof"
