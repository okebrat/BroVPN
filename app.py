#!/usr/bin/env python3
"""BroVPN: VPN obuna paneli. 127.0.0.1 da tinglaydi, tashqariga Caddy HTTPS bilan chiqaradi. Faqat standart kutubxona."""
import base64, hashlib, hmac, html, json, os, re, secrets, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import bot, core, xui

BASE = Path(__file__).resolve().parent
USER = "admin"
PASSWORD = os.getenv("PANEL_PASSWORD", "")
PORT = int(os.getenv("PANEL_PORT", "8090"))
fails = {}          # ip -> (urinishlar, blok tugash vaqti)
CSP = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"


def token_key(token):       # bazada faqat xesh turadi; parol o'zgarsa, sessiyalar bekor bo'ladi
    return hmac.new(PASSWORD.encode(), token.encode(), hashlib.sha256).hexdigest()


def need_id(body):
    return core.number(body.get("id"), 1, 10**12, "ID")


def do_client_add(b):
    p = core.row("SELECT * FROM plans WHERE id=?", b.get("plan"))
    if not p:
        raise ValueError("Tarifni tanlang")
    with core.tx():
        cid = core.grant(p, name=core.text(b.get("name"), 60, "Ism", True))
        core.event(f"{b['name']} qo'lda qo'shildi")
    core.push(cid)


def do_client_renew(b):
    p = core.row("SELECT * FROM plans WHERE id=?", b.get("plan"))
    if not p:
        raise ValueError("Tarifni tanlang")
    core.client(need_id(b))
    with core.tx():
        core.grant(p, cid=need_id(b))
    core.push(need_id(b))


def do_client_send(b):
    c = core.client(need_id(b))
    if not c["tg_id"]:
        raise ValueError("Bu mijoz botda emas. Havolani nusxalab, o'zingiz yuboring")
    bot.card(c["tg_id"], bot.lang_of(c["tg_id"]))


def do_settings(b):
    username = bot.connect(b["bot_token"].strip()) if b.get("bot_token") else None
    before = core.get("brand"), core.get("welcome_uz"), core.get("bot_token")
    core.save_settings(b)
    if username:
        core.put("bot_username", username)
    if core.get("bot_token") and (core.get("brand"), core.get("welcome_uz"), core.get("bot_token")) != before:
        try:
            bot.rebrand()
        except bot.TgError as e:        # Telegram nomni tez-tez almashtirishni cheklaydi
            return f"Saqlandi, lekin botning nomi hali almashmadi. {e}"


def do_test(b):
    if not core.get("admins"):
        raise ValueError("Avval admin ID kiriting. Botga /id deb yozsangiz, u aytadi")
    for a in core.get("admins"):
        bot.send(a, "✅ Panel bilan aloqa bor")


def do_backup(b):
    f = core.backup()
    if f.suffix != ".enc":
        return "Nusxa serverda saqlandi. Botga yuborish uchun zaxira parolini kiriting"
    if not core.get("admins"):
        return "Shifrlangan nusxa serverda saqlandi. Botga yuborish uchun admin ID kiriting"
    core.notify_admins(f"Zaxira nusxa, {core.date(core.now())}", file=f)
    return "Shifrlangan nusxa saqlandi va adminlarga yuborildi"


