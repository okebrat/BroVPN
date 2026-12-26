"""Baza, sozlamalar, obunalar va 3x-ui bilan moslash. Faqat standart kutubxona."""
import base64, json, os, re, secrets, shutil, sqlite3, subprocess, tempfile, threading, time, uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import xui

VERSION = "0.1.0"
DATA = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parent / "data"))
PUBLIC_URL = os.getenv("PUBLIC_URL", "http://127.0.0.1:8090").rstrip("/")
GB, DAY = 1 << 30, 86400

DEFAULTS = {
    # brend: faqat bazada turadi, shuning uchun yangilanish unga tegmaydi
    "brand": "BroVPN", "color": "#1f4fd1", "logo": "", "support": "", "channel": "",
    "welcome_uz": "Salom! Bu yerda VPN obunasini olishingiz mumkin.",
    "welcome_ru": "Здравствуйте! Здесь можно получить подписку на VPN.",
    "app_android": "v2rayNG, Hiddify", "app_iphone": "Streisand, V2Box",
    "app_windows": "v2rayN, Hiddify", "app_macos": "Hiddify, V2Box",
    # bot
    "bot_token": "", "admins": [], "pay_info": "", "currency": "so'm", "utc_offset": 5,
    "trial_on": True, "trial_days": 1, "trial_gb": 2,
    "remind_on": True, "alert_on": True, "ref_on": False, "ref_days": 5,
    "backup_on": True, "backup_password": "",
    # ichki
    "last_backup": "", "bot_username": "",
}
SECRET = ("bot_token", "backup_password")      # brauzerga hech qachon qaytarilmaydi
INTERNAL = ("last_backup", "bot_username", "logo")

# Yangi versiya bazaga maydon qo'shsa, shu ro'yxat OXIRIGA yangi qadam yoziladi. Eskilari o'zgartirilmaydi.
MIGRATIONS = [
    """
    CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE sessions(key TEXT PRIMARY KEY, until INTEGER NOT NULL);
    CREATE TABLE plans(id INTEGER PRIMARY KEY, name TEXT NOT NULL, days INTEGER NOT NULL, gb INTEGER NOT NULL,
        devices INTEGER NOT NULL, price INTEGER NOT NULL, enabled INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE users(tg_id INTEGER PRIMARY KEY, name TEXT NOT NULL DEFAULT '', username TEXT NOT NULL DEFAULT '',
        lang TEXT NOT NULL DEFAULT 'uz', trial_used INTEGER NOT NULL DEFAULT 0, ref_by INTEGER,
        ref_paid INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL);
    CREATE TABLE clients(id INTEGER PRIMARY KEY, tg_id INTEGER UNIQUE, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
        uuid TEXT NOT NULL, sub TEXT NOT NULL UNIQUE, plan TEXT NOT NULL DEFAULT '', trial INTEGER NOT NULL DEFAULT 0,
        limit_bytes INTEGER NOT NULL DEFAULT 0, devices INTEGER NOT NULL DEFAULT 0, expires INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'active', reminded INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL);
    CREATE TABLE servers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL, token TEXT NOT NULL,
        host TEXT NOT NULL, inbounds TEXT NOT NULL, flow TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE access(client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
        server_id INTEGER NOT NULL REFERENCES servers(id) ON DELETE CASCADE,
        links TEXT NOT NULL DEFAULT '[]', used INTEGER NOT NULL DEFAULT 0, dirty INTEGER NOT NULL DEFAULT 1,
        reset INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(client_id, server_id));
    CREATE TABLE payments(id INTEGER PRIMARY KEY, tg_id INTEGER NOT NULL, plan TEXT NOT NULL, days INTEGER NOT NULL,
        gb INTEGER NOT NULL, devices INTEGER NOT NULL, price INTEGER NOT NULL, file_id TEXT NOT NULL DEFAULT '',
        file_kind TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, created INTEGER NOT NULL, decided INTEGER);
    CREATE TABLE events(id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, text TEXT NOT NULL);
    CREATE TABLE traffic(day TEXT PRIMARY KEY, bytes INTEGER NOT NULL);
    """,
]

lock = threading.RLock()
push_lock = threading.Lock()        # 3x-ui'ga bir vaqtda bitta oqim yozadi
kick = threading.Event()            # moslashni 60 soniya kutmasdan boshlash
health = {}                         # server_id -> oxirgi holati
db = None


