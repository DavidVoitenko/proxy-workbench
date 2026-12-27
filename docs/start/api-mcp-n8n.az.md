---
layout: guide
lang: az
title: "Skript, süni intellekt agenti və ya n8n qoşun"
description: "Yerli ünvandan işləyən proxy əldə edin və daha çoxunu qoşmaq üçün uyğun yolu seçin."
entrance: proxies
order: 23
---

# Skript, süni intellekt agenti və ya n8n qoşun

[English](api-mcp-n8n.md)

Bu səhifə skript yazan və ya avtomatlaşdırma quran insanlar üçündür. Skriptiniz öz kompüterinizdəki tətbiqə müraciət edir və işləyən proxy alır. Şəbəkəyə heç nə açılmır.

Əvvəlcə [pulsuz proxy-lər tapın](find-free-proxies.az.md) və ya [öz siyahınızı yoxlayın](check-my-list.az.md). Pulsuz proxy-ləri tanımadığınız şəxslər işlədir, ona görə onlardan parol və ya şəxsi məlumat göndərməyin.

**Lazım olan düymə: Copy (Kopyala)**

## Nə etməli

1. Proxy Workbench-i açın və soldan **Gateway** (Şlüz) bölməsini seçin.
2. **More settings** (Daha çox ayar) bölməsini açın. Səhifənin aşağısında **API for your programs:** (Proqramlarınız üçün API:) sətrini tapın və **Copy** (Kopyala) düyməsini basın.
3. Kopyalanmış ünvanı brauzerə yapışdırın. Bir işləyən proxy görünəcək. Başqasını almaq üçün səhifəni yeniləyin.
4. Eyni ünvanı skriptinizdə istifadə edin:

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: API for your programs sətri və Copy düyməsi -->

## Daha çoxu lazım olanda

- **Proqramdan yoxlamaları başlatmaq və nəticələri oxumaq.** Yuxarıdan **Advanced mode** (Təkmil rejim) seçimini yandırın, **API Keys** (API açarları) bölməsini açın və **Issue the first key** (İlk açarı ver) düyməsini basın. Gizli açar bir dəfə göstərilir. Sonra [API təlimatına](../automation/api.md) əməl edin.
- **Süni intellekt agenti.** Yerli MCP serveri ona neçə proxy-nin işlədiyini və yoxlamanın necə getdiyini bildirir. Siz daha çox icazə verənə qədər o yalnız oxuyur. [MCP təlimatı](../automation/mcp-status.md)
- **n8n.** Öz n8n serverinizdə `n8n-nodes-proxy-workbench` icma node-unu quraşdırın. [n8n təlimatı](../automation/n8n.md)

## İşləmirsə

- **Brauzer proxy əvəzinə xəta göstərir.** Hazırda SOCKS5 proxy olmaya bilər. Ünvanda `socks5` sözünü `all` ilə əvəz edin və ya yenidən axtarın.
- **Brauzer ünvanı aça bilmir.** Proxy Workbench eyni kompüterdə işləməlidir. Portu tətbiqdəki portla müqayisə edin.
- **API 403 cavabı verir.** Açarın lazım olan hüququ yoxdur. Həmin hüquqla başqa açar verin.
- **Docker istifadə edirsiniz.** Konteynerin içində `127.0.0.1` konteynerin özüdür. [Docker təlimatına](../automation/docker.md) baxın.
- **Soldakı adlar fərqlidir.** **Advanced mode** (Təkmil rejim) aktivdir. Bu səhifədə təsvir olunan sadə görünüşə qayıtmaq üçün yuxarıda onu basın.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