OPS = {
    "client_add": do_client_add, "client_renew": do_client_renew, "client_send": do_client_send,
    "client_days": lambda b: core.change(need_id(b), days=core.number(b.get("n"), 1, 3650, "Kun")),
    "client_gb": lambda b: core.change(need_id(b), gb=core.number(b.get("n"), 1, 100000, "GB")),
    "client_pause": lambda b: core.change(need_id(b), pause=True), "client_resume": lambda b: core.change(need_id(b), pause=False),
    "client_del": lambda b: core.client_del(need_id(b)),
    "plan_save": core.save_plan, "plan_del": lambda b: core.run("DELETE FROM plans WHERE id=?", need_id(b)) and None,
    "pay_ok": lambda b: core.pay_ok(need_id(b)), "pay_no": lambda b: core.pay_no(need_id(b)),
    "server_add": lambda b: core.server_add(b) and None, "server_edit": lambda b: core.server_edit(need_id(b), b),
    "server_del": lambda b: core.server_del(need_id(b)), "server_restart": lambda b: core.server_get(need_id(b))[1].restart(),
    "settings": do_settings, "logo": lambda b: core.save_logo(b.get("data")), "test": do_test, "backup": do_backup,
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "web", ""
    timeout = 30

    def log_message(self, *a):          # obuna havolalari jurnalga tushmasin
        pass

    def send(self, code, data, ctype="application/json; charset=utf-8", headers=None):
        body = data if isinstance(data, bytes) else (data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)).encode()
        self.send_response(code)
        for k, v in {"Content-Type": ctype, "Content-Length": str(len(body)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                     "Referrer-Policy": "no-referrer", "Content-Security-Policy": CSP, **(headers or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def session(self):
        m = re.search(r"(?:^|;\s*)brovpn=([\w-]{20,80})(?:;|$)", self.headers.get("Cookie", ""))
        return m[1] if m else ""

    def authed(self):
        token = self.session()
        return bool(token and core.row("SELECT 1 FROM sessions WHERE key=? AND until>?", token_key(token), core.now()))

    def cookie(self, value, age):
        secure = "; Secure" if self.headers.get("X-Real-IP") else ""        # Caddy orqali = HTTPS
        return {"Set-Cookie": f"brovpn={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}{secure}"}

    def login(self, body):
        ip = self.headers.get("X-Real-IP") or self.client_address[0]        # Caddy bu headerni o'zi yozadi
        count, until = fails.get(ip, (0, 0))
        if until > time.monotonic():
            return self.send(429, {"error": "Urinishlar ko'payib ketdi. 15 daqiqadan keyin urinib ko'ring"})
        good = hmac.compare_digest(str(body.get("user", "")).encode(), USER.encode())
        good &= hmac.compare_digest(str(body.get("password", "")).encode(), PASSWORD.encode())
        if not good:
            if len(fails) > 10000:
                fails.clear()
            fails[ip] = (0, time.monotonic() + 900) if count >= 4 else (count + 1, 0)
            if count >= 4:
                threading.Thread(target=core.notify_admins, args=(f"Panelga {ip} dan 5 marta xato kirish, 15 daqiqaga bloklandi",), daemon=True).start()
            time.sleep(1)
            return self.send(401, {"error": "Login yoki parol noto'g'ri"})
        fails.pop(ip, None)
        token = secrets.token_urlsafe(32)
        core.run("INSERT INTO sessions VALUES(?,?)", token_key(token), core.now() + 30 * core.DAY)
        self.send(200, {"ok": True}, headers=self.cookie(token, 30 * core.DAY))

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/sub/"):
            found = core.subscription(path[5:]) if re.fullmatch(r"/sub/[\w-]{20,60}", path) else None
            return self.send(200, found[1], "text/plain; charset=utf-8", found[0]) if found else self.send(404, "", "text/plain")
        if path == "/":
            page = (BASE / ("index.html" if self.authed() else "login.html")).read_text()
            # brend sahifaga serverda yoziladi: yuklanayotganda eski nom ko'rinib qolmaydi
            for k, v in {"%BRAND%": html.escape(core.get("brand")), "%COLOR%": core.get("color")}.items():
                page = page.replace(k, v)
            return self.send(200, page, "text/html; charset=utf-8")
        if path in ("/panel.js", "/login.js", "/style.css"):
            return self.send(200, (BASE / path[1:]).read_bytes(), "text/css" if path.endswith("css") else "text/javascript", {"Cache-Control": "no-cache"})
        if path == "/logo":
            kind = core.get("logo").split(":")[0]
            return self.send(200, (core.DATA / "logo").read_bytes(), "image/" + kind) if kind else self.send(404, "", "text/plain")
        if not self.authed():
            return self.send(401, {"error": "Kirish talab qilinadi"})
        if path == "/api/state":
            return self.send(200, core.state())
        m = re.fullmatch(r"/api/receipt/(\d{1,12})", path)
        p = m and core.row("SELECT * FROM payments WHERE id=? AND file_id<>''", int(m[1]))
        if not p:
            return self.send(404, {"error": "Topilmadi"})
        try:
            data = bot.download(p["file_id"])
        except bot.TgError as e:
            return self.send(502, {"error": str(e)})
        kind = next((k for sign, k in {**core.LOGOS, b"%PDF-": "pdf"}.items() if data.startswith(sign)), None)
        if kind in ("png", "jpeg", "webp"):
            return self.send(200, data, "image/" + kind)
        self.send(200, data, "application/octet-stream", {"Content-Disposition": f'attachment; filename="chek-{p["id"]}.{kind or "bin"}"'})

    def do_POST(self):
        if self.headers.get("X-Panel") != "1":          # CSRF himoyasi
            self.close_connection = True
            return self.send(403, {"error": "Ruxsat yo'q"})
        if self.path != "/api/login" and not self.authed():
            self.close_connection = True
            return self.send(401, {"error": "Kirish talab qilinadi"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= (1_000_000 if self.path == "/api/do" else 4096):
                self.close_connection = True
                raise ValueError("So'rov noto'g'ri")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("So'rov noto'g'ri")
            if self.path == "/api/login":
                return self.login(body)
            if self.path == "/api/logout":
                core.run("DELETE FROM sessions WHERE key=?", token_key(self.session()))
                return self.send(200, {"ok": True}, headers=self.cookie("", 0))
            op = OPS.get(body.get("op")) if self.path == "/api/do" else None
            if not op:
                return self.send(404, {"error": "Topilmadi"})
            self.send(200, {"ok": True, "note": op(body)})
        except (ValueError, xui.XError, bot.TgError) as e:
            self.send(400, {"error": str(e)})
        except Exception as e:
            print(f"{self.path}: {type(e).__name__}: {e}", flush=True)
            self.send(500, {"error": "Kutilmagan xato. Jurnal: journalctl -u brovpn -n 30"})


def main():
    core.open_db()
    if sys.argv[1:2] == ["add-server"]:         # install.sh: shu serverdagi 3x-ui; token muhit orqali keladi
        core.server_add({"name": sys.argv[2], "host": sys.argv[3], "sni": sys.argv[4], "url": os.environ["XUI_URL"], "token": os.environ["XUI_TOKEN"]})
        return print("Server qo'shildi")
    if len(PASSWORD) < 12:
        raise SystemExit("PANEL_PASSWORD kamida 12 belgi bo'lsin (/etc/brovpn.env)")
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    server.daemon_threads = True
    threading.Thread(target=core.loop, daemon=True).start()
    threading.Thread(target=bot.loop, daemon=True).start()
    print(f"BroVPN {core.VERSION}: http://127.0.0.1:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
