'use strict';
const $ = id => document.getElementById(id), GB = 2 ** 30, DAY = 86400;
const TABS = {home: 'Bosh sahifa', clients: 'Mijozlar', plans: 'Tariflar', pays: "To'lovlar", servers: 'Serverlar', bot: 'Bot sozlamalari', brand: 'Brend'};
let S, tab = 'home', find = '';

// Mijoz ismi Telegram'dan keladi, ya'ni begona matn: sahifaga faqat h() orqali tushadi
const h = v => String(v ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt()};`);
const num = n => String(n).replace(/\B(?=(\d{3})+$)/g, ' ');
const money = n => `${num(n)} ${S.settings.currency}`;
const gb = b => `${(b / GB).toFixed(b < 10 * GB ? 1 : 0).replace(/\.0$/, '')} GB`;
const shift = ts => new Date((ts + S.settings.utc_offset * 3600) * 1000).toISOString();
const date = ts => shift(ts).slice(0, 10).split('-').reverse().join('.');
const time = ts => (shift(ts).slice(0, 10) === shift(S.now).slice(0, 10) ? '' : shift(ts).slice(8, 10) + '.' + shift(ts).slice(5, 7) + ' ') + shift(ts).slice(11, 16);
const btn = (label, op, id = '', cls = '') => `<button class="${cls}" data-do="${op}" data-id="${id}">${label}</button>`;
const field = (label, name, value = '', extra = '', note = '') => `<label><span>${label}</span><input name="${name}" value="${h(value)}" ${extra}>${note && `<small>${note}</small>`}</label>`;
const area = (label, name, value, note = '') => `<label><span>${label}</span><textarea name="${name}">${h(value)}</textarea>${note && `<small>${note}</small>`}</label>`;
const check = (label, name, on, note = '') => `<label class="check"><input type="checkbox" name="${name}" ${on ? 'checked' : ''}><span><b>${label}</b>${note && `<br><small>${note}</small>`}</span></label>`;
const head = (title, extra = '') => `<div class="head"><h1>${title}</h1>${extra}</div>`;

let toastTimer;
function toast(message, bad) {
  const t = $('toast');
  if (t.matches(':popover-open')) t.hidePopover();
  t.textContent = message; t.className = bad ? 'bad' : ''; t.showPopover();      // popover ochiq dialog ustida ham ko'rinadi
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.hidePopover(), bad ? 7000 : 3500);
}

async function api(path, body) {
  const r = await fetch(path, body && {method: 'POST', headers: {'X-Panel': '1', 'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  if (r.status === 401) { location.reload(); throw Error('Qayta kiring'); }
  const data = await r.json();
  if (!r.ok) throw Error(data.error);
  return data;
}

const send = async (op, body = {}, done = 'Bajarildi') => { const r = await api('/api/do', {...body, op}); toast(r.note || done); await load(); };

async function load() {
  S = await api('/api/state');
  draw();
}

const view = {
  home() {
    const max = Math.max(...S.days.map(d => d.bytes), 1), wait = S.payments.filter(p => p.status === 'wait').length;
    const on = S.servers.reduce((n, s) => n + (s.health?.online || 0), 0), down = S.servers.filter(s => s.enabled && s.health?.up === false);
    const todo = [];
    if (!S.servers.length) todo.push(['Server ulanmagan', 'servers', 'Server qo\'shish']);
    if (!S.settings.bot_token_set) todo.push(['Bot tokeni kiritilmagan', 'bot', 'Botni sozlash']);
    if (!S.settings.admins.length) todo.push(['Admin ID kiritilmagan, cheklar botga kelmaydi', 'bot', 'Kiritish']);
    if (!S.settings.pay_info) todo.push(["To'lov ma'lumoti yo'q, mijoz sotib ololmaydi", 'bot', 'Kiritish']);
    if (!S.plans.length) todo.push(["Tarif yo'q", 'plans', "Tarif qo'shish"]);
    if (wait) todo.push([`${wait} ta to'lov tasdiq kutmoqda`, 'pays', "Ko'rish"]);
    down.forEach(s => todo.push([`${h(s.name)}: ${h(s.health.error)}`, 'servers', "Ko'rish"]));
    return head('Bosh sahifa') + `<div class="stats">
      <div class="card"><small>Faol mijozlar</small><strong>${num(S.active)}</strong><small>hozir ulangan: ${on}</small></div>
      <div class="card"><small>Shu oy tushum</small><strong>${num(S.income)}</strong><small>${h(S.settings.currency)}</small></div>
      <div class="card"><small>Bugungi trafik</small><strong>${gb(S.days[6].bytes)}</strong><small>${S.servers.length} ta server</small></div>
      <div class="card ${S.soon ? 'warn' : ''}"><small>Muddati tugayapti</small><strong>${S.soon}</strong><small>3 kun ichida</small></div></div>
      <div class="two"><section class="card"><h2>Oxirgi 7 kun trafigi, GB</h2><div class="bars">${S.days.map(d =>
        `<div><b>${gb(d.bytes).replace(' GB', '')}</b><i style="height:${Math.round(d.bytes / max * 75)}%"></i><span class="muted">${d.day}</span></div>`).join('')}</div></section>
      <section class="card"><h2>E'tibor kerak</h2>${todo.length ? `<div class="list">${todo.map(([t, to, b]) => `<div><div>${t}</div><button data-tab="${to}">${b}</button></div>`).join('')}</div>` : '<p class="empty">Hammasi joyida</p>'}</section></div>
      <section class="card log"><h2>Oxirgi amallar</h2>${S.events.map(e => `<div><time>${time(e.ts)}</time><span>${h(e.text)}</span></div>`).join('') || '<p class="muted">Hali amal yo\'q</p>'}</section>`;
  },
  clients() {
    const q = find.toLowerCase(), list = S.clients.filter(c => !q || `${c.name} ${c.username || ''} ${c.tg_id || ''}`.toLowerCase().includes(q));
    const tag = c => c.status === 'active' ? c.expires - S.now < 3 * DAY ? ['warn', c.trial ? 'Sinovda' : 'Tugayapti'] : ['', 'Faol'] : {expired: ['off', 'Muddati tugagan'], limited: ['off', 'Trafigi tugagan'], paused: ['bad', "To'xtatilgan"]}[c.status];
    return head('Mijozlar', btn("Mijoz qo'shish", 'clientNew', '', 'main')) + `<input id="find" type="search" placeholder="Ism, username yoki Telegram ID" aria-label="Qidirish" value="${h(find)}">` +
      (list.length ? `<div class="card scroll"><table><thead><tr><th scope="col">Mijoz<th scope="col">Tarif<th scope="col">Trafik<th scope="col">Tugash sanasi<th scope="col">Holati<th scope="col"><span class="muted">Amal</span></tr></thead><tbody>${list.slice(0, 300).map(c => {
        const [cls, word] = tag(c);
        return `<tr><th scope="row">${h(c.name)}${c.username ? `<br><small>@${h(c.username)}</small>` : ''}</th><td>${h(c.plan)}</td><td>${gb(c.used)} / ${c.limit_bytes ? gb(c.limit_bytes) : 'cheksiz'}</td><td>${date(c.expires)}</td><td><span class="tag ${cls}">${word}</span>${c.dirty ? '<br><small>serverga yozilmoqda</small>' : ''}</td><td>${btn('Boshqarish', 'clientOpen', c.id)}</td></tr>`;
      }).join('')}</tbody></table></div>${list.length > 300 ? `<p class="muted">Birinchi 300 tasi ko'rsatildi, jami ${list.length}. Qidiruvdan foydalaning.</p>` : ''}` : `<div class="card empty">${q ? 'Topilmadi' : "Hali mijoz yo'q. Ular botdan o'zi keladi yoki qo'lda qo'shasiz."}</div>`);
  },
  plans() {
    return head('Tariflar', btn("Tarif qo'shish", 'planOpen', '', 'main')) + (S.plans.length ? `<div class="grid">${S.plans.map(p => `<div class="card"><h2>${h(p.name)}</h2><strong>${money(p.price)}</strong>
      <p>${p.days} kun, ${p.gb ? p.gb + ' GB' : 'cheksiz trafik'}<br>${p.devices ? p.devices + ' ta qurilma' : 'qurilma cheklanmagan'}<br><small>${p.active} faol mijoz${p.enabled ? '' : ', botda yashirilgan'}</small></p><div class="btns">${btn('Tahrirlash', 'planOpen', p.id)}</div></div>`).join('')}</div>` : `<div class="card empty">Hali tarif yo'q. Masalan: "1 oy", 30 kun, 100 GB.</div>`) +
      '<p class="muted">O\'zgarish botda darrov ko\'rinadi. Sotib olgan mijozlarning eski shartlari saqlanadi.</p>';
  },
  pays() {
    return head("To'lovlar") + (S.payments.length ? `<div class="card list">${S.payments.map(p => `<div><div><b>${h(p.name)}</b>${p.username ? ` @${h(p.username)}` : ''}<br><span class="muted">${h(p.plan)}, ${money(p.price)}, ${time(p.created)}</span></div>
      <div class="btns">${btn('Chek', 'receipt', p.id)}${p.status === 'wait' ? btn('Rad etish', 'payNo', p.id) + btn('Tasdiqlash', 'payOk', p.id, 'main') : `<span class="tag ${p.status === 'ok' ? '' : 'off'}">${p.status === 'ok' ? 'Tasdiqlangan' : 'Rad etilgan'}</span>`}</div></div>`).join('')}</div>` : '<div class="card empty">Hali to\'lov yo\'q. Mijoz botga chek yuborsa, shu yerda chiqadi.</div>');
  },
  servers() {
    return head('Serverlar', btn("Server qo'shish", 'serverNew', '', 'main')) + (S.servers.length ? `<div class="grid">${S.servers.map(s => {
      const x = s.health, [cls, word] = !s.enabled ? ['off', "O'chirilgan"] : !x || x.up === null ? ['off', 'Tekshirilmoqda'] : x.up ? ['', 'Ishlayapti'] : ['bad', 'Aloqa yo\'q'];
      return `<div class="card"><div class="head"><h2>${h(s.name)}</h2><span class="tag ${cls}">${word}</span></div><p>${h(s.host)}<br>${s.clients} faol mijoz, hozir ulangan: ${x?.online || 0}</p>${x?.up ? `<p class="muted">Protsessor ${x.cpu}%, xotira ${x.mem}%</p>` : x?.error ? `<p class="err">${h(x.error)}</p>` : ''}<div class="btns">${btn('Tahrirlash', 'serverOpen', s.id)}${btn('Xray\'ni qayta yoqish', 'serverRestart', s.id)}</div></div>`;
    }).join('')}</div>` : '<div class="card empty">Server ulanmagan. 3x-ui manzili va API tokenini kiritib qo\'shing.</div>');
  },
  bot() {
    const s = S.settings;
    return head('Bot sozlamalari') + `<form id="settings" class="form wide">
      <section class="card form"><h2>Ulanish</h2>${field('Bot tokeni', 'bot_token', '', `type="password" autocomplete="off" placeholder="${s.bot_token_set ? 'Kiritilgan. Almashtirish uchun yangisini yozing' : '@BotFather beradi'}"`, s.bot_username ? `Ulangan: @${h(s.bot_username)}` : '')}
      ${field('Admin ID', 'admins', s.admins.join(', '), 'inputmode="numeric"', 'Botga /id deb yozing, u aytadi. Bir nechta bo\'lsa, vergul bilan')}
      ${area("To'lov ma'lumoti", 'pay_info', s.pay_info, 'Mijoz tarif tanlaganda ko\'radi: karta raqami, egasining ismi')}
      ${field('Pul birligi', 'currency', s.currency)}${field('Vaqt mintaqasi, UTC dan farq', 'utc_offset', s.utc_offset, 'type="number"', 'Toshkent uchun 5')}</section>
      <section class="card form"><h2>Avtomatik ishlar</h2>${check('Bepul sinov', 'trial_on', s.trial_on, 'Har bir mijozga bir marta')}
      ${field('Sinov, kun', 'trial_days', s.trial_days, 'type="number" min="1"')}${field('Sinov, GB', 'trial_gb', s.trial_gb, 'type="number" min="0"')}
      ${check('Muddat eslatmasi', 'remind_on', s.remind_on, 'Tugashidan 3 kun va 1 kun oldin')}${check('Server ogohlantirishi', 'alert_on', s.alert_on, 'Server javob bermasa, adminga xabar keladi')}
      ${check("Do'st taklif qilish", 'ref_on', s.ref_on, "Do'sti sotib olsa, taklif qilganga kun qo'shiladi")}${field('Taklif uchun, kun', 'ref_days', s.ref_days, 'type="number" min="1"')}</section>
      <section class="card form"><h2>Zaxira nusxa</h2>${check('Har kecha saqlash', 'backup_on', s.backup_on, 'Serverda oxirgi 7 tasi turadi')}
      ${field('Zaxira paroli', 'backup_password', '', `type="password" autocomplete="new-password" placeholder="${s.backup_password_set ? 'Kiritilgan' : 'Kamida 10 belgi'}"`, 'Parol kiritilsa, shifrlangan nusxa adminga botdan ham boradi. Parolni alohida yozib qo\'ying: usiz nusxa ochilmaydi')}
      <div class="btns">${btn('Hozir saqlash', 'backup')}</div></section>
      <section class="card form"><h2>Ilovalar</h2><p class="muted">"Qanday ulash" bo'limida ko'rinadi</p>${['android:Android', 'iphone:iPhone', 'windows:Windows', 'macos:macOS'].map(x => x.split(':')).map(([k, n]) => field(n, 'app_' + k, s['app_' + k])).join('')}</section>
      <div class="btns"><button class="main">Saqlash</button>${btn('Botni sinash', 'test')}</div></form>`;
  },
  brand() {
    const s = S.settings;
    return head('Brend') + `<form id="settings" class="form wide"><section class="card form"><h2>Ko'rinish</h2>
      ${field('Xizmat nomi', 'brand', s.brand, 'maxlength="40" required', "Panel, bot va mijoz ilovasida ko'rinadi")}
      <label><span>Asosiy rang</span><input type="color" name="color" value="${h(s.color)}"></label>
      <label><span>Logotip</span><input type="file" id="logo" accept="image/png,image/jpeg,image/webp"><small>PNG, JPG yoki WEBP, 500 KB gacha. Tanlashingiz bilan saqlanadi</small></label>${s.logo ? `<div class="btns">${btn("Logotipni o'chirish", 'logoDel')}</div>` : ''}</section>
      <section class="card form"><h2>Matnlar va kontakt</h2>${field('Yordam kontakti', 'support', s.support, 'placeholder="@username"')}${field('Kanal', 'channel', s.channel, 'placeholder="@kanal"')}
      ${area("Salomlashish, o'zbekcha", 'welcome_uz', s.welcome_uz)}${area('Salomlashish, ruscha', 'welcome_ru', s.welcome_ru)}</section>
      <section class="card form"><h2>Domen va bot</h2><p>Hozirgi manzil:</p><code>${h(S.public_url)}</code><p class="muted">Domen serverda almashadi: <b>bash domain.sh yangi-domen</b>. Eski domen ham ishlab turadi, mijozlarning havolasi uzilmaydi.</p><p class="muted">Bot username'ini almashtirish uchun yangi bot ochib, tokenini "Bot sozlamalari"ga kiriting. Mijozlar bazasi saqlanadi.</p></section>
      <div class="btns"><button class="main">Saqlash</button></div></form>`;
  }
};

