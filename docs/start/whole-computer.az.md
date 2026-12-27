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

**Lazım olan keçid: Entire computer (Bütün kompüter)**

## Bütün kompüter

1. Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Connect** (Qoşulun) düyməsinə basın və **You are connected** (Qoşulmusunuz) yazısını gözləyin.
3. **All ways and settings** (Bütün üsullar və ayarlar) düyməsinə basın və **Entire computer** (Bütün kompüter) seçimini yandırın. **On, without a server** (Aktivdir, serversiz) yazısını görürsünüz və belə keçid yoxdur? Hazırda tətbiq serversiz işləyir. **Connect through a server** (Server vasitəsilə qoşulun) düyməsinə basın, sonra **Entire computer** (Bütün kompüter) seçimini yandırın. Hər dəfə serverdən keçmək üçün **All ways and settings → Choose which sites go through the connection** (Bütün üsullar və ayarlar → Bağlantıdan hansı saytların keçdiyini seçin) bölməsini seçin, **Always hide my address** (Ünvanımı həmişə gizlət) qutusunu işarələyin, **Save** (Saxla) düyməsinə basın və yenidən qoşulun.
4. Sistem icazə istəyir. Mac və ya Linux-da parolunuzu daxil edin, Windows-da **Yes** basın. Pəncərə sistemə aiddir, tətbiq parolu görmür.
5. Keçidin altında **All browsers and apps** (Bütün brauzerlər və tətbiqlər) sözlərini gözləyin.

![Bütün üsullar və ayarlar səhifəsi: Entire computer keçidi və All browsers and apps yazısı](../assets/screenshots/open/whole-computer.webp)

Keçid aktiv olduğu müddətdə tətbiq yalnız server vasitəsilə olan üsullardan istifadə edir. Onu söndürəndə VPN yenidən yalnız brauzerə və əksər proqramlara xidmət edir. Sistemə heç nə quraşdırılmır, ona görə tətbiqi yenidən başlatdıqda icazə yenidən istənilir.

## Yalnız bəzi saytlar

1. **All ways and settings** (Bütün üsullar və ayarlar), sonra **Choose which sites go through the connection** (Bağlantıdan hansı saytların keçdiyini seçin) düyməsinə basın.
2. Üç variantdan birini seçin:
   - **Everything** (Hər şey).
   - **Only sites from my list** (Yalnız siyahımdakı saytlar). Digərləri VPN-siz olduğu kimi birbaşa açılır.
   - **Everything except** (Hər şey, bunlardan başqa). Bankınız və VPN qəbul etməyən digər saytlar üçün uyğundur.
3. Saytları hər sətirdə bir dənə olmaqla yazın.
4. **Save** (Saxla) düyməsinə basın.

Birbaşa açılan saytlar həmişə sizin real ünvanınızı görür.

## Yalnız bəzi proqramlar

Windows və Linux-da proqram siyahısının necə işləyəcəyini seçə bilərsiniz:

1. **All ways and settings** (Bütün üsullar və ayarlar), sonra **Choose which sites go through the connection** (Bağlantıdan hansı saytların keçdiyini seçin) düyməsinə basın.
2. **Programs** (Proqramlar) altında ikisindən birini seçin:
   - **These programs without the VPN** (Bu proqramlar VPN-siz). Onlar birbaşa gedir, qalan hər şey VPN-dən keçir.
   - **Only these programs through the VPN** (Yalnız bu proqramlar VPN-dən). DNS-ləri də daxil olmaqla qalan hər şey birbaşa gedir.
3. Proqramları **Choose a program** (Proqram seçin) ilə əlavə edin. Proqram başqa proqramı, məsələn oyun başladıcısını və ya köməkçini işə salırsa, həmin faylı da əlavə edin.
4. **Only these programs through the VPN** (Yalnız bu proqramlar VPN-dən) üçün **Whole computer, every program (VPN)** (Bütün kompüter, bütün proqramlar (VPN)) seçimini də yandırın və **Save** (Saxla) düyməsinə basın. Sistem proxy-si proqramları bir-birindən ayıra bilmir.

**Only these programs through the VPN** (Yalnız bu proqramlar VPN-dən) aktiv olanda və heç bir server cavab verməyəndə yalnız siyahıdakı proqramlar bağlantını itirir. **Stay offline if the connection drops** (Bağlantı kəsilsə oflayn qal) qutusunu işarəli saxlayın: onda VPN yenidən başlayanda da onlar birbaşa getmir. Tətbiqin yerli portuna əl ilə yönəldilən brauzer də bu rejimdə VPN-dən istifadə edir. Siyahı boş olanda proqram əlavə edənədək **Connect** (Qoşulun) düyməsi sönülü qalır.

macOS-da sistem hansı proqramın bağlantı açdığını etibarlı şəkildə bildirmir, ona görə bu seçim orada gizlədilib. Bunun əvəzinə yuxarıdakı sayt siyahılarından istifadə edin.

Əmr sətrində `--device` və bir ya da daha çox `--only-app` yolunu ötürün:

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## VPN kəsilərsə

VPN kəsiləndə saytların real ünvanınızı görməməsi üçün **All ways and settings → Choose which sites go through the connection** (Bütün üsullar və ayarlar → Bağlantıdan hansı saytların keçdiyini seçin) bölməsini açın, **Stay offline if the connection drops** (Bağlantı kəsilsə oflayn qal) qutusunu işarələyin və **Save** (Saxla) düyməsinə basın. Bundan sonra brauzerdəki saytlar VPN qayıdanadək gözləyir. VPN-i nəzərə almayan proqramlar yenə də yan keçir: onlar üçün **Entire computer** (Bütün kompüter) seçimini də yandırın. Tətbiqdən çıxmaq və ya **Disconnect** (Bağlantını kəsin) düyməsinə basmaq bu qorumanı bitirir.

## İşləmirsə

- **Sistem pəncərəsini bağladınız.** Keçidi yenidən yandırın və razılaşın.
- **Şirkət və ya məktəb kompüterindən istifadə edirsiniz.** İcazə verməyə bilər. Keçidi sönülü saxlayın: brauzer onsuz da işləyir.
- **Başqa VPN aktivdir.** Əvvəlcə onu söndürün.
- **Linux keçidi göstərmir.** İş masasına `pkexec` lazımdır. `polkit` paketini (bəzi sistemlərdə `pkexec`) quraşdırın və tətbiqi yenidən başladın.
- **Bir sayt açılmaqdan imtina edir.** Onu **Everything except** (Hər şey, bunlardan başqa) siyahısına əlavə edin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
