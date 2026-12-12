#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    echo 'Usage: sh infra/gitops/publish-lab-source.sh HELM_SOURCE_DIRECTORY' >&2
    exit 2
fi

source_dir=$(CDPATH='' cd -- "$1" && pwd)
test -f "$source_dir/gestion-projets/Chart.yaml"
test -f "$source_dir/lab-values.yaml"
lab="$HOME/devops-kubernetes-lab/gitops"
remote="$lab/http/gestion-projets.git"
worktree="$lab/staging"
install -d -m 700 "$lab" "$lab/http"
if [ ! -d "$remote" ]; then
    git init --bare --initial-branch=staging "$remote"
fi
if [ ! -d "$worktree/.git" ]; then
    git clone "$remote" "$worktree"
fi

cd "$worktree"
test "$(git branch --show-current)" = staging
git pull --ff-only origin staging 2>/dev/null || {
    # An empty bare repository has no branch until its first push.
    if git --git-dir="$remote" show-ref --verify --quiet refs/heads/staging; then exit 1; fi
}
mkdir -p infra/helm
git rm -qr --ignore-unmatch -- infra/helm/gestion-projets
cp -R "$source_dir/gestion-projets" infra/helm/
cp "$source_dir/lab-values.yaml" infra/helm/
git add -- infra/helm/gestion-projets infra/helm/lab-values.yaml
if ! git diff --cached --quiet; then
    git -c user.name='DevOps classroom lab' -c user.email=devops-lab@localhost \
        commit -m 'Set signed Gestion des Projets deployment'
    git push origin HEAD:staging
fi
touch "$remote/git-daemon-export-ok"
git rev-parse HEAD
