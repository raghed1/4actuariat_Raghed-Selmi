#!/bin/sh
set -eu
umask 077

if [ "$#" -ne 1 ]; then
    echo 'Usage: sh recovery/mysql-restore-drill.sh NEW_RESULTS_DIRECTORY' >&2
    exit 2
fi

mkdir -- "$1"
results=$(CDPATH='' cd -- "$1" && pwd)
namespace=gestion-projets-data
pod=gestion-projets-mysql-0
app_db=project_management
run_id="$(date -u +%Y%m%d_%H%M%S)_$(openssl rand -hex 3)"
app_restore="restore_app_$run_id"
fixture="restore_source_$run_id"
fixture_restore="restore_fixture_$run_id"

mysql_in_pod() {
    sudo -n k3s kubectl --request-timeout=20s -n "$namespace" exec -i "$pod" -- sh -ec '
        test "$MYSQL_DATABASE" = project_management
        export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"
        exec "$@"
    ' sh "$@"
}

sql() { mysql_in_pod mysql --protocol=socket --user=root --batch --skip-column-names "$@"; }

verify() {
    database=$1
    label=$2
    sql "$database" < "$results/$label-queries.sql" > "$results/$label-$database.raw"
    awk -F '\t' -v db="$database." 'BEGIN { OFS="\t" }
        index($1, db) == 1 { $1=substr($1,length(db)+1) }
        { print }
    ' "$results/$label-$database.raw" > "$results/$label-$database.tsv"
}

round_trip() {
    source_db=$1
    target_db=$2
    label=$3

    # Only ordinary InnoDB tables are in scope for this cross-schema lab restore.
    unsupported=$(sql -e "SELECT
        (SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA='$source_db' AND (TABLE_TYPE != 'BASE TABLE' OR ENGINE != 'InnoDB')) +
        (SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA='$source_db') +
        (SELECT COUNT(*) FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA='$source_db') +
        (SELECT COUNT(*) FROM information_schema.EVENTS WHERE EVENT_SCHEMA='$source_db');")
    if [ "$unsupported" != 0 ]; then
        echo "Unsupported database objects in $source_db." >&2
        exit 1
    fi
    tables=$(sql -e "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA='$source_db' ORDER BY TABLE_NAME;")
    test -n "$tables"
    : > "$results/$label-queries.sql"
    while IFS= read -r table; do
        case "$table" in ''|*[!A-Za-z0-9_]*) echo 'Unsupported table identifier.' >&2; exit 1 ;; esac
        printf "SELECT 'rows %s', COUNT(*) FROM \`%s\`;\nCHECKSUM TABLE \`%s\` EXTENDED;\n" \
            "$table" "$table" "$table" >> "$results/$label-queries.sql"
    done <<EOF
$tables
EOF

    started=$(date +%s%3N)
    mysql_in_pod mysqldump --protocol=socket --user=root --single-transaction --quick \
        --set-gtid-purged=OFF --no-tablespaces --skip-add-drop-table --skip-triggers \
        "$source_db" > "$results/$label.sql.part"
    test -s "$results/$label.sql.part"
    mv -- "$results/$label.sql.part" "$results/$label.sql"
    printf '%s backup created in %s ms\n' "$label" "$(($(date +%s%3N) - started))"
    (cd "$results" && sha256sum "$label.sql" > "$label.sha256" && sha256sum --check "$label.sha256")

    sql -e "CREATE DATABASE \`$target_db\`;"
    started=$(date +%s%3N)
    sql "$target_db" < "$results/$label.sql"
    printf '%s restored to %s in %s ms\n' "$label" "$target_db" "$(($(date +%s%3N) - started))"

    verify "$source_db" "$label"
    verify "$target_db" "$label"
    if ! cmp -s "$results/$label-$source_db.tsv" "$results/$label-$target_db.tsv"; then
        echo "Row counts or table checksums differ for $label." >&2
        exit 1
    fi
    printf 'Verified %s row counts and table checksums:\n' "$label"
    cat "$results/$label-$target_db.tsv"
}

for attempt in $(seq 1 10); do
    if server_version=$(sql -e 'SELECT VERSION();' 2>/dev/null); then break; fi
    sleep 3
done
test -n "$server_version"
printf 'MySQL version %s\n' "$server_version"
round_trip "$app_db" "$app_restore" application

sql -e "CREATE DATABASE \`$fixture\`;
CREATE TABLE \`$fixture\`.restore_probe (id INT PRIMARY KEY, label VARCHAR(80) NOT NULL) ENGINE=InnoDB;
INSERT INTO \`$fixture\`.restore_probe VALUES (1, 'fixture-company-a'), (2, 'fixture-company-b'), (3, 'fixture-company-c');"
round_trip "$fixture" "$fixture_restore" fixture
echo 'Restored fixture rows:'
sql "$fixture_restore" -e 'SELECT id,label FROM restore_probe ORDER BY id;'
