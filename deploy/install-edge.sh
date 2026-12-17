#!/usr/bin/env bash
# Publishes Stargazer on stargazer.lucasaguiar.online (nginx vhost + Cloudflare Tunnel ingress)
# and turns the old address, meridian.lucasaguiar.online, into a permanent redirect to it.
# Run from the project root:   sudo bash deploy/install-edge.sh
# Safe to run again.
#
# What it touches (copies of what it replaces go to /var/backups/stargazer-edge-<timestamp>/):
#   /etc/nginx/conf.d/stargazer-limits.conf                    new
#   /etc/nginx/sites-available/stargazer.lucasaguiar.online    new (+ symlink in sites-enabled)
#   /etc/nginx/sites-available/meridian.lucasaguiar.online     replaced by the redirect
#   /etc/nginx/conf.d/meridian-limits.conf                     removed (nothing uses it anymore)
#   /etc/cloudflared/config.yml                                missing ingress entries added
# The new ingress is validated and nginx is tested before anything goes live; on failure the
# previous files are put back. cloudflared is restarted only if its config changed, which drops
# the tunnel (every hostname) for a few seconds.
set -euo pipefail

HOST=stargazer.lucasaguiar.online
OLD_HOST=meridian.lucasaguiar.online
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CF=/etc/cloudflared/config.yml
BACKUP=/var/backups/stargazer-edge-$(date +%Y%m%d%H%M%S)

[ "$(id -u)" -eq 0 ] || { echo "Run with sudo: sudo bash deploy/install-edge.sh" >&2; exit 1; }

mkdir -p "$BACKUP"

# --- cloudflared ingress: prepare and validate a candidate, install it at the end ------------
cp -a "$CF" "$BACKUP/config.yml"
cp -a "$CF" "$BACKUP/config.new.yml"
python3 - "$BACKUP/config.new.yml" "$HOST" "$OLD_HOST" <<'PY'
import re, sys
path, hosts = sys.argv[1], sys.argv[2:]
text = open(path).read()
missing = [h for h in hosts if not re.search(rf"^\s*-?\s*hostname:\s*{re.escape(h)}\s*$", text, re.M)]
if missing:
    entries = "".join(f"  - hostname: {h}\n    service: http://localhost:80\n\n" for h in missing)
    # The catch-all (the entry without a hostname) must stay last.
    match = re.search(r"^  - service: http_status:\d+\s*$", text, re.M)
    if not match:
        sys.exit("catch-all entry not found in the cloudflared config; edit it by hand")
    open(path, "w").write(text[:match.start()] + entries + text[match.start():])
PY
if ! cloudflared --config "$BACKUP/config.new.yml" tunnel ingress validate; then
    echo "Invalid ingress: nothing was changed." >&2
    exit 1
fi

# --- nginx ---------------------------------------------------------------------------------
FILES=(
    /etc/nginx/conf.d/stargazer-limits.conf
    /etc/nginx/conf.d/meridian-limits.conf
    "/etc/nginx/sites-available/$HOST"
    "/etc/nginx/sites-available/$OLD_HOST"
)
WAS_ENABLED=()
for h in "$HOST" "$OLD_HOST"; do
    if [ -L "/etc/nginx/sites-enabled/$h" ]; then WAS_ENABLED+=("$h"); fi
done
for f in "${FILES[@]}"; do
    if [ -e "$f" ]; then cp -a "$f" "$BACKUP/"; fi
done

restore_nginx() {
    rm -f "/etc/nginx/sites-enabled/$HOST" "/etc/nginx/sites-enabled/$OLD_HOST"
    for f in "${FILES[@]}"; do
        rm -f "$f"
        if [ -e "$BACKUP/$(basename "$f")" ]; then cp -a "$BACKUP/$(basename "$f")" "$f"; fi
    done
    for h in "${WAS_ENABLED[@]}"; do
        ln -sfn "/etc/nginx/sites-available/$h" "/etc/nginx/sites-enabled/$h"
    done
}

install -m 644 "$HERE/nginx/stargazer-limits.conf" /etc/nginx/conf.d/stargazer-limits.conf
for h in "$HOST" "$OLD_HOST"; do
    install -m 644 "$HERE/nginx/$h.conf" "/etc/nginx/sites-available/$h"
    ln -sfn "/etc/nginx/sites-available/$h" "/etc/nginx/sites-enabled/$h"
done
rm -f /etc/nginx/conf.d/meridian-limits.conf

if ! nginx -t; then
    echo "nginx -t failed: putting the previous nginx files back." >&2
    restore_nginx
    exit 1
fi
systemctl reload nginx
echo "nginx: $HOST installed, $OLD_HOST now redirects to it."

if cmp -s "$CF" "$BACKUP/config.new.yml"; then
    echo "cloudflared: both hostnames are already in $CF, nothing to do."
else
    cat "$BACKUP/config.new.yml" > "$CF"
    systemctl restart cloudflared
    echo "cloudflared: ingress updated and service restarted."
fi

echo
echo "Done. Previous files: $BACKUP"
echo "Local check:  curl -si -H 'Host: $HOST' http://127.0.0.1/ | head -5"