def notify_user(tg_id, key, **kw):      # bot.py almashtiradi
    pass


def notify_admins(message, file=None):
    pass


def now():
    return int(time.time())


def open_db():
    global db
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(DATA / "panel.db", check_same_thread=False, isolation_level=None)
    os.chmod(DATA / "panel.db", 0o600)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    done = db.execute("PRAGMA user_version").fetchone()[0]
    if done > len(MIGRATIONS):
        raise SystemExit("Baza panelning yangiroq versiyasidan. Panelni yangilang.")
    for n, script in enumerate(MIGRATIONS[done:], done + 1):
        db.executescript(f"BEGIN;{script};PRAGMA user_version={n};COMMIT;")


@contextmanager
def tx():
    with lock:
        db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            db.execute("ROLLBACK")
            raise
        db.execute("COMMIT")


def rows(sql, *args):
    with lock:
        return [dict(r) for r in db.execute(sql, args)]


def row(sql, *args):
    found = rows(sql, *args)
    return found[0] if found else None


def run(sql, *args):
    with lock:
        return db.execute(sql, args)


def get(key):
    r = row("SELECT value FROM settings WHERE key=?", key)
    return json.loads(r["value"]) if r else DEFAULTS[key]


def put(key, value):
    run("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, json.dumps(value))


def event(message):
    run("INSERT INTO events(ts,text) VALUES(?,?)", now(), message)
    run("DELETE FROM events WHERE id <= (SELECT MAX(id) FROM events) - 1000")


def local(ts=None):
    return datetime.fromtimestamp(now() if ts is None else ts, timezone(timedelta(hours=get("utc_offset"))))


def date(ts):
    return local(ts).strftime("%d.%m.%Y")


def money(n):
    return f"{n:,}".replace(",", " ") + " " + get("currency")


# ---------- kiritilgan ma'lumotni tekshirish ----------

def number(value, low, high, what):
    try:
        n = int(str(value).replace(" ", ""))
    except ValueError:
        raise ValueError(f"{what}: butun son kiriting") from None
    if not low <= n <= high:
        raise ValueError(f"{what}: {low} dan {high} gacha bo'lsin")
    return n


def text(value, size, what, need=False):
    s = str(value or "").strip()
    if need and not s:
        raise ValueError(f"{what}: to'ldirilmagan")
    if len(s) > size:
        raise ValueError(f"{what}: {size} belgidan oshmasin")
    return s


NAMES = {"brand": "Nomi", "support": "Yordam kontakti", "channel": "Kanal", "currency": "Pul birligi", "pay_info": "To'lov ma'lumoti",
         "trial_days": "Sinov kuni", "trial_gb": "Sinov trafigi", "ref_days": "Taklif uchun kun", "utc_offset": "Vaqt mintaqasi"}
RANGE = {"utc_offset": (-12, 14), "trial_days": (1, 30), "trial_gb": (0, 1000), "ref_days": (1, 90)}


def save_settings(body):
    out = {}
    for key, value in body.items():
        if key not in DEFAULTS or key in INTERNAL:
            continue
        if isinstance(DEFAULTS[key], bool):
            out[key] = bool(value)
        elif key == "admins":
            ids = [i for i in re.split(r"[\s,]+", str(value)) if i]
            if not all(re.fullmatch(r"\d{4,15}", i) for i in ids):
                raise ValueError("Admin ID faqat raqam bo'ladi. Botga /id deb yozsangiz, ID'ingizni aytadi")
            out[key] = [int(i) for i in ids]
        elif key in RANGE:
            out[key] = number(value, *RANGE[key], NAMES[key])
        elif key == "color":
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(value)):
                raise ValueError("Rang noto'g'ri")
            out[key] = value.lower()
        elif key in SECRET:
            value = str(value or "").strip()
            if not value:                    # bo'sh kelsa, eskisi qoladi
                continue
            if key == "bot_token" and not re.fullmatch(r"\d{5,15}:[A-Za-z0-9_-]{30,60}", value):
                raise ValueError("Bot tokeni noto'g'ri. Uni @BotFather beradi")
            if key == "backup_password" and not 10 <= len(value) <= 200:
                raise ValueError("Zaxira paroli kamida 10 belgi bo'lsin")
            out[key] = value
        else:
            size = {"brand": 40, "support": 100, "channel": 100, "currency": 10}.get(key, 1000)
            out[key] = text(value, size, NAMES.get(key, key), need=key in ("brand", "currency"))
    with tx():
        for key, value in out.items():
            put(key, value)
    return out


