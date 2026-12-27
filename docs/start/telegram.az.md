---
layout: guide
lang: az
title: "Telegram-ı geri qaytarın"
description: "Tətbiq işləyərkən serversiz və hesabsız Telegram mesajlarını aktiv edin."
entrance: open
order: 7
---

# Telegram-ı geri qaytarın

[English](telegram.md)

Kompüterdə sizə server lazım deyil. Tətbiq `127.0.0.1` ünvanında yerli veb-proksi (MTProto/SOCKS5) başladır və Telegram-ı TLS WebSocket daxilində rəsmi veb girişə (`web.telegram.org`, [Telegram MTProto nəqliyyatları](https://core.telegram.org/mtproto/mtproto-transports)) ötürür, başqalarının serveri olmadan. Serversiz keçid aktiv olduqda veb girişi onunla yönləndirir, VPN qoşulu ikən veb ünvanlar işləməsə isə çalışan VPN-ə keçir. Provayderiniz həmin ünvanı görə bilər. Telegram mesajlarınızı həmişəki kimi özü şifrələyir. Bu üsul mesajlar üçündür. Zənglər üçün [bir düymə ilə qoşulun](connect.az.md) və [**Entire computer** (Bütün kompüter)](whole-computer.az.md) seçimini yandırın. Bunun əvəzinə yoxlanmış SOCKS5 proksi lazımdır? Bax: [Telegram üçün işləyən pulsuz proksilər](free-telegram-proxy.az.md).

**Lazım olan düymə: Turn on for Telegram (Telegram üçün yandır)**

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

## Kompüterdə

1. Proxy Workbench-i açın və solda **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz şəkildə açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Bütün üsullar və ayarlar), sonra **Free ways: without a server, Telegram** (Pulsuz üsullar: serversiz, Telegram) və **Telegram** düyməsinə basın.
3. **Turn on for Telegram** (Telegram üçün yandır) düyməsinə basın. Düymə **Open in Telegram** (Telegram-da aç) olaraq dəyişəndə yenidən basın.
4. Telegram `127.0.0.1` ünvanlı proksi server barədə kiçik bir pəncərə göstərir. Bu, sizin öz kompüterinizdir. **Connect Proxy** düyməsinə basın.
5. Bir neçə saniyədən sonra söhbətləriniz yenilənməyə başlayır.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram aktivdir, Telegram-da aç düyməsi görünür" width="440">

**Bilməli olduğunuz bir məqam.** Proxy Workbench heç vaxt Telegram hesabınızın kodunu və ya parolunu soruşmur.

Telegram-dan istifadə etdiyiniz müddətdə tətbiqi açıq saxlayın. Onun brauzer səhifəsini bağlaya bilərsiniz: tətbiqdən çıxanadək işləyir (Mac-də saatın yanındakı menyudan, Windows-da Başlat menyusundakı **Quit Proxy Workbench** ilə). Tətbiqi hər dəfə işə saldıqdan sonra bunu burada bir daha aktiv edin. Bu, yalnız bu kompüterdəki Telegram üçündür.

## Android telefonda

1. [Workbench VPN](phone-android.az.md)-i açın və **Qoşulun** düyməsinə toxunun.
2. **Qoşulub** yazısını gözləyin və aşağıdakı sətrə baxın. Orada ölkə adı yazılıb? Onda Telegram server üzərindən işləyir. Onu açın.
3. Sətirdə **Serversiz** yazılıb? Digər saytlar açıla bilər, amma Telegram bağlı qala bilər. **Ölkələr** düyməsinə toxunun, bir ölkə seçin və yenidən qoşulun: indi tətbiq yalnız serverləri götürür.

iPhone-da [bu üç üsuldan](phone-iphone.az.md) birini seçin.

## Artıq lazım olmayanda

Telegram-da **Settings → Advanced → Connection type** bölməsini açın və **Disable proxy** seçin. Proxy Workbench-i silib bu addımı unutsanız, Telegram onu axtarmağa davam edir və qoşulmur.

## Alınmadısa

- **Telegram daim qoşulmağa çalışır.** Tətbiqdə **Turn off** (Söndür), sonra yenidən **Turn on for Telegram** (Telegram üçün yandır) və **Open in Telegram** (Telegram-da aç) düyməsinə basın.
- **Tətbiqi bağladıqdan və ya kompüteri yenidən başlatdıqdan sonra Telegram dayandı.** Tətbiqi açın, eyni yerə keçin və **Turn on for Telegram** (Telegram üçün yandır) düyməsinə yenidən basın. Telegram özü yenidən qoşulur. Yaxud yuxarıda göstərildiyi kimi proksini söndürün.
- **Heç nə kömək etmir.** Şəbəkəniz Telegram veb saytını da bloklaya bilər. Onda [bir düymə ilə qoşulun](connect.az.md).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
