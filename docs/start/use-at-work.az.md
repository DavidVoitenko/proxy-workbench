---
layout: guide
lang: az
title: "Proxy Workbench-i işdə istifadə edə bilərəm?"
description: "AGPL-3.0 və GPL-3.0 ilə kommersiya və daxili istifadəyə icazə verilir. Lisenziyanın sadə mənası və İT administratorunuzdan nə soruşmalı olduğunuz."
entrance: open
order: 4.8
---

# Proxy Workbench-i işdə istifadə edə bilərəm?

[English](use-at-work.md)

Bəli. Proxy Workbench-in açıq mənbəli lisenziyaları şirkətdə, o cümlədən kommersiya və daxili işlər üçün pulsuz istifadəyə icazə verir. İş kompüterinə quraşdırmazdan və ya şirkət şəbəkəsində işlətməzdən əvvəl İT administratorunuzdan soruşun. Bu səhifə hüquqi məsləhət deyil.

## AGPL-3.0 və GPL-3.0 sadə dillə

- **Kompüter proqramı, Python paketi və konteyner:** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **Android tətbiqi:** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (Mihomo mühərriki onun içindədir).
- **Daxili və kommersiya istifadəsi:** pulsuz icazə verilir. Bir təşkilat daxilində nüsxələri işlətmək yayım sayılmır ([GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **Şirkət daxilində saxlanılan dəyişikliklər:** təşkilatınızdan kənarda heç kim dəyişdirilmiş nüsxəni almırsa və ya ona şəbəkə üzərindən daxil olmursa, onları dərc etməli deyilsiniz.
- **Kənara və ya şəbəkə üzərindən paylaşılan dəyişikliklər:** dəyişdirilmiş nüsxəni başqalarına verirsinizsə və ya AGPL-3.0 ilə kənar istifadəçilərin dəyişdirilmiş versiyanı şəbəkə üzərindən işlətməsinə imkan verirsinizsə, dəyişdirilmiş mənbə kodunu eyni lisenziya ilə verməlisiniz ([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **Zəmanət verilmir.** Ətraflı: [Lisenziyalar](../program/licences.md).

## İş kompüteri və şirkət məlumatları

1. **Əvvəlcə İT administratorunuzdan soruşun.** Şirkət qaydaları tez-tez tətbiq quraşdırmağı, proxy/DNS ayarlarını dəyişməyi və ya korporativ təhlükəsizlik divarından yan keçməyi qadağan edir.
2. **İş məlumatlarını heç vaxt tanımadığınız şəxslərin serverlərindən göndərməyin.** Pulsuz ictimai serverlər və proxy-lər sayt adlarını və şifrələnməmiş trafiki görən naməlum şəxslərə məxsusdur ([Nə qədər təhlükəsizdir?](is-it-safe.az.md)). İş tapşırıqları üçün yalnız təsdiqlənmiş şirkət proxy-lərindən və ya [öz serverinizdən](own-server.az.md) istifadə edin.
3. **Təhlükəsizlik yoxlaması üçün.** Bütün təyinat ünvanları və yerli fayllar [Texniki məxfilik məlumatında](../privacy-technical.md) sənədləşdirilib. Avtomatik yeniləmə yoxlamalarını `PROXY_WORKBENCH_UPDATES=off` ilə söndürmək olar.
4. **Tətbiqin içində lisenziyaları oxuyun.** Kompüterdə **How it works → Licenses** (Necə işləyir → Lisenziyalar) bölməsini açın. Android-də **Daha çox → Kömək → Lisenziyalar** bölməsini açın.

Yerli qaydaları da yoxlayın: [Yaşadığınız yerdə VPN qanunidir?](is-vpn-legal.az.md).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
