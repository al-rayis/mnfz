#!/usr/bin/env bash
# Tries the running server the way a reader would: a book, speech in both languages, both sites
# and the contact form. For a test machine only: with CHECK_MAIL=1 it needs the mailpit test mailbox.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
port="$(docker compose port caddy 443 | sed 's/.*://')"
c() { curl -ksS -m 90 --connect-to "::127.0.0.1:$port" "$@"; }
is() { [ "$2" = "$3" ] && echo "ok    $1" || { echo "WRONG $1: got '$2', expected '$3'"; bad=1; }; }
code='%{http_code}'

docker compose exec -T app python -c "import fitz,sys; d=fitz.open(); d.new_page().insert_text((50,80),'Reading on a new server.'); sys.stdout.buffer.write(d.tobytes())" > "$T/book.pdf"
is "opens a book" "$(c -c "$T/jar" -F "file=@$T/book.pdf" https://mnfz.app/extract -o "$T/book.json" -w $code)" 200
is "finds its words" "$(grep -c 'server' "$T/book.json")" 1
id="$(sha256sum "$T/book.pdf" 2>/dev/null || shasum -a 256 "$T/book.pdf")"
is "shows the page" "$(c -b "$T/jar" "https://mnfz.app/page-image/${id%% *}/1" -o /dev/null -w $code)" 200
is "hides the page from others" "$(c "https://mnfz.app/page-image/${id%% *}/1" -o /dev/null -w $code)" 404
say() { c -H 'Content-Type: application/json' -d "$1" https://mnfz.app/synthesize -o /dev/null -w "$code %{content_type}"; }
is "speaks English" "$(say '{"text":"Reading on a new server.","voice":"en_US-lessac-medium"}')" "200 audio/wav"
is "speaks Arabic" "$(say '{"text":"مرحبا بكم في منفذ","voice":"ar_JO-kareem-medium"}')" "200 audio/wav"
is "refuses to fill the disk" "$(c -H 'Content-Type: application/json' -d '{"tier":"lite"}' https://mnfz.app/study-buddy/offline/download -o /dev/null -w $code)" 400
is "browser extension" "$(c https://mnfz.app/chrome-extension.zip -o /dev/null -w $code)" 200
is "assistants at the old address" "$(c https://mnfz.tech/.well-known/oauth-protected-resource | grep -c 'https://mnfz.tech/mcp')" 1
is "old book links" "$(c 'https://mnfz.tech/?doc=1' | grep -c 'https://mnfz.app')" 1
is "mnfz.tech in Arabic" "$(c https://mnfz.tech/ar/services/ -o /dev/null -w $code)" 200
is "mnfz.org moved page" "$(c https://mnfz.org/research -o /dev/null -w "$code %{redirect_url}")" "301 https://mnfz.org/work/"
is "missing page" "$(c https://mnfz.org/nothing -o /dev/null -w $code)" 404
is "www" "$(c https://www.mnfz.org/work/ -o /dev/null -w "$code %{redirect_url}")" "301 https://mnfz.org/work/"
form() { c -H "Origin: $1" -H 'Accept: application/json' --data-urlencode 'name=Test' --data-urlencode 'email=test@example.com' --data-urlencode 'message=Hello from the check' https://mnfz.org/contact/send -o /dev/null -w $code; }
is "form refuses other sites" "$(form https://example.com)" 403
if [ -n "${CHECK_MAIL:-}" ]; then
  is "form sends" "$(form https://mnfz.org)" 200
  is "the email arrives" "$(docker compose exec -T edge wget -qO- http://mailtest:8025/api/v1/messages | grep -c 'mnfz.org: message from Test')" 1
fi
exit "${bad:-0}"