LOGOS = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpeg", b"RIFF": "webp"}


def save_logo(data):
    if not data:
        return put("logo", "")
    raw = base64.b64decode(str(data).split(",")[-1])
    kind = next((k for sign, k in LOGOS.items() if raw.startswith(sign)), None)
    if not kind or (kind == "webp" and raw[8:12] != b"WEBP"):
        raise ValueError("Logotip PNG, JPG yoki WEBP bo'lsin")
    if len(raw) > 500_000:
        raise ValueError("Logotip 500 KB dan oshmasin")
    (DATA / "logo.tmp").write_bytes(raw)
    (DATA / "logo.tmp").replace(DATA / "logo")
    put("logo", f"{kind}:{now()}")


def save_plan(body):
    values = (text(body.get("name"), 40, "Nomi", True), number(body.get("days"), 1, 3650, "Muddat"), number(body.get("gb"), 0, 100000, "Trafik"),
              number(body.get("devices"), 0, 100, "Qurilma"), number(body.get("price"), 0, 10**10, "Narx"), int(bool(body.get("enabled", True))))
    if body.get("id"):
        run("UPDATE plans SET name=?,days=?,gb=?,devices=?,price=?,enabled=? WHERE id=?", *values, body["id"])
    else:
        run("INSERT INTO plans(name,days,gb,devices,price,enabled) VALUES(?,?,?,?,?,?)", *values)


# ---------- obunalar ----------

def client(cid):
    c = row("SELECT c.*, COALESCE((SELECT SUM(used) FROM access WHERE client_id=c.id),0) used FROM clients c WHERE c.id=?", cid)
    if not c:
        raise ValueError("Mijoz topilmadi")
    return c


def client_of(tg_id):
    c = row("SELECT id FROM clients WHERE tg_id=?", tg_id)
    return client(c["id"]) if c else None


def mark(cid, reset=False):
    """Mijozni barcha serverlarda yangilash kerak deb belgilaydi."""
    run("INSERT OR IGNORE INTO access(client_id,server_id) SELECT ?,id FROM servers", cid)
    run("UPDATE access SET dirty=1, reset=MAX(reset,?), used=CASE WHEN ? THEN 0 ELSE used END WHERE client_id=?", int(reset), int(reset), cid)


def grant(plan, tg_id=None, cid=None, name="", trial=False):
    """Obuna ochadi yoki uzaytiradi. tx() ichida chaqiriladi."""
    old = row("SELECT id FROM clients WHERE tg_id=? OR id=?", tg_id, cid)
    start, left = now(), 0
    if old:
        c = client(old["id"])
        cid = c["id"]
        if c["expires"] > now() and not c["trial"]:
            start = c["expires"]
            left = max(0, c["limit_bytes"] - c["used"])     # qolgan trafik yonib ketmaydi
    else:
        tag = secrets.token_hex(5)
        cid = run("INSERT INTO clients(tg_id,name,email,uuid,sub,expires,created) VALUES(?,?,?,?,?,0,?)", tg_id,
                  name or f"mijoz_{tag[:4]}", f"u_{tag}", str(uuid.uuid4()), secrets.token_urlsafe(24), now()).lastrowid
    run("UPDATE clients SET plan=?, trial=?, limit_bytes=?, devices=?, expires=?, status='active', reminded=0 WHERE id=?",
        plan["name"], int(trial), plan["gb"] * GB + left if plan["gb"] else 0, plan["devices"], start + plan["days"] * DAY, cid)
    mark(cid, reset=True)
    return cid


def trial(tg_id):
    """Bepul sinov: har bir Telegram foydalanuvchisiga bir marta."""
    with tx():
        u = row("SELECT * FROM users WHERE tg_id=?", tg_id)
        if not get("trial_on") or not u or u["trial_used"] or row("SELECT 1 FROM clients WHERE tg_id=?", tg_id):
            return None
        run("UPDATE users SET trial_used=1 WHERE tg_id=?", tg_id)
        cid = grant({"name": "Sinov", "days": get("trial_days"), "gb": get("trial_gb"), "devices": 1}, tg_id=tg_id, name=u["name"], trial=True)
        event(f"{u['name']} bepul sinovni boshladi")
    push(cid)
    return cid


