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

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Proxy Workbench-i açın və **Internet** (İnternet) bölməsini seçin. **All ways and settings** (Bütün yollar və ayarlar), sonra **Choose which sites go through the connection** (Bağlantıdan hansı saytların keçəcəyini seçin) basın.
2. Yalnız digər proqramların əsl ünvanınızdan istifadə etməsinə razısınızsa davam edin. **Programs** (Proqramlar) altında **Only these programs through the VPN** (VPN-dən yalnız bu proqramlar) seçin, **Choose a program** (Proqram seçin) basın və Discord-u seçin (yeniləmələr onu versiya qovluğuna qoyursa, içindəki Discord faylını seçin).
3. Tətbiqin proqram üzrə yönləndirmə aparması və UDP ötürməsi üçün **Whole computer, every program (VPN)** (Bütün kompüter, bütün proqramlar (VPN)) seçimini yandırın.
4. **Save** (Saxlayın), sonra **Connect** (Qoşulun) basın ([VPN-dən nəyin keçəcəyini seçin](whole-computer.az.md)).

Mac-inizdə proqram seçicisi yoxdursa, səsli zənglər üçün **Entire computer** (Bütün kompüter), veb çat üçün isə **Only sites from my list** (Yalnız siyahımdakı saytlar) istifadə edin.

## Android telefonda

1. [Workbench VPN](phone-android.az.md)-i açın, **Nə üçün: hər şey** bölməsinə toxunun və **Zənglər** seçin (ya da **Daha çox** → **Oyunlar və zənglər** bölməsini açın).
2. **Qoşulun** düyməsinə toxunun. Digər tətbiqlərin ünvanınızı görməsinə razısınızsa, **Daha çox** → **VPN-dən istifadə edən tətbiqlər** bölməsində digər tətbiqləri söndürün.
3. Geri qayıdın və soruşularsa **İndi yenidən qoşulun** düyməsinə toxunun. Android VPN olmadan bağlantıları bloklayırsa, digər tətbiqlərin internetə çıxışı olmayacaq.

Pulsuz serverlər tez-tez UDP-ni kəsir və ya zəngin ortasında ayrılır; uzun səsli söhbətlər və ekran paylaşımı üçün [öz serveriniz](own-server.az.md) daha sabitdir. Pulsuz açıq serverlərdə Discord parolunuzu daxil etməyin ([Təhlükəsizdirmi?](is-it-safe.az.md)).

## İşləmirsə

- Səs RTC Connecting və ya No Route mərhələsində qalır. **Entire computer** (Bütün kompüter) aktiv olduğundan əmin olun, sonra UDP ötürənini tapmaq üçün **Another server** (Başqa server) basın.
- Discord yeniləmədən sonra işləməyi dayandırdı. Yeniləmə proqram faylının yerini dəyişə bilər. Köhnə sətri silin və yeni Discord faylını yenidən seçin.
- Səs yalnız brauzerdə işləyir. [Discord Support](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) məsləhət verdiyi kimi Discord üçün yerli firewall və ya antivirus qaydalarını yoxlayın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
