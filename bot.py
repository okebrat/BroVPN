"""Telegram bot: tarif, chek, obuna. Faqat standart kutubxona (long polling, port kerak emas)."""
import html, json, os, secrets, shutil, subprocess, time, urllib.error, urllib.parse, urllib.request

import core

API = os.getenv("TELEGRAM_API", "https://api.telegram.org")     # sinovda almashtiriladi

T = {
    "uz": {
        "buy": "🛒 Sotib olish", "my": "🔑 Obunam", "how": "📱 Qanday ulash", "help": "💬 Yordam", "friend": "🎁 Do'st taklif qilish", "lang": "🌐 Русский",
        "plans": "Tarifni tanlang:", "no_plans": "Hozircha tarif yo'q. Keyinroq kiring.", "trial": "Bepul sinov, {days} kun",
        "days": "{n} kun", "gb": "{n} GB", "nolimit": "cheksiz trafik", "dev": "{n} ta qurilma",
        "pay": "<b>{plan}</b>\nNarxi: <b>{price}</b>\n\n{info}\n\nTo'lagach, chek rasmini shu yerga yuboring.",
        "no_info": "To'lov ma'lumoti hali kiritilmagan. Yordamga yozing.",
        "got": "Chek qabul qilindi. Tekshirgach, obunangizni shu yerga yuboramiz.", "wait": "Oldingi chekingiz tekshirilmoqda, biroz kuting.",
        "first": "Avval tarifni tanlang.", "ready": "✅ <b>To'lov tasdiqlandi.</b>", "trial_ok": "✅ <b>Bepul sinov ochildi.</b>",
        "trial_no": "Bepul sinov bir marta beriladi. Tarifni tanlang.", "rejected": "To'lov tasdiqlanmadi. Savolingiz bo'lsa, yordamga yozing.",
        "card": "<b>{brand}</b>: {status}\nMuddati: {date} gacha\nTrafik: {used} / {limit}\n\nObuna havolangiz (bosib nusxalang):\n<code>{url}</code>",
        "late": "\n\nServer hozir band, ulanish bir necha daqiqada tayyor bo'ladi.",
        "active": "faol", "expired": "muddati tugagan", "limited": "trafigi tugagan", "paused": "to'xtatilgan", "none": "Sizda obuna yo'q.",
        "qr": "QR kod", "device": "Qurilmangizni tanlang:",
        "steps": "<b>{device}</b>\n\n1. Ilovani o'rnating: {apps}\n2. «Obunam» bo'limidan havolani nusxalang.\n3. Ilovada + ni bosib, buferdan qo'shing va ulaning.\n4. Ulanmay qolsa, ilovada obunani yangilang.",
        "contact": "Yordam: {support}", "no_contact": "Savolingizni keyinroq bering, kontakt hali kiritilmagan.", "channel": "\nKanal: {channel}",
        "ref": "Do'stingiz shu havola orqali kirib obuna sotib olsa, sizga {days} kun qo'shiladi:\n{url}", "ref_bonus": "🎁 Do'stingiz obuna oldi, sizga {days} kun qo'shildi.",
        "remind": "⏳ Obunangiz {date} da tugaydi. Uzaytirish uchun «Sotib olish»ni bosing.",
        "expired_msg": "Obunangiz muddati tugadi. Uzaytirish uchun «Sotib olish»ni bosing.",
        "limited_msg": "Trafigingiz tugadi. Davom etish uchun «Sotib olish»ni bosing.",
    },
    "ru": {
        "buy": "🛒 Купить", "my": "🔑 Моя подписка", "how": "📱 Как подключить", "help": "💬 Помощь", "friend": "🎁 Пригласить друга", "lang": "🌐 O'zbekcha",
        "plans": "Выберите тариф:", "no_plans": "Тарифов пока нет. Зайдите позже.", "trial": "Бесплатная проба, дней: {days}",
        "days": "дней: {n}", "gb": "{n} ГБ", "nolimit": "безлимитный трафик", "dev": "устройств: {n}",
        "pay": "<b>{plan}</b>\nЦена: <b>{price}</b>\n\n{info}\n\nПосле оплаты отправьте сюда фото чека.",
        "no_info": "Реквизиты ещё не указаны. Напишите в поддержку.",
        "got": "Чек получен. После проверки пришлём подписку сюда.", "wait": "Предыдущий чек ещё проверяется, подождите немного.",
        "first": "Сначала выберите тариф.", "ready": "✅ <b>Оплата подтверждена.</b>", "trial_ok": "✅ <b>Бесплатная проба открыта.</b>",
        "trial_no": "Бесплатная проба даётся один раз. Выберите тариф.", "rejected": "Оплата не подтверждена. Если есть вопросы, напишите в поддержку.",
        "card": "<b>{brand}</b>: {status}\nДействует до: {date}\nТрафик: {used} / {limit}\n\nСсылка подписки (нажмите, чтобы скопировать):\n<code>{url}</code>",
        "late": "\n\nСервер сейчас занят, подключение будет готово через несколько минут.",
        "active": "активна", "expired": "срок истёк", "limited": "трафик закончился", "paused": "приостановлена", "none": "У вас нет подписки.",
        "qr": "QR-код", "device": "Выберите устройство:",
        "steps": "<b>{device}</b>\n\n1. Установите приложение: {apps}\n2. Скопируйте ссылку в разделе «Моя подписка».\n3. В приложении нажмите +, добавьте из буфера и подключитесь.\n4. Если связь пропала, обновите подписку в приложении.",
        "contact": "Помощь: {support}", "no_contact": "Контакт поддержки ещё не указан, напишите позже.", "channel": "\nКанал: {channel}",
        "ref": "Если друг перейдёт по ссылке и купит подписку, вам добавится дней: {days}\n{url}", "ref_bonus": "🎁 Друг купил подписку, вам добавлено дней: {days}.",
        "remind": "⏳ Подписка заканчивается {date}. Чтобы продлить, нажмите «Купить».",
        "expired_msg": "Срок подписки истёк. Чтобы продлить, нажмите «Купить».",
        "limited_msg": "Трафик закончился. Чтобы продолжить, нажмите «Купить».",
    },
}
DEVICES = {"android": "Android", "iphone": "iPhone", "windows": "Windows", "macos": "macOS"}
esc = html.escape


