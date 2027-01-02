---
layout: guide
lang: tr
title: "Otel, kafe veya havalimanı Wi-Fi ağı"
description: "Önce Wi-Fi giriş sayfasını geçin, ardından Proxy Workbench kendiliğinden bağlansın."
entrance: open
order: 36
---

# Otel, kafe veya havalimanı Wi-Fi ağı

[English](hotel-wifi.md)

Otel, kafe veya havalimanı Wi-Fi ağı önce kendi sayfasında oturum açmanızı ister; VPN ise o sayfayı engelleyebilir ya da bağlanırken takılı kalabilir.

1. Otel veya kafe Wi-Fi ağına bağlanın, ardından Proxy Workbench'i açın. Bilgisayarda **İnternet → Bağlan** yolunu izleyin; Android'de **Bağlan** düğmesine dokunun.
2. Uygulama ağın önce giriş istediğini söylediğinde: bilgisayarda Wi-Fi giriş sayfasının görünmesi için tarayıcıda sıradan bir site açın. Android'de **Oturum açma sayfasını aç** (veya **Oturum açın**) seçeneğine dokunun: diğer uygulamalarınız korunurken yalnızca o giriş sayfası VPN dışından geçer.
3. Girişi tamamlayın (oda numarası, erişim kodu veya onay düğmesi) ve giriş sayfasını kapatın.
4. Birkaç saniye bekleyin. Bilgisayarda arama kendiliğinden sürer (uygulama 30 dakikaya kadar bekler). Android'de de girişten sonra arama kendiliğinden başlar.
5. Bilgisayarda gelecek yolculuklar için **Tüm yöntemler ve ayarlar → Bağlantıdan geçecek siteleri seçin → Yabancı ağlar** bölümünü açın, ev Wi-Fi ağınızı **Bu ağ benim** ile işaretleyin ve **Benim olarak işaretlemediğim ağlarda VPN’i aç** kutusunu işaretleyin. Yeni bir ağdaki ilk saniyeler yine VPN olmadan geçer.

**Adresimi her zaman gizle**, **Çift** koruma veya Tor açıksa bağlantı kurulana kadar internet kapalı kalır. Önce **Bağlantıyı kes** düğmesine basın, Wi-Fi sayfasında oturum açın, ardından yeniden **Bağlan** düğmesine basın ([Bağlantıyla ilgili her şey](../vpn/connection-control.md)).

Herkese açık Wi-Fi ağlarında yabancıların ücretsiz sunucuları üzerinden parola girmeyin veya bankacılık işlemi yapmayın ([Ne kadar güvenli?](is-it-safe.tr.md)).

## İşe yaramadıysa

- **Giriş sayfası açılmıyor.** **Bağlantıyı kes** düğmesine basın, giriş ekranını tetiklemek için tarayıcıda sıradan bir site açın, oturum açmayı tamamlayın ve ardından yeniden **Bağlan** düğmesine basın.
- **Giriş yaptıktan sonra hâlâ bağlantı yok.** Kısa bir süre bekleyip **Yeniden deneyin** düğmesine basın veya otel Wi-Fi ağının VPN bağlantı noktalarını engelleyip engellemediğini kontrol edin ([Bağlı ama hiçbir şey açılmıyor](connected-but-nothing-opens.tr.md)).
- **Uygulama devam etmeyi hiç önermiyor.** Giriş yaparken Proxy Workbench'i açık tutun. Hâlâ bekliyorsa **Bağlan** düğmesine elle basın.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
