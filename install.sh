#!/bin/bash
# Faqat MUTLAQO TOZA serverga: bash install.sh
# O'rnatadi: 3x-ui (rasmiy manbadan), Caddy, BroVPN paneli va boti.
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$SRC/lib.sh"

[ ! -f "$ENVF" ] || { echo "BroVPN allaqachon o'rnatilgan. Yangilash: git pull && bash update.sh"; exit 1; }

# shellcheck source=/dev/null
OS_ID="$(. /etc/os-release; echo "$ID")"
# shellcheck source=/dev/null
OS_VER="$(. /etc/os-release; echo "${VERSION_ID:-0}")"
case "$OS_ID" in ubuntu) MIN=24.04 ;; debian) MIN=12 ;; *) MIN="" ;; esac
if [ -z "$MIN" ] || ! dpkg --compare-versions "$OS_VER" ge "$MIN"; then
  echo "Bu tizim mos emas: $OS_ID $OS_VER. Ubuntu 24.04+ yoki Debian 12+ kerak."; exit 1
fi

# Toza server tekshiruvi. Oldingi urinish yarmida to'xtagan bo'lsa, belgi fayli davom etishga ruxsat beradi
if [ ! -f "$APP/.installing" ]; then
  DIRTY=""
  BUSY="$(ss -Hltnp | awk '{n=split($4,a,":"); if (a[n] ~ /^(80|443|2053|8090|8443)$/) print "  port " a[n] ": " $6}')"
  [ -z "$BUSY" ] || DIRTY+="$BUSY"$'\n'
  for p in nginx apache2 caddy docker.io docker-ce mysql-server mariadb-server; do
    if [ "$(dpkg-query -W -f='${db:Status-Status}' "$p" 2>/dev/null)" = installed ]; then DIRTY+="  o'rnatilgan dastur: $p"$'\n'; fi
  done
  for d in /usr/local/x-ui /etc/x-ui /www/server /usr/local/hestia /usr/local/cpanel /opt/niqob /opt/marzban /opt/remnawave; do
    if [ -e "$d" ]; then DIRTY+="  boshqa panel yoki sayt: $d"$'\n'; fi
  done
  if [ -n "$DIRTY" ]; then
    printf "Bu server toza emas:\n%sBroVPN faqat yangi, bo'sh VPS'ga o'rnatiladi. Hech narsa o'zgartirilmadi.\n" "$DIRTY"; exit 1
  fi
fi

echo "BroVPN o'rnatish. Savollarga javob bering, keyin hammasi o'zi bajariladi."
while :; do
  read -rsp "Panel paroli (kamida 12 ta harf va raqam, yozganda ko'rinmaydi): " PW; echo
  [[ "$PW" =~ ^[A-Za-z0-9]{12,}$ ]] && break
  echo "Faqat lotin harflari va raqamlar, kamida 12 ta."
