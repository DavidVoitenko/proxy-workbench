---
layout: guide
lang: az
title: "Janitor AI üçün proksi: şəbəkə proksisi deyil, model ünvanı"
description: "IP:port proksiləri niyə Janitor AI Proxy bölməsinə uyğun gəlmir və ora nə yazmaq lazımdır."
entrance: open
order: 6.5
---

# Janitor AI üçün proksi: şəbəkə proksisi deyil, model ünvanı

[English](janitor-ai-proxy.md)

"Janitor AI üçün proksi" axtardınız və `IP:port` ünvanları tapdınız, yaxud Proxy Workbench-in `127.0.0.1` ünvanını Janitor AI-nin **Proxy** bölməsinə yapışdırdınız və xəta aldınız.

Janitor AI-də (**API Settings → Proxy**) **Proxy** sözü HTTP və ya SOCKS5 şəbəkə proksisini deyil, **OpenAI ilə uyğun AI model API ünvanını** (məsələn, OpenRouter kimi model xidmətinin `https://` URL-ini) bildirir.

1. Şəbəkə girişini model URL-indən ayrı saxlayın. Janitor AI saytının özü şəbəkənizdə açılmırsa, əvvəlcə Proxy Workbench-də brauzerinizi [bir düymə ilə](connect.az.md) qoşun. `127.0.0.1` ünvanını və ya şəbəkə proksisini Janitor AI ayarlarına yapışdırmayın.
2. OpenAI ilə uyğun söhbət API-si olan rəsmi AI model provayderi seçin (məsələn, [OpenRouter](https://openrouter.ai/) və ya etibar etdiyiniz başqa xidmət) və oradakı hesabınızda API açarı yaradın. Bu açarı məxfi saxlayın.
3. Provayderin model siyahısından dəqiq **Model Name** (model ID-si) dəyərini tək bir simvol belə dəyişmədən kopyalayın.
4. Janitor AI söhbətində menyunu açın → **API Settings → Proxy**, konfiqurasiya əlavə edin və doldurun:
   - **Model Name**: 3-cü addımdakı dəqiq model ID-si.
   - **Proxy URL** (API URL): provayderin söhbət endpoint-i (OpenRouter üçün: `https://openrouter.ai/api/v1/chat/completions`, ardınca əlavə heç nə yazmadan).
   - **API Key**: 2-ci addımdakı API açarınız.
5. **Save Settings** düyməsinə basın və **brauzer vərəqini yenidən yükləyin** (`F5`). Yeniləmədən Janitor AI yeni ayarları nəzərə almaya bilər.

## Alınmadısa

- **`401` və ya `403` xətası.** API açarını əlavə boşluqsuz yenidən yapışdırın və provayder hesabınızda aktiv olduğunu təsdiqləyin.
- **`404` xətası və ya model tapılmadı.** URL-in `/chat/completions` ilə bitdiyinə (OpenRouter üçün) və model ID-sinin provayder səhifəsi ilə tam eyni olduğuna əmin olun.
- **`429` xətası (sorğu limiti).** Pulsuz model tariflərində sərt sorğu limitləri var; bir az gözləyin və ya başqa model ID-si seçin.
- **Janitor AI saytının özü açılmır.** Bax: [ChatGPT və digər AI xidmətləri](ai-services.az.md) və ya [Sayt və ya messencer açılmır](site-does-not-open.az.md). Ödənişli API açarlarını etibarsız pulsuz proksilər vasitəsilə heç vaxt göndərməyin ([Nə dərəcədə təhlükəsizdir?](is-it-safe.az.md)).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
