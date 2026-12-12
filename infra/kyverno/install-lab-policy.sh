#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    echo 'Usage: sh infra/kyverno/install-lab-policy.sh COSIGN_PUBLIC_KEY' >&2
    exit 2
fi

manifests=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
openssl pkey -pubin -in "$1" -noout
sudo -n k3s kubectl apply -f "$manifests/release-namespace.yaml" -f "$manifests/require-release-digests.yaml"
python3 - "$manifests/require-release-signatures.yaml.tmpl" "$1" <<'PY' | sudo -n k3s kubectl apply -f -
from pathlib import Path
import sys

template, public_key = map(Path, sys.argv[1:])
key_block = "\n".join(f"            {line}" for line in public_key.read_text().splitlines())
print(template.read_text().replace("@PUBLIC_KEY@", key_block))
PY
