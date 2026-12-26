---
layout: guide
lang: uz
title: "O‘zingizning xavfsiz VPNingiz: nimani va qayerdan sotib olish"
description: "Qaysi serverni olish, narxi qancha, qanday to‘lash va keyin nimani bosish kerak. Sotuvchilar narxlari sana va havolalar bilan."
entrance: expert
order: 29
---

# O‘zingizning xavfsiz VPNingiz: nimani va qayerdan sotib olish

[English](buy-own-vpn.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3 dan yangiroq versiya kerak.** Raqam ilova sahifasining pastida turadi. Agar [relizlar ro‘yxati](https://github.com/DavidVoitenko/proxy-workbench/releases)da yangirog‘i bo‘lmasa, bu tugmalar ilovada hali yo‘q.
<!-- {% endcomment %} -->

Kichik server ijaraga olasiz, Proxy Workbench esa uni faqat siz uchun VPNga aylantiradi. Ijara oyiga taxminan 2 dan 7 dollar yoki yevrogacha turadi, ilovaning o‘zi bepul. Kompyuteringizda terminal kerak emas. Ehtimol, xosting saytidagi server konsoliga bitta yoki ikkita tayyor buyruqni qo‘yishga to‘g‘ri kelar.

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shu sababli tugma nomlari bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

**Kerakli tugma: A safe VPN of your own** (O‘zingizning xavfsiz VPNingiz). U **Tools** (Asboblar) sahifasida va **Internet → All ways and settings** (Internet → Barcha usullar va sozlamalar)da joylashgan.

## Sizga kerakmi

| | Bepul serverlar | O‘z serveringiz | Tayyor pullik VPN |
| --- | --- | --- | --- |
| Narxi | 0 | oyiga taxminan $2–7 yoki €2–7 | sotuvchidan qarang |
| Sozlash | bitta tugma | xosting kompaniyasida buyurtma va ilovada uch qadam | odatda ularning ilovasi va hisob |
| Qaysi saytlarni ochganingizni kim ko‘radi | server egasi, begona odam | xosting kompaniyasi server qaysi manzillarga ulanishini ko‘rishi mumkin | kompaniya; nimalarni yozib olishini o‘z so‘zlaridan bilasiz |
| Manzildan yana kim foydalanadi | hamma | faqat siz va kalit bergan odamlaringiz | boshqa mijozlar |
| Nechta mamlakat | ko‘p, lekin doim emas | har bir serverga bitta | odatda ko‘p |
| Nima bo‘lishi mumkin | server istalgan kuni yo‘qolishi mumkin | manzil bloklanadi va yangisi kerak bo‘ladi | saytlar umumiy manzilni tanib, rad etadi |

Hali ishonchingiz komil emasmi? Bepul **Connect** (Ulanish) tugmasidan boshlang. Bepul serverlar parollar, bank yoki ish uchun emas: ular uchun o‘z serveringiz yoki ishongan kompaniyangiz kerak.

O‘z serveringiz sizni ko‘rinmas qilmaydi. Xosting kompaniyasi kim to‘layotganini biladi. Kirgan saytingiz kimligingizni biladi. Manzil doim bitta va faqat sizniki, shuning uchun saytlar sizni undan tanib qolishi mumkin.

## Nimani sotib olish kerak

Bu VPS yoki “virtual server” deyiladi. Buyurtmada quyidagilarni tanlang:

- **Xotira:** 1 GB yetarli, 512 MB ham bo‘ladi. Ko‘prog‘i uchun to‘lashga sabab yo‘q.
- **Tizim:** oddiy Ubuntu yoki Debian. Tayyor dasturlari bor obraz (WordPress, LEMP, Plesk) olmang: uning veb-serveri VPNga kerakli portni band qilib qo‘yadi. Amazon Lightsail’da bu **OS Only** yorlig‘i.
- **Manzil:** o‘z IPv4 manzili. Eng arzon tariflarda ba’zan faqat IPv6 bo‘ladi: ular mos kelmaydi.
- **Trafik:** bir kishi uchun oyiga 500 GB odatda yetarli. Yuqori sifatli video soatiga bir necha gigabayt oladi. Ayrim sotuvchilar server qabul qilgan va yuborgan trafikni qo‘shib hisoblaydi: unda 1 TB ning yarmi sizga qoladi. Limitdan oshganda nima bo‘lishini aniqlang: biri serverni sekinlashtiradi, boshqasi pul oladi. Amazon Lightsail’da ortiqcha gigabayt $0.09 dan boshlanadi va 100 GB serverning o‘zidan qimmatga tushadi.
- **Muddat:** soatbay yoki bir oy. Birdaniga bir yilga to‘lamang.
- **SSH kalit:** ilovadagi qatorni qo‘ying. Uni **Create a key for the server** (Server uchun kalit yaratish) tugmasi yasaydi.

Sizga boshqaruv panellari, zaxira nusxalar, litsenziyalar yoki ikkinchi manzil kerak emas.

## Qaysi mamlakat

- **Qancha yaqin bo‘lsa, shuncha tez.** Qo‘shni mamlakat odatda boshqa qit’adan yaxshiroq.
- **Kerakli saytlar u yerda ochilishi kerak.** Sun’iy intellekt va video xizmatlari hamma mamlakatda ham ishlamaydi.
- **Mamlakatingizni yashirmoqchimisiz?** Boshqa mamlakatdan server oling.
- **Qonunlar farq qiladi.** Yashaydigan joyingizda va server turgan joyda nima ruxsat etilganini tekshiring. Serveringiz orqali qilingan ishlar uchun o‘zingiz javob berasiz.

Ba’zi saytlar, gohida banklar ham, server faqat sizniki bo‘lsa ham data-markaz manzillarini tanib rad etadi. Shuning uchun avval bir soatga yoki bir oyga server olib, kerakli saytlarni ochib ko‘ring.

## Qanday to‘lash va ular nima so‘rashadi

- Ko‘pchilik sotuvchilar kartalar va PayPal qabul qiladi. Hammasi ham kriptovalyuta olmaydi.
- Bankingiz kartasi xorijda rad etilishi mumkin. Ma’lumotlaringizni kiritishdan oldin aniqlang: sotuvchi saytida to‘lov usullari yozilgan.
- Virtual va oldindan to‘langan kartalar ba’zan rad etiladi.
- Yangi mijozdan telefon raqamini tasdiqlash yoki hujjat ko‘rsatish so‘ralishi mumkin. Haqiqiy ma’lumotlaringizni bering: birovnikidan yoki o‘ylab topilganidan foydalanilgan buyurtma bekor qilinishi mumkin.
- Buyurtma paytida VPN va proksini o‘chiring. Ayrim sotuvchilar buni so‘raydi.

## Qanday qilib arzon sinab ko‘rish

1. Soatbay to‘lovni tanlang. Bir oqshom uchun server bir necha sent turadi.
2. Uni sozlang va kerakli saytlarni oching.
3. To‘g‘ri kelmadimi? Xosting saytida serverni **Delete** (O‘chirish) qiling. Faqat o‘chirib qo‘yilgan (to‘xtatilgan) server uchun ham pul olinaveradi.

Soatbay to‘lov yo‘qmi? Pulni qaytarish-qaytarmasligini o‘qing va bir oyga oling.

## Server sotuvchilari

**Biz buning uchun pul olmaymiz va hech kimni alohida tavsiya qilmaymiz.** Havolalar oddiy va bizga hech narsa keltirmaydi. Sotuvchilar alifbo tartibida berilgan.

Jadvalda tekshiruv kunida quyidagilarning barchasiga mos kelgan taniqli sotuvchilar bor:

- narx ularning o‘z sahifasida va hisobsiz ko‘rinadi;
- soliqgacha oyiga ko‘pi bilan $7 yoki €7 turadigan, 512 MB yoki undan ko‘p xotirali, Ubuntu yoki Debian tizimli va o‘z IPv4 manzilli tarif bor;
- bu bir yilga va’da bermasdan bir oylik narx;
- saytlarida to‘lov usullari ko‘rsatilgan.

Jadvalda yo‘qligi yomon degani emas. Biz saytlarni o‘qidik va bu sotuvchilardan hech narsa sotib olmadik.

<!-- sellers: day -->

Sotuvchilar saytidagi narxlar va qoidalarni 2026-yil 23-dekabrda o‘qidik. O‘shandan beri o‘zgargan bo‘lishi mumkin: to‘lashdan oldin sotuvchi sahifasiga qarang.

<!-- /sellers: day -->

<!-- sellers: servers -->

| Sotuvchi | Mos keladigan eng kichik tarif | Qayerda | Qanday to‘lash | Nima so‘rashadi | Qanday sinash |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), AQSh [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: 1 GB xotira, trafik 1 TB. Oyiga **$5**, soatiga $0.0075 | AQSh, Kanada, Yevropaning 7 mamlakati, Hindiston, Indoneziya, Yaponiya, Singapur, Avstraliya, Braziliya | Kartalar, PayPal, Google Pay | Telefon raqami: SMS orqali kod keladi | Soatbay. Hisobda qolgan pul so‘rov bo‘yicha qaytariladi: birinchi 7 kunda hisobni yopsangiz hammasi, keyinroq $5 ayirib |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), AQSh [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: 512 MB xotira, trafik 1 TB, kirish va chiqish birga. Oyiga **$5**, soatiga $0.0067. $3.50 lik tarifda IPv4 yo‘q va u mos kelmaydi | AQSh, Kanada, Yevropaning 6 mamlakati, Osiyo va Avstraliyada 8 joy, Braziliya | Ko‘pchilik kredit kartalar | Kodli telefon raqami, manzil, to‘lov usuli | Soatbay. AWS yangi mijozlarga $200 gacha kredit va’da qiladi |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), Germaniya [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: 8 GB xotira, trafikda qat’iy limit yo‘q, “fair use”. Oyiga **€6.40**. Bir oyga to‘laganda yana bir martalik €2; soliq mamlakatingizga bog‘liq | Yevropa, Amerika, Osiyo, Avstraliya | Kartalar, PayPal. Yevroda bank o‘tkazmasi va Skrill ham bor. Kriptovalyuta yo‘q | O‘qilgan sahifalarda topilmadi | Jismoniy shaxs birinchi 14 kunda voz kechishi mumkin |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), AQSh [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: 512 MB xotira, trafik 500 GB. Oyiga **$4**, soatiga $0.00595 | AQSh, Kanada, Niderlandiya, Germaniya, Buyuk Britaniya, Hindiston, Singapur, Avstraliya | Kartalar, PayPal, Google Pay, Apple Pay, Alipay; steyblkoinlar hamma uchun emas. Virtual va oldindan to‘langan kartalar yo‘q | To‘lov usuli. PayPal: $5 tekshiruv to‘lovi | Soniyabay. Pul qaytarilmaydi |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), Germaniya [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: 1 GB xotira, trafik 20 TB, Singapurda 500 GB. Oyiga **€5.49**, soatiga €0.0088. IPv4 bilan, QQS siz, Finlyandiyada. Germaniyada €6.49, Singapurda €7.99. Cost-Optimized qatoridagi tariflar o‘sha kuni “mavjud emas” deb belgilangan edi | Germaniya, Finlyandiya, Singapur; AQSh qimmatroq | Kartalar, PayPal, SEPA debit, bank o‘tkazmasi. Apple Pay yo‘q, kriptovalyuta yo‘q | Pasport yoki ID karta, yoxud o‘z kartangizdan oldindan to‘lov so‘rashi mumkin. VPNsiz ro‘yxatdan o‘tishni so‘raydi | Soatbay |
| [IONOS](https://www.ionos.com/servers/vps-usa), Germaniya [2](https://www.ionos.com/servers/vps) | VPS S+: 2 GB xotira, cheksiz trafik. Oyiga **$6**. AQSh saytida; soliq qo‘shilishi mumkin | AQSh, Buyuk Britaniya, Germaniya, Ispaniya | Visa, Mastercard, American Express, Discover, PayPal (AQSh sayti) | O‘qilgan sahifalarda topilmadi | 30 kunda pul qaytariladi. Istalgan vaqtda bekor qilish mumkin |
| [Kamatera](https://www.kamatera.com/pricing/), AQSh va Isroil [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: 1 GB xotira, trafik 5 TB. Oyiga **$4** | AQSh, Kanada, Yevropaning 7 mamlakati, Isroil, Gonkong, Yaponiya, Singapur, Avstraliya | Egasi ismi yozilgan kartalar. Birinchi karta to‘lovidan keyin PayPal | Bank tekshiruvli karta (3-D Secure). Usiz $10 depozit | Bitta server uchun 30 kun bepul, 1 TB gacha trafik; karta kerak. Ungacha serverni o‘chiring, aks holda to‘lov o‘zi boshlanadi. Joriy oy qaytarilmaydi |
| [LunaNode](https://www.lunanode.com/pricing), Kanada [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: 1 GB xotira, trafik 1 TB. Oyiga **$3.50**, soatiga $0.00486 | Kanada (Toronto) | Kartalar, PayPal, Bitcoin | VPN yoki proksisiz ro‘yxatdan o‘tishni so‘raydi. O‘zingiz uchun VPN ruxsat etilgan, ommaviy emas | Soatbay, oldindan to‘lanadi. Qolgani so‘rov bo‘yicha qaytariladi |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), Fransiya [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: 4 GB xotira, cheksiz trafik, Osiyoda 500 GB. Oyiga **€4.49**. Oyma-oy to‘laganda, QQS siz, Irlandiya uchun. Sahifadagi €3.81 narx 12 oyga va’da berganlar uchun (6-havola ochiq narxlar ro‘yxati). O‘sha kuni bu tarif tugagan edi | Yevropa, AQSh, Hindiston, Singapur, Avstraliya | Kartalar, PayPal | Buyurtmani qo‘lda tekshirib, hujjat so‘rashi mumkin | Jismoniy shaxs birinchi 14 kunda voz kechishi mumkin; ishlatilgan kunlar ushlab qolinadi |
| [Vultr](https://www.vultr.com/pricing/), AQSh [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: 1 GB xotira, trafik 1 TB. Oyiga **$5**, soatiga $0.007. IPv4 bilan 512 MB $3.50 turadi, faqat Nyu-York yaqinida. $2.50 lik tarifda IPv4 yo‘q. Raqamlar tariflarning ochiq ro‘yxatidan olingan (2-havola): narxlar sahifasi bizda ochilmadi | Olti qit’adagi 31 shahar | Kartalar, PayPal, Alipay, UnionPay, BitPay orqali kriptovalyuta | Elektron pochta manzili va to‘lov usuli | Soatbay. Pul qaytarilmaydi |
| [Webdock](https://webdock.io/en/pricing), Daniya [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: 2 GB xotira, trafik 1 TB chiqish. Oyiga **€2.15** | Daniya | Kartalar, PayPal | O‘qilgan sahifalarda topilmadi | Eng qisqa muddat bir oy. Pul qaytarilmaydi |

<!-- /sellers: servers -->

Nom yonidagi raqamlar biz bularni o‘qigan boshqa sahifalarga olib boradi.

**Foydalanuvchi nomi.** Ilova uni so‘raydi. Sotuvchilar saytlarida shunday deyilgan:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` yoki `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. Saytdagi konsol parol so‘raydi: **Rescue → Reset Root Password** parol beradi
- LunaNode: `ubuntu` yoki `debian`
- OVHcloud: `ubuntu` yoki `debian`
- Vultr: `root`
- Webdock: bo‘sh serverda foydalanuvchini panelda o‘zingiz yaratasiz (**Shell Users**): unga kalitni bering va **Passwordless Sudo**ni yoqing. `admin` faqat veb-serveri bor obrazlarda bo‘ladi, ular esa mos kelmaydi

<!-- /sellers: logins -->

Qolganlari uchun server haqidagi xatga qarang. Ko‘pincha bu `root` bo‘ladi.

## Yomon sotuvchi belgilari

- Narx jadvaldagilarning barchasidan ancha past yoki “bitta to‘lov bilan umrbod” deb yozilgan.
- Saytda kompaniya nomi, manzili va pulni qaytarish qoidalari yo‘q.
- Faqat kriptovalyuta yoki jismoniy shaxsga o‘tkazma talab qilishadi.
- “To‘liq anonimlik”, “hamma narsaga ruxsat” yoki “hech qachon bloklanmaydi” deb va’da berishadi.
- Bo‘sh server o‘rniga tayyor kalit yoki “sozlangan VPN server” sotishadi: kirish huquqi sotuvchida qoladi.
- Elektron pochtangiz parolini yoki kalit faylingizni so‘rashadi. Haqiqiy xosting kompaniyasiga faqat `ssh-ed25519` bilan boshlanadigan qator kerak.

## Sotib olganingizdan keyin: uch qadam

1. **Sotib oling.** Ilovada **All ways and settings → A safe VPN of your own** (Barcha usullar va sozlamalar → O‘zingizning xavfsiz VPNingiz)ni oching va **Create a key for the server** (Server uchun kalit yaratish)ni bosing. Qatorni buyurtmadagi “SSH key” maydoniga nusxalang. Server allaqachon bormi yoki bunday maydon yo‘qmi? Buyruqni nusxalab, xosting saytidagi server konsoliga qo‘ying.
2. **Manzilni qo‘ying.** U `203.0.113.5` ko‘rinishida bo‘ladi va xosting panelida yoki xatda turadi. Foydalanuvchi nomini tekshiring.
3. **Sozlang.** Ilova serverda nima o‘zgarishini va server barmoq izini ko‘rsatadi. Barmoq izini xosting saytidagi bilan solishtiring. U yerda yo‘qmi? Yonida uni server konsolida ko‘rsatadigan buyruq turibdi. Bir xilmi? **Set up the server** (Serverni sozlash), keyin **Connect** (Ulanish)ni bosing.

Telefon: sozlashdan keyin **Show the code to a phone** (Kodni telefonga ko‘rsatish)ni bosing va kamerani unga qarating. Batafsil: [Android](phone-android.uz.md), [iPhone](phone-iphone.uz.md).

## Ishlamasa

- **“Server ilovani kiritmadi.”** Foydalanuvchi nomi va kalitni tekshiring. **Create a key for the server** (Server uchun kalit yaratish)ni yana bosing: bu o‘sha kalit. Buyruqni server konsoliga qo‘ying. Ilovadagi nom konsolga kirishda ishlatgan nomingiz bo‘lishi kerak.
- **Konsol parol so‘rayapti.** U xosting panelida yoki server haqidagi xatda bo‘ladi, ko‘pincha uni o‘sha yerda tiklash mumkin. Konsol matnni qo‘ymayaptimi? Buyruqni qo‘lda tering.
- **“Server sozlandi, lekin shu yerdan javob bermayapti.”** Xosting saytida o‘z xavfsizlik devori bor. U yerda ilova aytgan portlarni oching. Amazon Lightsail Ubuntu va Debian uchun dastlab faqat 22 va 80 portlarini ochadi.
- **“Bu server mos kelmaydi”** yoki **“Serverdagi boshqa dastur portni band qilib qo‘ygan.”** Xosting panelida unga oddiy Ubuntu yoki Debian’ni qaytadan o‘rnating. Serverdagi hamma narsa o‘chib ketadi.
- **Kerakli sayt rad etyapti.** Boshqa mamlakat yoki boshqa sotuvchini sinab ko‘ring. Sun’iy intellekt xizmatlari uchun [alohida tekshiruv](ai-services.uz.md) bor.
- **Endi kerak emas.** Xosting saytida serverni o‘chiring, aks holda pul to‘lashda davom etasiz.

Boshqa savollar: [O‘z serveringizni sozlash](own-server.uz.md).

## Xavfsiz saqlash uchun

- **Tizimni oyiga bir marta yangilang.** Ilova buni qilmaydi. Server konsolida `sudo -i`, keyin `apt update && apt upgrade` yozing va xosting panelida serverni qayta ishga tushiring.
- **Xosting kompaniyasidagi hisobingizni himoyalang.** Unga kirgan odam serverga egalik qiladi. Boshqa joyda ishlatmaydigan parol qo‘ying va ikki bosqichli kirishni yoqing.
- **Kalit faylini yoki server parolini hech kimga bermang.** Do‘stingiz uchun ilovadagi kod yoki havola yetarli. Do‘stingiz serveringiz orqali nima qilgani haqida sizdan so‘raladi.

## Agar VPN emas, proksi kerak bo‘lsa

Proksi bitta dastur yoki bitta brauzer profilining manzilini o‘zgartiradi. U kompyuter qilayotgan hamma narsani shifrlamaydi. Sotuvchi u orqali qaysi saytlarni ochganingizni ko‘radi. Proksini login va parol bilan sotib oling: ularsiz manzilni bilgan har kim undan foydalanishi mumkin.

| Turi | Bu nima | Nima uchun | Maqbul narx |
| --- | --- | --- | --- |
| Data-markaz | server manzili | tez va arzon: narxlarni tekshirish, skriptlar, qat’iy himoyasiz saytlar | o‘z manzilingiz uchun oyiga taxminan $0.5–2.5; yuzta umumiy taxminan $3 |
| Uy (rezident) | uy ulanishining manzili | data-markazlarni rad etadigan saytlar | gigabaytiga taxminan $1–8 |
| Mobil | mobil tarmoq manzili | eng qat’iy saytlar; boshqalari uchun odatda ortiqcha | gigabaytiga $2 dan yoki bitta manzil uchun kuniga taxminan $10 |

Umumiy proksilar arzonroq, biroq boshqa odamlar sababli sayt ularni yopib qo‘ygan bo‘lishi mumkin. Uy proksilari gigabayt bilan hisoblanadi: ular orqali video qimmatga tushadi. Sotuvchidan uy manzillari qayerdan olinishini va egalari bunga rozi bo‘lgan-bo‘lmaganini so‘rang.

### Proksi sotuvchilari

Tanlov xuddi shunday: hisobsiz o‘z sahifasida narx, qo‘ng‘iroq yoki shartnomasiz kichik birinchi buyurtma, saytda to‘lov usullari. Saytida faqat kompaniyalarga sotishini yozgan sotuvchilar bu yerda yo‘q. **Biz buning uchun pul olmaymiz va hech kimni alohida tavsiya qilmaymiz.**

<!-- sellers: proxies -->

| Sotuvchi | Data-markaz | Uy | Mobil | Qanday to‘lash | Nima so‘rashadi | Qanday sinash |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | GB uchun $0.50 | GB uchun $1 | GB uchun $2 | Kartalar, Google Pay, Apple Pay, Alipay; shaxsni tekshirgandan keyin kriptovalyuta | Kriptovalyuta bilan to‘lasangiz hujjat | Birinchi buyurtma $5, keyingi har biri $50 dan. Sotuvchi birinchisi uchun 7 kunda pulni qaytarishni va’da qiladi; kriptovalyuta qaytarilmaydi |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | Oyiga $3.50 ga 100 ta umumiy | GB uchun $4 | GB uchun $8; o‘sha kuni chegirma bilan $4 | Kartalar, PayPal, Google Pay, Apple Pay, Alipay, kriptovalyuta (hamma turi uchun emas) | O‘qilgan sahifalarda topilmadi | 3 kun va 100 MB bepul, biroq keyin tarif o‘zi boshlanadi. 20% dan ko‘p ishlatilmagan bo‘lsa, 14 kunda pul qaytariladi |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 30 kunga $9 ga 5 ta o‘z manzili | GB uchun $7.35 | Bitta manzil uchun kuniga $10.11 yoki 30 kunga $130 | Kartalar, PayPal, Google Pay, Apple Pay, Alipay, kriptovalyuta | PayPal bilan: shaxsingizni tasdiqlash | Uy proksilari: ishlamasa va ko‘pi bilan 100 MB ishlatilgan bo‘lsa, 24 soatda pul qaytariladi. Kriptovalyuta qaytarilmaydi |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | Bitta manzil oyiga $1 | GB uchun $5 | GB uchun $7.50 | Kartalar, PayPal, Google Pay, Apple Pay. Kriptovalyuta yo‘q | Hamma anketani to‘ldiradi: kompaniya nomi, aloqa, nima uchun. Sotuvchi kamida choragini rad etishini yozadi | Eng kichik tarif oyiga $15, pul qaytarilmaydi. Bepul sinov faqat so‘rov bo‘yicha |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | Bitta manzil $0.49 dan; muddat buyurtmada yozilgan | GB uchun $3.50 | Bitta manzil $10 dan; muddat buyurtmada yozilgan | Kartalar, PayPal, kriptovalyuta | O‘qilgan sahifalarda topilmadi | Ishlamasa 24 soatda pul qaytariladi yoki boshqa proksi beriladi |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | AQShda bitta manzil oyiga $2.50, 5 ta manzildan | GB uchun $3.50 | Oyiga $250 dan | Kartalar, PayPal. Kriptovalyuta yo‘q | O‘qilgan sahifalarda topilmadi | Kartasiz bepul sinov. Data-markaz: 2 kunda pul qaytariladi |
| [Webshare](https://www.webshare.io/pricing) | Oyiga $2.99 ga 100 ta umumiy | GB uchun $3.50 | topilmadi | Kartalar; telefonda Google Pay va Apple Pay | O‘qilgan sahifalarda topilmadi | Kartasiz oyiga 10 ta umumiy va 1 GB bepul. Trafik kam bo‘lsa 2 kunda pul qaytariladi |

<!-- /sellers: proxies -->

Biz taxmin qilmadik: “topilmadi” degani o‘qigan sahifalarimizda bunday narx yo‘q. Soliq qo‘shilishi mumkin.

### Katta buyurtmadan oldin tekshiring

1. Eng kichik hajmni sotib oling: bitta manzil, bitta gigabayt yoki bir kun.
2. Kompyuterda **I have my own proxy** (O‘z proksim bor)ni bosing, Androidda **Yana → O‘z serveringiz yoki proksi**ni oching. Sotuvchi bergan qatorni qo‘ying va **Check and connect** (Tekshirish va ulanish) / **Tekshirib ulanish**ni bosing.
3. [Tezlik va tozalik](../vpn/speed-and-cleanliness.md) sahifasida mamlakat, tezlik va manzil kiritilgan ro‘yxatlarga qarang.
4. Kerakli saytni oching. Bir-ikki kun ishladimi? Unda ko‘proq sotib oling.

Ishlamayaptimi? Darhol sotuvchiga yozing: ko‘pincha pulni qaytarish uchun faqat bir yoki ikki kun vaqt bo‘ladi.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