class TgError(RuntimeError):
    pass


def call(method, params=None, files=None, token=None, timeout=20):
    token = token or core.get("bot_token")
    if not token:
        raise TgError("Bot tokeni kiritilmagan")
    params = {k: v if isinstance(v, str) else json.dumps(v) for k, v in (params or {}).items()}
    if files:
        mark = secrets.token_hex(16)
        body = b"".join(f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in params.items())
        for k, (name, data) in files.items():
            body += f'--{mark}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\n\r\n'.encode() + data + b"\r\n"
        body, ctype = body + f"--{mark}--\r\n".encode(), f"multipart/form-data; boundary={mark}"
    else:
        body, ctype = urllib.parse.urlencode(params).encode(), "application/x-www-form-urlencoded"
    req = urllib.request.Request(f"{API}/bot{token}/{method}", data=body, headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())["result"]
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read()).get("description", "")
        except ValueError:
            why = ""
        raise TgError(f"Telegram: {why or e.code}") from None
    except (OSError, ValueError, KeyError) as e:        # xato matniga token tushib qolmasin
        raise TgError(f"Telegram bilan aloqa yo'q ({type(e).__name__})") from None


def download(file_id):
    path = call("getFile", {"file_id": file_id})["file_path"]
    try:
        with urllib.request.urlopen(f"{API}/file/bot{core.get('bot_token')}/{urllib.parse.quote(path)}", timeout=30) as r:
            return r.read(21 << 20)
    except OSError:
        raise TgError("Chekni Telegram'dan olib bo'lmadi") from None


def lang_of(tg_id):
    u = core.row("SELECT lang FROM users WHERE tg_id=?", tg_id)
    return u["lang"] if u and u["lang"] in T else "uz"


def menu(lang):
    t = T[lang]
    keys = [[t["buy"], t["my"]], [t["how"], t["help"]], ([t["friend"]] if core.get("ref_on") else []) + [t["lang"]]]
    return {"keyboard": [[{"text": k} for k in line] for line in keys], "resize_keyboard": True, "is_persistent": True}


