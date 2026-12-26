---
layout: guide
lang: uz
title: "Android telefonda bloklangan saytlarni ochish"
description: "Bitta ilovani o‘rnating va bitta tugmani bosing. Kompyuter ham, hisob ham kerak emas."
entrance: open
order: 2
---

# Android telefonda bloklangan saytlarni ochish

[English](phone-android.md)

Telefonlar uchun o‘zining bepul Workbench VPN ilovasi bor. Kompyuter ham, hisob ham kerak emas. U Android 10 yoki undan yangi versiyali telefonlar va [planshetlar](tablet.uz.md) uchun mo‘ljallangan.

**Kerakli tugma: Ulanish**

## Nima qilish kerak

1. Telefonda [yuklab olish sahifasini](https://proxyworkbench.com/download.uz.html#android) oching va Android fayliga, `.apk` ga teging. Faylni faqat shu yerdan oling, hech qachon suhbatdan olmang. Asosiy fayl (`ARM64`) deyarli barcha telefonlarga tushadi. O‘rnatilmayaptimi? [Nima qilish kerakligini](#does-not-install) ko‘ring.
2. Faylni oching. Android brauzeringiz ilovalarni o‘rnatishiga ruxsat berishni so‘raydi. Ruxsat bering va **O‘rnatish** tugmasini bosing.
3. **Workbench VPN** ilovasini oching, **Boshlash**, keyin **Ulanish**ni bosing. Ilova begonalarning serverlari haqida ogohlantiradi: **Tushundim, ulanish**ni bosing. Saytlaringiz ular orqali o‘tishini istamasangiz, uning o‘rniga **Begonalar serverlarisiz**ni bosing.
4. Android ilova trafigingizni kuzatishi mumkinligi haqida ogohlantiradi. Barcha VPN ilovalari haqida shunday deydi, chunki barcha trafik ilova orqali o‘tadi. Bepul server egasi qaysi saytlarni ochganingizni ko‘rishi mumkin. Bu sizga ma’qul bo‘lsa, rozilik bering.
5. **Ulangan** yozuvini ko‘rsangiz, avval ochilmagan saytni oching.

<img src="../assets/screenshots/open/android-on.webp" alt="Telefondagi Workbench VPN: Ulandi yozuvi, mamlakat va tezlik" width="260">

**Bilish kerak bo‘lgan narsa.** Bepul serverlar begonalarga tegishli, egasi qaysi saytlarni ochganingizni ko‘rishi mumkin. Saytlar va videolar uchun bo‘ladi, parollar va bank ishlari uchun ulardan foydalanmaganingiz ma’qul. Ilova serversiz usuldan foydalanganda internet provayderingiz ham qaysi saytlarni ochganingizni ko‘radi.

## Ilova yana nimalar qila oladi

<p><img src="../assets/screenshots/open/android-countries.webp" alt="Mamlakatlar sahifasi: Eng tez va ro‘yxat, chiziqlar har bir mamlakat qanchalik tez javob berishini ko‘rsatadi" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="O‘z serverim yoki proksim sahifasi va Tekshirish va ulanish tugmasi" width="260"></p>

- **Boshqa mamlakat.** Pastdagi **Mamlakatlar** tugmasini bosing va tanlang. Dastlab **Eng tez** tanlangan bo‘ladi. [Bu haqda batafsil](choose-country.uz.md)
- **Nima uchun.** Asosiy sahifada mamlakat ostidagi **Nima uchun: hammasi** tugmasini bosing va **Hammasi**, **Video** (avval tezroq serverlarni tanlaydi), **Qo‘ng‘iroqlar** (barqaror ovoz), **O‘yinlar** (eng tez javob) yoki **Sun’iy intellekt** (**Sun’iy intellekt xizmatlari**dagi xizmatlardan foydalanadi)ni tanlang. Ilova bir nechta serverni solishtiradi. Mobil internetda video tezligini tekshirish har bir server uchun ko‘pi bilan 1 MB sarflaydi va tegishingizni kutadi. Ilova serverni almashtirsa ham tanlovingiz saqlanadi. Mos server topilmasa, odatdagidek ulanadi va bu haqda xabar beradi.
- **Server yaxshimi?** **Yana → Tezlik va manzil**ni, keyin **Tekshirish**ni bosing. [So‘zlar nimani anglatadi](check-connection.uz.md)
- **Bu server orqali nimalar ochiladi.** **Yana**, keyin **Ochilgan saytlar**ni bosing. Ilova YouTube, Telegram, Instagram, sun’iy intellekt xizmatlari va boshqalarni tekshiradi. Ochilmaganini bosing, u saytni ochadigan serverni qidiradi.
- **Himoya.** **Yana**, keyin **Himoya**ni bosing. **Oddiy**ni (bitta server), **Yopiq**ni (ortida Cloudflare WARP turgan server, shunda server egasi saytlaringizni, Cloudflare esa manzilingizni ko‘rmaydi) yoki **Ikki karra**ni (ikki mamlakatda ikkita server) tanlang. [Bu haqda batafsil](../vpn/double-protection.md)
- **Faqat ruxsat berilgan saytlar ochiladigan tarmoqlar.** **Yana**, keyin **Yopiq tarmoqlar**ni bosing. Shunday tarmoqda ekaningizni va serverlar zaxirasi tayyorligini ko‘rasiz. [Bu haqda batafsil](allowed-sites-only.uz.md)
- **Televizor yoki konsol bilan ulashing.** Server orqali ulangan paytda asosiy sahifadagi **VPNni televizorga ulashish** (yoki **Yana**, keyin **VPNni ulashish**) tugmasini bosib, telefon VPNini Wi-Fi yoki ulanish nuqtasi orqali PlayStation, Switch, noutbuk, planshet yoki proksi menyusi bor televizorga bering. [Nega oddiy ulanish nuqtasi VPNni chetlab o‘tadi](android-hotspot-vpn.uz.md) · [Bu haqda batafsil](tv-console-router.uz.md)
- **Bankni VPNdan tashqarida qoldiring.** **Yana**, keyin **VPN’dan foydalanadigan ilovalar**ni bosing va ro‘yxatda bank ilovasini o‘chirib qo‘ying. Telefondagi barcha ilovalar shu yerda, qidiruv ularni nomi bo‘yicha topadi.
- **Android Auto, xabarlar, Wi-Fi qo‘ng‘iroqlar va to‘lovlar.** Ular VPN yoqilganida ko‘pincha buziladi. Ulangandan keyin asosiy sahifa bir marta ularni VPN’dan tashqarida qoldirishni so‘raydi: **VPN’dan tashqariga chiqarish**ni bosing. **Faqat to‘silganlar** rejimida ular o‘zlari VPN’dan tashqarida o‘tadi. [Aynan nima va qachon](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **O‘yinlar va qo‘ng‘iroqlar.** **Yana**, keyin **O‘yinlar va qo‘ng‘iroqlar**ni bosing. Qo‘ng‘iroq va o‘yinlar uchun server javob vaqtini hamda yo‘qolgan paketlarni ko‘rasiz, kechikishi pastroq va yo‘qotishlari kamroq server qidirishingiz, shuningdek faqat tanlangan o‘yinga VPNdan foydalanishga ruxsat berishingiz mumkin. VPN kechikishni kamdan-kam kamaytiradi; o‘yin yoki serverlari bloklanganida yordam beradi.
- **O‘z proksingiz.** **Yana**, keyin **O‘z serveringiz yoki proksi**ni bosing. Sotuvchi bergan qatorni qo‘ying va **Tekshirib ulanish**ni bosing. [Bu haqda batafsil](own-proxy.uz.md)
- **ChatGPT va boshqa sun’iy intellekt xizmatlari.** **Yana**, keyin **Sun’iy intellekt xizmatlari**ni bosing. Keraklilarini tanlang, ilova ular qabul qiladigan serverni qidiradi. [Bu haqda batafsil](ai-services.uz.md)
- **O‘zi yoqilsin.** **Yana**, keyin **Avtomatik yoqish**ni bosing. Sahifada Android sozlamalaridagi uch qadam ko‘rsatiladi.
- **Notanish Wi-Fi tarmog‘ida yoqilsin.** **Yana → Avtomatik yoqish → Begona Wi-Fi’da yoqish** bo‘limida (dastlab o‘chiq), **Bu uy tarmog‘i** deb belgilanmagan har qanday Wi-Fi tarmog‘ida VPN oxirgi mamlakat, himoya va sayt sozlamalaringiz bilan avtomatik ulanadi. Mobil tarmoqlar uchun alohida tugma bor. Tarmoqlar joylashuv ruxsatisiz va Wi-Fi nomlarisiz aniqlanadi, marshrutizatoringizni almashtirsangiz **Bu uy tarmog‘i**ni qayta belgilang. Qo‘lda o‘chirilgan VPN tarmoq o‘zgarmaguncha o‘chiq turadi, tizimga kirish sahifasi bor Wi-Fi esa tizimga kirguningizcha kutadi. Ilova yopiq paytda Androidning doimiy yoqilgan VPNi ishonchliroq; batareya cheklovlarisiz ilova fonda ham ishga tushishi mumkin. Android bunga yo‘l qo‘ymasa, bitta **Ulanish** tugmasi bor bildirishnoma chiqadi.
- **Vaqtincha to‘xtatish va avtomatik o‘chirish.** Ulangan paytda **Tanaffus**ni bosing. VPN 5 daqiqa, 15 daqiqa yoki 1 soatga o‘chib, keyin avtomatik qayta yoqiladi. Yoki **Bir soatdan keyin o‘chirish**ni tanlang.
- **Bildirishnoma tugmalari.** Ulangan paytda bildirishnomada **Uzish**, **Boshqa server** va **Tanaffus** (15 daqiqa) tugmalari bor. Telefon qulflangan bo‘lsa, **Uzish** va **Tanaffus** uchun PIN-kod yoki barmoq izi kerak (Android 12 va undan yangisida).
- **Bosh ekran vidjeti.** Holatni ko‘rish va VPNni yoqib-o‘chirish uchun **Yana → Avtomatik yoqish → Bosh ekranga tugma qo‘shish** orqali 2x1 tugmani qo‘shing.
- **Yaqinda tanlangan mamlakatlar.** Asosiy sahifada oxirgi uch mamlakat bayrog‘idan birini bosib ulaning; olib tashlash uchun bosib turing.
- **Ilovani yoningizdagi odamga bering.** **Yana**, keyin **Ilovani ulashish**ni bosing. Kod ishlashi uchun boshqa telefonda internet bo‘lishi kerak. Internet bo‘lmasa, shu sahifada <b>GitHub ochilmayaptimi?</b>ni bosing, keyin **Wi-Fi orqali ulashish** yoki **Fayl qilib yuborish**ni bosing.
- **Boshqa telefonga ko‘chirish.** **Yana**, keyin **Boshqa telefonga ko‘chirish**ni bosing (yoki yangi o‘rnatishning birinchi sahifasida **Bu ilova menda bor**ni tanlang). Quyiga qarang.
- **Manzilingiz doim yashirilsin.** **Yana → Tajribali foydalanuvchilar uchun → Qaysi saytlar VPNdan foydalanadi**ni bosing va **Manzilimni doim yashirish**ni yoqing. Shunda saytlar faqat server orqali ochiladi. Android ilovani o‘zi yopib qo‘ysa, saytlar manzilingizni yana ko‘radi. Android VPN sozlamalaridagi **VPNsiz ulanishlarni bloklash** bunga yo‘l qo‘ymaydi.
- **Hammasi joyidami.** Telefon, tarmoq va ilovani bir bosishda tekshirish hamda shaxsiy ma’lumotlarsiz hisobotni nusxalash uchun **Yana → Yordam → Hammasi joyidami**ni bosing. [Bu haqda batafsil](it-does-not-work.uz.md#hammasi-joyidami)
- **Yangi versiyalarni olish.** Ilova o‘zini yangilaydi. Ba’zan Android tasdiqlashingizni so‘raydi. Yangilanish haqida hammasi **Yana → Tajribali foydalanuvchilar uchun → Yangilash** bo‘limida (yangilanish tayyor bo‘lsa **Yana → Yangilash**da) ko‘rsatilgan.
- **Boshqa ilova uchun bepul proksilar.** **Yana**, keyin **Bepul proksilar**ni bosing. [Bu haqda batafsil](find-free-proxies.uz.md#android-telefonda)
- **Ko‘zga tashlanmaydigan ilova.** **Yana → Ko‘zga tashlanmaydigan ilova** bo‘limida bosh ekranda oddiy belgi va nomni (Kalkulyator, Eslatmalar, Ob-havo yoki Soat) tanlashingiz, telefon PIN-kodi, chizma, barmoq izi yoki yuz bilan qulfni yoqishingiz, yoxud saqlangan ma’lumotlarni o‘chirib ilovani yopish uchun **Hammasini o‘chirish**ni bosishingiz mumkin. Android haqiqiy nomni Android sozlamalarida, VPN ulanganda holat satrida VPN belgisini va tizim talab qiladigan xabarni baribir ko‘rsatadi.
- **Tilingiz.** Ilova 24 tilda ishlaydi va telefon tiliga moslashadi. **Yana → Til va mavzu** faqat ilovaning tilini o‘zgartiradi.

**O‘rnatgandan keyin.** 2-qadamda bergan ruxsatni bekor qiling: telefon sozlamalarida “noma’lum ilovalar” deb qidiring, brauzeringizni tanlang va ruxsatni o‘chiring.

**Ilova nimalar qilishi mumkin.** Kamera: faqat kodni skanerlash uchun, Android avval so‘raydi. Telefon qulfi: faqat ilova qulfini yoqsangiz. Ilovalarni o‘rnatish: faqat o‘z yangilanishlarini. Kontaktlar, joylashuv, fayllar yoki xabarlarni so‘ramaydi.

## Boshqa telefonga ko‘chirish

Bir qadamda o‘z serverlaringiz nomlari bilan, tanlagan mamlakat va himoya darajasi, tanlangan va yashirilgan serverlar, ilova va sayt qoidalari, manzilni almashtirish sozlamasi, til va mavzu ko‘chadi. Ommaviy ro‘yxatlar, tekshiruv natijalari, qaydlar va qurilma ro‘yxatga olishlari (Cloudflare ham) eski telefonda qoladi.

1. Eski telefonda **Yana → Boshqa telefonga ko‘chirish**ni oching (**Yana → Yordam** ichida ham bor), **Bu telefondan yuborish**ni bosing va **Ekrandagi kod**, **Fayl** yoki **Internetsiz Wi-Fi orqali**ni tanlang. Ilova bir martalik ibora tuzib, uni bir marta ko‘rsatadi.
2. Yangi telefonda birinchi sahifadagi **Bu ilova menda bor**ni bosing (yoki **Yana → Boshqa telefonga ko‘chirish → Bu telefonga olish**ni oching), keyin kodni skanerlang yoki faylni ochib iborani kiriting.
3. Nimalar kelishini o‘qing, keyin **Bu telefondagi hammasini almashtirish** yoki **Bor narsalarga qo‘shish**ni tanlang. Ko‘chirishdan keyin hech narsa o‘z-o‘zidan ulanmaydi.

Faylni hech qachon iborasi bilan birga yubormang. Eski ilova yangi ko‘chirish kodlarini xushmuomalalik bilan rad etadi. Xuddi shu `.pwopen` faylni kompyuter dasturida ham ochish mumkin: o‘z serverlaringizni import qiladi, telefon sozlamalarini esa xatosiz tashlab ketadi.

<a id="does-not-install"></a>

## Fayl o‘rnatilmayapti

Telefonda nima yozilganiga qarang.

- **“Paketni tahlil qilishda muammo yuz berdi”.** Ko‘pincha telefon juda eski bo‘ladi. **Sozlamalar**, keyin **Telefon haqida** bo‘limini oching: Android 10 yoki undan yangi versiya kerak. Eski versiyada ilova ishlamaydi, lekin telefonni [kompyuter orqali ulash](tv-console-router.uz.md) mumkin. Agar Android versiyasi mos kelsa, fayl to‘liq yuklanmagan: uni o‘chirib, qayta yuklab oling.
- **“Ilova telefoningizga mos kelmaganligi uchun uni o‘rnatib bo‘lmadi”.** Bu noto‘g‘ri fayl. [Yuklab olish sahifasidagi](https://proxyworkbench.com/download.uz.html#android) katta tugmani bosing: u fayl deyarli barcha telefonlarga tushadi. U ham o‘rnatilmasa, telefon eski yoki TV pristavka bo‘lsa, tugma ostidagi boshqa fayllarni ochib `ARMv7` ni tanlang. Chromebook yoki emulyator uchun `x86-64` kerak.
- **“Paket mavjud paket bilan zid kelganligi uchun ilovani o‘rnatib bo‘lmadi”.** Telefonda boshqa joydan olingan Workbench VPN allaqachon bor. Uni o‘chirib, bizning sahifamizdagi faylni o‘rnating.
- **Samsung telefoni o‘rnatishga yoki yangilashga ruxsat bermayapti.** Auto Blocker himoyasi xalaqit beryapti. **Sozlamalar**, keyin **Xavfsizlik va maxfiylik**, keyin **Auto Blocker** bo‘limini oching. Uni o‘chiring, ilovani o‘rnating va yana yoqib qo‘ying.
- **Telefon bu manbadan ilova o‘rnatish mumkin emasligini aytmoqda.** Shu xabarda **Sozlamalar** tugmasini bosing va brauzerga o‘rnatishga ruxsat bering. Keyin ruxsatni qaytarib oling.
- **Telefon kuttiradi yoki do‘kondan tashqari ilovani bloklaydi.** Kompyuterdagi Proxy Workbench’dan USB orqali [telefonga kabel bilan o‘rnatish](#by-cable) mumkin.
- **Joy yetmayapti.** Kamida 200 MB joy bo‘shating.

Hech narsa yordam bermadimi? [Bizga yozing](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose): telefon modeli, Android versiyasi va ekrandagi yozuvlar.

<a id="by-cable"></a>

## Telefonga kabel bilan o‘rnatish

Google [Android Developer Verification](https://developer.android.com/developer-verification) tizimini joriy qildi (dastlab 2026-yilda ayrim hududlarda, 2027-yilda esa butun dunyo bo‘ylab kengaytiriladi). Android Google Play’dan tashqaridagi `.apk` faylni tekshirishni so‘raganda ikkita yo‘lingiz bor:

1. Android tasdiqlanmagan ilovalar uchun kengaytirilgan o‘rnatish jarayonini taklif qilsa, Dasturchi parametrlarida bir martalik sozlashni (kutish muddati bilan birga) bajaring va `.apk` faylni yuklab olish sahifamizdan o‘rnating. U yerda doim SHA-256 ni tekshiring va zararli dastur ogohlantirishlarini hech qachon o‘chirmang.
2. Kutish muddatisiz kompyuterdan USB kabel orqali o‘rnatish uchun quyidagi qadamlarni bajaring. Google `adb` orqali USB o‘rnatishni avvalgidek ochiq qoldirgan.

Kompyuteringizdagi Proxy Workbench’da **All ways and settings → Phone and other devices → Android phone** (Barcha usullar va sozlamalar → Telefon va boshqa qurilmalar → Android telefon) bo‘limini oching, keyin **Install on the phone by cable** (Telefonga kabel bilan o‘rnatish) tugmasini bosing. Karta telefonni kuzatib, qaysi bosqichda ekaningizni ko‘rsatadi.

1. **Telefonni kabel bilan ulang.** Faqat quvvat emas, ma’lumot uzatadigan USB kabeldan foydalaning.
2. **USB orqali nosozliklarni tuzatishni yoqing.**
   - **Android:** **Sozlamalar → Telefon haqida** → **Tuzilish raqami**ga 7 marta bosing → **Sozlamalar → Tizim → Dasturchi parametrlari**ga qayting → **USB orqali nosozliklarni tuzatish**ni yoqing.
   - **Samsung:** **Sozlamalar → Telefon haqida → Dasturiy ta’minot ma’lumotlari** → **Tuzilish raqami**ga 7 marta bosing, keyin **Dasturchi parametrlari → USB orqali nosozliklarni tuzatish** (Samsung o‘rnatishni bloklasa, **Xavfsizlik va maxfiylik** bo‘limida **Auto Blocker**ni o‘chiring).
   - **Xiaomi:** **Sozlamalar → Telefon haqida** → **OT versiyasi**ga 7 marta bosing, keyin **Qo‘shimcha sozlamalar → Dasturchi parametrlari** → **USB orqali nosozliklarni tuzatish** va **USB orqali o‘rnatish**ni yoqing.
3. **Telefonda bu kompyuterga ruxsat bering.** Ekranni qulfdan chiqaring va telefon USB orqali nosozliklarni tuzatish haqida so‘raganda **Ruxsat berish**ni bosing.
4. **Install (O‘rnatish) tugmasini bosing.** Dastur telefondan protsessor turini so‘raydi, faqat tugmani bosganingizdan keyin mos keladigan APK faylni yuklab oladi hamda SHA-256 ni va loyiha imzolash sertifikatini tekshiradi.

Kompyuterda Android Platform Tools (`adb`) bo‘lmasa, karta rasmiy Google havolasini ko‘rsatadi ([developer.android.com/tools/releases/platform-tools](https://developer.android.com/tools/releases/platform-tools)). ZIP arxivni yuklab oling, ichida `platform-tools` papkasi bo‘ladigan qilib **Downloads** (Yuklanmalar) papkasiga oching va **Check again** (Qayta tekshirish) tugmasini bosing (yoki `platform-tools` papkasini standart Android SDK papkasiga joylashtiring: Windows’da `%USERPROFILE%\AppData\Local\Android\Sdk\`, macOS’da `~/Library/Android/sdk/`, Linux’da `~/Android/Sdk/`). Dastur `adb` ni hech qachon yashirincha yuklab olmaydi.

Telefonda Android 10 yoki undan yangi versiya bo‘lishi kerak. Xuddi shu yoki undan yangiroq versiya allaqachon o‘rnatilgan bo‘lsa, karta bu haqda aytadi. Boshqa birov imzolagan nusxa hech qachon avtomatik o‘chirilmaydi. Ilova o‘rnatilib, telefonda ochilgach, **Dasturchi parametrlari**da **USB orqali nosozliklarni tuzatish**ni yana o‘chirib qo‘ying.

## Ishlamasa

- **Telefon fayldan ogohlantiradi.** “Noma’lum dasturchi” ilova do‘kondan tashqaridan olinganida odatiy ogohlantirish. Telefon virus bor desa yoki ilovani zararli deb ko‘rsatsa, to‘xtang va himoyani o‘chirmang.
- **“Hozircha ulana olmadik”.** **Qayta urinib ko‘ring**ni bosing. **Boshqa tarmoqni tanlang** tugmasi bo‘lsa, uni ham sinab ko‘ring.
- **Bitta sayt ochilmaydi.** **Yana**, keyin <strong>Sayt ochilmayaptimi?</strong>ni bosing. Manzilini yozing.
- **Boshqa VPN yoqilgan.** Android bir vaqtda faqat bittasiga ruxsat beradi. Boshqasini o‘chiring.
- **Android Auto ishga tushmayapti yoki RCS chatlar va Wi-Fi qo‘ng‘iroqlar kelmayapti.** **Yana**, keyin **VPN’dan foydalanadigan ilovalar**ni bosing va ro‘yxat ustidagi **Android Auto** yoki **SMS, RCS chatlar va Wi-Fi qo‘ng‘iroqlar**ni o‘chiring. [Bu haqda batafsil](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **PayPal, eBay yoki bank qo‘shimcha tasdiq so‘raydi yoxud hisobni bloklaydi.** Bepul server orqali u yerga kirmang. [**Banklar, to‘lovlar va sotuvchi hisoblari**](../phone/phone-extras.md#banks-payments-and-seller-accounts)ni yoqing, shunda bu saytlar VPN’dan tashqarida o‘tadi.
- **Ro‘yxatda biror ilova yo‘q.** Ro‘yxat ustidagi **Tizim ilovalarini ko‘rsatish**ni yoqing yoki nomini yozing. [Bu haqda batafsil](../phone/phone-extras.md#an-app-is-not-in-the-list)
- **Banklar kabi sanoqli saytlar ochiladi.** [Faqat ruxsat berilgan saytlar ochiladi](allowed-sites-only.uz.md) maqolasini o‘qing.

## Tajribali foydalanuvchilar uchun

- **Manzilni avtomatik almashtirish.** **Yana → Tajribali foydalanuvchilar uchun → Manzilni avtomatik almashtirish** bo‘limida 10, 30 yoki 60 daqiqani tanlang. Ilova ulanish uzilmagan holda boshqa server qidiradi va faqat ishlasa o‘tadi.
- **O‘z serveringiz.** **Yana → O‘z serveringiz yoki proksi** maydoniga `vless://…` kabi havolalarni ham qo‘ying. [O‘z serveringiz](i-have-a-key.uz.md)
- **Serverlaringizni kompyuterdan o‘tkazish.** Kompyuterda **All ways and settings** (Barcha usullar va sozlamalar), keyin **Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol yoki marshrutizatorni ulash)ni bosing, **Android**ni tanlang va kamerani kodga qarating: ilova ko‘chadi. **The app is installed** (Ilova o‘rnatildi)ni bosing. Serverlaringiz bor keyingi kodni ilovaning o‘zida skanerlang: **Yana → O‘z serveringiz yoki proksi → QR kodni skanerlash**.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
