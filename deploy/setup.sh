#!/usr/bin/env bash
# Puts all of Mnfz (the reader, mnfz.tech and mnfz.org) on one ordinary Linux server.
#
#   On the new server:   sudo bash deploy/setup.sh [--data mnfz-data.tar.gz]
#   On the Mac, first:   bash deploy/setup.sh export     copies accounts, books and voices out of Modal
#
# Run it again at any time: to update, or once the addresses point here. See deploy/README.md.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
umask 077
HOSTS="mnfz.app www.mnfz.app mnfz.tech www.mnfz.tech mnfz.org www.mnfz.org"
say() { printf '\n%s\n' "$*"; }
stop() { printf '\nStopped: %s\n' "$*" >&2; exit 1; }

if [ "${1:-}" = export ]; then
  command -v modal >/dev/null || stop "the modal command is missing (pip install modal, then modal setup)."
  out="$PWD/../mnfz-data-$(date +%Y%m%d-%H%M%S).tar.gz"
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
  # Read only. Spoken audio is left out, because it is made again when needed.
  for item in $(modal volume ls "${MODAL_VOLUME:-mnfz-data}" / | grep -vE '^audio_cache/?$|\.bak$'); do
    echo "Copying $item"
    modal volume get "${MODAL_VOLUME:-mnfz-data}" "/$item" "$tmp/" >/dev/null
  done
  [ -s "$tmp/mnfz_users.db" ] || stop "the accounts file did not arrive."
  tar -czf "$out" -C "$tmp" .
  say "Saved $(cd .. && pwd)/$(basename "$out")"
  echo "It holds people's accounts and books. Keep it private, and never add it to GitHub."
  exit
fi

DATA=""
while [ $# -gt 0 ]; do
  case "$1" in
    --data) DATA="${2:-}"; [ -f "$DATA" ] || DATA="${OLDPWD:-.}/$DATA"; [ -f "$DATA" ] || stop "cannot find the data file."; shift 2 ;;
    *) stop "unknown option $1" ;;
  esac
done

# 1. Docker
if ! docker compose version >/dev/null 2>&1; then
  [ "$(uname)" = Linux ] || stop "install Docker first."
  say "Installing Docker"
  curl -fsSL https://get.docker.com | sh
fi
docker info >/dev/null 2>&1 || stop "Docker is not reachable. Run this with sudo."

# 2. Settings, asked once and kept in deploy/.env on this server only
if [ ! -f .env ]; then
  secret() { od -An -tx1 -N32 /dev/urandom | tr -d ' \n'; }
  ask() { # ask NAME "question": uses $NAME when it is already set
    local v="${!1:-}"
    if [ -z "$v" ] && [ -t 0 ]; then read -r -p "$2: " v; fi
    case "$v" in *"'"*) stop "$1 cannot contain a single quote." ;; esac
    printf "%s='%s'\n" "$1" "$v" >> .env.new
  }
  : > .env.new
  say "Settings. Press Enter to leave one out; you can add it to deploy/.env later."
  ask GOOGLE_CLIENT_ID "Google client ID (without it nobody can sign in)"
  ask CONTACT_TO "Email address that receives the contact forms"
  ask SMTP_URL "Mail server for sending them, such as smtps://user:password@smtp.example.com"
  ask MAIL_FROM "Address they are sent from (Enter for contact-form@mnfz.tech)"
  JWT_SECRET="${JWT_SECRET:-$(secret)}" ask JWT_SECRET ""
  ADMIN_KEY="${ADMIN_KEY:-$(secret)}" ask ADMIN_KEY ""
  for name in AZURE_TTS_ENABLED AZURE_SPEECH_KEY AZURE_SPEECH_REGION; do ask "$name" "$name (optional Azure voices)"; done
  mv .env.new .env
fi

# 3. Accounts, books and voices from the old provider
if [ -n "$DATA" ]; then
  say "Bringing in accounts, books and voices"
  rm -rf data.new && mkdir data.new
  tar -xzf "$DATA" -C data.new
  [ -s data.new/mnfz_users.db ] || stop "that file has no Mnfz accounts in it."
  docker compose stop app 2>/dev/null || true
  if [ -e data ]; then mv data "data.before-$(date +%Y%m%d-%H%M%S)"; fi
  mv data.new data
fi
mkdir -p data

# 4. Real certificates need the addresses to point here. Until then the server signs its own.
IP="$(curl -4 -fsS -m 10 https://1.1.1.1/cdn-cgi/trace 2>/dev/null | sed -n 's/^ip=//p' || true)"
here=yes
for h in $HOSTS; do
  [ -n "$IP" ] && [ "$(getent ahostsv4 "$h" 2>/dev/null | awk 'NR==1 {print $1}')" = "$IP" ] || here=no
done
if [ "$here" = yes ]; then export TLS_MODE=""; else export TLS_MODE="tls internal"; fi

# 5. Build and start
say "Building and starting. The first time takes several minutes."
docker compose up -d --build --remove-orphans

# 6. Check every address on this server, whatever the public addresses say
port="$(docker compose port caddy 443 | sed 's/.*://')"
get() { curl -ksS -m 20 --connect-to "$1:443:127.0.0.1:$port" "https://$1$2" 2>/dev/null || true; }
echo "Waiting for the reader"
for _ in $(seq 60); do case "$(get mnfz.app /voices)" in *'"voices"'*) up=1; break ;; esac; sleep 3; done
[ -n "${up:-}" ] || { docker compose logs --tail 40 app edge; stop "the reader did not start. The lines above say why."; }
get mnfz.app / | grep -qi '<title>.*mnfz' || stop "mnfz.app is not showing the reader."
for h in mnfz.tech mnfz.org; do get $h / | grep -q "https://$h/" || stop "$h is not showing its site."; done

say "Mnfz is running on this server: the reader, mnfz.tech and mnfz.org all answer."
if [ "$here" = no ]; then
  echo "People still reach the old provider. To switch, give these names an A record with the value ${IP:-of this server}:"
  printf '  %s\n' $HOSTS
  echo "Then run this script again, so that it gets real certificates."
fi
for name in GOOGLE_CLIENT_ID SMTP_URL CONTACT_TO; do
  if grep -q "^$name=''" .env; then echo "Not set yet: $name (deploy/.env, then run this script again)"; fi
done