def refresh_status(cid):
    """Muddat yoki trafik o'zgargach holatni qayta hisoblaydi (to'xtatilgan mijozga tegmaydi)."""
    c = client(cid)
    if c["status"] == "paused":
        return "paused"
    s = "expired" if c["expires"] <= now() else "limited" if c["limit_bytes"] and c["used"] >= c["limit_bytes"] else "active"
    run("UPDATE clients SET status=? WHERE id=?", s, cid)
    return s


def change(cid, days=0, gb=0, pause=None):
    with tx():
        c = client(cid)
        if days:
            run("UPDATE clients SET expires=?, reminded=0 WHERE id=?", max(now(), c["expires"]) + days * DAY, cid)
        if gb:
            if not c["limit_bytes"]:
                raise ValueError("Bu mijozda trafik cheklanmagan")
            run("UPDATE clients SET limit_bytes=limit_bytes+? WHERE id=?", gb * GB, cid)
        if pause is not None:
            run("UPDATE clients SET status=? WHERE id=?", "paused" if pause else "active", cid)
        refresh_status(cid)
        mark(cid)
    push(cid)


def push(cid=None):
    """Kutilayotgan o'zgarishlarni 3x-ui'ga yozadi. Server o'chiq bo'lsa, belgi qoladi va keyin yana urinadi."""
    bad, there = set(), {}
    with push_lock:
        for a in rows("""SELECT a.client_id, a.server_id FROM access a JOIN servers s ON s.id=a.server_id
                         WHERE a.dirty=1 AND s.enabled=1 AND (? IS NULL OR a.client_id=?) ORDER BY a.server_id""", cid, cid):
            if a["server_id"] in bad:
                continue
            with tx():
                s = row("SELECT * FROM servers WHERE id=?", a["server_id"])
                c = row("SELECT * FROM clients WHERE id=?", a["client_id"])
                st = row("SELECT * FROM access WHERE client_id=? AND server_id=?", a["client_id"], a["server_id"])
                if not (s and c and st):
                    continue
                run("UPDATE access SET dirty=0, reset=0 WHERE client_id=? AND server_id=?", c["id"], s["id"])
            want = {"id": c["uuid"], "email": c["email"], "flow": s["flow"], "enable": c["status"] == "active",
                    "totalGB": c["limit_bytes"], "expiryTime": c["expires"] * 1000, "limitIp": c["devices"],
                    "subId": c["email"], "tgId": 0, "reset": 0, "comment": "BroVPN"}
            try:
                api = xui.XUI(s["url"], s["token"])
                if s["id"] not in there:
                    there[s["id"]] = set(api.clients())
                links = api.put(json.loads(s["inbounds"]), want, c["email"] in there[s["id"]], bool(st["reset"]))
                run("UPDATE access SET links=? WHERE client_id=? AND server_id=?", json.dumps(links), c["id"], s["id"])
            except xui.XError as e:
                bad.add(s["id"])
                run("UPDATE access SET dirty=1, reset=MAX(reset,?) WHERE client_id=? AND server_id=?", st["reset"], c["id"], s["id"])
                print(f"push {c['email']} -> {s['name']}: {e}", flush=True)
    return not bad


def links(c):
    brand, out = get("brand"), []
    for a in rows("""SELECT a.links, s.host, s.name FROM access a JOIN servers s ON s.id=a.server_id
                     WHERE a.client_id=? AND s.enabled=1 ORDER BY s.id""", c["id"]):
        out += [xui.dress(link, a["host"], f"{brand} {a['name']}") for link in json.loads(a["links"])]
    return out


def sub_url(c):
    return f"{PUBLIC_URL}/sub/{c['sub']}"


def subscription(token):
    """Ilova o'qiydigan obuna: (sarlavhalar, matn) yoki None."""
    r = row("SELECT id FROM clients WHERE sub=?", token)
    if not r:
        return None
    c = client(r["id"])
    head = {"profile-title": "base64:" + base64.b64encode(get("brand").encode()).decode(), "profile-update-interval": "6",
            "subscription-userinfo": f"upload=0; download={c['used']}; total={c['limit_bytes']}; expire={c['expires']}"}
    support = get("support")
    if re.fullmatch(r"@\w{4,32}", support, re.A):
        head["support-url"] = "https://t.me/" + support[1:]
    return head, base64.b64encode("\n".join(links(c) if c["status"] == "active" else []).encode()).decode()


