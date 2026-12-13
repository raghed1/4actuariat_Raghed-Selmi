#!/bin/sh
set -eu

if [ "$#" -ne 1 ] || ! printf '%s\n' "$1" | grep -Eq '^[0-9a-f]{40}$'; then
    echo 'Usage: sh infra/gitops/promote-demo.sh APPROVED_STAGING_COMMIT' >&2
    exit 2
fi

repo=${GITOPS_LAB_REPOSITORY:-"$HOME/devops-kubernetes-lab/gitops/http/gestion-projets.git"}
staging=refs/heads/staging
demo=refs/heads/demo
revision=$1
if [ "$(git --git-dir="$repo" rev-parse --verify "$staging")" != "$revision" ]; then
    echo 'The approved revision is no longer the staging head.' >&2
    exit 1
fi

old=$(git --git-dir="$repo" rev-parse --verify "$demo" 2>/dev/null || printf '%040d' 0)
if [ "$old" != "$(printf '%040d' 0)" ] && ! git --git-dir="$repo" merge-base --is-ancestor "$old" "$revision"; then
    echo 'Demo promotion must fast-forward the existing branch.' >&2
    exit 1
fi

# Verify staging and update demo in the same ref transaction.
printf 'start\nverify %s %s\nupdate %s %s %s\nprepare\ncommit\n' "$staging" "$revision" "$demo" "$revision" "$old" |
    git --git-dir="$repo" update-ref --stdin
printf 'Demo revision %s\n' "$revision"
