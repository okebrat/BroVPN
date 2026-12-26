# shellcheck shell=bash
# install.sh, update.sh, domain.sh va restore.sh uchun umumiy qism
APP=/opt/brovpn
DATA=/var/lib/brovpn
ENVF=/etc/brovpn.env
HOSTS=/etc/brovpn.hosts          # birinchi qator: hozirgi manzil, qolganlari: eski domenlar
CODE=(app.py bot.py core.py xui.py index.html login.html panel.js login.js style.css)

[ "$(id -u)" = 0 ] || { echo "root sifatida ishga tushiring (sudo)"; exit 1; }

put_code() {
  install -d -m 755 "$APP"
  install -m 644 "${CODE[@]/#/$SRC/}" "$APP/"
}

# "systemctl is-active" yetarli emas: qulayotgan xizmat ham qayta yonish orasida "active" ko'rinadi
answers() {
  for _ in $(seq 20); do
    sleep 1
    curl -sf -o /dev/null --noproxy '*' --max-time 3 http://127.0.0.1:8090/ && return 0
  done
  return 1
}

write_caddy() {
  local host ip=""
  while read -r host; do
    [[ "$host" =~ ^[0-9.]+$ ]] && ip="$host"
  done < "$HOSTS"
  {
    printf '{\n\thttps_port 8443\n'
    [ -z "$ip" ] || printf '\tdefault_sni %s\n' "$ip"      # IP orqali kirganda brauzer server nomini yubormaydi
    printf '}\n'
    while read -r host; do
      [ -n "$host" ] || continue
      printf 'https://%s:8443 {\n' "$host"
      [ "$host" != "$ip" ] || printf '\ttls {\n\t\tissuer acme {\n\t\t\tprofile shortlived\n\t\t}\n\t}\n'
      printf '\treverse_proxy 127.0.0.1:8090 {\n\t\theader_up X-Real-IP {remote_host}\n\t}\n}\n'
    done < "$HOSTS"
  } > /etc/caddy/Caddyfile.new
  if ! caddy validate --config /etc/caddy/Caddyfile.new --adapter caddyfile > /dev/null 2>&1; then
    caddy validate --config /etc/caddy/Caddyfile.new --adapter caddyfile || true
    rm -f /etc/caddy/Caddyfile.new
    echo "Caddy sozlamani qabul qilmadi, hech narsa o'zgarmadi"; return 1
  fi
  chmod 644 /etc/caddy/Caddyfile.new
  mv /etc/caddy/Caddyfile.new /etc/caddy/Caddyfile
  systemctl restart caddy
}

wait_https() {
  echo "Sertifikat kutilmoqda..."
  for _ in $(seq 30); do
    curl -s -o /dev/null --max-time 5 "https://$1:8443/" && return 0
    sleep 3
  done
  return 1
}
