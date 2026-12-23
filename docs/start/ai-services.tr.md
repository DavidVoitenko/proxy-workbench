---
layout: guide
lang: tr
title: "ChatGPT ve diğer yapay zekâ hizmetleri açılmıyor"
description: "İhtiyacınız olan hizmetleri seçin. Uygulama, gerçekten erişim sağlayan bir yol bulup bağlanır."
entrance: open
order: 5
---

# ChatGPT ve diğer yapay zekâ hizmetleri açılmıyor

[English](ai-services.md)

Bir yapay zekâ hizmeti sayfasını gösterebilir ama ülkenize veya adresinize yine de izin vermeyebilir. Uygulama her hizmeti kendi kuralına göre kontrol eder. Bu yüzden “ülkenizde kullanılamıyor” yazan bir sayfa, hizmet açılıyor demek değildir. Uygulama ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney ve Mistral'i tanır.

**İhtiyacınız olan düğme: Bir yol bul ve bağlan**

## Bilgisayarda

1. Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm yöntemler ve ayarlar**, ardından **Yapay zekâ servisleri için: ChatGPT, Claude, Gemini** seçeneğine basın.
3. İhtiyacınız olan hizmetleri seçin. ChatGPT, Claude ve Gemini zaten seçilidir; seçimi kaldırmak için üzerlerine basın. Ne kadar çok hizmet seçerseniz hepsi için tek bir adres bulmak o kadar zorlaşır.
4. **Buradan denetle** düğmesine basın. Her yerde **çalışıyor** yazıyorsa sorun ağda değildir; başka bir şey yapmanız gerekmez.
5. **Bir yol bul ve bağlan** düğmesine basın. Uygulama önce kendi sunucularınızı dener, başkalarının sunucularını kullanmadan önce size sorar.
6. **Bağlandınız** veya **Açık, sunucusuz** yazmasını bekleyin. Uygulama, yalnızca seçtiğiniz tüm hizmetlere erişebildiğinde bağlanır. Sonra hizmeti açıp her zamanki gibi oturum açın.

<img src="../assets/screenshots/open/ai-services.webp" alt="Yapay zekâ hizmetleri listesi ve denetim sonucu" width="440">

## Android telefonda

1. [Workbench VPN](phone-android.tr.md) uygulamasında **Daha fazla**, ardından **Yapay zekâ hizmetleri** seçeneğine dokunun.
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
- **Çalışıyordu, sonra durdu.** Hizmet adresi engellemiştir. Yeniden **Bir yol bul ve bağlan** düğmesine basın.
- **Sık sık oluyor.** Bu hizmetler birçok ücretsiz adresi engeller. [Kendi proxy'niz](own-proxy.tr.md) daha istikrarlıdır ve adresi değişmez.
- **Terminal kullanmak sizin için daha kolaysa.** Python paketiyle `proxy-workbench unblock check` bulunduğunuz yerden kontrol eder. `proxy-workbench unblock up --auto --for chatgpt --system-proxy` ise bir yol bulup tarayıcıyı bağlar. Tüm hizmetler için `ai` yazın. Windows yükleyicisinde komut `proxy-workbench-cli` olur.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
