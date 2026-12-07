#!/bin/bash
# Copies reports and frames into a folder served by a web server (Caddy, nginx).
# Frames are hard-linked, so disk usage does not double. Video files are never published.
#   SRC=/opt/creative-intel/data DST=/var/www/intel deploy/publish_site.sh
set -e
SRC=${SRC:-$(cd "$(dirname "$0")/.." && pwd)/data}
DST=${DST:-/var/www/intel}
mkdir -p "$DST/reports" "$DST/frames"
rsync -a --delete --link-dest="$SRC/frames/" "$SRC/frames/" "$DST/frames/"
rsync -a --delete --include='board_*.html' --include='boards.js' --include='update_status.js' --include='hooks_*.html' --include='history_*.html' --exclude='*' "$SRC/reports/" "$DST/reports/"
# The index page opens the last viewed dashboard (board_report.py stores it in localStorage), otherwise the first one.
START=$(cd "$DST/reports" && ls board_*.html 2>/dev/null | head -1)
cat > "$DST/index.html" <<HTML
<!doctype html><html lang="en"><meta charset="utf-8"><meta name="robots" content="noindex,nofollow">
<title>Creative intel</title>
<script>var f="$START";try{var l=localStorage.getItem("intel_board");if(l&&/^board_[a-z0-9_]+\.html$/.test(l))f=l}catch(e){}location.replace("reports/"+f+location.hash)</script>
<noscript><meta http-equiv="refresh" content="0;url=reports/$START"></noscript>
<a href="reports/$START">Open the dashboard</a></html>
HTML
printf 'User-agent: *\nDisallow: /\n' > "$DST/robots.txt"
echo "published: $(ls "$DST/reports" | wc -l) reports, $(ls "$DST/frames" | wc -l) videos with frames"
