---
layout: guide
lang: tr
title: "Ücretsiz proxy'lerle ücretsiz VPN"
description: "Uygulama ücretsiz proxy bulur, sitelerinizde denetler ve çalışan bir proxy ile bağlanır."
entrance: open
order: 11
---

# Ücretsiz proxy'lerle ücretsiz VPN

[English](free-proxies-vpn.md)

**Bağlan** düğmesi daha iyi bir yol bulamazsa ücretsiz proxy'leri zaten dener. Bu sayfayı, örneğin tek bir site için özellikle ücretsiz proxy kullanmak istediğinizde açın.

**Size gereken düğme: Bulun ve bağlanın**

## Ne yapmalısınız

1. Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm yöntemler ve ayarlar**, ardından **Ücretsiz yollar: sunucusuz, Telegram** seçeneğine basın.
3. **Uygulamanın bulup denetlediği ücretsiz proxy’ler** bölümünü açın.
4. İstediğiniz siteyi yazın veya alanı boş bırakın.
5. **Riski anlıyorum ve parola girmeyeceğim** kutusunu işaretleyip **Bulun ve bağlanın** düğmesine basın. Uygulama herkese açık listeleri okur ve şu sayım görünür: **Hangilerinin çalıştığı denetleniyor**.
6. **Bağlandınız** yazısını görünce siteyi açın.

<img src="../assets/screenshots/open/free-proxies.webp" alt="Uygulama, denetlenmiş ücretsiz proxy'leri sayıyor" width="440">

## Uygulama neleri denetler

- Belirttiğiniz sitenin proxy üzerinden gerçekten açılıp açılmadığını.
- O sırada bu sitenin sertifikasını kimsenin değiştirip değiştirmediğini. Bunu yaptığı tespit edilen proxy elenir.
- Proxy'nin hâlâ çalışıp çalışmadığını. Proxy çalışmayı durdurursa uygulama sıradakine geçer ve az proxy kaldığında durumu size bildirir.

## Proxy sahibinin görebildikleri

Bu proxy'leri yabancılar işletir. Sahibi adresinizi ve hangi siteleri açtığınızı görür. `https://` ile açılan sitede okuduklarınızı ve yazdıklarınızı göremez. İnternet sağlayıcınız yine de hangi siteleri açtığınızı görür.

**Şu işler için kullanmayın:** banka, e-posta, iş ve parola gerektiren her şey. Bunlar için [kendi proxy'nizi](own-proxy.tr.md) kullanın.

## İşe yaramadıysa

- **Proxy bulunamadı.** Site alanını boş bırakıp düğmeye yeniden basın.
- **Yavaş.** Ücretsiz proxy'lerde bu olağandır. **Daha fazla ücretsiz proxy bulun** düğmesine basın.
- **Çalışıyordu, sonra durdu.** Ücretsiz proxy'ler aylarca değil, saatlerce çalışır. Yeniden arayın.
- **Proxy adreslerinin kendisi gerekiyor.** [Çalışan ücretsiz proxy'ler bulun](find-free-proxies.tr.md) sayfasına bakın.

Olmadı mı? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
