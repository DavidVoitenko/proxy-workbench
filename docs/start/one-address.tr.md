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

Bu, kendi proxy ayarları olan bir program içindir. Tarayıcınızdaki siteler için [tek düğmeye basmak](connect.tr.md) daha kolaydır. Proxy Workbench size tek bir adres verir. Adresi bir kez girin: her yeni bağlantı sıradaki çalışan proxy üzerinden gider; çalışmayanlar atlanır.

Önce [ücretsiz proxy bulun](find-free-proxies.tr.md) veya [kendi listenizi kontrol edin](check-my-list.tr.md). Uygulamanın en az bir çalışan proxy'ye ihtiyacı var.

**İhtiyacınız olan düğme: Kopyala**

## Ne yapmalısınız

1. Proxy Workbench'i açıp soldan **Geçit** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download). En üstte **Açık** yazısını, hemen altında da genellikle `127.0.0.1:8899` olan adresi görürsünüz.
2. **Kapalı** mı yazıyor? Yanındaki anahtarı açın.
3. Adresin yanındaki **Kopyala** düğmesine basın.
4. Programınızın proxy ayarlarını açıp tür olarak **SOCKS5** veya **HTTP** seçin. Genellikle ikisi de çalışır.
5. Programınızda her şey için tek alan mı var? 3. adımda kopyaladığınızı yapıştırın; kullanıcı adı ve parola zaten içindedir. Birden çok alan mı var? Adres olarak `127.0.0.1`, bağlantı noktası olarak `8899` yazın; uygulama başka değer gösteriyorsa onları kullanın ve kullanıcı adı ile parolayı aynı sayfadan kopyalayın. Bunlar olmadan adres çalışmaz.
6. Programda IP adresinizi gösteren bir sayfa açın. Kendi adresiniz görünmemeli.

![Programlarınız için adresin bulunduğu sayfa](../assets/screenshots/open/gateway.webp)

Programınız çalışırken Proxy Workbench'i de açık tutun. Uygulama sayfasını tarayıcıda kapatabilirsiniz. Bu adrese yalnızca bu bilgisayar erişebilir. Parola uygulamayı yeniden başlattığınızda da aynı kalır; bir kez girmeniz yeterlidir. Başkası parolanızı biliyor mu? Yanındaki **Yeni parola** düğmesine basıp yeni parolayı programınıza girin.

**Bilmeniz gereken bir şey var.** Ücretsiz proxy'leri yabancılar işletir. Bu adresi her gün kullandığınız tarayıcıya eklemeyin; e-postanızı veya bankanızı bu proxy üzerinden açmayın.

## Daha fazlası gerektiğinde

- **Hata olduğunda, birkaç dakikada bir veya siz istediğiniz anda başka adres.** [Çıkışı otomatik değiştirme](../gateway/exit-rotation.md) sayfasına bakın.
- **Bir süre aynı adresi kullanma.** Oturum adını kullanıcı adı alanına yazın. [Kılavuzu](../program/manual.en.md#gateway) okuyun.
- **Her ülke veya görev için ayrı bağlantı noktası.** [Bağlantı noktalarını gruplama](../gateway/group-ports.md) sayfasına bakın.
- **Kendi proxy'lerinizi ve ücretli proxy'leri de kullanma.** Bunları [Proxy'lerim](../proxies/personal.md) sayfasından ekleyin, ardından [aynı ayarlardan](../gateway/exit-rotation.md) etkinleştirin.

## İşe yaramadıysa

- **“Havuzdaki proxy'ler” 0 gösteriyor.** Bu bilgiyi **Diğer ayarlar** altında görürsünüz. Şu anda çalışan proxy yok; yeniden arayın veya kontrol edin.
- **Program hiç bağlanamıyor.** Adres, bağlantı noktası, kullanıcı adı ve parolayı uygulamadakilerle karşılaştırın; **Geçit** bölümünün açık olup olmadığına bakın. HTTP ve SOCKS5 türlerinden diğerini deneyin.
- **Bazı siteler açılıyor, bazıları açılmıyor.** Bir siteyi açan proxy başka bir site tarafından engellenebilir. Proxy'leri ihtiyacınız olan siteye göre kontrol edin.
- **Programınız bir betik.** [Birden çok dil için hazır örneklere](../automation/clients-other-languages.md) veya [API bağlantısına](api-mcp-n8n.tr.md) bakın.
- **Soldaki bölüm adları farklı.** **Gelişmiş mod** açıktır. Bu sayfanın anlattığı basit görünüme dönmek için üstteki düğmeye basın.
- **Önceki ayara dönmek istiyorsunuz.** Programınızın ayarlarından proxy'yi kapatın.

Olmadı mı? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
