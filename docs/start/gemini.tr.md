---
layout: guide
lang: tr
title: "Gemini VPN açıkken bile kullanılamıyor"
description: "Sunucu adresini, tarayıcı çerezlerini ve Google hesap ülkesini adım adım kontrol edin."
entrance: open
order: 28
---

# Gemini VPN açıkken bile kullanılamıyor

[English](gemini.md)

Google Gemini ülkenizde desteklenmediğini söylüyor veya VPN bağlıyken bile açılmıyor.

## Adım adım kontrol edilecekler

1. Bilgisayarda **Tüm yöntemler ve ayarlar**, ardından **Yapay zekâ servisleri için: ChatGPT, Claude, Gemini** seçeneğini açın, Gemini’yi işaretleyin ve **Bir yol bulun ve bağlanın** düğmesine basın ([ChatGPT ve diğer yapay zekâ servisleri](ai-services.tr.md)). Android’de **Daha fazla** → **Yapay zekâ servisleri için** bölümünü açıp Gemini’yi seçin.
2. Sitelerin gördüğü ülkeyi [bağlantı kontrol sayfasında](https://proxyworkbench.com/vpn-check.tr.html) kontrol edin ve Google’ın [desteklenen Gemini ülkeleri](https://support.google.com/gemini/answer/13594961) listesiyle karşılaştırın.
3. Kayıtlı çerezler olmadan denemek için `gemini.google.com` adresini yeni bir gizli pencerede açın.
4. Google hesabınızın ülkesini, yaş şartını ve ödeme profilini kontrol edin. Google yalnızca IP adresinizi değil, hesap ilişkilendirmesini ve iş, okul veya Family Link kurallarını da kontrol eder. Kalıcı olarak taşındıysanız ve listelenen ülke yanlışsa [Google’ın ülke ilişkilendirme formunu](https://policies.google.com/country-association-form) inceleyin.
5. Gemini mobil uygulamasını kullanıyorsanız desteklenen ülke listesinin web uygulamasından farklı olabileceğini ve Google Play ülkenize de bağlı olduğunu unutmayın.

Ücretsiz herkese açık sunucular Google tarafından sık sık engellenir veya doğrulama ister. Yabancıların işlettiği sunucular üzerinden bağlıyken Google parolanızı girmeyin ([Ne kadar güvenli?](is-it-safe.tr.md)); düzenli oturum açmak için [kendi sunucunuzu](own-server.tr.md) veya [kendi proxy’nizi](own-proxy.tr.md) kullanın.

## İşe yaramadıysa

- Sunucu reddediliyor. **Başka sunucu** düğmesini deneyin veya **Yapay zekâ servisleri için** bölümünde başka bir ülke seçin.
- İş, okul veya yönetilen hesap. Yönetici, konumunuzdan veya VPN’den bağımsız olarak Gemini’yi kapatmış olabilir.
- Google insan olduğunuzu doğrulamanızı istiyor. Doğrulamayı tarayıcıda kendiniz tamamlayın. Proxy Workbench bunu sizin yerinize asla çözmez.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
