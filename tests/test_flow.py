#!/usr/bin/env python3
"""To'liq yo'l sinovi: soxta Telegram + 3x-ui.  python3 tests/test_flow.py
Haqiqiy 3x-ui bilan:  XUI_URL=http://127.0.0.1:2053/yol XUI_TOKEN=... python3 tests/test_flow.py  (faqat sinov 3x-ui'sida!)"""
import base64, http.client, json, os, subprocess, sys, tempfile, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
TOKEN, PW, ADMIN, USER, FRIEND = "123456789:" + "A" * 35, "sinovparoli123", 1001, 2002, 3003
sent, updates, confirmed, xclients, xstate = [], [], [0], {}, {"down": False}


class Quiet(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def out(self, data, code=200):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code); self.send_header("Content-Length", str(len(body))); self.end_headers()
        try: self.wfile.write(body)
        except OSError: pass


class Telegram(Quiet):
    def do_GET(self): self.out(PNG)

    def do_POST(self):
        raw, method = self.rfile.read(int(self.headers["Content-Length"])), self.path.split("/")[-1]
        if method == "getUpdates":
            off = int(urllib.parse.parse_qs(raw.decode())["offset"][0])
            confirmed[0] = max(confirmed[0], off)       # Telegram tasdiqlangan xabarni qayta bermaydi
            new = [u for u in updates if u["update_id"] >= confirmed[0]]
            if not new: time.sleep(.05)
            return self.out({"ok": True, "result": new})
        q = {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode()).items()} if b"form-data" not in raw[:200] else {"raw": raw}
        sent.append((method, q))
        self.out({"ok": True, "result": {"getMe": {"username": "sinov_bot"}, "getFile": {"file_path": "p/1.png"}}.get(method, {})})


