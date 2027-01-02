---
layout: guide
lang: az
title: "Discord: səsli zənglər və ekran paylaşımı"
description: "UDP ilə VPN-də Discord səs xətalarını düzəldin və VPN-dən yalnız Discord-u keçirin."
entrance: open
order: 33
---

# Discord: səsli zənglər və ekran paylaşımı

[English](discord.md)

Discord çatı açılmır, səs RTC Connecting və ya No Route mərhələsində ilişib qalır, ya da ekran paylaşımı işləmir.

[Discord Voice Connection Errors](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) səhifəsində qeyd olunur ki, Discord səsli rabitəsi UDP tələb edir və yalnız UDP dəstəkləyən VPN-lərdə işləyir. Yalnız brauzer üçün olan proxy Discord-un səs trafikini ötürmür.

## VPN-dən yalnız Discord (Windows və Linux)

1. Proxy Workbench-i açın və **İnternet** bölməsini seçin. **Bütün üsullar və ayarlar**, sonra **Bağlantıdan hansı saytların keçdiyini seç** düyməsini basın.
2. Yalnız digər proqramların əsl ünvanınızdan istifadə etməsinə razısınızsa davam edin. **Proqramlar** altında **Yalnız bu proqramlar VPN ilə** seçimini edin, **Proqram seç** düyməsini basın və Discord-u seçin (yeniləmələr onu versiya qovluğuna qoyursa, içindəki Discord faylını seçin).
3. Tətbiqin proqram üzrə yönləndirmə aparması və UDP ötürməsi üçün **Bütün kompüter, bütün proqramlar (VPN)** seçimini yandırın.
4. **Saxlayın**, sonra **Qoşul** düyməsini basın ([VPN-dən nəyin keçəcəyini seçin](whole-computer.az.md)).

Mac-inizdə proqram seçicisi yoxdursa, səsli zənglər üçün **Bütün kompüter**, veb çat üçün isə **Yalnız siyahımdakı saytlar** istifadə edin.

## Android telefonda

1. [Workbench VPN](phone-android.az.md)-i açın, **Nə üçün: hər şey** bölməsinə toxunun və **Zənglər** seçin (ya da **Daha çox** → **Oyunlar və zənglər** bölməsini açın).
2. **Qoşul** düyməsinə toxunun. Digər tətbiqlərin ünvanınızı görməsinə razısınızsa, **Daha çox** → **VPN-dən istifadə edən tətbiqlər** bölməsində digər tətbiqləri söndürün.
3. Geri qayıdın və soruşularsa **İndi yenidən qoşulun** düyməsinə toxunun. Android VPN olmadan bağlantıları bloklayırsa, digər tətbiqlərin internetə çıxışı olmayacaq.

Pulsuz serverlər tez-tez UDP-ni kəsir və ya zəngin ortasında kəsilir; uzun səsli söhbətlər və ekran paylaşımı üçün [öz serveriniz](own-server.az.md) daha sabitdir. Pulsuz açıq serverlərdə Discord parolunuzu daxil etməyin ([Təhlükəsizdirmi?](is-it-safe.az.md)).

## İşləmirsə

- Səs RTC Connecting və ya No Route mərhələsində qalır. **Bütün kompüter** seçiminin aktiv olduğundan əmin olun, sonra UDP ötürən serveri tapmaq üçün **Başqa server** düyməsini basın.
- Discord yeniləmədən sonra işləməyi dayandırdı. Yeniləmə proqram faylının yerini dəyişə bilər. Köhnə sətri silin və yeni Discord faylını yenidən seçin.
- Səs yalnız brauzerdə işləyir. [Discord Support](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) məsləhət verdiyi kimi Discord üçün yerli firewall və ya antivirus qaydalarını yoxlayın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
