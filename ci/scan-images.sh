#!/bin/sh
set -eu

if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
    echo "Usage: sh ci/scan-images.sh BACKEND_IMAGE FRONTEND_IMAGE [PROJECTS_IMAGE]" >&2
    exit 2
fi

scanner='ghcr.io/aquasecurity/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36'
cataloger='ghcr.io/anchore/syft:v1.57.2@sha256:e97e20b6e6d1699c60296b66ab337941724f9bd06ac279d893eda89601fc4b2a'
reports=security-reports
mkdir -p "$reports"
scratch=$(mktemp -d)
trap 'rm -f "$scratch/backend.tar" "$scratch/frontend.tar" "$scratch/projects.tar" "$scratch/os.json" "$scratch/libraries.json" "$scratch/sbom.json"; rmdir "$scratch"' EXIT

trivy() {
    docker run --rm \
        --mount "type=bind,src=$scratch,dst=/scan,readonly" \
        --mount type=volume,src=devops-trivy-cache,dst=/cache \
        "$scanner" "$@"
}

scan_image() {
    service=$1
    image=$2
    image_id=$(docker image inspect --format '{{.Id}}' "$image")
    docker image save --output "$scratch/$service.tar" "$image"
    test "$(docker image inspect --format '{{.Id}}' "$image")" = "$image_id"
    trivy image --cache-dir /cache --timeout 12m --parallel 1 --no-progress \
        --input "/scan/$service.tar" --scanners vuln --pkg-types os \
        --format json > "$scratch/os.json"
    docker run --rm --network none -e SYFT_CHECK_FOR_APP_UPDATE=false \
        --mount "type=bind,src=$scratch,dst=/scan,readonly" \
        "$cataloger" scan "docker-archive:/scan/$service.tar" -o cyclonedx-json > "$scratch/sbom.json"
    trivy sbom --cache-dir /cache --timeout 12m --no-progress --scanners vuln \
        --pkg-types library --list-all-pkgs --format json /scan/sbom.json > "$scratch/libraries.json"
    if [ "$service" != frontend ]; then
        python3 - "$scratch/sbom.json" "$scratch/libraries.json" <<'PY'
import json
import sys
from pathlib import Path

sbom, scan = [json.loads(Path(path).read_text()) for path in sys.argv[1:]]
if not any(component.get("purl", "").startswith("pkg:maven/") for component in sbom["components"]):
    raise SystemExit("The service SBOM contains no Maven packages.")
if not any(result.get("Type") == "jar" and result.get("Packages") for result in scan.get("Results") or []):
    raise SystemExit("Trivy reported no Java packages in the service SBOM scan.")
PY
    fi
    printf '%s %s\n' "$image_id" "$image" > "$reports/$service.image.txt"
    mv "$scratch/os.json" "$reports/$service.os.trivy.json"
    mv "$scratch/libraries.json" "$reports/$service.libraries.trivy.json"
    mv "$scratch/sbom.json" "$reports/$service.cdx.json"
}

scan_image backend "$1"
scan_image frontend "$2"
services="backend frontend"
if [ "$#" -eq 3 ]; then
    scan_image projects "$3"
    services="$services projects"
fi
set --
for service in $services; do
    set -- "$@" "$reports/$service.os.trivy.json" "$reports/$service.libraries.trivy.json"
done
python3 ci/check-image-vulnerabilities.py "$@"

mkdir -p release-images
set --
for service in $services; do
    mv "$scratch/$service.tar" release-images/
    cp "$reports/$service.image.txt" release-images/
    set -- "$@" "$service.tar"
done
for service in $services; do
    set -- "$@" "$service.image.txt"
done
(
    cd release-images
    sha256sum "$@" > SHA256SUMS
    sha256sum --check SHA256SUMS
)
