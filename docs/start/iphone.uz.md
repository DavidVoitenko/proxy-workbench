---
layout: guide
lang: uz
title: "iPhone’ingiz uchun bitta mos usul"
description: "Ko‘pi bilan uchta qisqa savolga javob bering va iPhone yoki iPad’da bloklangan saytlarni ochishning bitta aniq usulini barcha qadamlari bilan oling."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# iPhone’ingiz uchun bitta mos usul

[English](iphone.md)

App Store’da o‘z ilovamiz yo‘q. Bepul sing-box ilovasiga profilimizni qo‘shing yoki qurilmadagi VPN’dan foydalaning. Boshqalarning serverlari uchun javob bermaymiz.

[sing-box · Sozlamali profil](iphone-auto-switch.uz.md) · [Ilovasiz va App Store’siz](iphone-built-in-vpn.uz.md) · [Proxy Workbench’ni bosh ekranga qo‘shish](iphone-home-screen.uz.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>Bepul serverlar haqida:</strong> ularni begona odamlar yuritadi va qaysi saytlarni ochganingizni ko‘radi. Bepul serverlar orqali bankingizni ochmang va parol kiritmang.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="{total} ta savoldan {done}-savol" data-done-label="Sizga mos usul tayyor" data-next-tpl="Sinab ko‘ring: {way}" data-announce-tpl="Tavsiya etilgan usul: {way}" data-reset-announce="Javoblar tozalandi. Birinchi savoldan boshlang." markdown="1">
<section class="iphone-picker plate" aria-label="iPhone uchun usul tanlang" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">2 ta savoldan 1-savol</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Boshidan boshlash</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Yoningizda kompyuter bormi?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Ha</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Yo‘q</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>O‘z kalitingiz yoki serveringiz bormi?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Ha</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Yo‘q</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Bu nima ekanini bilmayman</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Nimani ochmoqchisiz?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Brauzerdagi saytlarni</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Barcha ilovalarni</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Keyingi qadamni ko‘rish uchun yuqoridagi javobni bosing.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="bizning ro‘yxat bilan Hiddify" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizga eng mos usul</span></p>

## Hiddify va bizning ro‘yxat bir bosishda

Bu iPhone yoki iPad’dagi barcha ilovalar uchun ishlaydi, kompyuter kerak emas. App Store’dan bitta bepul ilova o‘rnatasiz va ochiq serverlar ro‘yxatimizni qo‘shasiz (u har 3 soatda tekshiriladi).

1. [App Store](https://apps.apple.com/app/id6596777532) orqali **Hiddify Proxy & VPN** ilovasini o‘rnating (ishlab chiquvchi: Holistic Resilience). U bepul va iOS yoki iPadOS 15.5 yoxud undan yangiroq versiyani talab qiladi.
2. Hiddify’ni oching. Birinchi marta ochganda **Region** (Hudud) bo‘limidan hozir turgan mamlakatingizni, u yo‘q bo‘lsa **Other** (Boshqa) bandini tanlang va **Start** (Boshlash) tugmasini bosing.
3. iPhone’da to‘liq serverlar ro‘yxatimizni qo‘shish uchun quyidagi bir bosishlik tugmani bosing (yoki [serverlar sahifasini](https://proxyworkbench.com/servers.uz.html) ochib, o‘zingizning mamlakatingizdan boshqa istalgan mamlakat qatoridagi **Hiddify** havolasini bosing). Hiddify ochilishiga ruxsat bering.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Ro‘yxatimizni Hiddify’ga qo‘shish</a></p>

4. Hiddify **Add profile?** (Profil qo‘shilsinmi?) deb so‘raydi. **OK** tugmasini bosing va ro‘yxat qo‘shilgunicha kuting.
5. Katta dumaloq **Tap to connect** (Ulanish uchun bosing) tugmasini bosing. Hiddify eng tez serverni o‘zi tanlaydi.
6. iPhone VPN konfiguratsiyasi haqida so‘raydi: **Allow** tugmasini bosing, keyin iPhone passcode kodini kiriting. Buni faqat bir marta qilasiz.
7. **Connected** (Ulangan) yozuvini kuting va kerakli sayt yoki ilovani oching.

Agar sayt baribir ochilmasa, Hiddify o‘z mamlakatingizdagi serverni tanlagan bo‘lishi mumkin: katta tugma ostidagi server kartasini bosing va boshqa mamlakatdagi serverni tanlang.

Agar bir bosishlik havola hech narsani ochmasa, [serverlar sahifasini](https://proxyworkbench.com/servers.uz.html) oching, **Nusxalash** (yoki uning yonidagi **oyna** havolasini bosib turib nusxalang), keyin Hiddify’da yuqori o‘ng burchakdagi **+** va **Clipboard** (Vaqtinchalik xotira) tugmalarini bosing. Keyinroq yangi ro‘yxat olish uchun profil kartasidagi ikki strelkali tugmani bosing. Hiddify’ni boshqa odamlar yaratadi va bu loyiha uni nazorat qilmaydi.

<div class="caution" role="note"><p>Bu bepul serverlarni begona odamlar yuritadi va qaysi saytlarni ochganingizni ko‘radi. Ular orqali parol kiritmang va bankingizni ochmang.</p></div>

Batafsil: [iPhone’da kompyutersiz bepul VPN](iphone-without-computer.uz.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Ishlamadimi?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Keyingi usulni sinash</button>
    <button type="button" class="station iphone-prev" hidden>Oldingi usul</button>
    <a class="iphone-alt-link" href="it-does-not-work.uz.html" hidden>Yordam qo‘llanmasini ochish</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizga eng mos usul</span></p>

## Karing (Hiddify ishlamasa, ikkinchi ilova)

App Store’ingizda Hiddify bo‘lmasa, u ulanmasa yoki quyidagi iPhone Shortcuts avtomatlashtirishini xohlasangiz, **Karing** ilovasidan foydalaning. Karing bepul (ishlab chiquvchi: Supernova Nebula LLC, iOS yoki iPadOS 15.0 yoxud undan yangiroq).

1. App Store’dan [Karing](https://apps.apple.com/app/id6472431552) ilovasini o‘rnating.
2. iPhone’da [serverlar sahifasini](https://proxyworkbench.com/servers.uz.html) oching va kerakli mamlakat qatoridagi **Nusxalash** tugmasini bosing (o‘z mamlakatingizdan boshqasini tanlang). GitHub ochilmasa, yonidagi **oyna** havolasini barmog‘ingiz bilan bosib turing va undan nusxa oling.
3. Karing’ni oching va **Accept & Continue** tugmasini bosing. Tilingizni tanlang va yuqori o‘ng burchakdagi **Next** tugmasini bosing. **Country Or Region** bo‘limida hozir turgan mamlakatingizni tanlang. Boshqa hech narsani o‘zgartirmay, **Next**, oxirgi ekranda esa **Done** tugmasini bosing. Ro‘yxat qo‘shish menyusi o‘zi ochiladi.
4. **Import From Clipboard** tugmasini bosing va iPhone so‘rasa, joylashtirishga ruxsat bering.
5. **Add Profile Link** ekranida manzil allaqachon yozilgan bo‘ladi. **Remark** maydoni bo‘sh bo‘lsa, unga istalgan nom yozing. Yuqori o‘ng burchakdagi tasdiq belgisini bosing, **Added successfully** yozuvini kuting va **Ok** tugmasini bosing.
6. Asosiy ekranga qaytish uchun yuqori chap burchakdagi strelkani, keyin pastdagi qizil qalqonli dumaloq tugmani bosing. iPhone VPN konfiguratsiyasi haqida so‘rasa, **Allow** tugmasini bosing va passcode kodini kiriting.
7. Qalqon yashil rangga kirgach, kerakli sayt yoki ilovani oching.

VPN’ni o‘chirish uchun o‘sha qalqonni bosing. Karing ro‘yxatni har 12 soatda o‘zi yangilaydi. Qo‘lda yangilash uchun **My Profiles** bo‘limini oching va strelkali bulut belgisini bosing. Pulli soxta nusxani o‘rnatmaslik uchun App Store’da ishlab chiquvchi nomini (Supernova Nebula LLC) tekshiring.

<div class="caution" role="note"><p>Bu bepul serverlarni begona odamlar yuritadi va qaysi saytlarni ochganingizni ko‘radi. Ular orqali parol kiritmang va bankingizni ochmang.</p></div>

Batafsil: [iPhone’da kompyutersiz bepul VPN](iphone-without-computer.uz.md#app-storeingizda-hiddify-bolmasa).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Ishlamadimi?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Keyingi usulni sinash</button>
    <button type="button" class="station iphone-prev" hidden>Oldingi usul</button>
    <a class="iphone-alt-link" href="it-does-not-work.uz.html" hidden>Yordam qo‘llanmasini ochish</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="o‘z kalitingiz" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizga eng mos usul</span></p>

## O‘z kalitingiz yoki serveringiz

Agar sizda server havolasi (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) yoki `https://` obunasi allaqachon bo‘lsa, uni to‘g‘ridan-to‘g‘ri iPhone’ga qo‘shing. Bu kompyutersiz ishlaydi va uydan chiqqaningizda ham ishlashda davom etadi.

1. Butun qatorni birinchi harfidan oxirgi harfigacha nusxalang.
2. [App Store](https://apps.apple.com/app/id6596777532) orqali **Hiddify Proxy & VPN** ilovasini o‘rnating (ishlab chiquvchi: Holistic Resilience). App Store’ingizda u bo‘lmasa, [Karing](https://apps.apple.com/app/id6472431552) ilovasini o‘rnating (ishlab chiquvchi: Supernova Nebula LLC).
3. Hiddify’da yuqori o‘ng burchakdagi **+** va **Clipboard** tugmalarini bosing (so‘rasa, joylashtirishga ruxsat bering). Karing’da **My Profiles** (yoki qo‘shish menyusini) oching, **Import From Clipboard** tugmasini bosing, **Remark** bo‘sh bo‘lsa nom yozing va yuqori o‘ng burchakdagi tasdiq belgisini bosing.
4. Katta ulanish tugmasini (Karing’da dumaloq qalqonni) bosing. iPhone VPN konfiguratsiyasi haqida so‘rasa, **Allow** tugmasini bosing va passcode kodini kiriting.
5. Kerakli sayt yoki ilovani oching.

**Login va parolli pulli proksingiz bormi yoki kompyuter QR-kod tayyorlashini xohlaysizmi?** Kompyuterda Proxy Workbench’ni oching (dastur hozircha inglizcha), **Internet**ni tanlang, **I have my own proxy** (O‘z proksim bor) tugmasini bosing, qatorni joylashtiring va **Check and connect** (Tekshirish va ulanish)ni bosing. Keyin **All ways and settings** (Barcha usullar va sozlamalar), **Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol yoki routerni ulash), **iPhone va Apple TV** va **With my server** (Mening serverim bilan)ni bosing. iPhone kamerasini kodga qarating va sahifadagi ko‘rsatmalarga amal qiling.

Havolangizni hech kimga bermang: u bor har bir kishi serveringizdan foydalana oladi. Xosting kompaniyasi yoki proksi sotuvchisi trafik qayerga ketayotganini ko‘radi. Qo‘llanmalar: [O‘z serveringizni ulang](i-have-a-key.uz.md) · [O‘z proksim orqali ulanish](own-proxy.uz.md) · [O‘z serveringizni sozlash](own-server.uz.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Ishlamadimi?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Keyingi usulni sinash</button>
    <button type="button" class="station iphone-prev" hidden>Oldingi usul</button>
    <a class="iphone-alt-link" href="it-does-not-work.uz.html" hidden>Yordam qo‘llanmasini ochish</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="shu Wi-Fi’dagi kompyuter" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizga eng mos usul</span></p>

## Shu Wi-Fi’dagi kompyuter orqali (bitta QR-kod)

iPhone’ga hech qanday ilova o‘rnatish shart emas. Kompyuteringiz yoqiq turadi va VPN ulanishini uy Wi-Fi tarmog‘i orqali Safari va ko‘pchilik ilovalarga ulashadi. Hali Proxy Workbench yo‘qmi? [Kompyuteringiz uchun yuklab oling](https://proxyworkbench.com/download.uz.html).

1. Kompyuterda Proxy Workbench’ni oching (dastur hozircha inglizcha), **Internet**ni tanlang, **Connect** (Ulanish)ni bosing va **You are connected** (Ulandingiz) yozuvini kuting.
2. **All ways and settings** (Barcha usullar va sozlamalar), keyin **Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol yoki routerni ulash), **iPhone va Apple TV** va **Without apps, over this Wi-Fi** (Ilovalarsiz, shu Wi-Fi orqali)ni bosing. QR-kod ko‘rinadi.
3. iPhone kamerasini kodga qarating va sahifani oching. O‘sha sahifada **Copy the address** (Manzilni nusxalash) tugmasini bosing.
4. iPhone’da **Settings → Wi-Fi** bo‘limini oching va tarmog‘ingiz yonidagi “i” belgisini bosing.
5. Eng pastda **Configure Proxy** bo‘limini oching, **Automatic** ni tanlang, manzilni **URL** maydoniga joylashtiring va **Save** tugmasini bosing.
6. Telefondagi sahifaga qayting va **Check** (Tekshirish) tugmasini bosing.

**Bilish foydali:** qo‘ng‘iroqlar, o‘yinlar, pochta va ayrim messenjerlar kompyuterni chetlab o‘tadi (Telegram uchun o‘sha sahifada alohida tugma bor). Bir vaqtning o‘zida 8 tagacha qurilma ulanishi mumkin. Kompyuter o‘chsa yoki taxminan bir yarim daqiqa aloqani yo‘qotsa, iPhone bildirmasdan to‘g‘ridan-to‘g‘ri internetga qaytadi. **Ishingiz tugagach, Configure Proxy’ni yana Off holatiga qaytaring**, aks holda kompyuter o‘chiq paytda saytlar ochilmay qoladi.

<div class="caution" role="note"><p>Agar kompyuter bepul serverlardan foydalansa, ularni begona odamlar yuritadi va qaysi saytlarni ochganingizni ko‘radi. Ular orqali parol kiritmang va bankingizni ochmang.</p></div>

Batafsil: [iPhone’ni ulash: uchta usul](phone-iphone.uz.md#2-ilovalarsiz-shu-wi-fi-orqali).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Ishlamadimi?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Keyingi usulni sinash</button>
    <button type="button" class="station iphone-prev" hidden>Oldingi usul</button>
    <a class="iphone-alt-link" href="it-does-not-work.uz.html" hidden>Yordam qo‘llanmasini ochish</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="uy shlyuzi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizga eng mos usul</span></p>

## Uy shlyuzi (barcha ilovalar, iPhone’ga ilova o‘rnatmasdan)

Bu uyda doim yoqiq turadigan va routerga Ethernet kabeli bilan ulangan Linux kompyuter uchun (Docker o‘rnatilgan NAS, Raspberry Pi yoki mini kompyuter; [talablar](home-gateway.uz.md#menga-mos-keladimi)ga qarang). Linux kompyuterdagi Wi-Fi ishlamaydi, Windows va Mac’dagi Docker esa konteynerga uy tarmog‘ida o‘z manzilini bera olmaydi. iPhone’ga hech narsa o‘rnatilmaydi, uy Wi-Fi’ida bo‘lganingizda barcha ilovalarning IPv4 trafigi shlyuz orqali o‘tadi (trafik chetlab o‘tmasligi uchun routerda IPv6 ni o‘chiring).

1. Linux kompyuteringizdagi papkaga [compose.gateway.yml](../../compose.gateway.yml) faylini yuklab oling.
2. Uning yonida `ip route` natijasidagi qiymatlar bilan `.env` faylini yarating (qiymatlarni yakka qo‘shtirnoq ichiga oling):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   O‘z kalitingiz yoki obunangiz bormi? Uni `PW_VPN_KEY='...'` ga yozing va `PW_VPN_STRANGERS` qatorini olib tashlang.
3. Konteynerni ishga tushiring: `docker compose -f compose.gateway.yml up -d`.
4. `docker compose -f compose.gateway.yml ps` buyrug‘i `healthy` ko‘rsatishini kuting.
5. iPhone uchun aniq raqamlarni chiqaring:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Routeringiz IPv6 berayotgan bo‘lsa, avval router sozlamalarida IPv6 ni o‘chiring, aks holda trafikning bir qismi VPN’ni chetlab o‘tadi.

6. iPhone’da **Settings → Wi-Fi** bo‘limini oching va uy tarmog‘ingiz yonidagi “i” belgisini bosing. **Configure IP** ni oching, **Manual** ni tanlang, yuqoridagi natijadan **IP Address**, **Subnet Mask** va **Router** qiymatlarini kiriting va **Save** tugmasini bosing. Keyin **Configure DNS** ni oching, **Manual** ni tanlang, eski DNS yozuvlarini o‘chiring, natijadagi **DNS** manzilini qo‘shing va **Save** tugmasini bosing.

Uydan chiqqaningizda yoki oddiy internetni qaytarmoqchi bo‘lganingizda **Configure IP** va **Configure DNS** ni yana **Automatic** holatiga qaytaring. Birorta VPN server javob bermasa, IPv4 trafigi to‘g‘ridan-to‘g‘ri chiqib ketish o‘rniga to‘xtaydi (routerda IPv6 o‘chiq bo‘lsa, hech narsa to‘g‘ridan-to‘g‘ri chiqmaydi).

<div class="caution" role="note"><p><code>PW_VPN_STRANGERS='yes'</code> bilan serverlarni begona odamlar yuritadi va qaysi saytlarni ochganingizni ko‘radi (manzilni yashirish yoqilmagan bo‘lsa, ro‘yxatimizdagi banklar, to‘lov xizmatlari, sotuvchi kabinetlari va davlat xizmatlari to‘g‘ridan-to‘g‘ri ochiladi). Bepul serverlar orqali parol kiritmang va bankingizni ochmang.</p></div>

Batafsil: [Butun uy uchun VPN: konsol, televizor, iPhone](home-gateway.uz.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Ishlamadimi?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Keyingi usulni sinash</button>
    <button type="button" class="station iphone-prev" hidden>Oldingi usul</button>
    <a class="iphone-alt-link" href="it-does-not-work.uz.html" hidden>Yordam qo‘llanmasini ochish</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## O‘zi yoqilsin

Apple’ning **Shortcuts** ilovasi va **Karing** yordamida tanlangan ilovani ochganingizda iPhone VPN’ni o‘zi ishga tushirishini sozlashingiz mumkin. iOS VPN konfiguratsiyasini saqlashi uchun avval Karing ichida kamida bir marta qo‘lda ulaning.

1. iPhone’da **Shortcuts** ilovasini oching va pastdagi **Automation** bo‘limiga o‘ting.
2. Yangi avtomatlashtirish yaratish uchun **+** tugmasini bosing, keyin **App** ni tanlang.
3. Kerakli ilovani tanlang, **Is Opened** belgilangan qolsin, **Run Immediately** ni tanlang va **Next** tugmasini bosing.
4. **New Blank Automation** tugmasini bosing, **Karing** ni qidiring, uning VPN kalit amalini qo‘shing va **ON** kalitini yoqilgan holatga o‘tkazing.
5. **Done** tugmasini bosing. Endi o‘sha ilova ochilganda Karing ulanishga harakat qiladi. Ilovadan chiqqaningizda VPN’ni o‘chirish uchun **Is Closed** va kaliti o‘chiq holatdagi ikkinchi avtomatlashtirish yarating.

**Doim ulangan holda saqlash (Connect On Demand):** Karing iOS’ning **Connect On Demand** funksiyasini ham qo‘llab-quvvatlaydi. **Settings → VPN** bo‘limini oching, **Karing** yonidagi “i” belgisini bosing va **Connect On Demand** ni (yoki Karing ichida **Always keep connected** ni) yoqing.

**Hiddify haqida:** Hiddify ilova ochilganda VPN’ni yoqish uchun iOS Shortcuts amaliga ega emas, chunki uning iOS tunneli ilovaning ichidan ishga tushiriladi (sozlamalarida faqat uzilishdan keyin qayta ulanish uchun **Always-on VPN** bor). Agar ma’lum bir ilovani ochganda VPN o‘zi ishga tushishini istasangiz, **Karing** dan foydalaning. Ba’zi iOS versiyalarida Karing’ning Shortcuts kaliti holatni yangilay olmasligi mumkin: shunday bo‘lsa, qalqonni Karing ichida yoqing.

</section>

iPhone haqida boshqa qo‘llanmalar: [barcha beshta bepul ilova](iphone-apps.uz.md) · [eski iPhone (iOS 12–14)](iphone-old.uz.md) · [Wi-Fi yoki ilova bo‘yicha avtoyoqish](iphone-auto-vpn.uz.md) · [bitta ilova uchun VPN’ni chetlab o‘tish](iphone-exclude-app.uz.md) · [iOS yangilanishidan keyin ishlamay qoldi](iphone-after-update.uz.md) · [shifrlangan DNS va Wi-Fi proksi](iphone-dns-proxy.uz.md).

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
