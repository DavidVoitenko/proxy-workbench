---
layout: guide
lang: az
title: "Jurnalistlər üçün qeyd"
description: "VPN nəyi qoruyur, nəyi gizlətmir və onun əvəzinə nə vaxt Tor Browser istifadə etməlisiniz."
entrance: open
order: 4.3
---

# Jurnalistlər üçün qeyd

[English](for-journalists.md)

Həssas mənbələrlə və ya bloklanmış saytlarla işləyirsiniz və VPN-in nəyi qoruduğunu, nəyi açıq qoyduğunu və nə vaxt Tor lazım olduğunu bilmək istəyirsiniz.

1. İstənilən VPN-in məhdudiyyətlərini bilin. VPN etibarı internet provayderinizdən server sahibinə ötürür. Mənbələr, qaralamalar, hesablar və ya parollar üçün heç vaxt tanımadığınız şəxslərin pulsuz serverlərini istifadə etməyin ([Təhlükəsizdirmi?](is-it-safe.az.md)). Provayderiniz yenə VPN olduğunu görə bilər və daxil olduğunuz hər sayt hesabınızı tanıyır.
2. Gündəlik iş üçün öz serverinizdən və ya iki mərhələli yoldan istifadə edin. [Öz serverinizə](own-server.az.md) üstünlük verin. Heç bir tək server həm ünvanınızı, həm də saytlarınızı görməməlidirsə, **Double** (İkiqat) və ya **Sealed** (Qapalı) qorumanı seçin (kompüterdə **Internet → All ways and settings → Protection: usual, sealed, double or Tor** (İnternet → Bütün yollar və ayarlar → Qoruma: adi, qapalı və ya ikiqat); Android-də **Daha çox → Qoruma**; bax: [İkiqat qoruma](../vpn/double-protection.md)) və VPN qırılarkən interneti kəsən açar (kill switch) ilə **Entire computer** (Bütün kompüter) seçimini yandırın ([VPN-dən nəyin keçəcəyini seçin](whole-computer.az.md)).
3. Şəxsiyyəti və ya mənbəni qorumaq üçün Tor Browser istifadə edin. Adi brauzer VPN və ya tətbiqin **Through Tor** (Tor üzərindən) marşrutu üzərindən belə cookie və brauzer izlərini açıq qoyur. Rəsmi [Tor Browser](https://www.torproject.org/download/) yükləyin və [Tor Browser Təlimatını](https://tb-manual.torproject.org/) oxuyun. Daha sürətli yollar alınmayanda Proxy Workbench körpülərlə **Through Tor** (Tor üzərindən) marşrutundan da istifadə edə bilər ([Tor və WARP](../vpn/tor-and-warp.md)), amma şəbəkə yenə Tor-u görə bilər.
4. VPN işarəsi risk yaradırsa, telefonda görünürlüyü azaldın. Android-də neytral işarə və ad (**Kalkulyator**, **Qeydlər**, **Hava** və ya **Saat**), tətbiq kilidi və ya **Hər şeyi sil** üçün **Daha çox → Gözə dəyməyən tətbiq** bölməsini açın. Android sistem ayarlarında əsl adı, qoşulu olarkən isə vəziyyət panelində VPN işarəsini yenə göstərir.
5. Yükləmələr bloklananda tətbiqi oflayn paylaşın. Yerli Wi-Fi və ya USB yaddaşda şifrələnmiş `.pwopen` faylı üçün addımları izləyin ([Tətbiqi internetsiz ötürün](without-internet.az.md)).

## Nəsə yolunda getmədisə

Həssas məlumat göndərməyi dayandırın. Həssas təfərrüatları GitHub-da açıq yazmayın, çünki paylaşımlar və ulduzlar hesab adınızın yanında görünür. Tanımadığınız şəxsin serverində giriş məlumatları daxil etmisinizsə və ya [sertifikat xəbərdarlığı](certificate-error.az.md) görmüsünüzsə, [Təhlükəsizdirmi?](is-it-safe.az.md) səhifəsindəki bərpa addımlarını izləyin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