# ---------- to'lovlar ----------

def decide(pid, status):
    # ikki marta bosilsa ham faqat birinchisi o'tadi
    if run("UPDATE payments SET status=?, decided=? WHERE id=? AND status='wait'", status, now(), pid).rowcount != 1:
        raise ValueError("Bu to'lov allaqachon ko'rib chiqilgan")
    return row("SELECT p.*, u.name, u.ref_by, u.ref_paid FROM payments p JOIN users u USING(tg_id) WHERE p.id=?", pid)


def pay_ok(pid):
    friend = None
    with tx():
        p = decide(pid, "ok")
        cid = grant({"name": p["plan"], "days": p["days"], "gb": p["gb"], "devices": p["devices"]}, tg_id=p["tg_id"], name=p["name"])
        event(f"{p['name']}: {p['plan']} to'lovi tasdiqlandi, {money(p['price'])}")
        if get("ref_on") and p["ref_by"] and not p["ref_paid"]:
            run("UPDATE users SET ref_paid=1 WHERE tg_id=?", p["tg_id"])
            friend = row("SELECT id, tg_id FROM clients WHERE tg_id=? AND trial=0", p["ref_by"])
    push(cid)
    notify_user(p["tg_id"], "ready")
    if friend:
        change(friend["id"], days=get("ref_days"))
        notify_user(friend["tg_id"], "ref_bonus", days=get("ref_days"))


def pay_no(pid):
    with tx():
        p = decide(pid, "no")
        event(f"{p['name']}: {p['plan']} to'lovi rad etildi")
    notify_user(p["tg_id"], "rejected")


# ---------- serverlar ----------

HOST_RE = re.compile(r"[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?|[0-9a-fA-F:]{3,39}")


def server_fields(body):
    host = str(body.get("host", "")).strip()
    if not HOST_RE.fullmatch(host):
        raise ValueError("Server manzili IP yoki domen bo'lsin")
    return text(body.get("name"), 40, "Server nomi", True), host


def server_add(body):
    name, host = server_fields(body)
    url = xui.clean_url(body.get("url", ""))
    token = str(body.get("token") or "").strip()
    if not re.fullmatch(r"[\x21-\x7e]{10,300}", token):
        raise ValueError("API token noto'g'ri")
    sni = str(body.get("sni") or "").strip().lower()
    if sni and not re.fullmatch(r"([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}", sni):
        raise ValueError("Niqob sayt nomi noto'g'ri. Namuna: www.example.com")
    if row("SELECT 1 FROM servers WHERE url=?", url):
        raise ValueError("Bu 3x-ui allaqachon qo'shilgan")
    api = xui.XUI(url, token)
    api.status()
    ib = api.pick_inbound(number(body.get("inbound") or 0, 0, 10**9, "Inbound raqami"), sni, int(body.get("port") or 443))
    with tx():
        sid = run("INSERT INTO servers(name,url,token,host,inbounds,flow) VALUES(?,?,?,?,?,?)", name, url, token, host,
                  json.dumps([ib["id"]]), "xtls-rprx-vision" if ib.get("tlsFlowCapable") else "").lastrowid
        run("INSERT INTO access(client_id,server_id) SELECT id,? FROM clients", sid)     # eski mijozlar yangi serverni ham oladi
        event(f"{name} serveri qo'shildi")
    kick.set()
    return sid


def server_edit(sid, body):
    name, host = server_fields(body)
    run("UPDATE servers SET name=?, host=?, enabled=? WHERE id=?", name, host, int(bool(body.get("enabled", True))), sid)
    event(f"{name} serveri o'zgartirildi")
    kick.set()


def server_get(sid):
    s = row("SELECT * FROM servers WHERE id=?", sid)
    if not s:
        raise ValueError("Server topilmadi")
    return s, xui.XUI(s["url"], s["token"])


def server_del(sid):
    s, api = server_get(sid)
    note = ""
    with push_lock:
        try:
            there = api.clients()
            for c in rows("SELECT email FROM clients"):
                if c["email"] in there:
                    api.call("clients/del/" + c["email"], {})
        except xui.XError:
            note = "Server javob bermadi: mijozlar o'sha 3x-ui ichida qoldi, ularni qo'lda o'chiring"
        run("DELETE FROM servers WHERE id=?", sid)
    health.pop(sid, None)
    event(f"{s['name']} serveri olib tashlandi")
    return note