function draw() {
  const wait = S.payments.filter(p => p.status === 'wait').length, b = S.settings;
  $('nav').innerHTML = Object.entries(TABS).map(([k, n]) => `<button data-tab="${k}" ${k === tab ? 'aria-current="page"' : ''}>${n}${k === 'pays' && wait ? `<b>${wait}</b>` : ''}</button>`).join('');
  $('brand').innerHTML = (b.logo ? `<img src="/logo?${h(b.logo)}" alt="">` : '') + `<span>${h(b.brand)}</span>`;
  document.title = b.brand;
  paint(b.color);
  $('main').innerHTML = view[tab]();
}

function paint(color) {       // och rangda tugma yozuvi qora bo'ladi
  const [r, g, b] = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16) / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
  document.documentElement.style.setProperty('--brand', color);
  document.documentElement.style.setProperty('--on', .2126 * r + .7152 * g + .0722 * b > .2 ? '#15202b' : '#fff');
}

let onForm;
function dialog(title, body, submit) {
  onForm = submit;
  $('dlg').innerHTML = `<form class="form"><h2>${title}</h2>${body}<p class="err" role="alert"></p><div class="btns">${submit ? '<button class="main">Saqlash</button>' : ''}<button type="button" data-do="close">Yopish</button></div></form>`;
  if (!$('dlg').open) $('dlg').showModal();
}
const planPick = () => `<label><span>Tarif</span><select name="plan">${S.plans.map(p => `<option value="${p.id}">${h(p.name)}, ${p.days} kun</option>`).join('')}</select></label>`;
const by = (list, id) => S[list].find(x => x.id == id) || {};
const ask = (q, op, id, done) => confirm(q) && send(op, {id}, done).then(() => $('dlg').close());

