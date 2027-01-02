---
layout: guide
lang: tr
title: "Uygulamayı kaldırın"
description: "Tek düğmeyle bilgisayarın kendi ayarlarını geri yükleyin. Sonra programı silin."
entrance: both
order: 5
---

# Uygulamayı kaldırın

[English](remove-the-app.md)

Proxy Workbench'e artık ihtiyacınız yok mu? Önce bilgisayarın kendi ayarlarını geri yüklemesini sağlayın, sonra uygulamayı silin.

**Gereken düğme: Bu bilgisayardaki her şeyi kaldır**

## Bilgisayarda

1. Uygulamayı açıp soldan **İnternet** bölümünü seçin. **Tüm yöntemler ve ayarlar**, ardından **Bu bilgisayardaki her şeyi kaldır** düğmesine basın.
2. **Her şeyi geri yükleyin** düğmesine basın. Uygulama bağlantıyı keser, internet ayarlarını geri yükler, başkalarının erişimini kapatır ve bilgisayar açıldığında artık başlamaz. Bunların her birini denetler.
3. **Bilgisayar önceki hâline getirildi.** yazmasını bekleyin. Yanında onay işareti olmayan satır, geriye ne kaldığını söyler.
4. Sunucularınıza, parolalarınıza ve sonuçlarınıza da artık ihtiyacınız yok mu? **Hiçbir şeyin geri getirilemeyeceğini anlıyorum** kutusunu işaretleyip **Her şeyi silin ve uygulamayı kapatın** düğmesine basın. Bunlar geri getirilemez.
5. Telegram'ı burada etkinleştirdiniz mi? Telegram'da **Ayarlar → Gelişmiş → Bağlantı türü** bölümünü açıp **Proxy'yi devre dışı bırak** seçeneğini seçin.
6. Uygulamadan çıkıp programı silin.
   - **Windows:** **Ayarlar → Uygulamalar → Yüklü uygulamalar** bölümünü açın, **Proxy Workbench**'i bulup **Kaldır** düğmesine basın. Taşınabilir sürümü mü kullanıyorsunuz? Klasörünü silin.
   - **Mac:** **Uygulamalar** klasöründe **Proxy Workbench**'i Çöp Sepeti'ne sürükleyin. Orada değil mi? Komutla yüklediniz: Finder'da `Shift + Command + G` tuşlarına basıp `~/Applications` yazın.
   - **Linux:** AppImage dosyasını silin.

Uygulama sizin için bir sunucu kurdu mu? 1. adımdan önce [burada anlatıldığı gibi](own-server.tr.md#işe-yaramadıysa) **Sunucudan kaldır** düğmesine basın. Ardından barındırma sitesindeki kiralamayı sonlandırın, yoksa ödeme yapmaya devam edersiniz.

## Telefonda

- **Android:** Workbench VPN'i açıp **Bağlantıyı kes** düğmesine dokunun. Ardından diğer uygulamalar gibi silin.
- **iPhone:** App Store'dan yüklediğiniz uygulamayı silin. Uygulamasız yöntemi mi kullandınız? **Ayarlar → Wi-Fi** bölümünü açıp ağınızın yanındaki “i” işaretine, ardından **Proxy'yi Yapılandır** ve **Kapalı** seçeneklerine dokunun.

## İşe yaramadıysa

- **İnternet yok.** Uygulamayı yeniden yükleyip açın ve [ayarları geri yüklemesini](it-does-not-work.tr.md#internet-tamamen-kesildi) sağlayın. Sonra uygulamayı yeniden silin.
- **Programı zaten sildiniz.** Yeniden yükleyin, 1–3. adımları uygulayın ve bir kez daha silin.
- **Telegram bağlanmıyor.** Proxy hâlâ etkin: 5. adımı uygulayın.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
