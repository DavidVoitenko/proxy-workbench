---
layout: guide
lang: tr
title: "Bir betiği, yapay zekâ ajanını veya n8n'i bağlayın"
description: "Yerel bir adresten çalışan bir proxy alın ve daha fazlası için doğru bağlantı yolunu seçin."
entrance: proxies
order: 23
---

# Bir betiği, yapay zekâ ajanını veya n8n'i bağlayın

[English](api-mcp-n8n.md)

Bu sayfa, betik (script) yazan veya otomasyon kuranlar içindir. Betiğiniz, kendi bilgisayarınızdaki uygulamaya sorar ve çalışan bir proxy alır. Dışarıdan erişime hiçbir şey açılmaz.

Önce [ücretsiz proxy bulun](find-free-proxies.tr.md) veya [kendi listenizi kontrol edin](check-my-list.tr.md). Ücretsiz proxy'leri tanımadığınız kişiler işletir, bu yüzden onların üzerinden parola veya özel bilgi göndermeyin.

**Size gereken düğme: Kopyala**

## Ne yapmalısınız

1. Proxy Workbench'i açın ve solda **Geçit** bölümünü seçin.
2. **Diğer ayarlar** bölümünü açın. Sayfanın altında **Programlarınız için API:** satırını bulun ve **Kopyala** düğmesine tıklayın.
3. Kopyaladığınız adresi tarayıcınıza yapıştırın. Çalışan bir proxy görürsünüz. Başka bir tane almak için sayfayı yenileyin.
4. Aynı adresi betiğinizde kullanın:

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: The line API for your programs with the button Copy -->

## Daha fazlası gerektiğinde

- **Bir programdan kontrol başlatmak ve sonuçları okumak.** Üstte **Gelişmiş mod** düğmesini açın, **Anahtarlar** bölümüne girin ve **İlk anahtarı ver** düğmesine tıklayın. Gizli anahtar yalnızca bir kez gösterilir. Sonra [API kılavuzunu](../automation/api.md) izleyin.
- **Yapay zekâ ajanı.** Yerel bir MCP sunucusu, ona kaç proxy'nin çalıştığını ve kontrolün nasıl gittiğini bildirir. Siz daha fazlasına izin verene kadar yalnızca okur. [MCP kılavuzu](../automation/mcp-status.md)
- **n8n.** Kendi n8n sunucunuza `n8n-nodes-proxy-workbench` topluluk düğümünü kurun. [n8n kılavuzu](../automation/n8n.md)

## İşe yaramadıysa

- **Tarayıcıda proxy yerine hata görünüyor.** Şu anda SOCKS5 proxy olmayabilir. Adresteki `socks5` sözcüğünü `all` yapın veya yeniden arama yapın.
- **Tarayıcı adresi açamıyor.** Proxy Workbench aynı bilgisayarda çalışıyor olmalı. Bağlantı noktasını (port) uygulamadakiyle karşılaştırın.
- **API 403 yanıtı veriyor.** Anahtarın gereken yetkisi yok. Bu yetkiye sahip başka bir anahtar oluşturun.
- **Docker kullanıyorsunuz.** Bir kapsayıcının içinde `127.0.0.1`, kapsayıcının kendisidir. [Docker kılavuzuna](../automation/docker.md) bakın.
- **Soldaki adlar farklı.** **Gelişmiş mod** açıktır. Bu sayfada anlatılan basit görünüme dönmek için üstteki düğmeye basın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
