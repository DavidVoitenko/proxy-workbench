---
layout: guide
lang: az
title: "Bir faylda şifrələnmiş DNS və bir sətirlik Wi-Fi proksi"
description: "Proxy Workbench-in tətbiqsiz iPhone üçün artıq təklif etdikləri: şifrələnmiş DNS profili və bir sətirlik avtomatik Wi-Fi proksi."
entrance: open
order: 14.6
---

# Bir faylda şifrələnmiş DNS və bir sətirlik Wi-Fi proksi

[English](iphone-dns-proxy.md)

Hər iki seçim Proxy Workbench-də artıq mövcuddur və eyni Wi-Fi şəbəkəsindəki kompüter vasitəsilə işləyir: şifrələnmiş DNS profili terminaldan verilir, bir sətirlik Wi-Fi proksi isə birbaşa kompüter tətbiqinin içindədir. Heç biri ev Wi-Fi şəbəkənizdən kənarda tam VPN-i əvəz etmir.

## Bir faylda şifrələnmiş DNS (iOS 14 və daha yeni)

`.mobileconfig` profili DNS sorğularını Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) və ya AdGuard (`adguard`) vasitəsilə şifrələyir. Bu, VPN deyil: yalnız DNS sorğularını sadə bloklamalardan gizlədir və IP ünvanınızı dəyişmir ([Proksi, VPN, Tor və ya DNS](vpn-proxy-tor-dns.az.md)).

1. Kompüterdə terminalda bu əmri işlədin:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   `cloudflare` əvəzinə `google`, `quad9` və ya `adguard` yaza bilərsiniz.
2. Eyni Wi-Fi şəbəkəsində QR kodu iPhone kamerası ilə skan edin və səhifəni **Safari** brauzerində açın (digər brauzerlər profili quraşdırmayacaq). Kompüterinizin sertifikatı barədə xəbərdarlıq gözləniləndir: yalnız ünvan uyğun gəlirsə davam edin.
3. **Download the setting** və **Allow** düymələrinə toxunun.
4. 8 dəqiqə ərzində **Settings → Profile Downloaded** bölməsini açın və **Install** düyməsinə toxunun ([Apple](https://support.apple.com/102400)).

Profili sonra silmək üçün **Settings → General → VPN & Device Management** bölməsini açın və **Remove Profile** düyməsinə toxunun ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). Saytda hələlik kompüter düyməsi və ya birbaşa `.mobileconfig` yükləməsi yoxdur: indi yalnız terminaldan işləyir. Ətraflı: [Telefonları kompüterdən qoşun](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## Wi-Fi-də bir sətirlik proksi

Bu, iPhone-a heç bir tətbiq quraşdırmadan Safari-ni və əksər iPhone tətbiqlərini kompüterinizdəki Proxy Workbench bağlantısından keçirir ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

1. Kompüterdə **Internet** (İnternet) bölməsini açın, **Connect** (Qoşulun) düyməsinə basın və **You are connected** (Qoşulmusunuz) yazısını gözləyin.
2. **All ways and settings** (Bütün üsullar və ayarlar) **→ Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol və ya yönləndirici qoşun) **→ iPhone → Without apps, over this Wi-Fi** (Tətbiqsiz, bu Wi-Fi ilə) basın. (Terminal: `proxy-workbench unblock share --wifi`.)
3. iPhone-da QR kodu skan edin və **Copy the address** düyməsinə toxunun.
4. **Settings → Wi-Fi** bölməsini açın, şəbəkənizin yanındakı “i” işarəsinə toxunun, aşağıda **Configure Proxy** bəndini açın, **Automatic** seçin, ünvanı **URL** sahəsinə yapışdırın və **Save** düyməsinə toxunun.
5. Telefon səhifəsinə qayıdın və **Check** düyməsinə toxunun.

**Məhdudiyyətlər:** yalnız kompüter eyni Wi-Fi şəbəkəsində açıq qaldığı müddətdə işləyir (yaxınlıqda kompüter olmadan uzaqdan bir sətirlik proksi yoxdur). Zənglər, oyunlar, poçt və bəzi messencerlər kompüterdən yan keçir. Bitirəndə **Configure Proxy** bəndini yenidən **Off** vəziyyətinə gətirin, əks halda kompüter söndürüləndə saytlar açılmayacaq. Ətraflı: [iPhone-u qoşun: üç üsul](phone-iphone.az.md#2-tətbiqsiz-bu-wi-fi-üzərindən).

Kompüteriniz pulsuz serverlərdən istifadə edirsə, onları tanımadığınız şəxslər işlədir və hansı saytları açdığınızı görürlər. Onlar vasitəsilə parol daxil etməyin və bankınızı açmayın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
