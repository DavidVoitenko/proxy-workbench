---
layout: guide
lang: az
title: "iPhone qoşmaq: üç üsul"
description: "Kompüterdən pulsuz serverlərlə, eyni Wi-Fi üzərindən heç bir tətbiqsiz və ya öz proksinizlə."
entrance: open
order: 3
---

# iPhone qoşmaq: üç üsul

[English](phone-iphone.md)

**Telefon və digər cihazlar → iPhone və Apple TV → Serveri avtomatik dəyişən VPN**

iPhone və ya iPad-ə pulsuz sing-box tətbiqini quraşdırın. Tətbiqdə “Yeni profil” → “QR kodu skan et” seçimini açın. Profili yadda saxlayın və VPN-ə icazə verin. Bu kompüter olmadan işləyir. Siyahı avtomatik yenilənir. İctimai server sahibləri hansı saytlara daxil olduğunuzu görə bilər.

[sing-box · Tənzimlənən profil](iphone-auto-switch.az.md) · [Tətbiqsiz və App Store olmadan](iphone-built-in-vpn.az.md) · [Proxy Workbench-i əsas ekrana əlavə et](iphone-home-screen.az.md)

Kompüter yoxdur? [iPhone-da kompütersiz pulsuz VPN quraşdırın](iphone-without-computer.az.md). Hansı üsulun uyğun olduğuna əmin deyilsiniz? [Üç qısa suala cavab verin](iphone.az.md).