def client_del(cid):
    c = client(cid)
    with push_lock:
        for s in rows("SELECT * FROM servers"):
            try:
                xui.XUI(s["url"], s["token"]).drop(c["email"])
            except xui.XError as e:
                raise ValueError(f"{s['name']}: {e}. Mijoz o'chirilmadi, server ishlaganda qayta urining") from None
        run("DELETE FROM clients WHERE id=?", cid)
    event(f"{c['name']} o'chirildi")


# ---------- doimiy moslash ----------

def poll_server(s):
    h = health.setdefault(s["id"], {"up": None, "fails": 0, "alerted": False, "error": "", "cpu": 0, "mem": 0, "online": 0})
    api = xui.XUI(s["url"], s["token"])
    try:
        with push_lock:         # yarim yozilgan holatni o'qimaslik uchun
            st, found, online = api.status(), api.clients(), api.online()
            with tx():
                count(s["id"], found)
        if (st.get("xray") or {}).get("state") != "running":
            raise xui.XError("Xray ishlamayapti")
    except xui.XError as e:
        h.update(fails=h["fails"] + 1, error=str(e))
        if h["fails"] >= 3 or h["up"] is None:
            h["up"] = False
        if h["fails"] >= 3 and not h["alerted"] and get("alert_on"):
            h["alerted"] = True
            notify_admins(f"⚠️ {s['name']} serveri: {e}")
        return
    mem = st.get("mem") or {}
    mine = {r["email"] for r in rows("SELECT email FROM clients")}
    h.update(up=True, fails=0, error="", cpu=round(st.get("cpu") or 0),
             mem=round(100 * mem.get("current", 0) / max(1, mem.get("total", 1))), online=len(mine & set(online)))
    if h["alerted"]:
        h["alerted"] = False
        notify_admins(f"✅ {s['name']} serveri yana ishlayapti")


def count(sid, found):
    """Trafikni hisoblaydi."""
    grown = 0
    for a in rows("SELECT a.*, c.email FROM access a JOIN clients c ON c.id=a.client_id WHERE a.server_id=? AND a.dirty=0", sid):
        rec = found.get(a["email"])
        if rec is None:         # 3x-ui'da qo'lda o'chirilgan: qayta ochamiz
            run("UPDATE access SET dirty=1 WHERE client_id=? AND server_id=?", a["client_id"], sid)
            continue
        t = rec.get("traffic") or {}
        used = (t.get("up") or 0) + (t.get("down") or 0)
        if used != a["used"]:
            grown += used - a["used"] if used > a["used"] else used
            run("UPDATE access SET used=? WHERE client_id=? AND server_id=?", used, a["client_id"], sid)
    if grown:
        run("INSERT INTO traffic VALUES(?,?) ON CONFLICT(day) DO UPDATE SET bytes=bytes+excluded.bytes", local().strftime("%Y-%m-%d"), grown)


def expire():
    """Muddati yoki trafigi tugaganlarni uzadi, tugayotganlarga eslatadi."""
    for r in rows("""SELECT c.id FROM clients c WHERE status='active' AND (expires<? OR
                     (limit_bytes>0 AND (SELECT SUM(used) FROM access WHERE client_id=c.id)>=limit_bytes))""", now() + 3 * DAY):
        with tx():
            state_now = refresh_status(r["id"])
            c = client(r["id"])
            if state_now != "active":
                mark(c["id"])
                event(f"{c['name']}: " + ("muddati tugadi" if state_now == "expired" else "trafigi tugadi"))
            stage = 2 if c["expires"] - now() <= DAY else 1
            remind = state_now == "active" and get("remind_on") and not c["trial"] and stage > c["reminded"]
            if remind:
                run("UPDATE clients SET reminded=? WHERE id=?", stage, c["id"])
        if c["tg_id"] and state_now != "active":
            notify_user(c["tg_id"], state_now)
        elif c["tg_id"] and remind:
            notify_user(c["tg_id"], "remind", date=date(c["expires"]))


