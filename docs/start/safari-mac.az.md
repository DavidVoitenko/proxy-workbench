---
layout: guide
lang: az
title: "Mac-də Safari-ni Proxy Workbench vasitəsilə işlədin"
description: "Brauzer uzantısı olmadan macOS sistem proksi ayarları ilə Safari-ni Proxy Workbench-dən keçirin."
entrance: open
order: 41
---

# Mac-də Safari-ni Proxy Workbench vasitəsilə işlədin

[English](safari-mac.md)

Mac-də Safari-dən istifadə edirsiniz və onu Proxy Workbench vasitəsilə işlətmək istəyirsiniz, çünki brauzer uzantımız Safari-də deyil, Chrome və Firefox-da işləyir.

1. Mac-də Proxy Workbench-i açın, solda **İnternet** bölməsini seçin və **Qoşul** düyməsinə basın.
2. **Qoşuldunuz** və ya **Aktivdir, serversiz** yazısını gözləyin. Standart **Brauzer və əksər proqramlar** rejimində Proxy Workbench aktiv şəbəkə xidmətinizdə macOS HTTP və HTTPS proksisini qurur və Safari onu avtomatik istifadə edir ([Apple proksi ayarları](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. macOS şəbəkə proksi ayarlarını dəyişmək üçün administrator parolunuzu istəsə, sistem pəncərəsində təsdiqləyin.
4. Safari-ni açın və saytların hansı ünvanı gördüyünü yoxlayın ([Sürəti və ünvanı yoxlayın](check-connection.az.md)). Tətbiq **Aktivdir, serversiz** göstərəndə saytlar hələ də öz ünvanınızı görür.
5. Bitirəndə tətbiqdə və ya saatın yanındakı Mac menyu zolağında **Bağlantını kəsin** düyməsinə basın. Proxy Workbench əvvəlki macOS proksi ayarlarını bərpa edir.

Tanımadığınız şəxslərin pulsuz serverləri üzərindən parol daxil etməyin və bank tətbiqlərini açmayın ([Bu nə dərəcədə təhlükəsizdir?](is-it-safe.az.md)).

## Alınmadısa

- **Safari proksini nəzərə almır və ya köhnə ölkənizi göstərir.** **System Settings → Apple Account → iCloud → Private Relay** bölməsində [iCloud Private Relay](https://support.apple.com/en-us/102602) seçimini yoxlayın və Proxy Workbench-dən istifadə edərkən onu müvəqqəti dayandırın, yaxud [**Bütün kompüter**](whole-computer.az.md) seçimini yandırın.
- **macOS-un nə tətbiq etdiyini yoxlamaq istəyirsiniz.** Safari-də **Safari → Settings → Advanced → Proxies → Change Settings** ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)) bölməsini açın.
- **Başqa VPN artıq açıqdır.** Onu söndürün və ya [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) təlimatına əməl edin.
- **Qəzadan sonra internet yoxdur.** Ayarları bərpa etməsi üçün Proxy Workbench-i yenidən açın və ya [VPN-dən sonra interneti düzəldin](fix-internet.az.md) səhifəsinə baxın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
