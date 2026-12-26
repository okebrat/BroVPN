"""3x-ui (3.13+) REST API bilan ishlash. Faqat standart kutubxona."""
import json, re, secrets, urllib.error, urllib.parse, urllib.request


class XError(RuntimeError):
    """3x-ui javob bermadi yoki so'rovni rad etdi."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):      # token begona manzilga ketib qolmasin
        return None


opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)


def clean_url(url):
    """Panel manzilini tekshiradi. Shifrlanmagan http faqat shu serverning o'zida mumkin."""
    url = re.sub(r"/panel(/api.*)?$", "", str(url).strip().rstrip("/"))
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.query or u.fragment:
        raise ValueError("3x-ui manzili noto'g'ri. Namuna: https://server.uz:2053/yashirin-yol")
    if u.scheme == "http" and u.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Boshqa serverdagi 3x-ui faqat https orqali ulanadi, aks holda token ochiq ketadi")
    return url


class XUI:
    def __init__(self, url, token, timeout=15):
        self.base, self.token, self.timeout = url.rstrip("/") + "/panel/api/", token, timeout

    def call(self, path, body=None):
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        try:
            with opener.open(req, timeout=self.timeout) as r:
                data = json.loads(r.read(64 << 20))
        except urllib.error.HTTPError as e:
            raise XError({401: "3x-ui tokenni qabul qilmadi", 404: "3x-ui topilmadi: manzil yoki yashirin yo'l noto'g'ri"}
                         .get(e.code, f"3x-ui xatosi: HTTP {e.code}")) from None
        except (OSError, ValueError) as e:
            raise XError(f"3x-ui bilan aloqa yo'q: {getattr(e, 'reason', e)}") from None
        if not isinstance(data, dict) or not data.get("success"):
            raise XError(str(data.get("msg") if isinstance(data, dict) else data).strip()[:300])
        return data.get("obj")

    def status(self):
        return self.call("server/status")

    def restart(self):
        self.call("server/restartXrayService", {})

    def clients(self):
        """email -> yozuv"""
        return {c["email"]: c for c in self.call("clients/list") or []}

    def online(self):
        return self.call("clients/onlines", {}) or []

    def inbounds(self):
        return self.call("inbounds/options") or []

    def pick_inbound(self, wanted=0, sni="", port=443):
        """Ko'rsatilgan yoki birinchi mos VLESS inbound; yo'q bo'lsa Reality ochadi."""
        found = [i for i in self.inbounds() if i["protocol"] == "vless"]
        if wanted:
            for i in found:
                if i["id"] == wanted:
                    return i
            raise XError(f"3x-ui'da {wanted}-raqamli VLESS inbound yo'q")
        for i in found:
            if i["enable"] and i["security"] == "reality":
                return i
        if not sni:
            raise XError("Reality inbound topilmadi. Niqob sayt nomini kiriting, uni panel o'zi ochadi")
        made = self.call("inbounds/add", reality(port, sni, self.call("server/getNewX25519Cert")))
        return next(i for i in self.inbounds() if i["id"] == made["id"])

    def put(self, inbounds, client, there, reset=False):
        """Mijozni kerakli holatga keltiradi (bor bo'lsa yangilaydi) va havolalarini qaytaradi."""
        name = urllib.parse.quote(client["email"], safe="")
        if there:
            if reset:
                self.call(f"clients/resetTraffic/{name}", {})
            self.call(f"clients/update/{name}", client)
        else:
            self.call("clients/add", {"client": client, "inboundIds": inbounds})
        links = self.call(f"clients/links/{name}") or []
        if not links:
            raise XError("3x-ui havola bermadi, inbound yoqilganini tekshiring")
        return links

    def drop(self, email):
        if email in self.clients():
            self.call("clients/del/" + urllib.parse.quote(email, safe=""), {})


def reality(port, sni, keys):
    return {
        "remark": "vpn", "enable": True, "listen": "", "port": port, "protocol": "vless", "expiryTime": 0, "total": 0,
        "settings": json.dumps({"clients": [], "decryption": "none", "encryption": "none"}),
        "streamSettings": json.dumps({
            "network": "tcp", "security": "reality",
            "realitySettings": {
                "show": False, "xver": 0, "target": f"{sni}:443", "serverNames": [sni],
                "privateKey": keys["privateKey"], "shortIds": [secrets.token_hex(4)],
                "settings": {"publicKey": keys["publicKey"], "fingerprint": "chrome", "serverName": "", "spiderX": "/"}},
            "tcpSettings": {"acceptProxyProtocol": False, "header": {"type": "none"}}}),
        "sniffing": json.dumps({"enabled": True, "destOverride": ["http", "tls", "quic"]})}


def dress(link, host, title):
    """Havoladagi manzil va nomni almashtiradi: server IP'si yoki brend o'zgarsa, havola ham o'zgaradi."""
    u = urllib.parse.urlsplit(link)
    user = u.netloc.rsplit("@", 1)[0]
    addr = f"[{host}]" if ":" in host else host
    return urllib.parse.urlunsplit((u.scheme, f"{user}@{addr}:{u.port}", u.path, u.query, urllib.parse.quote(title)))
