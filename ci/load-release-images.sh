#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    echo "Usage: sh ci/load-release-images.sh RELEASE_IMAGES_DIRECTORY" >&2
    exit 2
fi

cd -- "$1"
actual_checksums=$(sha256sum backend.tar frontend.tar backend.image.txt frontend.image.txt)
expected_checksums=$(cat SHA256SUMS)
if [ "$actual_checksums" != "$expected_checksums" ]; then
    echo 'Release image archive or metadata checksum mismatch.' >&2
    exit 1
fi

for service in backend frontend; do
    read -r expected_id image < "$service.image.txt"
    docker image load --input "$service.tar" >&2
    actual_id=$(docker image inspect --format '{{.Id}}' -- "$image")
    if [ "$expected_id" != "$actual_id" ]; then
        echo "The loaded $service image does not match the Jenkins image ID." >&2
        exit 1
    fi
    printf '%s %s %s\n' "$service" "$actual_id" "$image"
done