done
IP="$(ip -4 route get 1.1.1.1 | grep -oP 'src \K[0-9.]+')"
read -rp "Serverning ochiq IP manzili [$IP]: " ANSWER; IP="${ANSWER:-$IP}"
[[ "$IP" =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo "IPv4 manzil noto'g'ri: $IP"; exit 1; }
echo "Obuna uchun domen. Uning DNS A yozuvi $IP ga qaragan bo'lsin (Cloudflare'da kulrang bulut)."
read -rp "Domen (bo'lmasa Enter, IP ishlatiladi): " HOST; HOST="${HOST,,}"
[ -z "$HOST" ] || [[ "$HOST" =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$ ]] || { echo "Domen noto'g'ri: $HOST"; exit 1; }
read -rp "Niqob sayt: VPN trafigi shu saytga o'xshab ko'rinadi [www.debian.org]: " SNI; SNI="${SNI:-www.debian.org}"
[[ "$SNI" =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$ ]] || { echo "Sayt nomi noto'g'ri: $SNI"; exit 1; }

mkdir -p "$APP"; touch "$APP/.installing"
trap 'echo; echo "O'"'"'rnatish to'"'"'xtadi ($LINENO-qator). Xatoni tuzatib, qayta ishga tushiring: bash install.sh"' ERR

echo "== Dasturlar"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q curl openssl python3 qrencode sqlite3 gnupg debian-keyring debian-archive-keyring apt-transport-https ca-certificates

PROBE="$(timeout 15 openssl s_client -connect "$SNI:443" -servername "$SNI" -tls1_3 -alpn h2 < /dev/null 2>/dev/null || true)"
if [[ "$PROBE" != *"ALPN protocol: h2"* ]]; then
  echo "$SNI niqobga yaramaydi: TLS 1.3 va HTTP/2 bilan ishlamayapti yoki bu serverdan ochilmayapti. Boshqa sayt tanlang."; exit 1
fi

# IP uchun sertifikatga Caddy 2.10+ kerak, shuning uchun rasmiy manba
curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list
chmod o+r /usr/share/keyrings/caddy-stable-archive-keyring.gpg /etc/apt/sources.list.d/caddy-stable.list
apt-get update -q
apt-get install -y -q caddy
systemctl stop caddy

echo "== 3x-ui"
XBIN=/usr/local/x-ui/x-ui
if [ ! -f /root/brovpn-3x-ui.txt ]; then
  XUSER="$(openssl rand -hex 5)"; XPASS="$(openssl rand -hex 12)"; XPATH="$(openssl rand -hex 9)"
  curl -fsSL https://raw.githubusercontent.com/MHSanaei/3x-ui/master/install.sh -o "$APP/.3x-ui.sh"
  XUI_NONINTERACTIVE=1 XUI_USERNAME="$XUSER" XUI_PASSWORD="$XPASS" XUI_PANEL_PORT=2053 XUI_WEB_BASE_PATH="$XPATH" \
    XUI_SSL_MODE=none XUI_SERVER_IP="$IP" bash "$APP/.3x-ui.sh" < /dev/null
  rm -f "$APP/.3x-ui.sh"
  (umask 077; printf 'Kompyuteringizda: ssh -L 2053:127.0.0.1:2053 root@%s\nKeyin oching: http://localhost:2053/%s/\nLogin: %s\nParol: %s\n' \
    "$IP" "$XPATH" "$XUSER" "$XPASS" > /root/brovpn-3x-ui.txt)
fi
XPATH="$(sed -n 's|.*localhost:2053/\(.*\)/$|\1|p' /root/brovpn-3x-ui.txt)"
# 3x-ui tashqariga ko'rinmaydi; o'z obuna serveri (2096) kerak emas, obunani BroVPN beradi
systemctl stop x-ui
"$XBIN" setting -listenIP 127.0.0.1 > /dev/null
sqlite3 /etc/x-ui/x-ui.db "DELETE FROM settings WHERE key='subEnable'; INSERT INTO settings(key,value) VALUES('subEnable','false');"
XTOKEN="$("$XBIN" setting -tokenName brovpn -getApiToken | sed -n 's/^apiToken: //p')"
[ -n "$XTOKEN" ] || { echo "3x-ui API token bermadi"; exit 1; }
systemctl start x-ui
for _ in $(seq 30); do
  curl -sf -o /dev/null --max-time 3 -H "Authorization: Bearer $XTOKEN" "http://127.0.0.1:2053/$XPATH/panel/api/server/status" && break
  sleep 1
done

echo "== BroVPN"
id brovpn > /dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin brovpn
install -d -m 700 -o brovpn -g brovpn "$DATA"
put_code
if [ ! -f "$DATA/panel.db" ] || [ "$(sqlite3 "$DATA/panel.db" 'SELECT COUNT(*) FROM servers' 2>/dev/null || echo 0)" = 0 ]; then
  # tokenlar buyruq qatorida ko'rinmasin: muhit orqali uzatiladi
  XUI_URL="http://127.0.0.1:2053/$XPATH" XUI_TOKEN="$XTOKEN" DATA_DIR="$DATA" \
    runuser -u brovpn -- python3 "$APP/app.py" add-server "Asosiy" "$IP" "$SNI"
fi

cat > /etc/systemd/system/brovpn.service <<UNIT
[Unit]
Description=BroVPN panel
After=network-online.target x-ui.service
Wants=network-online.target
[Service]
User=brovpn
EnvironmentFile=$ENVF
ExecStart=/usr/bin/python3 -B $APP/app.py
Restart=always
RestartSec=3
UMask=0077
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ReadWritePaths=$DATA
[Install]
WantedBy=multi-user.target
UNIT
printf '%s\n' "${HOST:-$IP}" > "$HOSTS"
(umask 077; printf 'PANEL_PASSWORD=%s\nDATA_DIR=%s\nPUBLIC_URL=https://%s:8443\n' "$PW" "$DATA" "${HOST:-$IP}" > "$ENVF")
systemctl daemon-reload
systemctl enable -q brovpn caddy
systemctl restart brovpn
answers || { journalctl -u brovpn -n 20 --no-pager; rm -f "$ENVF"; echo "Panel ishga tushmadi"; exit 1; }
write_caddy || { rm -f "$ENVF"; exit 1; }
rm -f "$APP/.installing"
trap - ERR

if command -v ufw > /dev/null && ufw status | grep -q '^Status: active'; then
  echo "Firewall yoniq. Portlarni oching: ufw allow 80,443,8443/tcp"
fi
echo
if wait_https "${HOST:-$IP}"; then echo "Tayyor!"; else
  echo "Panel o'rnatildi, lekin sertifikat hali yo'q. 80 va 8443 portlar ochiqligini$([ -z "$HOST" ] || echo " va DNS yozuvini") tekshiring: journalctl -u caddy -n 40"
fi
echo "Panel:  https://${HOST:-$IP}:8443   (login: admin)"
echo "3x-ui:  kirish ma'lumotlari /root/brovpn-3x-ui.txt faylida"
echo "Keyingi qadam: panelda \"Bot sozlamalari\" va \"Tariflar\" bo'limlarini to'ldiring."
