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

## Ne yapmalısınız

1. Proxy Workbench'i açın ve soldan **Açık internet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download).
2. **Yapay zekâ hizmetlerini aç** düğmesine basın.
3. İhtiyacınız olan hizmetleri işaretleyin. Yalnızca gerekenleri seçin; seçim arttıkça hepsi için tek adres bulmak zorlaşır.
4. **Buradan kontrol et** düğmesine basın. Her yerde **Çalışıyor** yazıyorsa sorun ağda değildir; başka bir şey yapmanız gerekmez.
5. **Bir yol bul ve bağlan** düğmesine basın. Uygulama önce kendi sunucularınızı dener, başkalarının sunucularını kullanmadan önce size sorar.
6. Seçtiğiniz her hizmette **Çalışıyor** yazana kadar bekleyin. Sonra hizmeti açıp her zamanki gibi oturum açın.

<img src="../assets/screenshots/open/ai-services.webp" alt="Yapay zekâ hizmetleri listesi ve denetim sonucu" width="440">

## Sonuçlar ne anlama gelir

- **Çalışıyor.** Hizmet bu adrese izin veriyor. Uygulama oturum açmadığı için hesabınızla ilgili sınırları göremez.
- **Bu adresin bulunduğu ülkede kullanılamıyor.** Başka ülkede bir sunucu gerekir.
- **Bu adresi kabul etmiyor.** Ülke uygundur ama hizmet bu adresi engellemiştir. Başka bir adres işe yarayabilir.
- **Hizmetin kendisi çalışmıyor.** Bekleyip yeniden deneyin.
- **Anlaşılamadı.** Hizmeti tarayıcıda açıp kontrol edin.

**Bilmeniz gereken bir şey var.** Başka bir ülkeden bağlanmak hizmetin koşullarını değiştirmez; hizmet hesabınızı sınırlayabilir. OpenAI ve Anthropic desteklenen ülkeleri yayımlar: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## İşe yaramadıysa

- **“İhtiyacınız olan sitelerin hepsini açan sunucu bulunamadı.”** Daha az hizmet seçip yeniden deneyin. Listede hangisinin izin vermediğini görebilirsiniz.
- **Uygulama “Çalışıyor” diyor ama tarayıcı insan olup olmadığınızı soruyor.** Tarayıcıda kendiniz doğrulayın. Uygulama bunu sizin yerinize yapmaz.
- **Çalışıyordu, sonra durdu.** Hizmet adresi engellemiştir. Yeniden **Bir yol bul ve bağlan** düğmesine basın.
- **Sık sık oluyor.** Bu hizmetler birçok ücretsiz adresi engeller. [Kendi sunucunuz veya proxy'niz](i-have-a-key.tr.md) daha istikrarlıdır ve adresi değişmez.
- **Terminal kullanmak sizin için daha kolaysa.** `proxy-workbench unblock check` bulunduğunuz yerden kontrol eder. `proxy-workbench unblock up --auto --for chatgpt` ise bir yol bulur. Tüm hizmetler için `ai` yazın.
