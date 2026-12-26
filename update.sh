#!/bin/bash
# cd BroVPN && git pull && bash update.sh
# Baza, brend va sozlamalarga tegmaydi. Yangi versiya ishga tushmasa, eskisini qaytaradi (chiqish kodi 3).
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$SRC/lib.sh"
[ -f "$ENVF" ] || { echo "Avval o'rnating: bash install.sh"; exit 1; }

OLD="$(mktemp -d)"; trap 'rm -rf "$OLD"' EXIT
mkdir "$OLD/code" "$OLD/data"
cp -a "$APP/." "$OLD/code/"
systemctl stop brovpn                       # nusxa olinayotganda baza o'zgarmasin
cp -a "$DATA"/panel.db* "$OLD/data/"
put_code
systemctl restart brovpn
if answers; then
  echo "Yangilandi: $(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$APP/core.py")"
  exit 0
fi

echo "Yangi versiya ishga tushmadi:"
journalctl -u brovpn -n 15 --no-pager || true
systemctl stop brovpn
rm -rf "$APP" "$DATA"/panel.db*
cp -a "$OLD/code" "$APP"
cp -a "$OLD"/data/panel.db* "$DATA/"      # faqat fayllar: papkaning egasi va huquqi o'zgarmasin
systemctl reset-failed brovpn || true
systemctl restart brovpn
if answers; then echo "Oldingi versiya va baza qaytarildi, panel ishlayapti."; exit 3; fi
echo "Panel ishga tushmadi: journalctl -u brovpn -n 30"; exit 1
