---
layout: guide
lang: az
title: "Minecraft serveri VPN və ya proksidən imtina edir"
description: "Kompüterdə və ya Android-də digər tətbiqləri VPN-də saxlayaraq Minecraft-ı birbaşa buraxın."
entrance: open
order: 23
---

# Minecraft serveri VPN və ya proksidən imtina edir

[English](minecraft.md)

VPN və ya proksi yandırılı olanda Minecraft çoxoyunçulu serveri bağlantınızdan imtina edir.

Bir çox çoxoyunçulu server botların və bloklanmadan yayınmağın qarşısını almaq üçün məlum VPN və proksi ünvanlarını bloklayır. [Minecraft Yardım](https://help.minecraft.net/hc/en-us) da çoxoyunçulu oyun işləməyəndə VPN, proksi, təhlükəsizlik divarı, NAT və portları yoxlamağı tövsiyə edir. İstisnanı yalnız IP ünvanınızı oyun serverinə göstərməyə razısınızsa edin. Eyni Java faylından istifadə edən digər proqramlar da VPN-dən kənara çıxa bilər.

## Kompüterdə

1. Proxy Workbench-i açın və soldan **Internet** (İnternet) seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Bütün üsullar və ayarlar), sonra **Choose which sites go through the connection** (Hansı saytların bağlantıdan keçəcəyini seçin) basın.
3. Windows və ya Linux-da **Programs without the VPN** (VPN-siz proqramlar) altında **Choose a program** (Proqram seçin) basın və həm Minecraft Launcher-i, həm də onun başlatdığı oyun və ya Java faylını əlavə edin ([VPN vasitəsilə bir proqram](one-program.az.md) təlimatına baxın).
4. Mac-ınızda proqram seçici yoxdursa, **Everything except** (Bunlardan başqa hamısı) seçin və serverin domen adını daxil edin. Bu, onun alt domenlərini də əhatə edir.
5. **Save** (Saxla) basın, Minecraft-ı yenidən başladın və serverə yenidən qoşulun.

## Android telefonda

1. [Workbench VPN](phone-android.az.md) açın və **Daha çox**, sonra **VPN-dən istifadə edən tətbiqlər** seçin.
2. Digər tətbiqlər VPN-də qalarkən Minecraft-ın birbaşa getməsi üçün onu söndürün.
3. Minecraft-ı bağlayın və yenidən açın.

Kompüterdə **Always hide my address** (Ünvanımı həmişə gizlət) yandırılı olduğu müddətdə istisna siyahısı dayandırılır. Həmişə hər serverin VPN və proksi ilə bağlı öz qaydalarına əməl edin.

## İşləmədisə

- Server hələ də imtina edir. Başladıcının istifadə etdiyi Java faylını əlavə etdiyinizi yoxlayın.
- Şəbəkənizdə Minecraft özü bloklanıb. Oyunu istisna etmək əvəzinə VPN-i yandırılı saxlayın, **Entire computer** (Bütün kompüter) aktiv edin və **Another server** (Başqa server) yaxud [öz proksinizi](own-proxy.az.md) sınayın.
- Digər çoxoyunçulu xətaları. Oyun versiyanızın serverlə uyğun olduğuna əmin olun və [Minecraft Yardım](https://help.minecraft.net/hc/en-us) səhifəsindəki hesab və ya təhlükəsizlik divarı məsləhətlərini yoxlayın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
