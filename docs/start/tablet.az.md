---
layout: guide
lang: az
title: "Planşet üçün VPN: Android və iPad"
description: "Android planşetinə (Android 10 və ya daha yeni) Workbench VPN quraşdırın, yaxud iPad-də açıq siyahımızla pulsuz App Store tətbiqindən istifadə edin."
entrance: open
order: 3.5
---

# Planşet üçün VPN: Android və iPad

[English](tablet.md)

Bəli, planşetlərdə də işləyir. Android planşetində (Android 10 və ya daha yeni) pulsuz **Workbench VPN** tətbiqimiz birbaşa işləyir. iPad (iPadOS 15 və ya daha yeni) açıq server siyahımızla pulsuz App Store tətbiqi vasitəsilə, ya da kompüter və ya Android telefon üzərindən qoşulur.

**Lazım olan düymə: Qoşulun**

## Android planşetində

Android 10 və ya daha yeni versiya lazımdır, hesab lazım deyil.

1. Planşetdə [yükləmə səhifəsini](https://proxyworkbench.com/download.az.html#android) açın və Android faylına (`.apk`) toxunun. Əvvəlcə `ARM64` götürün; planşet qəbul etməsə, `ARMv7` (Chromebook və ya emulyatorda isə `x86-64`) götürün.
2. Yüklənmiş faylı açın. Soruşulanda brauzerə tətbiq quraşdırmağa icazə verin, sonra **Quraşdır** düyməsinə toxunun.
3. **Workbench VPN** tətbiqini açın, **Başla**, sonra **Qoşulun** düyməsinə toxunun.
4. Tanımadığınız şəxslərin pulsuz serverlərini daxil etmək üçün **Aydındır, qoşul**, onları ötürmək üçün isə **Başqalarının serverləri olmadan** seçin.
5. Android-in VPN icazə sorğusunu təsdiqləyin ([Google](https://support.google.com/android/answer/9089766)).
6. **Qoşulub** yazısını gözləyin, sonra Android ayarlarında brauzeriniz üçün naməlum tətbiqləri quraşdırma icazəsini söndürün.

Android quraşdırma xətaları (Samsung **Auto Blocker** daxil olmaqla), USB ilə quraşdırma və əlavə seçimlər üçün [Android telefonda bloklanmış saytları açın](phone-android.az.md#does-not-install) səhifəsinə baxın.

## iPad-də

Öz tətbiqimiz App Store-da yoxdur. Bunun əvəzinə pulsuz üçüncü tərəf tətbiqi (bu layihədən kənar hazırlanmış) quraşdırın və hər 3 saatdan bir yoxlanılan açıq server siyahımızı əlavə edin:

1. [App Store](https://apps.apple.com/app/id6596777532)-dan **Hiddify Proxy & VPN** quraşdırın (tərtibatçı: Holistic Resilience, iPadOS 15.5 və ya daha yeni). Regionunuzda yoxdursa, [App Store](https://apps.apple.com/app/id6472431552)-dan **Karing** quraşdırın (tərtibatçı: Supernova Nebula LLC, iPadOS 15.0 və ya daha yeni).
2. iPad-də [serverlər səhifəsini](https://proxyworkbench.com/servers.az.html) açın və **Ölkələr** bölməsinə qədər enin.
3. Hiddify-da öz ölkənizdən başqa istənilən ölkə sətrində **Hiddify** üzərinə toxunun, **Profil əlavə edilsin?** → **OK** təsdiqləyin və **Qoşulmaq üçün toxunun** düyməsini basın. Karing-də **Kopyalayın** düyməsinə toxunun və onu [iPhone və iPad təlimatında](iphone-without-computer.az.md#hiddify-app-store-unuzda-yoxdursa) göstərildiyi kimi idxal edin.
4. iPadOS soruşanda VPN konfiqurasiyasına icazə verin ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)) və **Qoşuldu** yazısını gözləyin.

iPad-i həmçinin [kompüter vasitəsilə](phone-iphone.az.md) və ya [Android telefondan](android-hotspot-vpn.az.md) qoşmaq olar.

## Nələri bilmək lazımdır

- Pulsuz serverlər tanımadığınız şəxslərə məxsusdur və sahibləri hansı saytları açdığınızı görür. Onlar saytlar və videolar üçün uyğundur, parollar, bank və sənədlər üçün yox. Bax: [Nə qədər təhlükəsizdir?](is-it-safe.az.md).
- Öz serverlərinizi Android cihazları arasında köçürmək üçün **Daha çox → Başqa telefona köçür** istifadə edin (planşetlərdə də işləyir).
- Pulsuz serverlər gəlib-gedir. Hər gün sabit bağlantı üçün [öz serverinizi](i-have-a-key.az.md) və ya [öz proksinizi](own-proxy.az.md) əlavə edin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