def backup():
    """Baza va logotip nusxasi. Parol berilgan bo'lsa shifrlaydi. Oxirgi 7 tasi saqlanadi."""
    folder = DATA / "backups"
    folder.mkdir(mode=0o700, exist_ok=True)
    password = get("backup_password")
    with tempfile.TemporaryDirectory(dir=DATA) as tmp:
        tmp = Path(tmp)
        (tmp / "in").mkdir()
        copy = sqlite3.connect(tmp / "in" / "panel.db")
        with lock:
            db.backup(copy)
        copy.close()
        if (DATA / "logo").exists():
            shutil.copy(DATA / "logo", tmp / "in" / "logo")
        out = Path(shutil.make_archive(str(tmp / "out"), "gztar", tmp / "in"))
        target = folder / f"brovpn-{local():%Y-%m-%d_%H%M%S}.tar.gz{'.enc' if password else ''}"
        if password:
            subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "300000", "-salt", "-in", str(out), "-out", str(tmp / "enc"),
                            "-pass", "env:BP"], check=True, env={**os.environ, "BP": password}, capture_output=True, timeout=120)
            out = tmp / "enc"
        os.chmod(out, 0o600)
        out.replace(target)
    for old in sorted(folder.glob("brovpn-*"))[:-7]:
        old.unlink()
    return target


def sync():
    for s in rows("SELECT * FROM servers WHERE enabled=1"):
        poll_server(s)
    expire()
    push()
    run("DELETE FROM sessions WHERE until<?", now())
    run("UPDATE payments SET status='old' WHERE status='new' AND created<?", now() - DAY)
    today = local()
    if get("backup_on") and today.hour >= 3 and get("last_backup") != today.strftime("%Y-%m-%d"):
        put("last_backup", today.strftime("%Y-%m-%d"))
        f = backup()
        event("Zaxira nusxa saqlandi")
        if f.suffix == ".enc":          # shifrlanmagan nusxa serverdan tashqariga chiqmaydi
            notify_admins(f"Zaxira nusxa, {date(now())}", file=f)


def loop():
    while True:
        kick.clear()
        try:
            sync()
        except Exception as e:      # bitta xato butun moslashni to'xtatmasin
            print(f"sync: {type(e).__name__}: {e}", flush=True)
        kick.wait(60)


# ---------- panel uchun ----------

def state():
    t, today = now(), local()
    month = int(today.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp())
    seen = {r["day"]: r["bytes"] for r in rows("SELECT * FROM traffic")}
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    s = {k: get(k) for k in DEFAULTS}
    return {
        "version": VERSION, "now": t, "public_url": PUBLIC_URL,
        "settings": {**{k: v for k, v in s.items() if k not in SECRET + ("last_backup",)}, **{k + "_set": bool(s[k]) for k in SECRET}},
        "active": row("SELECT COUNT(*) n FROM clients WHERE status='active'")["n"],
        "soon": row("SELECT COUNT(*) n FROM clients WHERE status='active' AND expires<?", t + 3 * DAY)["n"],
        "income": row("SELECT COALESCE(SUM(price),0) n FROM payments WHERE status='ok' AND decided>=?", month)["n"],
        "days": [{"day": d.strftime("%d.%m"), "bytes": seen.get(d.strftime("%Y-%m-%d"), 0)} for d in days],
        "plans": rows("SELECT p.*, (SELECT COUNT(*) FROM clients c WHERE c.plan=p.name AND c.status='active') active FROM plans p ORDER BY price"),
        "clients": [{**c, "sub": sub_url(c)} for c in rows(
            """SELECT c.id, c.tg_id, c.name, c.plan, c.trial, c.limit_bytes, c.devices, c.expires, c.status, c.sub, u.username,
               COALESCE(SUM(a.used),0) used, COALESCE(MAX(a.dirty),0) dirty FROM clients c
               LEFT JOIN access a ON a.client_id=c.id LEFT JOIN users u ON u.tg_id=c.tg_id GROUP BY c.id ORDER BY c.id DESC""")],
        "payments": rows("""SELECT p.id, p.plan, p.price, p.status, p.created, p.file_kind, u.name, u.username FROM payments p
                         JOIN users u USING(tg_id) WHERE p.status IN ('wait','ok','no') ORDER BY p.status='wait' DESC, p.id DESC LIMIT 100"""),
        "servers": [{**r, "health": health.get(r["id"])} for r in rows("""SELECT s.id, s.name, s.url, s.host, s.enabled,
                    (SELECT COUNT(*) FROM access a JOIN clients c ON c.id=a.client_id WHERE server_id=s.id AND c.status='active') clients
                    FROM servers s ORDER BY s.id""")],
        "events": rows("SELECT ts, text FROM events ORDER BY id DESC LIMIT 8"),
    }
