---
layout: guide
lang: az
title: "Hansı pulsuz VPN-i seçməli: dürüst müqayisə"
description: "Açıq server siyahılarını, tanınmış VPN-lərin pulsuz tariflərini, Tor, Psiphon və öz serverinizi rəsmi keçidlər və aydın fərqlərlə müqayisə edin."
entrance: open
order: 69
---

# Hansı pulsuz VPN-i seçməli: dürüst müqayisə

[English](which-free-vpn.md)

Heç bir pulsuz VPN bütün işlərə uyğun gəlmir, çünki serverlərə pul gedir və hər pulsuz seçim qiymət əvəzinə məxfilik, limit və ya sabitlikdən güzəştə gedir. Aşağıdan sizə həqiqətən lazım olan növü seçin.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.az.html">Proxy Workbench-i yükləyin</a></p>

| Növ | Üstünlükləri | Limitlər və risklər | Ən uyğun olduğu iş |
| --- | --- | --- | --- |
| **Açıq ictimai serverlər** (Proxy Workbench, [VPN Gate](https://www.vpngate.net/)) | Pulsuz, hesabsız, açıq mənbəli tətbiqlər ([Qoşulun](connect.az.md), [VPN Gate qeydi](vpn-gate.az.md)) | IP ünvanınızı və sayt adlarını görən tanımadığınız şəxslər işlədir; serverlər gəlib-gedir | Girişsiz açıq oxuma və video |
| **Tanınmış xidmətlərin pulsuz tarifləri** ([Proton VPN Free](https://protonvpn.com/free-vpn), [Windscribe Free](https://windscribe.com/features/use-for-free), [Cloudflare WARP](https://www.cloudflare.com/application/terms/)) | Dərc olunmuş siyasətlər və idarə olunan serverlər; Proton Free 1 cihazda reklamsız limitsiz trafik və açıq mənbəli tətbiqlər verir; Windscribe Free 10 ölkədə e-poçtla ayda 10 GB (e-poçtsuz 2 GB) verir | VPN tarifləri üçün hesab lazımdır, cihaz/trafik/ölkə limitləri var; Cloudflare WARP ölkə dəyişdiricisi deyil və tək istifadə edildikdə əsl IP ünvanınızı görür | Şirkətə etibar edirsinizsə, həmin limitlər daxilində gündəlik istifadə |
| **[Tor](https://www.torproject.org/)** ([təlimat](https://tb-manual.torproject.org/)) | Pulsuz, açıq mənbəli, çoxkeçidli könüllü şəbəkə: heç bir tək server həm IP-nizi, həm də saytı görmür; [körpülər](https://tb-manual.torproject.org/bridges/) sərt şəbəkələrdə kömək edir | Quruluşuna görə yüksək gecikmə, oyun və zənglərə uyğun deyil, tez-tez sayt yoxlamaları (CAPTCHA) çıxır | Məxfiliyə həssas veb gəzinti |
| **[Psiphon](https://psiphon.ca/)** | Pulsuz, açıq mənbəli, hesabsız; VPN, SSH və HTTP proksi yolları arasında avtomatik keçid edir | Pulsuz versiya reklam göstərir və anonimlikdən çox girişə fokuslanır | Standart VPN protokolları bloklananda tez giriş |
| **Öz serveriniz (VPS)** ([təlimat](buy-own-vpn.az.md), [quraşdırma](own-server.az.md)) | Xüsusi IP, daha sabit bağlantı, hesablar və e-poçt üçün uyğun; trafikinizi tanımadığınız şəxs görmür (hostinq provayderi ödəniş və trafiki görür) | Ayda təxminən 2-7 $ və ya 2-7 € başa gəlir, qısa quraşdırma tələb edir, hər serverə bir ölkə | Gündəlik iş, bank təhlükəsizliyi və şəxsi hesablar |

Proxy Workbench bir açıq mənbəli tətbiqdə açıq ictimai serverlər, Tor, Cloudflare WARP, öz Psiphon nüsxəniz və öz serverinizlə işləyə bilər ([Tor və WARP](../vpn/tor-and-warp.md)).

## Təhlükəsiz necə seçməli

1. Yalnız açıq saytlar və video lazım olduğunu, yoxsa hesablar, e-poçt və iş üçün istifadə edəcəyinizi müəyyənləşdirin.
2. Bu ehtiyacı yuxarıdakı bir sətirlə uyğunlaşdırın: parollar və bank əməliyyatları üçün tanımadığınız şəxslərin açıq serverlərindən istifadə etməyin ([Bu nə qədər təhlükəsizdir?](is-it-safe.az.md)).
3. Yalnız rəsmi saytdan yükləyin və təqdim olunduqda SHA-256 yoxlama cəmlərini tutuşdurun ([yükləmə xəbərdarlıqları](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Qoşulduqdan sonra saytların əslində nə gördüyünü [vpn-check](https://proxyworkbench.com/vpn-check.az.html) səhifəsində yoxlayın və [proksi, VPN, Tor yoxsa DNS](vpn-proxy-tor-dns.az.md) təlimatını oxuyun.

## Bəzi pulsuz VPN-lər niyə risklidir?

Serverləri işlətmək pul tələb edir. Xidmət necə maliyyələşdiyini (ödənişli tariflər, qrantlar, reklamlar və ya könüllü qovşaqlar) izah etmirsə, onun məxfilik siyasətinə, icazələrinə və izləməsinə ehtiyatla yanaşın.

## Tor VPN ilə eynidirmi?

Xeyr. Tor brauzer trafikini bir neçə könüllü qovşaqdan keçirir ki, heç bir qovşaq həm sizin kim olduğunuzu, həm də hansı saytı açdığınızı görməsin; standart VPN isə trafiki etibar etdiyiniz bir serverdən göndərir.

## Öz serverini icarəyə götürmək nə vaxt istənilən pulsuz VPN-dən yaxşıdır?

Hər gün eyni ölkəyə, sabit video və ya zənglərə, yaxud IP ünvanını tanımadığınız şəxslərlə paylaşmadan hesablara və e-poçta girişə ehtiyacınız olduqda.

## İşləmirsə

- **Sərt şəbəkədə heç nə qoşulmur.** Tor körpülərini sınayın ([ətraflı](../vpn/tor-and-warp.md)) və ya [Yalnız icazə verilən saytlar açılır](allowed-sites-only.az.md) bölməsini oxuyun.
- **Saytlar daim CAPTCHA göstərir.** Paylaşılan çıxış ünvanları əlavə yoxlama yaradır; serveri dəyişin və ya [öz serverinizdən](own-server.az.md) istifadə edin.
- **Trafikinizi kimin gördüyündən əmin deyilsiniz.** Bütün yolları [proksi, VPN, Tor yoxsa DNS](vpn-proxy-tor-dns.az.md) səhifəsində müqayisə edin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
