#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    echo "Usage: sh ci/load-release-images.sh RELEASE_IMAGES_DIRECTORY" >&2
    exit 2
fi

cd -- "$1"
services="backend frontend"
if [ -e projects.tar ] || [ -e projects.image.txt ]; then
    services="$services projects"
fi
set --
for service in $services; do set -- "$@" "$service.tar"; done
for service in $services; do set -- "$@" "$service.image.txt"; done
actual_checksums=$(sha256sum "$@")
expected_checksums=$(cat SHA256SUMS)
if [ "$actual_checksums" != "$expected_checksums" ]; then
    echo 'Release image archive or metadata checksum mismatch.' >&2
    exit 1
fi

for service in $services; do
    read -r expected_id image < "$service.image.txt"
    docker image load --input "$service.tar" >&2
    actual_id=$(docker image inspect --format '{{.Id}}' -- "$image")
    if [ "$expected_id" != "$actual_id" ]; then
        echo "The loaded $service image does not match the Jenkins image ID." >&2
        exit 1
    fi
    printf '%s %s %s\n' "$service" "$actual_id" "$image"
done
