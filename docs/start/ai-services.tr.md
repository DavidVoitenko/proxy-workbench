---
layout: guide
lang: tr
title: "ChatGPT ve diğer yapay zekâ hizmetleri açılmıyor"
description: "İhtiyacınız olan hizmetleri seçin. Uygulama, gerçekten erişim sağlayan bir yol arayıp bağlanır."
entrance: open
order: 6
---

# ChatGPT ve diğer yapay zekâ hizmetleri açılmıyor

[English](ai-services.md)

Bir yapay zekâ hizmeti sayfasını gösterebilir ama ülkenize veya adresinize yine de izin vermeyebilir. Uygulama her hizmeti kendi kuralına göre kontrol eder. Bu yüzden “ülkenizde kullanılamıyor” yazan bir sayfa, hizmet açılıyor demek değildir. Uygulama ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney ve Mistral'i tanır.

**İhtiyacınız olan düğme: Bir yol bulun ve bağlanın**

## Bilgisayarda

1. Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm yöntemler ve ayarlar**, ardından **Yapay zekâ servisleri için: ChatGPT, Claude, Gemini** seçeneğine basın.
3. Yalnızca ihtiyacınız olan hizmetleri seçin ve **Buradan denetleyin** düğmesine basın. Her yerde **çalışıyor** yazıyorsa sorun ağda değildir.
4. **Bir yol bulun ve bağlanın** düğmesine basın. Uygulama önce kendi sunucularınızı dener, başkalarının sunucularını kullanmadan önce size sorar.
5. **Bağlandınız** veya **Açık, sunucusuz** yazmasını bekleyin; hizmeti açıp her zamanki gibi oturum açın.

Genel sunucuları kabul ettikten sonra uygulama, sunucu listesinin yanındaki `opens.json` dosyasını da okur (üç saatte en fazla bir kez; 24 saatten eskiyse yok sayılır). ChatGPT, Claude, Gemini ve Copilot altında kaç ülkenin erişime izin verdiğini gösterir, örneğin **55 ülkeden 53 tanesinde açılır**. Seçtiğiniz bir ülke hizmetlerinizden birini reddederse başka ülkeler önerir ve geçiş için bir düğme sunar. Arama sırasında önce seçilen tüm hizmetlerin açıldığı ülkeler, sonra bilinmeyenler ve en son reddeden ülkeler denenir. Her sunucu kullanılmadan önce yine denetlenir ve seçtiğiniz ülke her zaman önce gelir.

<img src="../assets/screenshots/open/ai-services.tr.webp" alt="Yapay zekâ hizmetleri listesi ve denetim sonucu" width="440">

## Android telefonda

1. [Workbench VPN](phone-android.tr.md) uygulamasında **Daha fazla**, ardından **Yapay zekâ servisleri için** seçeneğine dokunun.
2. İhtiyacınız olan hizmetleri seçin. Uygulama hepsine erişim sağlayan bir sunucu bulup bağlanır.

## Sonuçlar ne anlama gelir

- **Çalışıyor.** Hizmet bu adrese izin veriyor. Uygulama oturum açmadığı için hesabınızla ilgili sınırları göremez.
- **Bu adresin bulunduğu ülkede kullanılamıyor.** Başka ülkede bir sunucu gerekir.
- **Bu adresi kabul etmiyor.** Ülke uygundur ama hizmet bu adresi engellemiştir. Başka bir adres işe yarayabilir.
- **Hizmetin kendisi çalışmıyor.** Bekleyip yeniden deneyin.
- **Anlaşılamadı.** Hizmeti tarayıcıda açıp kontrol edin.

**Bilmeniz gereken bir şey var.** Başka bir ülkeden bağlanmak hizmetin koşullarını değiştirmez; hizmet hesabınızı sınırlayabilir. OpenAI ve Anthropic desteklenen ülkeleri yayımlar: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## İşe yaramadıysa

- **“Bu siteler uygulamadaki hiçbir yolla açılmadı.”** Daha az hizmet seçip yeniden deneyin. Mesaj, hangilerinin izin vermediğini söyler.
- **Uygulama “çalışıyor” diyor ama tarayıcı insan olup olmadığınızı soruyor.** Tarayıcıda kendiniz doğrulayın. Uygulama bunu sizin yerinize yapmaz.
- **Çalışıyordu, sonra durdu.** Hizmet adresi engellemiştir. Yeniden **Bir yol bulun ve bağlanın** düğmesine basın.
- **Sık sık oluyor.** Bu hizmetler birçok ücretsiz adresi engeller. [Kendi proxy'niz](own-proxy.tr.md) daha istikrarlıdır ve adresi değişmez.
- **Terminal kullanmak sizin için daha kolaysa.** Python paketiyle `proxy-workbench unblock check` bulunduğunuz yerden kontrol eder (güncel bir `opens.json` kayıtlıysa aynı ülke sayılarını ve önerileri de gösterir) ve `proxy-workbench unblock up --auto --for chatgpt --system-proxy` bir yol bulup tarayıcıyı bağlar. Tüm hizmetler için `ai` yazın. Windows yükleyicisinde komut `proxy-workbench-cli` olur.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
