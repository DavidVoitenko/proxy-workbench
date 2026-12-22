---
layout: guide
lang: tr
title: "Programım için tek adres"
description: "Programınıza bir adres girin; uygulama arkasındaki proxy'leri değiştirsin."
entrance: proxies
order: 22
---

# Programım için tek adres

[English](one-address.md)

Proxy'leri elle değiştirmeniz gerekmez. Programınıza bir kez tek bir adres girin. Her yeni bağlantı çalışan sıradaki proxy üzerinden gider; uygulama çalışmayanları atlar.

Önce [ücretsiz proxy bulun](find-free-proxies.tr.md) veya [kendi listenizi kontrol edin](check-my-list.tr.md). Uygulamanın en az bir çalışan proxy'ye ihtiyacı var.

**İhtiyacınız olan düğme: Adresi kopyala**

## Ne yapmalısınız

1. Proxy Workbench'i açıp soldan **Rotasyonlu Gateway** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download). Sayfanın üstünde **Çevrimiçi** yazısını ve genellikle `127.0.0.1:8899` olan bir adresi görürsünüz.
2. **Çevrimdışı** mı yazıyor? **Dönen vekili başlat** düğmesine basın.
3. **Adresi kopyala** düğmesine basın.
4. Programınızın proxy ayarlarını açıp tür olarak **SOCKS5** veya **HTTP** seçin.
5. Adres olarak `127.0.0.1`, bağlantı noktası olarak `8899` yazın; uygulama başka değer gösteriyorsa onları kullanın. Program kullanıcı adı ve parola sorarsa aynı sayfadan kopyalayın.
6. Programda IP adresinizi gösteren bir sayfa açın. Kendi adresiniz görünmemeli.

![Dönen Gateway sayfası, proxy'yi başlat düğmesiyle birlikte](../assets/screenshots/gateway-dark.png)

Programınız çalışırken Proxy Workbench'i de açık tutun. Uygulama sayfasını tarayıcıda kapatabilirsiniz. Bu adrese yalnızca bu bilgisayar erişebilir.

**Bilmeniz gereken bir şey var.** Ücretsiz proxy'leri yabancılar işletir. Bu adresi her gün kullandığınız tarayıcıya eklemeyin; e-postanızı veya bankanızı bu proxy üzerinden açmayın.

## Daha fazlası gerektiğinde

- **Bir site reddettiğinde veya birkaç dakikada bir başka adres.** [Çıkışı otomatik değiştirme](../exit-rotation.md) sayfasına bakın.
- **Bir süre aynı adresi kullanma.** Oturum adını kullanıcı adı alanına yazın. [Kılavuzu](../manual.en.md#gateway) okuyun.
- **Her ülke veya görev için ayrı bağlantı noktası.** [Bağlantı noktalarını gruplama](../group-ports.md) sayfasına bakın.
- **Kendi proxy'lerinizi ve ücretli proxy'leri de kullanma.** Bunları [Proxy'lerim](../personal.md) sayfasından ekleyin, ardından [aynı ayarlardan](../exit-rotation.md) etkinleştirin.

## İşe yaramadıysa

- **Proxy havuzu 0 gösteriyor.** Şu anda çalışan proxy yok. Yeniden arayın veya kontrol edin.
- **Program hiç bağlanamıyor.** Adres ve bağlantı noktasını uygulamadakilerle karşılaştırın. HTTP ve SOCKS5 türlerinden diğerini deneyin.
- **Bazı siteler açılıyor, bazıları açılmıyor.** Bir siteyi açan proxy başka bir site tarafından engellenebilir. Proxy'leri ihtiyacınız olan siteye göre kontrol edin.
- **Programınız bir betik.** [Birden çok dil için hazır örneklere](../clients-other-languages.md) veya [API bağlantısına](api-mcp-n8n.tr.md) bakın.
- **Önceki ayara dönmek istiyorsunuz.** Programınızın ayarlarından proxy'yi kapatın.