**Əvvəlcə kompüterdə:** Proxy Workbench-i açın, **Internet** (İnternet) bölməsini seçin, **All ways and settings** (Bütün üsullar və ayarlar), sonra **Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol və ya yönləndirici qoş) və **iPhone və Apple TV** düymələrinə basın. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Nə lazımdır | Evdən kənarda işləyir |
| --- | --- | --- |
| [1. Pulsuz serverlərlə](#1-pulsuz-serverlərlə) | Özünüzün heç nə | Bəli, siyahıdakı serverlər hələ işlədiyi müddətdə |
| [2. Tətbiqsiz](#2-tətbiqsiz-bu-wi-fi-üzərindən) | Açıq qalan kompüter | Xeyr |
| [3. Öz proksimlə](#3-öz-proksimlə) | Aldığınız proksi | Bəli |

## 1. Pulsuz serverlərlə

1. Kompüterdə **With free servers** (Pulsuz serverlərlə) seçin və **Find servers and show the code** (Serverləri tap və kodu göstər) düyməsinə basın. Kompüter pulsuz serverlər axtarır, onları yoxlayır və kod göstərir.
2. iPhone-un kamerasını koda tutun və səhifəni açın. Safari bağlantının məxfi olmadığı barədə xəbərdarlıq edir. Bu normaldır, çünki səhifə öz kompüterinizdədir: **Show Details**, sonra **visit this website** düyməsinə toxunun.
3. Səhifə özü dolur. Yalnız kod soruşarsa, kompüterin göstərdiyi kodu yazın və **Receive** (Qəbul et) düyməsinə toxunun.
4. Tətbiqin adı olan **Install** (Quraşdır) düyməsinə toxunun və onu App Store-dan yükləyin.
5. Səhifəyə qayıdın və eyni adlı **Add to** (Əlavə et) düyməsinə toxunun.
6. Həmin tətbiqdə bağlantını yandırın. iPhone VPN konfiqurasiyası barədə soruşur: **Allow** düyməsinə toxunun.
7. Əvvəllər açılmayan saytı açın.

<img src="../assets/screenshots/open/phone-qr.webp" alt="Kompüter iPhone üçün kod göstərir" width="440">

Kompüter açıq olduqda və hər ikisi eyni Wi-Fi şəbəkəsində olduqda telefondakı siyahı özü yenilənir. Evdən kənarda telefonda son siyahı qalır, pulsuz serverlər isə tez sıradan çıxır.

Bu serverləri tanımadığınız şəxslər işlədir və hansı saytları açdığınızı görürlər. Onlarla parol daxil etməyin və bankınızı açmayın.

## 2. Tətbiqsiz, bu Wi-Fi üzərindən

**Ev Wi-Fi-si**

Bu şəbəkədə iPhone və iPad üçündür. Bu kompüteri açıq saxlayın və bütün saytlar üçün server vasitəsilə qoşun. Profil Wi-Fi və proksini qurur. Parol cihazdakı profildə qalır. Bu kompüter işləməsə, Safari-də səhifə yüklənməyə bilər və ya xəta görünə bilər. Proksi ayarlarına məhəl qoymayan tətbiqlər birbaşa qoşula bilər. Paylaşım siz söndürənədək davam edir.

**QR kodu göstər** · Ev şəbəkəsində 5 dəqiqə ərzində bir dəfə endirmək olar. Kodu başqalarına göstərməyin. Eyni şəbəkədə Safari ilə açın. Xəbərdarlıq görsəniz, ünvanı və sertifikatın barmaq izini tutuşdurun. Endirməyə icazə verin. 8 dəqiqə ərzində “Ayarlar” → “Profil endirildi” → “Quraşdır” bölməsini açın.

**Bütün cihazlarla paylaşımı dayandır** · Paylaşım dayandırıldı. Əvvəlki bağlantını bərpa etmək üçün cihazın ayarlarında Wi-Fi profilini silin.

### Bu kompüterlə başqa üsullar

1. Kompüterdə **Connect** (Qoşulun) düyməsinə basın və **You are connected** (Qoşulmusunuz) yazısını gözləyin.
2. **Without apps, over this Wi-Fi** (Tətbiqsiz, bu Wi-Fi üzərindən) seçin. Kod görünür.
3. Onu iPhone ilə skan edin və səhifədə **Copy the address** (Ünvanı kopyala) düyməsinə toxunun.
4. iPhone-da **Ayarlar → Wi-Fi** bölməsini açın və şəbəkənizin yanındakı “i” işarəsinə toxunun.
5. Ən aşağıda **Configure Proxy** bölməsini açın, **Automatic** seçin, ünvanı **URL** sahəsinə yapışdırın və **Save** düyməsinə toxunun.
6. Səhifəyə qayıdın və **Check** (Yoxla) düyməsinə toxunun.

Bu, Safari və əksər tətbiqlər üçün işləyir. Zənglər, oyunlar, poçt və bəzi messencerlər kompüterdən yan keçir. Həmin səhifədə Telegram-ın öz düyməsi var. Bu, kompüterdə söndürənədək eyni vaxtda səkkiz cihazadək işləyir: növbəti cihaz üçün **One more phone** (Daha bir telefon) düyməsinə basın. Kompüter söndürülübsə və ya təxminən bir dəqiqə yarım bağlantısı olmayıbsa, iPhone sizə bildirmir: birbaşa internetə çıxır və saytlar öz ünvanınızı görür. Bağlantı qayıdanda eyni ünvan yenidən işləyir. Yeni kod və yeni ünvan yalnız yönləndirici kompüterə başqa ünvan verdikdə lazımdır.

**Bitirdikdə,** eyni yerdə **Off** seçin. Əks halda kompüter söndürüləndə saytlar yavaş açılır, ümumiyyətlə açılmır və ya birbaşa açılıb öz ünvanınızı görür.

## 3. Öz proksimlə

1. Kompüterdə [proksinizi əlavə edin](own-proxy.az.md) və qoşulun.
2. **All ways and settings** (Bütün üsullar və ayarlar), sonra **Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol və ya yönləndirici qoş), **iPhone və Apple TV** və **With my server** (Öz serverimlə) düymələrinə basın. Kod görünür.
3. iPhone-da birinci üsulun 2-dən 7-dək addımlarını yerinə yetirin.

Bundan sonra telefon kompütersiz işləyir. Kod sizin proksinizə giriş verir, ona görə onu kənar şəxslərə göstərməyin. [Öz serverinizin](i-have-a-key.az.md) linki də telefona eyni qaydada ötürülür.

## İşləmədisə

- **Səhifə telefonda açılmır.** Telefonun eyni Wi-Fi şəbəkəsində olduğunu yoxlayın. Qonaq şəbəkəsi çox vaxt cihazları bir-birindən ayrı saxlayır.
- **Tətbiq App Store-da yoxdur.** Seçim hesabınızın ölkəsindən asılıdır. Kompüterdə **Choose another app** (Başqa tətbiq seç) düyməsinə basın.
- **Tətbiq dərhal pul istəyir.** Tərtibatçının adını səhifədəki ilə müqayisə edin: bənzər saxta tətbiqlər olur. Bəzi dürüst tətbiqlər də pulludur, ona görə başqasını seçin.
- **Telefon qoşulub, amma saytlar açılmır.** Kodu yenidən göstərib təzə siyahı ötürün və ya ikinci üsuldan istifadə edin.
- **Öz proksiniz uyğun gəlmir.** Kompüter bunu bildirir və səbəbini göstərir. **Choose another app** (Başqa tətbiq seç) düyməsinə basın.
- **Kompüteriniz yoxdur.** [Kompütersiz pulsuz VPN quraşdırma təlimatından](iphone-without-computer.az.md) istifadə edin. Öz proksinizlə üçüncü üsul üçün yaxınınızdakı birinin kompüteri bir dəfəlik kifayətdir.

Bu tətbiqləri başqaları hazırlayır və bu layihə onlara nəzarət etmir.

Həmçinin baxın: [bir faylda şifrələnmiş DNS və Wi-Fi proksi](iphone-dns-proxy.az.md) · [kompütersiz beş pulsuz tətbiq](iphone-apps.az.md).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
