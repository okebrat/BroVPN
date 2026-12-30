# BroVPN

Telegram bot orqali VPN obunasini beradigan panel. Xray'ni [3x-ui](https://github.com/MHSanaei/3x-ui) boshqaradi, BroVPN esa tariflar, to'lovlar, mijozlar, bot va brendni.

> **Holati: v0.1.0, sinov versiyasi.** Haqiqiy VPS'da hali to'liq sinalmagan. Pullik mijozlarga hozircha ishlatmang.

> **⚠️ Faqat mutlaqo toza serverga o'rnating.** Sayt, boshqa panel yoki Niqob turgan serverga emas. O'rnatuvchi buni tekshiradi va server band bo'lsa, hech narsani o'zgartirmasdan to'xtaydi.

![Panel](docs/panel.png)

*Rasmdagi ma'lumotlar namuna.*

## Imkoniyatlar

- **Bot** (o'zbekcha va ruscha): tariflar, bepul sinov, chek qabul qilish, obuna havolasi va QR kod, qurilmaga mos ilova va qadamlar, do'st taklif qilish.
- **To'lov**: mijoz chek yuboradi, siz botda yoki panelda "Tasdiqlash"ni bosasiz, konfig o'zi boradi.
- **Mijozlar**: muddat uzaytirish, trafik qo'shish, to'xtatish. Muddati yoki trafigi tugagani o'zi uziladi.
- **Bir nechta server**: mijoz bitta obuna havolasida hammasini oladi. Server IP'si o'zgarsa, ilovada obunani yangilash kifoya.
- **Brend**: nom, rang, logotip va matnlar paneldan almashadi va yangilanishdan keyin saqlanadi.
- **Zaxira**: har kecha, parol kiritilsa shifrlangan holda adminga botdan ham boradi.

Protokol: VLESS + Reality.

## Talablar

Yangi, bo'sh VPS: Ubuntu 24.04+ yoki Debian 12+, root, ochiq IPv4. 1 GB RAM taxminiy minimum, o'lchanmagan.

| Port | Nima uchun |
|---|---|
| 443/tcp | VPN (Xray) |
| 8443/tcp | panel va obuna havolalari |
| 80/tcp | sertifikat olish |

Domen shart emas, lekin tavsiya qilinadi: IP o'zgarsa, obuna havolalari ishlayveradi. Uning A yozuvi serverga qarasin (Cloudflare'da kulrang bulut).

## O'rnatish

```
apt update && apt install -y git && git clone https://github.com/okebrat/BroVPN.git && cd BroVPN && bash install.sh
```

Keyin panelda (`https://DOMEN:8443`, login `admin`):

1. **Bot sozlamalari**: @BotFather bergan token va to'lov ma'lumoti. Botga `/id` deb yozib, chiqqan raqamni "Admin ID"ga kiriting.
2. **Tariflar**: kamida bitta tarif.
3. **Brend**: nom va yordam kontakti.

3x-ui tashqariga yopiq, faqat SSH orqali ochiladi. Kirish ma'lumotlari serverdagi `/root/brovpn-3x-ui.txt` faylida.

## Yangilash

```
cd BroVPN && git pull && bash update.sh
```

Baza, brend va sozlamalar joyida qoladi. Yangi versiya ishga tushmasa, eskisi bazasi bilan qaytariladi.

## Domenni almashtirish

```
bash domain.sh yangi-domen.uz
```

Eski domen ham ishlab turadi, mijozlarning havolasi uzilmaydi. Uni kamida bir necha oy saqlang.

## Yana server qo'shish

Ikkinchi VPS'ga faqat 3x-ui'ni HTTPS bilan o'rnating, API token oching va panelda "Serverlar" → "Server qo'shish"ni bosing. Hamma mijozlar yangi serverni o'zi oladi.

## Zaxiradan tiklash

```
bash restore.sh brovpn-....tar.gz.enc
```

Yangi serverga ko'chish: avval `install.sh`, keyin `restore.sh`. Serverdagi nusxalar: `/var/lib/brovpn/backups`.

## Qayerda nima turadi

| | |
|---|---|
| `/opt/brovpn` | kod, yangilanishda almashadi |
| `/var/lib/brovpn` | baza, logotip, zaxira nusxalar |
| `/etc/brovpn.env` | panel paroli va manzili |

Parolni almashtirish: `/etc/brovpn.env` ichida `PANEL_PASSWORD`, keyin `systemctl restart brovpn`. Xatolar: `journalctl -u brovpn -n 50`.

## Sinov

```
python3 tests/test_flow.py
```

Telegram va 3x-ui o'rniga soxta serverlar ishlatiladi, tashqariga hech narsa yuborilmaydi.

## Mas'uliyat

VPN xizmatini ko'rsatish yoki sotish ayrim davlatlarda litsenziya talab qiladi yoki cheklangan. Qonun talablarini o'zingiz tekshiring.

Litsenziya: MIT. 3x-ui alohida loyiha (GPL-3.0), uning kodi bu yerda yo'q, o'rnatuvchi uni rasmiy manbadan oladi.

Muallif: [okebrat](https://github.com/okebrat)
