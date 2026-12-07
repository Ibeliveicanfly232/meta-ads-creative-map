#!/bin/bash
# Publishes the dashboards from this computer to a web server: copies the reports and only the frames they reference
# to a staging folder on the server, then runs publish_site.sh there. Video files are never sent.
# Settings come from deploy/site.env (not tracked by git), see deploy/site.env.example.
set -e
cd "$(dirname "$0")/.."
. deploy/site.env
: "${SITE_HOST:?set SITE_HOST in deploy/site.env}" "${SITE_STAGING:?set SITE_STAGING in deploy/site.env}" "${SITE_DST:?set SITE_DST in deploy/site.env}"
SSH="ssh -o BatchMode=yes -o ConnectTimeout=20 ${SITE_KEY:+-i $SITE_KEY}"
R=data/reports
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
# Dashboards that are in the shared list, their overview pages, the list itself and the update status.
for b in $(ls "$R" | grep -E '^board_[a-z0-9_]+_(ios|android)\.html$'); do echo "$b"; h="hooks_${b#board_}"; [ -e "$R/$h" ] && echo "$h"; done > "$TMP/reports"
for f in boards.js update_status.js; do [ -e "$R/$f" ] && echo "$f" >> "$TMP/reports"; done
if grep -l access_token $(sed "s|^|$R/|" "$TMP/reports") 2>/dev/null; then echo "access_token found in a report, not publishing" >&2; exit 1; fi
# Frame folders referenced by those reports.
(cd "$R" && cat $(grep -E '^(board|hooks)_' "$TMP/reports") | grep -oE '\.\./frames/[0-9a-f]{32}' | sort -u | sed 's|.*/||; s|$|/|') > "$TMP/frames"
$SSH "$SITE_HOST" "mkdir -p '$SITE_STAGING/reports' '$SITE_STAGING/frames'"
rsync -a -e "$SSH" --files-from="$TMP/reports" "$R/" "$SITE_HOST:$SITE_STAGING/reports/"
rsync -a -r -e "$SSH" --files-from="$TMP/frames" ${SITE_FRAMES_LINK:+--link-dest="$SITE_FRAMES_LINK"} data/frames/ "$SITE_HOST:$SITE_STAGING/frames/"
$SSH "$SITE_HOST" "SRC='$SITE_STAGING' DST='$SITE_DST' bash -s" < deploy/publish_site.sh
