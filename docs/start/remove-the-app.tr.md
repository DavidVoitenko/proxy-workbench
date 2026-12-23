---
layout: guide
lang: tr
title: "Uygulamayı kaldırın"
description: "Önce bilgisayarın kendi ayarlarını geri yükleyin, sonra programı ve verilerini silin."
entrance: open
order: 13
---

# Uygulamayı kaldırın

[English](remove-the-app.md)

Proxy Workbench'e artık ihtiyacınız yok mu? Önce bilgisayarın kendi ayarlarını geri yüklemesini sağlayın, sonra uygulamayı silin.

## Bilgisayarda

1. Uygulamayı açın, **İnternet** bölümünü seçin ve **Bağlantıyı kes** düğmesine basın.
2. **Tüm yöntemler ve ayarlar** düğmesine, ardından **Bağlantıdan geçecek siteleri seç** seçeneğine basın. **Bilgisayar açıldığında bağlan** seçeneğinin işaretini kaldırıp **Kaydet** düğmesine basın.
3. Telegram'ı burada etkinleştirdiniz mi? Telegram'da **Ayarlar → Gelişmiş → Bağlantı türü** bölümünü açıp **Proxy'yi devre dışı bırak** seçeneğini seçin.
4. Uygulamadan çıkın: Mac'te saatin yanındaki menüden, Windows'ta Başlat menüsündeki **Quit Proxy Workbench** seçeneğiyle.
5. Programı silin.
   - **Windows:** **Ayarlar → Uygulamalar → Yüklü uygulamalar** bölümünü açın, **Proxy Workbench**'i bulup **Kaldır** düğmesine basın. Taşınabilir sürümü mü kullanıyorsunuz? Klasörünü silin.
   - **Mac:** **Uygulamalar** klasöründe **Proxy Workbench**'i Çöp Sepeti'ne sürükleyin.
   - **Linux:** AppImage dosyasını silin.
6. Bağlantılarınız, proxy'leriniz ve sonuçlarınız bilgisayarda kalır. Bunlara ihtiyacınız yok mu? [Verilerin bulunduğu klasörü](new-computer.tr.md#ne-yapmalısınız) de silin.

Uygulama sizin için bir sunucu kurdu mu? 4. adımdan önce [burada anlatıldığı gibi](own-server.tr.md#işe-yaramadıysa) **Sunucudan kaldır** düğmesine basın. Ardından barındırma sitesindeki kiralamayı sonlandırın, yoksa ödeme yapmaya devam edersiniz.

## Telefonda

- **Android:** Workbench VPN'i açıp **Bağlantıyı kes** düğmesine dokunun. Ardından diğer uygulamalar gibi silin.
- **iPhone:** App Store'dan yüklediğiniz uygulamayı silin. Uygulamasız yöntemi mi kullandınız? **Ayarlar → Wi-Fi** bölümünü açıp ağınızın yanındaki “i” işaretine, ardından **Proxy'yi Yapılandır** ve **Kapalı** seçeneklerine dokunun.

## İşe yaramadıysa

- **İnternet yok.** Uygulamayı yeniden yükleyip açın ve [ayarları geri yüklemesini](it-does-not-work.tr.md#internet-tamamen-kesildi) sağlayın. Sonra uygulamayı yeniden silin.
- **Telegram bağlanmıyor.** Proxy hâlâ etkin: 3. adımı uygulayın.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
