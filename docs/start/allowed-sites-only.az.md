---
layout: guide
lang: az
title: "Yalnız icazə verilən saytlar açılır"
description: "Şəbəkənizin yalnız bəzi saytlara girişə icazə verib-vermədiyini və nə edə biləcəyinizi öyrənin."
entrance: both
order: 3
---

# Yalnız icazə verilən saytlar açılır

[English](allowed-sites-only.md)

Bəzi şəbəkələrdə yalnız icazə verilən saytların siyahısındakı səhifələr açılır. Məsələn, siyahıda banklar, dövlət saytları və ölkənizdəki bir neçə iri şirkət ola bilər. Qalan saytlar və adi serverlər cavab vermir. Bu, ən çox mobil şəbəkələrdə baş verir.

**Belə şəbəkədən çıxış yoluna nə bu tətbiq, nə də başqa kimsə zəmanət verə bilər.** Bu, operatordan və bölgədən asılıdır, bir gün ərzində dəyişə bilər.

Bir neçə saytdan başqa hər şey sizə bağlıdırsa, heç kim şəbəkədən çıxa bilməz.

**Lazım olan düymə: Burada yalnız icazə verilən saytların açılıb-açılmadığını yoxlayın**

## Android telefonda

[Workbench VPN](phone-android.az.md) tətbiqimiz telefonun öz şəbəkəsini yoxlayır. Kompüter lazım deyil.

1. Wi-Fi-ni və başqa VPN-ləri söndürün. Telefon indi mobil internetdən istifadə edir.
2. Tətbiqi açın, **Daha çox**, sonra **Məhdud şəbəkələr** bölməsinə toxunun.
3. **İndi yoxlayın** düyməsinə toxunun.
4. Cavabı oxuyun. Cavab əsas səhifədə də görünür.
   - **“Adi şəbəkə.”** **Əsas** və **Qoşulun** düymələrinə toxunun. Düyməyə toxunmaq kifayətdir.
   - **“Burada yalnız icazə verilən saytlar açılır.”** 5-ci addıma keçin.
   - **Aydın cavab yoxdur.** Əllə yoxlayın: bankınız açılır, amma `wikipedia.org` və `github.com` açılmırsa, 5-ci addıma keçin.
5. Ev Wi-Fi-si kimi başqa şəbəkəyə qoşulun və **Qoşulun** düyməsinə toxunun.
6. Başqa şəbəkə yoxdur? Elə buradaca **Qoşulun** düyməsinə toxunun. Tətbiq əvvəlcədən saxladığı serverləri yoxlayacaq.

**Əvvəlcədən hazırlaşın.** Həmin səhifədə ehtiyatda neçə server olduğu və ehtiyatın nə vaxt yeniləndiyi göstərilir. **Hazırlayın** düyməsi ehtiyatı dərhal toplayır. Bunu adi şəbəkədə edin. Tətbiq ehtiyatı özü də yeniləyir: **Aydındır, qoşul** düyməsi ilə pulsuz serverlərə bir dəfə icazə verin və Wi-Fi-də olanda tətbiqi arabir açın. Belə şəbəkə üçün siyahılar varsa, tətbiq gündə bir dəfə işlək 100 serverədək ehtiyatı yeniləyir.

## Kompüterdə

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Telefonda Wi-Fi-ni və VPN-i söndürün, sonra giriş nöqtəsini yandırın (iPhone-da **Şəxsi giriş nöqtəsi**). Kompüteri telefona qoşun. İndi kompüter mobil internetdən istifadə edir.
2. Proxy Workbench-i açın və solda **Internet** (İnternet) bölməsini seçin. Tətbiq hələ quraşdırılmayıb? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. **All ways and settings** (Bütün üsullar və ayarlar), sonra **Find out why a site does not open** (Saytın niyə açılmadığını öyrənin) düyməsinə basın.
4. **Check whether only allowed sites open here** (Burada yalnız icazə verilən saytların açılıb-açılmadığını yoxlayın) düyməsinə basın və cavabı oxuyun.
   - **“This network has no allowed list.”** (“Bu şəbəkədə icazə verilən saytların siyahısı yoxdur.”) [Bir düymə](connect.az.md) kifayətdir.
   - **“Only sites from an allowed list open on this network now.”** (“Bu şəbəkədə indi yalnız icazə verilən siyahıdakı saytlar açılır.”) 5-ci addıma keçin.
   - **Aydın cavab yoxdur.** Hələlik tətbiq üç ölkənin icazə verilən saytlarını tanıyır. Başqa yerlərdə əllə yoxlayın: bankınız açılır, amma `wikipedia.org` və `github.com` açılmırsa, 5-ci addıma keçin.
5. Ev Wi-Fi-si kimi başqa şəbəkəyə qoşulun və **Connect** (Qoşulun) düyməsinə basın. Ev internetində çox vaxt belə siyahı olmur.
6. Başqa şəbəkə yoxdur? Elə buradaca **Connect** (Qoşulun) düyməsinə basın. Tətbiq əvvəlcədən saxladığı serverləri yoxlayacaq.

<img src="../assets/screenshots/open/allowed-check.webp" alt="İcazə verilən saytların siyahısının yoxlanma cavabı" width="440">

Yanınızda kompüter yoxdur, yalnız iPhone var? Telefonda bankınız açılır, amma `wikipedia.org` və `github.com` açılmırsa, belə siyahı ola bilər.

## İnternet hələ açıqkən hazırlaşın

Belə şəbəkədə artıq heç nə yükləmək olmur. Buna görə kompüterdəki tətbiq serverləri əvvəlcədən saxlayır.

1. Bir dəfə **Connect** (Qoşulun) düyməsinə basın və **Got it, connect** (Aydındır, qoşul) düyməsi ilə pulsuz serverlərə icazə verin.
2. Tətbiqi arabir işlədin. O, gündə bir dəfə işlək 200 serverədək ehtiyatı yeniləyib kompüterinizdə saxlayır.
3. Ehtiyatı yaxınlarınıza da verin: [tətbiqi internetsiz paylaşın](without-internet.az.md).

Şəbəkə açıqkən bu serverlərdən hansının şəbəkə bağlanandan sonra işləyəcəyini heç kim bilmir. Bəziləri işləyir, bəzən heç biri işləmir.

## Son yol: öz giriş serveriniz

Biri xaricdə, digəri ölkə daxilində olmaqla iki server icarəyə götürürsünüz. Bu, ödənişlidir, şəbəkədən keçməyən hər ünvan da sizə əlavə xərc yaradır. Ölkə daxilindəki serverin hostinq şirkəti onu kimin icarəyə götürdüyünü bilir və bu məlumatı səlahiyyətli orqanlara verməli ola bilər. Qaydalar ölkədən ölkəyə dəyişir. Əvvəlcə öz ölkənizdəki qaydaları öyrənin. [İş prinsipi](own-entry-server.az.md)

## İşləmədisə

- **Yoxlama aydın cavab vermir.** Hələlik əksər ölkələrdə bu adi haldır. Yuxarıda göstərildiyi kimi əllə yoxlayın. Olmasa, bir neçə dəqiqə gözləyib yenidən cəhd edin. Məhdudiyyətlər gəlib-gedə bilər.
- **Dünən işləyirdi.** Siyahı dəyişir. Başqa şəbəkəni bir də yoxlayın.
- **Sizə yalnız zəng etmək və ya yazışmaq lazımdır.** Adi telefon zəngləri və SMS üçün internet lazım deyil.

Nəsə alınmadı? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
