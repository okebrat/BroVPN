#!/bin/bash
# Zaxira nusxadan tiklash: bash restore.sh brovpn-2026-12-26_030000.tar.gz.enc
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$SRC/lib.sh"
[ -f "$ENVF" ] || { echo "Avval o'rnating: bash install.sh"; exit 1; }
FILE="${1:-}"
[ -f "$FILE" ] || { echo "Namuna: bash restore.sh nusxa.tar.gz.enc (serverdagi nusxalar: $DATA/backups)"; exit 1; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
if [[ "$FILE" == *.enc ]]; then
  read -rsp "Zaxira paroli: " BP; echo; export BP
  openssl enc -d -aes-256-cbc -pbkdf2 -iter 300000 -in "$FILE" -out "$TMP/a.tar.gz" -pass env:BP 2>/dev/null || { echo "Parol noto'g'ri yoki fayl buzilgan"; exit 1; }
else
  cp "$FILE" "$TMP/a.tar.gz"
fi
mkdir "$TMP/in"
tar -xzf "$TMP/a.tar.gz" -C "$TMP/in" --no-same-owner
[ "$(sqlite3 "$TMP/in/panel.db" 'PRAGMA integrity_check')" = ok ] || { echo "Nusxadagi baza buzilgan"; exit 1; }

systemctl stop brovpn
KEEP="$DATA/before-restore-$(date +%s)"; mkdir -m 700 "$KEEP"
mv "$DATA"/panel.db* "$KEEP/"
install -m 600 -o brovpn -g brovpn "$TMP/in/panel.db" "$DATA/panel.db"
[ ! -f "$TMP/in/logo" ] || install -m 600 -o brovpn -g brovpn "$TMP/in/logo" "$DATA/logo"
# Nusxadagi mahalliy 3x-ui manzili va tokeni eski serverniki bo'lishi mumkin: hozirgisi bilan almashtiramiz,
# keyin barcha mijozlar 3x-ui'ga qayta yoziladi
sqlite3 "$DATA/panel.db" "ATTACH '$KEEP/panel.db' AS cur;
  UPDATE servers SET (url,token,host,inbounds,flow) = (SELECT url,token,host,inbounds,flow FROM cur.servers WHERE url LIKE 'http://127.0.0.1:%' LIMIT 1)
    WHERE url LIKE 'http://127.0.0.1:%' AND EXISTS (SELECT 1 FROM cur.servers WHERE url LIKE 'http://127.0.0.1:%');
  UPDATE access SET dirty=1;"
chown brovpn:brovpn "$DATA"/panel.db*
systemctl start brovpn
answers || { echo "Panel ishga tushmadi: journalctl -u brovpn -n 30. Oldingi baza: $KEEP"; exit 1; }
echo "Tiklandi. Oldingi baza: $KEEP"
