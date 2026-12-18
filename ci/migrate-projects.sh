#!/bin/sh
set -eu
umask 077

if [ "$#" -ne 3 ]; then
    echo 'Usage: sh ci/migrate-projects.sh LEGACY_MYSQL ORGANIZATION_MYSQL PROJECTS_MYSQL' >&2
    exit 2
fi
source=$1
organization=$2
projects=$3
source_id=$(docker inspect --type container --format '{{.Id}}' "$source")
org_id=$(docker inspect --type container --format '{{.Id}}' "$organization")
projects_id=$(docker inspect --type container --format '{{.Id}}' "$projects")
if [ "$source_id" = "$org_id" ] || [ "$source_id" = "$projects_id" ] || [ "$org_id" = "$projects_id" ]; then
    echo 'Use three distinct MySQL containers.' >&2
    exit 2
fi

sql() {
    docker exec -i "$1" sh -ec 'MYSQL_PWD="$MYSQL_PASSWORD" exec mysql --default-character-set=utf8mb4 -h 127.0.0.1 -u "$MYSQL_USER" --batch --skip-column-names "$MYSQL_DATABASE"'
}

query() {
    printf '%s\n' "$2" | sql "$1"
}

dump() {
    container=$1
    shift
    docker exec "$container" sh -ec '
        MYSQL_PWD="$MYSQL_PASSWORD" exec mysqldump --default-character-set=utf8mb4 -h 127.0.0.1 -u "$MYSQL_USER"           --single-transaction --no-create-info --complete-insert --skip-triggers           --skip-add-locks --skip-disable-keys --skip-no-autocommit --order-by-primary --no-tablespaces --set-gtid-purged=OFF --hex-blob           "$MYSQL_DATABASE" "$@"
    ' sh "$@"
}

for descriptor in 'entreprises equipes' 'projets projets_detailles project_team_assignments'; do
    case "$descriptor" in
        entreprises*) target=$organization ;;
        *) target=$projects ;;
    esac
    for table in $descriptor; do
        if [ "$(query "$target" "SELECT COUNT(*) FROM $table")" != 0 ]; then
            echo "Destination table $table must be empty. Use fresh volumes." >&2
            exit 1
        fi
    done
done

columns=$(query "$source" "
SELECT e.TABLE_NAME,e.COLUMN_NAME,p.COLUMN_NAME
FROM information_schema.KEY_COLUMN_USAGE e
JOIN information_schema.KEY_COLUMN_USAGE p
  ON p.TABLE_SCHEMA=e.TABLE_SCHEMA AND p.TABLE_NAME=e.TABLE_NAME
WHERE e.TABLE_SCHEMA=DATABASE() AND e.REFERENCED_TABLE_NAME='equipes'
  AND p.REFERENCED_TABLE_NAME='projets'")
if ! printf '%s\n' "$columns" | grep -Ex '[a-zA-Z0-9_]+[[:blank:]][a-zA-Z0-9_]+[[:blank:]][a-zA-Z0-9_]+' >/dev/null; then
    echo 'Could not find the legacy team-to-project join table.' >&2
    exit 1
fi
read -r relation team_column project_column <<EOF
$columns
EOF
if [ "$(printf '%s\n' "$columns" | wc -l)" -ne 1 ]; then
    echo 'More than one legacy team-to-project join table was found.' >&2
    exit 1
fi

work=$(mktemp -d)
trap 'rm -f "$work/organization.sql" "$work/projects.sql" "$work/assignments.sql" "$work/source-rows.sql" "$work/target-rows.sql"; rmdir "$work"' EXIT
dump "$source" entreprises equipes > "$work/organization.sql"
dump "$source" projets projets_detailles > "$work/projects.sql"
link_query="SELECT DISTINCT $project_column, $team_column FROM $relation"
query "$source" "SELECT DISTINCT CONCAT(
    'INSERT INTO project_team_assignments (project_id,team_id) VALUES (',
    $project_column, ',', $team_column, ');') FROM $relation" > "$work/assignments.sql"

import() {
    target=$1
    shift
    { printf 'START TRANSACTION;\n'; cat "$@"; printf 'COMMIT;\n'; } | sql "$target"
}
import "$organization" "$work/organization.sql"
import "$projects" "$work/projects.sql" "$work/assignments.sql"

for table in entreprises equipes projets projets_detailles; do
    case "$table" in
        entreprises) target=$organization; fields='id,nom,adresse' ;;
        equipes) target=$organization; fields='id,nom,specialite,entreprise_id' ;;
        projets) target=$projects; fields='id,sujet' ;;
        projets_detailles) target=$projects; fields='id,description,technologie,cout_provisoire,date_debut,projet_id' ;;
    esac
    expected=$(query "$source" "SELECT COUNT(*) FROM $table")
    actual=$(query "$target" "SELECT COUNT(*) FROM $table")
    test "$expected" = "$actual"
    row_query="SELECT HEX(CAST(JSON_ARRAY($fields) AS CHAR CHARACTER SET utf8mb4)) FROM $table ORDER BY id"
    query "$source" "$row_query" > "$work/source-rows.sql"
    query "$target" "$row_query" > "$work/target-rows.sql"
    if ! cmp -s "$work/source-rows.sql" "$work/target-rows.sql"; then
        echo "Des lignes diffèrent dans $table." >&2
        exit 1
    fi
    printf '%s: %s\n' "$table" "$actual"
done
source_links=$(query "$source" "$link_query ORDER BY 1,2")
target_links=$(query "$projects" 'SELECT project_id, team_id FROM project_team_assignments ORDER BY 1,2')
test "$source_links" = "$target_links"
printf 'Affectations identiques (couples projet et équipe).\n'
