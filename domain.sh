#!/bin/bash
# Panel va obuna domenini almashtiradi: bash domain.sh yangi.uz
# Eski domen ham ishlab turadi, mijozlarning obuna havolasi uzilmaydi.
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$SRC/lib.sh"
[ -f "$ENVF" ] || { echo "Avval o'rnating: bash install.sh"; exit 1; }
NEW="${1:-}"; NEW="${NEW,,}"
[[ "$NEW" =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$ ]] || { echo "Namuna: bash domain.sh vpn.example.uz"; exit 1; }

cp "$HOSTS" "$HOSTS.old"
{ echo "$NEW"; grep -vxF "$NEW" "$HOSTS.old" || true; } > "$HOSTS"
write_caddy || { mv "$HOSTS.old" "$HOSTS"; exit 1; }
if ! wait_https "$NEW"; then
  mv "$HOSTS.old" "$HOSTS"; write_caddy
  echo "Sertifikat olinmadi, hammasi avvalgidek qoldi. $NEW ning A yozuvi shu serverga qaraganini tekshiring."; exit 1
fi
rm -f "$HOSTS.old"
sed -i "s|^PUBLIC_URL=.*|PUBLIC_URL=https://$NEW:8443|" "$ENVF"
systemctl restart brovpn
echo "Tayyor: https://$NEW:8443. Eski manzillar ham ishlaydi, ularning domenini hali o'chirmang."