class FakeXUI(Quiet):
    def do_GET(self): self.go({})
    def do_POST(self): self.go(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

    def go(self, b):
        p, ok, obj = self.path.split("/panel/api/")[1], True, None
        name = p.split("/")[-1]
        if xstate["down"]: return self.out({}, 502)
        if self.headers["Authorization"] != "Bearer sinov-token-123": return self.out({}, 401)
        if p == "server/status": obj = {"cpu": 5.2, "mem": {"current": 1, "total": 4}, "xray": {"state": "running"}}
        elif p == "inbounds/options": obj = [{"id": 1, "protocol": "vless", "enable": True, "security": "reality", "tlsFlowCapable": True}]
        elif p == "clients/list": obj = list(xclients.values())
        elif p == "clients/onlines": obj = list(xclients)[:1]
        elif p == "clients/add": xclients[b["client"]["email"]] = {**b["client"], "traffic": {"up": 0, "down": 0}}
        elif name not in xclients: ok = False
        elif "resetTraffic" in p: xclients[name]["traffic"] = {"up": 0, "down": 0}
        elif "update" in p: xclients[name].update(b)
        elif "/del/" in p: del xclients[name]
        elif "links" in p: obj = [f"vless://{xclients[name]['id']}@localhost:443?security=reality&sni=x.uz#main"]
        self.out({"success": ok, "msg": "" if ok else "not found", "obj": obj})


def serve(cls):
    s = ThreadingHTTPServer(("127.0.0.1", 0), cls); s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{s.server_port}"


REAL = "XUI_URL" in os.environ
XURL, XTOKEN = (os.environ["XUI_URL"], os.environ["XUI_TOKEN"]) if REAL else (serve(FakeXUI) + "/yol", "sinov-token-123")
work = tempfile.TemporaryDirectory()
ENV = {**os.environ, "DATA_DIR": work.name, "PANEL_PASSWORD": PW, "PANEL_PORT": "18090", "PUBLIC_URL": "https://vpn.test.uz:8443", "TELEGRAM_API": serve(Telegram)}
cookie, checks = "", 0


def start():
    p = subprocess.Popen([sys.executable, "-B", str(ROOT / "app.py")], env=ENV)
    wait(lambda: req("GET", "/")[0] == 200, "panel yonishi")
    return p


def req(method, path, body=None, head=None):
    try:
        c = http.client.HTTPConnection("127.0.0.1", 18090, timeout=40)
        c.request(method, path, None if body is None else json.dumps(body), {"X-Panel": "1", "Cookie": cookie, **(head or {})})
        r = c.getresponse()
        return r.status, r.read(), r.headers
    except OSError:
        return 0, b"", {}


def do(op, fail=False, **b):
    code, raw, _ = req("POST", "/api/do", {"op": op, **b})
    check((code == 200) != fail, f"{op}{' rad etilishi' if fail else ''}: {code} {raw.decode()[:200]}")
    return json.loads(raw)


def check(ok, what):
    global checks
    if not ok: raise SystemExit(f"XATO: {what}")
    checks += 1


def wait(fn, what, sec=15):
    end = time.time() + sec
    while time.time() < end:
        if fn(): return check(True, what)
        time.sleep(.1)
    check(False, what)


def state(): return json.loads(req("GET", "/api/state")[1])
def client(tg): return next((c for c in state()["clients"] if c["tg_id"] == tg), None)
def texts(chat): return [q.get("text", "") for m, q in sent if q.get("chat_id") == str(chat)]


def says(tg, text=None, **extra):
    who = {"id": tg, "first_name": "<b>Ali</b>" if tg == USER else f"U{tg}", "username": f"u{tg}", "language_code": "ru" if tg == FRIEND else "uz"}
    updates.append({"update_id": len(updates) + 1, "message": {"chat": {"id": tg, "type": "private"}, "from": who, **({"text": text} if text else {}), **extra}})


def press(tg, data):
    updates.append({"update_id": len(updates) + 1, "callback_query": {"id": "1", "from": {"id": tg}, "data": data, "message": {"chat": {"id": tg}, "message_id": 5}}})


def buy(tg, plan):
    n = len(texts(tg)); press(tg, f"plan:{plan}")
    wait(lambda: len(texts(tg)) > n and "8600" in texts(tg)[-1], "to'lov ma'lumoti")
    says(tg, photo=[{"file_id": "kichik"}, {"file_id": "katta"}])
    wait(lambda: any(p["status"] == "wait" for p in state()["payments"]), "chek qabul qilinishi")
    return next(p["id"] for p in state()["payments"] if p["status"] == "wait")


def remote(c):
    """3x-ui ichidagi yozuv"""
    sys.path.insert(0, str(ROOT)); sys.dont_write_bytecode = True
    import sqlite3, xui
    email = sqlite3.connect(Path(work.name) / "panel.db").execute("SELECT email FROM clients WHERE id=?", (c["id"],)).fetchone()[0]
    return xui.XUI(XURL, XTOKEN).clients().get(email)


proc = start()
try:
    # himoya
    check(req("GET", "/api/state")[0] == 401, "kirmasdan holat yopiq")
    check(req("POST", "/api/do", {"op": "backup"})[0] == 401, "kirmasdan amal yopiq")
    check(req("POST", "/api/login", {"user": "admin", "password": PW}, {"X-Panel": "0"})[0] == 403, "CSRF")
    check(req("POST", "/api/login", {"user": "admin", "password": "xato"})[0] == 401, "xato parol")
    code, _, head = req("POST", "/api/login", {"user": "admin", "password": PW})
    check(code == 200 and "HttpOnly" in head["Set-Cookie"], "kirish")
    cookie = head["Set-Cookie"].split(";")[0]
    for bad in ("/../core.py", "/core.py", "/sub/x", "/data/panel.db"): check(req("GET", bad)[0] == 404, bad)

    # sozlash
    do("server_add", True, name="A", host="203.0.113.1", url="http://203.0.113.9:2053/x", token="t" * 20)
    do("server_add", True, name="A", host="203.0.113.1", url=XURL, token="xato-token-xato")
    do("server_add", name="Finlandiya", host="203.0.113.1", url=XURL, token=XTOKEN)
    do("settings", True, bot_token="xato")
    do("settings", bot_token=TOKEN, admins=str(ADMIN), pay_info="8600 0000 0000 0000 <Ali>", backup_password="zaxira-parol-1", ref_on=True)
    do("plan_save", name="1 oy", days=30, gb=100, devices=2, price="30 000")
    s = state()
    check(TOKEN not in json.dumps(s) and XTOKEN not in json.dumps(s) and "zaxira-parol-1" not in json.dumps(s), "sirlar brauzerga chiqmaydi")
    check(s["settings"]["bot_username"] == "sinov_bot", "bot ulandi")
    plan = s["plans"][0]["id"]

    # sinov: bir marta
    says(USER, "/start"); wait(lambda: any("Salom" in t for t in texts(USER)), "salomlashish")
    says(FRIEND, f"/start ref_{USER}"); wait(lambda: any("Здравствуйте" in t for t in texts(FRIEND)), "ruscha salomlashish")
    press(USER, "trial"); wait(lambda: any("sinov ochildi" in t for t in texts(USER)), "bepul sinov")
    c = client(USER)
    check(c["status"] == "active" and c["limit_bytes"] == 2 << 30, "sinov shartlari")
    r = remote(c); check(r and r["enable"] and r["totalGB"] == 2 << 30 and r["expiryTime"] == c["expires"] * 1000, "sinov 3x-ui'da")
    press(USER, "trial"); wait(lambda: any("bir marta" in t for t in texts(USER)), "ikkinchi sinov rad etiladi")

    # sotib olish
    pid = buy(USER, plan)
    check(any(m == "sendPhoto" and q["chat_id"] == str(ADMIN) and q["photo"] == "katta" and "&lt;b&gt;Ali" in q["caption"] for m, q in sent), "chek adminga, ism xavfsiz")
    check(req("GET", f"/api/receipt/{pid}")[1] == PNG, "chek panelda")
    press(USER, f"ok:{pid}"); time.sleep(.5)
    check(state()["payments"][0]["status"] == "wait", "mijoz o'zini tasdiqlay olmaydi")
    press(ADMIN, f"ok:{pid}"); press(ADMIN, f"ok:{pid}")
    wait(lambda: any("tasdiqlandi" in t for t in texts(USER)), "tasdiq xabari"); time.sleep(.5)
    c = client(USER)
    check(29.9 < (c["expires"] - s["now"]) / 86400 < 30.1, "ikki marta bosish bir marta hisoblanadi")
    do("pay_ok", True, id=pid)
    r = remote(c); check(r["totalGB"] == 100 << 30 and r["limitIp"] == 2, "tarif 3x-ui'da")

    # obuna havolasi va brend
    path = urllib.parse.urlsplit(c["sub"]).path
    code, body, head = req("GET", path)
    link = base64.b64decode(body).decode()
    check(link.startswith("vless://") and "@203.0.113.1:" in link and link.endswith("#BroVPN%20Finlandiya"), f"havola: {link}")
    check(f"expire={c['expires']}" in head["subscription-userinfo"], "obuna ma'lumoti")
    do("settings", brand='Tez "VPN"', color="#0a7d55"); do("logo", data="data:image/png;base64," + base64.b64encode(PNG).decode())
    do("logo", True, data="data:image/png;base64," + base64.b64encode(b"<svg onload=1>").decode())
    do("server_edit", id=state()["servers"][0]["id"], name="Germaniya", host="203.0.113.77", enabled=True)
    link = base64.b64decode(req("GET", path)[1]).decode()
    check("@203.0.113.77:" in link and link.endswith("Tez%20%22VPN%22%20Germaniya"), "yangi IP va brend eski havolada")
    check(any(m == "setMyName" and "Tez" in q["name"] for m, q in sent), "bot nomi almashadi")

    # panel qayta yonganda (yangilanish) brend va mijozlar qoladi
    proc.terminate(); proc.wait(); proc = start()
    s = state()
    check(s["settings"]["brand"] == 'Tez "VPN"' and s["settings"]["color"] == "#0a7d55" and req("GET", "/logo")[1] == PNG, "brend saqlanadi")
    check('Tez &quot;VPN&quot;' in req("GET", "/")[1].decode(), "brend sahifada")
    check(base64.b64decode(req("GET", path)[1]).decode() == link, "obuna saqlanadi")

    # taklif bonusi
    pid = buy(FRIEND, plan); before = client(USER)["expires"]; do("pay_ok", id=pid)
    check(client(USER)["expires"] - before == 5 * 86400, "taklif uchun 5 kun")
    pid = buy(FRIEND, plan); do("pay_ok", id=pid)
    f = client(FRIEND)
    check(client(USER)["expires"] - before == 5 * 86400, "bonus bir marta")
    check(f["limit_bytes"] == 200 << 30 and f["expires"] - s["now"] > 59 * 86400, "uzaytirganda qolgani qo'shiladi")
    pid = buy(FRIEND, plan); do("pay_no", id=pid); check(client(FRIEND)["expires"] == f["expires"], "rad etilganda obuna o'zgarmaydi")

    # to'xtatish, davom ettirish
    do("client_pause", id=c["id"]); check(not remote(c)["enable"] and req("GET", path)[1] == b"", "to'xtatilganda uziladi")
    do("client_resume", id=c["id"]); check(remote(c)["enable"] and req("GET", path)[1], "davom etadi")
    do("client_days", True, id=c["id"], n=-5)

    if not REAL:
        # trafik tugashi, server o'chib qolishi
        import sqlite3
        kick = lambda: do("server_edit", id=state()["servers"][0]["id"], name="Germaniya", host="203.0.113.77", enabled=True)
        remote_email = remote(c)["email"]
        xclients[remote_email]["traffic"] = {"up": 1 << 30, "down": 100 << 30}; kick()
        wait(lambda: client(USER)["status"] == "limited" and not xclients[remote_email]["enable"], "trafik tugaganda uziladi")
        wait(lambda: any("Trafigingiz tugadi" in t for t in texts(USER)), "trafik xabari")
        check(state()["days"][6]["bytes"] == 101 << 30, "kunlik trafik")
        do("client_gb", id=c["id"], n=50); check(client(USER)["status"] == "active" and xclients[remote_email]["enable"], "trafik qo'shilsa ulanadi")
        xstate["down"] = True
        do("client_add", name="Qo'lda", plan=plan); do("client_del", True, id=c["id"])
        check(client(None)["dirty"] == 1, "server o'chiqligida navbatda turadi")
        xstate["down"] = False; kick()
        wait(lambda: client(None)["dirty"] == 0 and len(xclients) == 3, "server yonganda yoziladi")
        proc.terminate(); proc.wait()
        with sqlite3.connect(Path(work.name) / "panel.db") as d: d.execute("UPDATE clients SET expires=? WHERE tg_id=?", (int(time.time()) - 5, USER))
        proc = start()
        wait(lambda: client(USER)["status"] == "expired" and not xclients[remote_email]["enable"], "muddat tugaganda uziladi")
        wait(lambda: any("muddati tugadi" in t for t in texts(USER)), "muddat xabari")

    # zaxira: shifrlangan, ochiladi
    do("backup")
    enc = sorted((Path(work.name) / "backups").glob("*.enc"))[-1]
    raw = subprocess.run(["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "300000", "-in", str(enc), "-pass", "pass:zaxira-parol-1"], capture_output=True, check=True).stdout
    check(raw[:2] == b"\x1f\x8b" and TOKEN.encode() not in enc.read_bytes(), "zaxira shifrlangan")
    check(any(m == "sendDocument" for m, _ in sent), "zaxira adminga yuborildi")

    for x in state()["clients"]: do("client_del", id=x["id"])
    check(req("GET", path)[0] == 404, "o'chirilgan mijoz havolasi yopiladi")
    if not REAL: check(not xclients, "3x-ui tozalandi")
    do("server_del", id=state()["servers"][0]["id"])
    for _ in range(5): req("POST", "/api/login", {"user": "admin", "password": "xato"})
    check(req("POST", "/api/login", {"user": "admin", "password": PW})[0] == 429, "parol terishdan himoya")
    print(f"Hammasi joyida: {checks} tekshiruv ({'haqiqiy' if REAL else 'soxta'} 3x-ui)")
finally:
    proc.terminate(); proc.wait()
