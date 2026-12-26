---
layout: guide
lang: az
title: "ChatGPT və digər süni intellekt xidmətləri açılmır"
description: "Lazım olan xidmətləri seçin. Tətbiq onların həqiqətən giriş verdiyi yolu axtarıb qoşulur."
entrance: open
order: 6
---

# ChatGPT və digər süni intellekt xidmətləri açılmır

[English](ai-services.md)

Süni intellekt xidməti öz səhifəsini göstərib yenə də ölkənizi və ya ünvanınızı qəbul etməyə bilər. Tətbiq hər xidməti öz qaydası ilə yoxlayır, ona görə “ölkənizdə əlçatan deyil” yazılan səhifə açıq sayılmır. O, ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney və Mistral-ı tanıyır.

**Lazım olan düymə: Find a way and connect (Yol tap və qoşul)**

## Kompüterdə

1. Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz şəkildə açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Bütün yollar və ayarlar), sonra **For AI services: ChatGPT, Claude, Gemini** (Süni intellekt xidmətləri üçün: ChatGPT, Claude, Gemini) düyməsini basın.
3. Yalnız lazım olan xidmətləri seçin və **Check from here** (Buradan yoxla) düyməsini basın. Hər yerdə **works** (işləyir) yazılıbsa, problem şəbəkədə deyil.
4. **Find a way and connect** (Yol tap və qoşul) düyməsini basın. Tətbiq əvvəlcə öz serverlərinizi sınayır, tanımadığınız şəxslərin serverlərindən istifadə etməzdən əvvəl isə icazə istəyir.
5. **You are connected** (Qoşuldunuz) və ya **On, without a server** (Aktivdir, serversiz) yazısını gözləyin, xidməti açın və adi qaydada daxil olun.

Açıq serverlərə razılıq verdikdən sonra tətbiq server siyahısının yanındakı `opens.json` faylını da oxuyur (üç saatda ən çox bir dəfə; 24 saatdan köhnədirsə, istifadə edilmir). ChatGPT, Claude, Gemini və Copilot-un altında onları neçə ölkənin açdığını göstərir, məsələn **Opens in 53 of 55 countries** (55 ölkədən 53-də açılır). Seçdiyiniz ölkə xidmətlərinizdən birinə icazə vermirsə, tətbiq başqa ölkələr təklif edir və keçid düyməsi verir. Axtarış zamanı əvvəlcə seçilmiş bütün xidmətlərin açıldığı ölkələr, sonra naməlum ölkələr, sonda isə rədd edən ölkələr sınanır. Hər server yenə də istifadə edilməzdən əvvəl yoxlanır və seçdiyiniz ölkə həmişə birinci gəlir.

<img src="../assets/screenshots/open/ai-services.webp" alt="Yoxlama nəticəsi ilə süni intellekt xidmətlərinin siyahısı" width="440">

## Android telefonda

1. [Workbench VPN](phone-android.az.md)-də **Daha çox**, sonra **Süni intellekt xidmətləri üçün** bölməsinə toxunun.
2. Lazım olan xidmətləri seçin. Tətbiq hamısına giriş verən server axtarıb qoşulur.

## Nəticələr nə deməkdir

- **Works (İşləyir).** Xidmət bu ünvana giriş verir. Tətbiq hesabınıza daxil olmur, ona görə hesab limitlərini görə bilmir.
- **Bu ünvanın ölkəsində əlçatan deyil.** Başqa ölkədən server lazımdır.
- **Bu ünvanı qəbul etmir.** Ölkə uyğundur, amma xidmət məhz bu ünvanı bloklayıb. Başqa ünvan işləyə bilər.
- **Xidmətin özü işləmir.** Gözləyin və yenidən cəhd edin.
- **Aydın deyil.** Xidməti brauzerdə açıb yoxlayın.

**Bilməli olduğunuz bir məqam.** Başqa ölkə xidmətin şərtlərini dəyişmir və xidmət hesabınızı məhdudlaşdıra bilər. OpenAI və Anthropic ölkə siyahılarını dərc edir: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## İşləmirsə

- **“Bu saytlar tətbiqdəki heç bir üsulla açılmadı.”** Daha az xidmət seçib yenidən cəhd edin. Mesajda rədd edən xidmətlərin adları göstərilir.
- **Tətbiq “works” (işləyir) yazır, amma brauzer insan olduğunuzu soruşur.** Təsdiqi brauzerdə özünüz edin. Tətbiq bunu heç vaxt sizin yerinizə etmir.
- **İşləyirdi və dayandı.** Xidmət bu ünvanı bloklayıb. **Find a way and connect** (Yol tap və qoşul) düyməsini yenidən basın.
- **Bu tez-tez baş verir.** Bu xidmətlər bir çox pulsuz ünvanı bloklayır. [Öz proxy serveriniz](own-proxy.az.md) daha sabitdir və ünvan dəyişmir.
- **Terminaldan istifadə etməyə üstünlük verirsiniz.** Python paketi ilə `proxy-workbench unblock check` buradan yoxlayır (və təzə `opens.json` saxlanıbsa, eyni ölkə saylarını və təklifləri göstərir), `proxy-workbench unblock up --auto --for chatgpt --system-proxy` isə yol tapıb brauzeri qoşur. Bütün xidmətlər üçün `ai` yazın. Windows quraşdırıcısı ilə komanda `proxy-workbench-cli` adlanır.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