const act = {
  close: () => $('dlg').close(),
  logout: async () => { await api('/api/logout', {x: 1}); location.reload(); },
  clientNew() {
    if (!S.plans.length) throw Error("Avval tarif qo'shing");
    dialog("Mijoz qo'shish", field('Ism', 'name', '', 'required maxlength="60"') + planPick(), b => send('client_add', b, "Qo'shildi"));
  },
  clientOpen(id) {
    const c = by('clients', id);
    dialog(h(c.name), `<p>${h(c.plan)}, ${date(c.expires)} gacha<br><span class="muted">${gb(c.used)} / ${c.limit_bytes ? gb(c.limit_bytes) : 'cheksiz'}</span></p><div><b>Obuna havolasi</b><code>${h(c.sub)}</code></div>
      <div class="btns">${btn('Nusxalash', 'copy', id)}${c.tg_id ? btn('Botdan yuborish', 'clientSend', id) : ''}</div>
      <div class="btns">${S.plans.length ? btn('Tarif berish', 'clientRenew', id) : ''}${btn("Kun qo'shish", 'clientDays', id)}${c.limit_bytes ? btn("Trafik qo'shish", 'clientGb', id) : ''}</div>
      <div class="btns">${c.status === 'paused' ? btn('Davom ettirish', 'clientResume', id) : btn("Vaqtincha to'xtatish", 'clientPause', id)}${btn("O'chirish", 'clientDel', id, 'danger')}</div>`);
  },
  copy: async id => { await navigator.clipboard.writeText(by('clients', id).sub); toast('Nusxalandi'); },
  clientSend: id => send('client_send', {id}, 'Yuborildi'),
  clientRenew: id => dialog('Tarif berish', planPick() + '<p class="muted">Qolgan kun va trafik ustiga qo\'shiladi</p>', b => send('client_renew', {...b, id})),
  clientDays: id => dialog("Kun qo'shish", field('Necha kun', 'n', 30, 'type="number" min="1" required'), b => send('client_days', {...b, id})),
  clientGb: id => dialog("Trafik qo'shish", field('Necha GB', 'n', 50, 'type="number" min="1" required'), b => send('client_gb', {...b, id})),
  clientPause: id => send('client_pause', {id}, "To'xtatildi").then(act.close),
  clientResume: id => send('client_resume', {id}).then(act.close),
  clientDel: id => ask(`${by('clients', id).name} butunlay o'chirilsinmi? Ulanishi darrov uziladi.`, 'client_del', id, "O'chirildi"),
  planOpen(id) {
    const p = id ? by('plans', id) : {days: 30, gb: 100, devices: 2, enabled: 1};
    dialog(id ? 'Tarif' : "Tarif qo'shish", field('Nomi', 'name', p.name, 'required maxlength="40" placeholder="1 oy"') + field('Narxi, ' + h(S.settings.currency), 'price', p.price, 'inputmode="numeric" required') + field('Muddati, kun', 'days', p.days, 'type="number" min="1" required') +
      field('Trafik, GB', 'gb', p.gb, 'type="number" min="0" required', '0 = cheksiz') + field('Qurilmalar', 'devices', p.devices, 'type="number" min="0" required', '0 = cheklanmagan') + check("Botda ko'rinsin", 'enabled', p.enabled) + (id ? `<div class="btns">${btn("Tarifni o'chirish", 'planDel', id, 'danger')}</div>` : ''), b => send('plan_save', {...b, id: +id || 0}, 'Saqlandi'));
  },
  planDel: id => ask("Tarif o'chirilsinmi? Sotib olgan mijozlarning obunasi qoladi.", 'plan_del', id, "O'chirildi"),
  async receipt(id) {
    const r = await fetch('/api/receipt/' + id), type = r.headers.get('Content-Type');
    if (!r.ok) throw Error((await r.json()).error);
    if (!type.startsWith('image/')) return location.assign('/api/receipt/' + id);
    dialog('Chek', `<img src="/api/receipt/${+id}" alt="Mijoz yuborgan chek">`);
  },
  payOk: id => send('pay_ok', {id}, 'Tasdiqlandi, konfig yuborildi'),
  payNo: id => ask("To'lov rad etilsinmi? Mijozga xabar boradi.", 'pay_no', id, 'Rad etildi'),
  serverNew: () => dialog("Server qo'shish", field('Nomi', 'name', '', 'required placeholder="Germaniya"') + field('IP yoki domen', 'host', '', 'required', 'Mijozlar shu manzilga ulanadi') + field('3x-ui manzili', 'url', '', 'required placeholder="https://server.uz:2053/yashirin-yol"') +
    field('API token', 'token', '', 'type="password" autocomplete="off" required', '3x-ui sozlamalarida yaratiladi') + field('Niqob sayt', 'sni', 'www.debian.org', '', 'Reality inbound bo\'lmasa, panel uni 443-portda shu nom bilan ochadi'), b => send('server_add', b, "Server qo'shildi")),
  serverOpen(id) {
    const s = by('servers', id);
    dialog(h(s.name), field('Nomi', 'name', s.name, 'required') + field('IP yoki domen', 'host', s.host, 'required', 'IP bloklansa, shu yerda almashtiring. Mijoz ilovada obunani yangilasa, yangi manzil keladi') + `<p class="muted">3x-ui: ${h(s.url)}</p>` + check('Yoqilgan', 'enabled', s.enabled) + `<div class="btns">${btn('Serverni olib tashlash', 'serverDel', id, 'danger')}</div>`, b => send('server_edit', {...b, id}, 'Saqlandi'));
  },
  serverRestart: id => ask("Xray qayta yoqilsinmi? Mijozlar bir necha soniya uziladi.", 'server_restart', id),
  serverDel: id => ask('Server olib tashlansinmi? Undagi mijozlar bu serverga ulana olmaydi.', 'server_del', id, 'Olib tashlandi'),
  test: () => send('test', {}, 'Xabar yuborildi, botni tekshiring'),
  backup: () => send('backup'),
  logoDel: () => send('logo', {data: ''}, "Logotip o'chirildi")
};