def send(chat, message, buttons=None, markup=None):
    params = {"chat_id": chat, "text": message, "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}
    if buttons:
        markup = {"inline_keyboard": [[{"text": a, "callback_data": b}] for a, b in buttons]}
    if markup:
        params["reply_markup"] = markup
    return call("sendMessage", params)


def size(n, lang):
    return f"{n / core.GB:.1f}".rstrip("0").rstrip(".") + (" GB" if lang == "uz" else " ГБ")


def card(chat, lang, head=""):
    t, c = T[lang], core.client_of(chat)
    if not c:
        return send(chat, t["none"], markup=menu(lang))
    body = t["card"].format(brand=esc(core.get("brand")), status=t[c["status"]], date=core.date(c["expires"]), used=size(c["used"], lang),
                            limit=size(c["limit_bytes"], lang) if c["limit_bytes"] else "∞", url=esc(core.sub_url(c)))
    if c["status"] == "active" and not core.links(c):
        body += t["late"]
    send(chat, (head + "\n\n" if head else "") + body, [(t["qr"], "qr"), (t["how"], "how")] if shutil.which("qrencode") else [(t["how"], "how")])


def plans(chat, lang):
    t, u = T[lang], core.row("SELECT trial_used FROM users WHERE tg_id=?", chat)
    out = []
    if core.get("trial_on") and u and not u["trial_used"] and not core.client_of(chat):
        out.append((t["trial"].format(days=core.get("trial_days")), "trial"))
    for p in core.rows("SELECT * FROM plans WHERE enabled=1 ORDER BY price"):
        out.append((f"{p['name']}: {core.money(p['price'])}", f"plan:{p['id']}"))
    send(chat, t["plans"] if out else t["no_plans"], out)


def order(chat, lang, pid):
    t, p = T[lang], core.row("SELECT * FROM plans WHERE id=? AND enabled=1", pid)
    if not p:
        return plans(chat, lang)
    if core.row("SELECT 1 FROM payments WHERE tg_id=? AND status='wait'", chat):
        return send(chat, t["wait"])
    if not core.get("pay_info"):
        return send(chat, t["no_info"])
    with core.tx():
        core.run("DELETE FROM payments WHERE tg_id=? AND status='new'", chat)
        core.run("INSERT INTO payments(tg_id,plan,days,gb,devices,price,status,created) VALUES(?,?,?,?,?,?,'new',?)",
                 chat, p["name"], p["days"], p["gb"], p["devices"], p["price"], core.now())
    what = [t["days"].format(n=p["days"]), t["gb"].format(n=p["gb"]) if p["gb"] else t["nolimit"]] + ([t["dev"].format(n=p["devices"])] if p["devices"] else [])
    send(chat, t["pay"].format(plan=f"{esc(p['name'])}</b> ({', '.join(what)})<b>", price=esc(core.money(p["price"])), info=esc(core.get("pay_info"))))


def receipt(chat, lang, msg):
    t = T[lang]
    kind, f = ("photo", msg["photo"][-1]) if msg.get("photo") else ("document", msg["document"])
    with core.tx():
        busy = core.row("SELECT 1 FROM payments WHERE tg_id=? AND status='wait'", chat)
        p = None if busy else core.row("SELECT * FROM payments WHERE tg_id=? AND status='new' ORDER BY id DESC", chat)
        if p:
            core.run("UPDATE payments SET status='wait', file_id=?, file_kind=? WHERE id=?", f["file_id"], kind, p["id"])
            u = core.row("SELECT * FROM users WHERE tg_id=?", chat)
            core.event(f"{u['name']}: {p['plan']} uchun chek yubordi")
    if not p:
        return send(chat, t["wait"] if busy else t["first"])
    send(chat, t["got"])
    who = esc(u["name"]) + (f" (@{esc(u['username'])})" if u["username"] else "")
    buttons = {"inline_keyboard": [[{"text": "✅ Tasdiqlash", "callback_data": f"ok:{p['id']}"}, {"text": "❌ Rad etish", "callback_data": f"no:{p['id']}"}]]}
    for admin in core.get("admins"):
        try:
            call("send" + kind.capitalize(), {"chat_id": admin, kind: f["file_id"], "parse_mode": "HTML", "reply_markup": buttons,
                                              "caption": f"To'lov #{p['id']}\n{who}\n{esc(p['plan'])}, {esc(core.money(p['price']))}"})
        except TgError as e:
            print(f"admin {admin}: {e}", flush=True)


def qr(chat):
    c = core.client_of(chat)
    if c and shutil.which("qrencode"):
        png = subprocess.run(["qrencode", "-o", "-", "-s", "8", "-m", "3"], input=core.sub_url(c).encode(), capture_output=True, check=True, timeout=10).stdout
        call("sendPhoto", {"chat_id": chat}, {"photo": ("qr.png", png)})


def devices(chat, lang):
    send(chat, T[lang]["device"], [(name, "dev:" + key) for key, name in DEVICES.items()])


def seen(who, start=""):
    """Foydalanuvchini eslab qoladi. Taklif qilgan odam faqat birinchi kirishda yoziladi."""
    name = " ".join(filter(None, (who.get("first_name"), who.get("last_name"))))[:60] or str(who["id"])
    ref = int(start[4:]) if start.startswith("ref_") and start[4:].isdecimal() and len(start) < 20 else None
    if ref == who["id"] or (ref and not core.row("SELECT 1 FROM users WHERE tg_id=?", ref)):
        ref = None
    core.run("""INSERT INTO users(tg_id,name,username,lang,ref_by,created) VALUES(?,?,?,?,?,?)
                ON CONFLICT(tg_id) DO UPDATE SET name=excluded.name, username=excluded.username""",
             who["id"], name, who.get("username", ""), "ru" if str(who.get("language_code", "")).startswith("ru") else "uz", ref, core.now())


def on_message(msg):
    if msg["chat"]["type"] != "private" or "from" not in msg:
        return
    chat, said = msg["chat"]["id"], msg.get("text", "")
    seen(msg["from"], said[7:].strip() if said.startswith("/start ") else "")
    lang = lang_of(chat)
    t = T[lang]
    if msg.get("photo") or msg.get("document"):
        return receipt(chat, lang, msg)
    key = next((k for k in ("buy", "my", "how", "help", "friend", "lang") if said in (T["uz"][k], T["ru"][k])), "")
    if said == "/id":
        send(chat, f"<code>{chat}</code>")
    elif key == "buy" or said == "/buy":
        plans(chat, lang)
    elif key == "my":
        card(chat, lang)
    elif key == "how":
        devices(chat, lang)
    elif key == "help":
        s, ch = core.get("support"), core.get("channel")
        send(chat, (t["contact"].format(support=esc(s)) if s else t["no_contact"]) + (t["channel"].format(channel=esc(ch)) if ch else ""))
    elif key == "friend" and core.get("ref_on") and core.get("bot_username"):
        send(chat, t["ref"].format(days=core.get("ref_days"), url=f"https://t.me/{core.get('bot_username')}?start=ref_{chat}"))
    else:
        if key == "lang":
            lang = "uz" if lang == "ru" else "ru"
            core.run("UPDATE users SET lang=? WHERE tg_id=?", lang, chat)
        send(chat, esc(core.get("welcome_" + lang) or core.get("brand")), markup=menu(lang))


def on_button(q):
    chat, data, note = q["from"]["id"], q.get("data", ""), ""
    kind, _, arg = data.partition(":")
    lang = lang_of(chat)
    try:
        if kind in ("ok", "no"):
            if chat not in core.get("admins"):
                return
            try:
                (core.pay_ok if kind == "ok" else core.pay_no)(int(arg))
                note = "Tasdiqlandi" if kind == "ok" else "Rad etildi"
            except ValueError as e:
                note = str(e)
            m = q.get("message")
            if m:
                call("editMessageReplyMarkup", {"chat_id": m["chat"]["id"], "message_id": m["message_id"],
                                                "reply_markup": {"inline_keyboard": [[{"text": note[:60], "callback_data": "-"}]]}})
        elif kind == "trial":
            card(chat, lang, T[lang]["trial_ok"]) if core.trial(chat) else send(chat, T[lang]["trial_no"])
        elif kind == "plan" and arg.isdecimal():
            order(chat, lang, int(arg))
        elif kind == "qr":
            qr(chat)
        elif kind == "how":
            devices(chat, lang)
        elif kind == "dev" and arg in DEVICES:
            send(chat, T[lang]["steps"].format(device=DEVICES[arg], apps=esc(core.get("app_" + arg))))
    finally:
        try:
            call("answerCallbackQuery", {"callback_query_id": q["id"], "text": note[:190]})
        except TgError:
            pass


def notify_user(tg_id, key, **kw):
    lang = lang_of(tg_id)
    try:
        if key == "ready":
            card(tg_id, lang, T[lang]["ready"])
        else:
            send(tg_id, T[lang].get(key + "_msg", T[lang][key]).format(**kw))
    except TgError as e:        # foydalanuvchi botni bloklagan bo'lishi mumkin
        print(f"xabar {tg_id}: {e}", flush=True)


def notify_admins(message, file=None):
    for admin in core.get("admins"):
        try:
            if file:
                call("sendDocument", {"chat_id": admin, "caption": message}, {"document": (file.name, file.read_bytes())}, timeout=120)
            else:
                send(admin, esc(message))
        except TgError as e:
            print(f"admin {admin}: {e}", flush=True)


core.notify_user, core.notify_admins = notify_user, notify_admins


def connect(token):
    """Tokenni tekshiradi va bot nomini eslab qoladi."""
    me = call("getMe", token=token)
    return me["username"]


def rebrand():
    """Botning ko'rinadigan nomi va tavsifini brendga moslaydi."""
    call("setMyName", {"name": core.get("brand")})
    call("setMyShortDescription", {"short_description": core.get("welcome_uz")[:120]})


def loop():
    token, offset = "", 0
    while True:
        try:
            if core.get("bot_token") != token:
                token, offset = core.get("bot_token"), 0
            if not token:
                time.sleep(2)
                continue
            for u in call("getUpdates", {"offset": offset, "timeout": 25, "allowed_updates": ["message", "callback_query"]}, token=token, timeout=40):
                offset = u["update_id"] + 1
                try:
                    if "message" in u:
                        on_message(u["message"])
                    elif "callback_query" in u:
                        on_button(u["callback_query"])
                except Exception as e:          # bitta yomon xabar botni to'xtatmasin
                    print(f"bot: {type(e).__name__}: {e}", flush=True)
        except TgError as e:
            print(e, flush=True)
            time.sleep(5)
        except Exception as e:
            print(f"bot: {type(e).__name__}: {e}", flush=True)
            time.sleep(5)
