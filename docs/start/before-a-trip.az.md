---
layout: guide
lang: az
title: "Səfərdən əvvəl hazırlıq"
description: "Adi internetiniz hələ işləyərkən tətbiqi, server ehtiyatını və oflayn faylları saxlayın."
entrance: open
order: 35
---

# Səfərdən əvvəl hazırlıq

[English](before-a-trip.md)

Yükləmə səhifəsinin və ya adi serverlərin bloklana biləcəyi bir yerə gedirsiniz, buna görə tətbiqin və işlək serverlərin əvvəlcədən hazır olmasını istəyirsiniz.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Normal internetiniz hələ varkən Proxy Workbench-i kompüterinizdə və Android telefonunuzda yeniləyin. Quraşdırıcını [yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html) fleş karta və ya telefona saxlayın və [yoxlama məbləğini müqayisə edin](../program/download-warnings.md).
2. **Internet → Country** (İnternet → Ölkə; Android-də: **Ölkələr**) bölməsini açın, lazım ola biləcək bir neçə ölkəni yoxlayın və tətbiqin əvvəlcə onları sınaması üçün işlək serverlərdəki ulduza toxunun ([Ölkə seçin](choose-country.az.md)).
3. Normal Wi-Fi-də ehtiyat toplayın: **All ways and settings → Find out why a site does not open** (Bütün üsullar və ayarlar → Saytın niyə açılmadığını öyrən) bölməsini açın və **Prepare** (Hazırla) düyməsinə basın (Android-də: **Məhdud şəbəkələr** bölməsində **Hazırlayın** düyməsinə toxunun). Tətbiq işlək serverləri əvvəlcədən saxlayır ([Yalnız icazə verilən saytlar açılır](allowed-sites-only.az.md)).
4. Öz serveriniz varsa, onu **I have my own proxy** (Öz proxy-m var) bölməsində əlavə edin və qoşulduğunu təsdiqləyin ([Öz serverinizi qoşun](i-have-a-key.az.md)). Pulsuz serverlər tez-tez dəyişir və şifrə və ya bank üçün təhlükəsiz deyil.
5. **All ways and settings → Share the app → GitHub does not open? → Give it without internet → Make a file** (Bütün üsullar və ayarlar → Tətbiqi paylaş → GitHub açılmır? → İnternetsiz ver → Fayl yarat) bölməsində oflayn `.pwopen` ehtiyat faylı yaradın və şifrəni ayrıca kağıza yazın ([Tətbiqi internetsiz paylaşın](without-internet.az.md)).
6. Kafe və otel Wi-Fi şəbəkələrində avtomatik qoruma istəyirsinizsə, **All ways and settings → Unfamiliar networks** (Bütün üsullar və ayarlar → Yad şəbəkələr) bölməsini açın və **Turn the VPN on in networks I have not marked as mine** (Özümünkü kimi işarələmədiyim şəbəkələrdə VPN-i yandır) seçimini yandırın. Səfərdən əvvəl yerli qaydaları yoxlayın ([Yaşadığınız yerdə VPN qanunidirmi?](is-vpn-legal.az.md)).

Proxy Workbench hələ seçilmiş ölkə üçün bir kliklik səfər paketi yaratmır, buna görə bu addımlar eyni hissələri əl ilə toplayır.

## Alınmadısa

- **Ehtiyat boşdur və ya köhnəlib.** Yola çıxmazdan əvvəl normal Wi-Fi-də **Prepare** (Hazırla) düyməsini yenidən işə salın və pulsuz serverlərdən istifadə etməyi planlaşdırırsınızsa, onlara bir dəfə icazə verin.
- **Gəldikdən sonra yükləmə səhifəsi açılmır.** Fleş kartınızdan və ya `.pwopen` faylından quraşdırın, ya da tətbiqi ikinci cihazdan Wi-Fi ilə paylaşın ([Tətbiqi internetsiz paylaşın](without-internet.az.md)).
- **Getdiyiniz yerdə VPN istifadəsi məhdudlaşdırılıb.** Əvvəlcə yerli qanunları yoxlayın və tələb olunan yerlərdə tətbiqi söndürün ([Yaşadığınız yerdə VPN qanunidirmi?](is-vpn-legal.az.md)).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
