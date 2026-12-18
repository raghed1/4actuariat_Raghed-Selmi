#!/bin/sh
set -eu
umask 077

case "${1:-staging}" in
    staging) app_namespace=gestion-projets-release; db_namespace=gestion-projets-data ;;
    demo) app_namespace=gestion-projets-demo; db_namespace=gestion-projets-demo-data ;;
    *) echo 'Usage: sh infra/helm/prepare-lab-secrets.sh [staging|demo]' >&2; exit 2 ;;
esac
case "${2:-organization}" in
    organization) db_secret=gestion-projets-mysql; app_secret=gestion-projets-database; app_user=project_app ;;
    projects) db_secret=gestion-projets-projects-mysql; app_secret=gestion-projets-projects-database; app_user=projects_app ;;
    *) echo 'Usage: sh infra/helm/prepare-lab-secrets.sh [staging|demo] [organization|projects]' >&2; exit 2 ;;
esac
scratch=$(mktemp -d)
trap 'rm -f "$scratch/username" "$scratch/password" "$scratch/root-password"; rmdir "$scratch"' EXIT

kube() { sudo -n k3s kubectl "$@"; }

kube get namespace "$app_namespace" >/dev/null
kube create namespace "$db_namespace" --dry-run=client -o yaml | kube apply -f -
kube label namespace "$db_namespace" pod-security.kubernetes.io/enforce=restricted --overwrite

if [ -z "$(kube -n "$db_namespace" get secret "$db_secret" --ignore-not-found -o name)" ]; then
    printf '%s' "$app_user" > "$scratch/username"
    openssl rand -hex 24 | tr -d '\n' > "$scratch/password"
    openssl rand -hex 32 | tr -d '\n' > "$scratch/root-password"
    test -s "$scratch/password"
    test -s "$scratch/root-password"
    kube -n "$db_namespace" create secret generic "$db_secret" \
        --from-file="username=$scratch/username" --from-file="password=$scratch/password" \
        --from-file="root-password=$scratch/root-password"
fi

if [ -z "$(kube -n "$app_namespace" get secret "$app_secret" --ignore-not-found -o name)" ]; then
    kube -n "$db_namespace" get secret "$db_secret" -o jsonpath='{.data.username}' | base64 -d > "$scratch/username"
    kube -n "$db_namespace" get secret "$db_secret" -o jsonpath='{.data.password}' | base64 -d > "$scratch/password"
    test -s "$scratch/username"
    test -s "$scratch/password"
    kube -n "$app_namespace" create secret generic "$app_secret" \
        --from-file="username=$scratch/username" --from-file="password=$scratch/password"
fi

for field in username password; do
    db_value=$(kube -n "$db_namespace" get secret "$db_secret" -o "jsonpath={.data.$field}")
    app_value=$(kube -n "$app_namespace" get secret "$app_secret" -o "jsonpath={.data.$field}")
    if [ -z "$db_value" ] || [ "$db_value" != "$app_value" ]; then
        echo "The existing app and database secrets disagree on $field." >&2
        exit 1
    fi
done
