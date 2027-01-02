---
layout: guide
lang: az
title: "Bu nə qədər təhlükəsizdir?"
description: "Hansı saytları açdığınızı kim görür, tanımadığınız şəxsin serveri ilə nə etmək olar və nə olmaz, parol artıq daxil etmisinizsə nə etməli."
entrance: open
order: 4
---

# Bu nə qədər təhlükəsizdir?

[English](is-it-safe.md)

Tanımadığınız şəxsin serveri saytlar və videolar üçün uyğundur. Parollar, bank, iş və sənədlər üçün onu istifadə etməyin.

Pulsuz serverləri və proksiləri tanımadığınız şəxslər işlədir. Biz onları tanımırıq və onlara zəmanət verə bilmərik. Tətbiq onların ünvanlarını internetdəki açıq siyahılardan götürür. Bir insanın serveri niyə hamıya açdığı bilinmir: bəzən proksi səhvən də açıq qala bilər.

## Kim nəyi görür

<!-- who-sees -->

| Üsul | Hansı saytları açdığınızı kim görür | Nə üçün uyğundur | Nə üçün uyğun deyil |
| --- | --- | --- | --- |
| **Pulsuz server** | Sahibi, yəni tanımadığınız şəxs. Sahib ünvanınızı da görür. | Hesaba girmədən saytlar və videolar | Parollar, bank, iş, sənədlər, torrentlər |
| **Pulsuz proksi** | Sahibi, yəni tanımadığınız şəxs, ünvanınızı da görür. Provayderiniz də: proksiyə bağlantı adətən şifrələnmir. | Açıq səhifələr və saytın başqa ölkədən necə göründüyünə baxmaq | Parollar, bank, iş, sənədlər, torrentlər |
| **Ödənişli proksi və ya VPN** | Satıcı, ünvanınızı da görür və adətən kimin ödədiyini bilir. Şifrələnməmiş proksidə provayderiniz də. | Satıcıya etibar etdiyiniz hər şey | Satıcıya əmin deyilsinizsə, bank və sənədlər |
| [**Öz serveriniz**](own-server.az.md) | Hostinq şirkəti serverin trafikinin hara getdiyini görür və adətən kimin ödədiyini bilir. Tanımadığınız şəxs yoxdur. | Hesablar, poçt və gündəlik işlər. Bank server ünvanını rədd edə bilər. | Tanımadığınız şəxslərlə paylaşmaq: onların etdikləri sizin etdiyiniz kimi görünər |
| **Serversiz** | Həmişəki kimi provayderiniz. | Bank daxil olmaqla adi internetdə etdiyiniz hər şey | Ünvanınızı gizlətmək: saytlar onu görür |

Kiminsə çatda və ya kanalda hamı üçün paylaşdığı açar da pulsuz serverdir: onu tanımadığınız şəxs işlədir. Tətbiq belə açarı sizinkindən ayıra bilmir və onu sizinki kimi qəbul edir.

Pulsuz WARP açarı fərqlidir: orada sahib yerində Cloudflare şirkəti durur və o da ünvanınızı görür.

Niyə torrentlər yox: eyni faylı paylaşan hər kəs serverin ünvanını görür və şikayətlər sahibinə gedir. Torrent proqramı həmçinin bağlantıdan yan keçib öz ünvanınızı göstərə bilər.

## Sizi nə qoruyur

- **Saytların şifrələnməsi: `https://`.** Bununla server sahibi saytın adını görür, amma oxuduğunuz və yazdığınız məlumatları görmür. Brauzerin “Təhlükəsiz deyil” kimi işarələdiyi səhifə oxuna və dəyişdirilə bilər. Brauzer sertifikat barədə xəbərdarlıq edirsə, səhifəni bağlayın.
- **Sertifikat yoxlamaları.** Qoşulmazdan əvvəl tətbiq server vasitəsilə real bir sayt açır və onun sertifikatını yoxlayır. Sertifikatı dəyişdirən server istifadə olunmur.
- **Şifrələnməmiş səhifələr.** Tətbiq tapdığı pulsuz serverlər və proksilər vasitəsilə adi `http://` səhifələrinin keçməsinə icazə vermir: sahibi onları oxuya və dəyişdirə bilər. Telefonda bağlantını kəsənədək onlara icazə verə bilərsiniz: **Daha çox → Təcrübəlilər üçün → İndi nələr qorunur**. Özünüz əlavə etdiyiniz açarla isə açılırlar.
- **İki server.** Bağlantı ardıcıl iki serverdən keçə bilər. Birincisi ünvanınızı görür, amma saytları yox; ikincisi saytları görür, amma ünvanınızı yox. Bu daha yavaşdır. Hər ikisi eyni adama məxsusdursa və ya ikincisi şifrələnməmiş proksidirsə kömək etmir. Bir də **Qapalı** var: kompüterdə **All ways and settings** (Bütün üsullar və ayarlar) **→ Protection: usual, sealed, double or Tor** (Qoruma: adi, qapalı və ya ikiqat), Android-də **Daha çox → Qoruma** altında: arxasında Cloudflare WARP olan serverdir, ona görə server sahibi saytlarınızı görmür, Cloudflare isə ünvanınızı görmür. [Ətraflı](../vpn/double-protection.md)

## Tətbiq nəyi edə bilməz