const values = form => {
  const out = Object.fromEntries(new FormData(form));
  form.querySelectorAll('[type=checkbox]').forEach(c => { out[c.name] = c.checked; });
  return out;
};

document.addEventListener('click', async e => {
  const b = e.target.closest('button');
  if (!b) return;
  if (b.dataset.tab) { tab = b.dataset.tab; draw(); return scrollTo(0, 0); }
  if (!b.dataset.do) return;
  e.preventDefault(); b.disabled = true;
  try { await act[b.dataset.do](b.dataset.id); } catch (x) { toast(x.message, true); }
  b.disabled = false;
});

document.addEventListener('submit', async e => {
  e.preventDefault();
  const f = e.target, b = f.querySelector('button.main'), inDialog = !!f.closest('dialog');
  if (b) b.disabled = true;
  try {
    if (inDialog) { await onForm(values(f)); $('dlg').close(); } else await send('settings', values(f), 'Saqlandi');
  } catch (x) { inDialog ? f.querySelector('.err').textContent = x.message : toast(x.message, true); }
  if (b) b.disabled = false;
});

document.addEventListener('input', e => {
  if (e.target.id !== 'find') return;
  const at = e.target.selectionStart;
  find = e.target.value; draw(); $('find').focus(); $('find').setSelectionRange(at, at);
});

document.addEventListener('change', e => {
  const file = e.target.id === 'logo' && e.target.files[0];
  if (!file) return;
  if (file.size > 500000) return toast('Logotip 500 KB dan oshmasin', true);
  const r = new FileReader();
  r.onload = () => send('logo', {data: r.result}, 'Logotip saqlandi').catch(x => toast(x.message, true));
  r.readAsDataURL(file);
});

// yozayotgan yoki dialog ochiq paytda sahifa yangilanmaydi
setInterval(() => { if (!document.hidden && !$('dlg').open && !['bot', 'brand'].includes(tab) && document.activeElement?.id !== 'find') load().catch(() => {}); }, 20000);
load().catch(x => toast(x.message, true));
