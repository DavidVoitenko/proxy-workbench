---
layout: guide
lang: az
title: "VPN-dən nəyin keçdiyini seçin"
description: "Bütün kompüter yoxsa yalnız brauzer, bütün saytlar yoxsa yalnız bəziləri."
entrance: open
order: 8
---

# VPN-dən nəyin keçdiyini seçin

[English](whole-computer.md)

Başlanğıcda VPN brauzerə və əksər proqramlara xidmət edir. Bəzi proqramlar onu nəzərə almır və əvvəlki kimi internetə çıxır. Bir keçid bütün proqramları VPN-ə qoşur.

**Lazım olan keçid: Bütün kompüter**

## Bütün kompüter

1. Proxy Workbench-i açın və soldan **İnternet** bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Qoşul** düyməsinə basın və **Qoşuldunuz** yazısını gözləyin.
3. **Bütün üsullar və ayarlar** düyməsinə basın və **Bütün kompüter** seçimini yandırın. **Aktivdir, serversiz** yazısını görürsünüz və belə keçid yoxdur? Hazırda tətbiq serversiz işləyir. **Server vasitəsilə qoşul** düyməsinə basın, sonra **Bütün kompüter** seçimini yandırın. Hər dəfə serverdən keçmək üçün **Bütün üsullar və ayarlar → Bağlantıdan hansı saytların keçdiyini seç** bölməsini seçin, **Ünvanımı həmişə gizlət** qutusunu işarələyin, **Saxlayın** düyməsinə basın və yenidən qoşulun.
4. Sistem icazə istəyir. Mac və ya Linux-da parolunuzu daxil edin, Windows-da **Yes** basın. Pəncərə sistemə aiddir, tətbiq parolu görmür.
5. Keçidin altında **Bütün brauzerlər və tətbiqlər** sözlərini gözləyin.

![Bütün üsullar və ayarlar səhifəsi: Bütün kompüter keçidi və Bütün brauzerlər və tətbiqlər yazısı](../assets/screenshots/open/whole-computer.webp)

Keçid aktiv olduğu müddətdə tətbiq yalnız server vasitəsilə olan üsullardan istifadə edir. Onu söndürəndə VPN yenidən yalnız brauzerə və əksər proqramlara xidmət edir. Sistemə heç nə quraşdırılmır, ona görə tətbiqi yenidən başlatdıqda icazə yenidən istənilir.

## Yalnız bəzi saytlar

1. **Bütün üsullar və ayarlar**, sonra **Bağlantıdan hansı saytların keçdiyini seç** düyməsinə basın.
2. Üç variantdan birini seçin:
   - **Hamısı**.
   - **Yalnız siyahımdakı saytlar**. Digərləri VPN-siz olduğu kimi birbaşa açılır.
   - **Bunlardan başqa hamısı**. Bankınız və VPN qəbul etməyən digər saytlar üçün uyğundur.
3. Saytları hər sətirdə bir dənə olmaqla yazın.
4. **Saxlayın** düyməsinə basın.

Birbaşa açılan saytlar həmişə sizin real ünvanınızı görür.

## Yalnız bəzi proqramlar

Windows və Linux-da proqram siyahısının necə işləyəcəyini seçə bilərsiniz:

1. **Bütün üsullar və ayarlar**, sonra **Bağlantıdan hansı saytların keçdiyini seç** düyməsinə basın.
2. **Proqramlar** altında ikisindən birini seçin:
   - **Bu proqramlar VPN-siz**. Onlar birbaşa internetə çıxır, qalan hər şey VPN-dən keçir.
   - **Yalnız bu proqramlar VPN ilə**. DNS-ləri də daxil olmaqla qalan hər şey birbaşa internetə çıxır.
3. Proqramları **Proqram seç** ilə əlavə edin. Proqram başqa proqramı, məsələn oyun başladıcısını və ya köməkçini işə salırsa, həmin faylı da əlavə edin.
4. **Yalnız bu proqramlar VPN ilə** üçün **Bütün kompüter, bütün proqramlar (VPN)** seçimini də yandırın və **Saxlayın** düyməsinə basın. Sistem proxy-si proqramları bir-birindən ayıra bilmir.

**Yalnız bu proqramlar VPN ilə** aktiv olanda və heç bir server cavab verməyəndə yalnız siyahıdakı proqramlar bağlantını itirir. **Bağlantı kəsilərsə internetsiz qal** qutusunu işarəli saxlayın: onda VPN yenidən başlayanda da onlar birbaşa internetə çıxmır. Tətbiqin yerli portuna əl ilə yönəldilən brauzer də bu rejimdə VPN-dən istifadə edir. Siyahı boş olanda proqram əlavə edənədək **Qoşul** düyməsi sönülü qalır.

macOS-da sistem hansı proqramın bağlantı açdığını etibarlı şəkildə bildirmir, ona görə bu seçim orada gizlədilib. Bunun əvəzinə yuxarıdakı sayt siyahılarından istifadə edin.

Əmr sətrində `--device` və bir ya da daha çox `--only-app` yolunu ötürün:

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## VPN kəsilərsə

VPN kəsiləndə saytların real ünvanınızı görməməsi üçün **Bütün üsullar və ayarlar → Bağlantıdan hansı saytların keçdiyini seç** bölməsini açın, **Bağlantı kəsilərsə internetsiz qal** qutusunu işarələyin və **Saxlayın** düyməsinə basın. Bundan sonra brauzerdəki saytlar VPN qayıdanadək gözləyir. VPN-i nəzərə almayan proqramlar yenə də yan keçir: onlar üçün **Bütün kompüter** seçimini də yandırın. Tətbiqdən çıxmaq və ya **Bağlantını kəsin** düyməsinə basmaq bu qorumanı bitirir.

## İşləmirsə

- **Sistem pəncərəsini bağladınız.** Keçidi yenidən yandırın və razılaşın.
- **Şirkət və ya məktəb kompüterindən istifadə edirsiniz.** İcazə verməyə bilər. Keçidi sönülü saxlayın: brauzer onsuz da işləyir.
- **Başqa VPN aktivdir.** Əvvəlcə onu söndürün.
- **Linux keçidi göstərmir.** İş masasına `pkexec` lazımdır. `polkit` paketini (bəzi sistemlərdə `pkexec`) quraşdırın və tətbiqi yenidən başladın.
- **Bir sayt açılmaqdan imtina edir.** Onu **Bunlardan başqa hamısı** siyahısına əlavə edin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