- Pulsuz serveri kimin işlətdiyini və nəyi qeydə aldığını demək. Yoxlama serverin işlədiyini göstərir, ona etibar edə biləcəyinizi yox.
- Bütün saytları yoxlamaq. Server yoxlanılmamış saytı saxtalaşdıra bilər və onda yalnız brauzer sizə xəbərdarlıq edər.
- Başqa proqrama kopyaladığınız proksiyə nəzarət etmək. Bu yoxlamalar orada işləmir.
- Daxil olduğunuz saytdan sizi gizlətmək.
- Fayldakı virusdan və ya saxta saytdan qorumaq.
- Provayderinizdən VPN istifadə etdiyinizi gizlətmək.

## Tanımadığınız şəxsin serveri ilə artıq nəsə daxil etmisinizsə

1. Bağlantını kəsin. Qalanını adi internetinizlə edin. Sayt orada açılmırsa, öz serverinizdən və ya etibar etdiyiniz VPN-dən istifadə edin.
2. Həmin saytda və eyni parolu istifadə etdiyiniz hər yerdə parolu dəyişin.
3. İkiaddımlı girişi yandırın: parol və kod.
4. Hesab ayarlarında bütün digər cihazlardan çıxın.
5. Kart idisə, kartın üzərindəki nömrə ilə banka zəng edin.

Saytın ünvanı düzgün idisə və brauzer nə “Təhlükəsiz deyil” yazdı, nə də xəbərdarlıq etdisə, çox güman heç kim parolu görməyib. Yenə də dəyişməyə dəyər.

## Sizdən asılı olanlar

- **Qanun.** VPN və proksi qanunları ölkədən ölkəyə fərqlənir. Öz qanunlarınızı öyrənin: tətbiqdən necə istifadə etdiyinizə görə siz məsuliyyət daşıyırsınız ([Yaşadığınız yerdə VPN qanunidirmi?](is-vpn-legal.az.md)).
- **İşdə.** Kommersiya və daxili istifadəyə lisenziyalarımız çərçivəsində icazə verilir; əvvəlcə IT administratorunuzdan soruşun ([İşdə istifadə edə bilərəmmi?](use-at-work.az.md)).
- **Hesab və reklam yoxdur.** Tətbiq qeydiyyat, reklam və ya sənəd tələb etmir ([Qeydiyyatsız, reklamsız və sənədsiz VPN](no-account-no-ads.az.md)).
- **Başqalarının serverləri.** Onlarla hücum, spam, sındırma və nəhəng yükləmələr etməyin. Başqaları da onlardan istifadə edir.
- **Zəmanət yoxdur.** Lisenziyalarında deyildiyi kimi, tətbiq pulsuzdur və zəmanətsiz verilir: [kompüter üçün](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) və [Android üçün](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Bu səhifə hüquqi məsləhət deyil. [İstifadə şərtləri](../terms.md)

## Tətbiqdə bunu harada tapmaq olar

- **Kompüterdə:** **Internet** (İnternet) **→ All ways and settings** (Bütün üsullar və ayarlar) **→ How safe is it?** (Bu nə qədər təhlükəsizdir?). Eyni keçid pulsuz serverlərdən əvvəlki sualda və proksi siyahısının altında da var.
- **Android telefonda:** **Daha çox → Kömək → Nə qədər təhlükəsizdir?**

## Telefonda VPN olması sizi riskə atırsa

Android-də **Daha çox → Gözə dəyməyən tətbiq** açın:

- **Əsas ekran nişanı və adı.** Əsas ekran və Android TV üçün Kalkulyator, Qeydlər, Hava və ya Saat seçin. Bildirişlər neytral olur və kilid ekranında gizli qalır. Sürətli ayarlar düyməsi və əsas ekran vidceti də neytral qalır və ya onları silə bilərsiniz. Android yenə də əsl adı Android ayarlarında, qoşulu olanda VPN işarəsini vəziyyət sətrində və tələb etdiyi sistem bildirişini göstərir.
- **Tətbiq kilidi.** Tətbiqi açanda telefonun barmaq izi, üz tanıma, PIN və ya naxışını dərhal və ya arxa planda 1 yaxud 5 dəqiqədən sonra tələb edin. Səhifələr heç vaxt son tətbiqlər siyahısında görünmür. Bağlantı, sürətli ayarlar düyməsi və bildiriş düymələri işləməyə davam edir ki, bağlantını söndürməkdən məhrum olmayasınız.
- **Hər şeyi sil.** Bir təsdiqdən sonra telefondan bütün saxlanmış bağlantıları, ayarları, siyahıları və hesabatları silir və tətbiqi quraşdırıldıqdan sonrakı kimi bağlayır.

Nəyə ehtiyacınız olduğundan əmin deyilsiniz? [Proksi, VPN, Tor və ya DNS](vpn-proxy-tor-dns.az.md). VPN-dən qurtulmaq istəyirsiniz? [Onu söndürün və ya silin](turn-off-vpn.az.md) və [ödənişi ləğv edin](cancel-vpn-subscription.az.md).

Ümumiyyətlə tanımadığınız şəxslər olmasın istəyirsiniz? [Etibar etdiyiniz birindən proksi və ya VPN](i-have-a-key.az.md) götürün və ya [öz serverinizi](own-server.az.md) qurun. Tətbiqin özünün hansı ünvanlara müraciət etdiyi [Məxfilik](../privacy.md) bölməsində yazılıb.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
