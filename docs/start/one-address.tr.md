---
layout: guide
lang: tr
title: "Programım için tek adres"
description: "Programınıza tek bir adres girin, arkasındaki proxy'leri uygulama değiştirsin."
entrance: proxies
order: 14
---

# Programım için tek adres

[English](one-address.md)

Proxy'leri elle değiştirmeniz gerekmez. Programınıza bir kez, tek bir adres girin. Her yeni bağlantı, çalışan bir sonraki proxy üzerinden gider, uygulama çalışmayanları atlar.

Önce [ücretsiz proxy bulun](find-free-proxies.tr.md) veya [kendi listenizi kontrol edin](check-my-list.tr.md): uygulamaya çalışan en az bir proxy gerekir.

> **Bu adresi her gün kullandığınız tarayıcıya girmeyin.** Ücretsiz proxy'leri tanımadığınız kişiler işletir. Onların üzerinden asla e-postanızı, bankanızı veya devlet hizmetlerini açmayın.

**Size gereken düğme: Adresi kopyala**

## Ne yapmalısınız

1. Proxy Workbench'i açın ve solda **Rotasyonlu Gateway** bölümünü seçin. Üstte **Çevrimiçi** yazısını ve bir adresi görürsünüz, genellikle `127.0.0.1:8899`.
2. **Çevrimdışı** mı yazıyor? **Dönen vekili başlat** düğmesine tıklayın.
3. **Adresi kopyala** düğmesine tıklayın.
4. Programınızın proxy ayarlarını açın. Tür olarak **SOCKS5** veya **HTTP** seçin. Adrese `127.0.0.1`, bağlantı noktasına (port) `8899` yazın ya da uygulama ne gösteriyorsa onu girin.
5. O programda, IP adresinizi gösteren herhangi bir sayfayı açın. Gördüğünüz adres sizinki olmamalı.

![Başlatmadan önce Rotasyonlu Gateway sayfası ve Dönen vekili başlat düğmesi](../assets/screenshots/gateway-dark.png)

Programınız çalışırken Proxy Workbench açık kalsın. Tarayıcıdaki sayfasını kapatabilirsiniz. Adresi yalnızca bu bilgisayar kullanabilir.

## İşe yaramadıysa

- **“Havuzdaki proxy'ler” 0 gösteriyor.** Şu anda çalışan proxy yok. Yeniden arayın veya kontrol edin.
- **Program hiç bağlanamıyor.** Adresi ve bağlantı noktasını uygulamadakilerle karşılaştırın. Diğer türü deneyin: HTTP veya SOCKS5.
- **Bazı siteler açılıyor, bazıları açılmıyor.** Bir siteyi açan proxy'yi başka bir site engelleyebilir. Proxy'leri size gereken siteyle kontrol edin.
- **Programınız bir betik.** [Birkaç dil](../clients-other-languages.md) için hazır örneklere bakın veya [onu API'ye bağlayın](api-mcp-n8n.tr.md).
- **Eski hâline dönmek istiyorsunuz.** Programınızın ayarlarında proxy'yi kapatın.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
