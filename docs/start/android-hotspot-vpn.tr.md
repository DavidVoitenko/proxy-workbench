---
layout: guide
lang: tr
title: "Android erişim noktası VPN’i paylaşmıyor"
description: "Standart Android erişim noktası VPN’i neden atlar ve Workbench VPN bir dizüstü bilgisayar, tablet, TV veya konsolla nasıl paylaşılır."
entrance: open
order: 2.2
---

# Android erişim noktası VPN’i paylaşmıyor

[English](android-hotspot-vpn.md)

Standart Android, erişim noktası trafiğini doğrudan mobil operatörünüze gönderir ve tüm VPN uygulamalarını atlar ([Android erişim noktası](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). Bu yüzden erişim noktanıza bağlı cihazlar normal adresinizi görür. Onları VPN’den geçirmek için **Workbench VPN**’de **VPN’i paylaş** seçeneğini açın.

Erişim noktanız açıkken **Workbench VPN** ana ekranda şu satırı gösterir: **“İnternetinizi paylaşıyorsunuz. Bu cihazlar VPN dışından bağlanıyor.”**

**İhtiyacınız olan düğme: VPN’i paylaş** (Android’de)

## Android’de VPN nasıl paylaşılır

1. **Workbench VPN**’i bir sunucu üzerinden bağlayın. Sunucusuz mod paylaşım yapamaz.
2. Telefonun erişim noktasını açın veya her iki cihazı aynı Wi-Fi ağına bağlayın.
3. Ana sayfada **VPN’i TV ile paylaş** seçeneğine dokunun (veya **Daha fazla → VPN’i paylaş** bölümünü açın) ve **Paylaşımı aç** düğmesine basın. Bir QR kodu, **Adres** ve **Bağlantı noktası** görünür (genellikle `8899` numaralı bağlantı noktası).
4. Diğer cihazı aynı erişim noktasına veya Wi-Fi ağına bağlayın ve ayarlayın:
   - **Telefon veya tablet:** kamerayı QR koduna tutun. Adımların ve kopyalama düğmelerinin olduğu bir kurulum sayfası açılır. iPhone ve iPad’de **Ayarlar → Wi-Fi → i → Proxy’yi Yapılandır → Otomatik** yolunu açıp o sayfadaki `/proxy.pac` adresini girin. **Workbench VPN** kurulu başka bir Android telefonda **Bunun üzerinden bağlan** seçeneğine dokunun.
   - **Bilgisayar, TV veya konsol:** ağ ayarlarını açın, elle proxy seçin ve telefonda görünen **Adres** ve **Bağlantı noktası** bilgilerini girin. Kullanıcı adı ve parolayı boş bırakın.
5. Diğer cihaz proxy üzerinden gerçekten bir site açtığında ilk telefon cihazın size ait olup olmadığını sorar. **Evet** seçeneğine dokunun.

Kurulum sayfasını veya `/proxy.pac` adresini açmak onay penceresini tetiklemez. İzin verilen her cihaz yalnızca bu oturum için onaylı kalır.

## VPN’den ne geçer

- Proxy ayarı üzerinden (bilgisayar, iPhone, iPad, TV, konsol): tarayıcılar, video ve indirmeler telefondan geçer (yalnızca TCP). UDP üzerinden çalışan çoğu çevrimiçi oyun ve proxy ayarlarını yok sayan uygulamalar VPN dışından gider.
- **Workbench VPN kurulu başka bir Android telefonda:** etkin sunucu UDP destekliyorsa aramalar ve UDP oyunları dahil tüm uygulamalar ilk telefondan geçer.
- **Android TV veya TV kutusu:** [Workbench VPN’i doğrudan TV’ye yüklemek](android-tv.tr.md) daha iyidir.

Daha fazla ayrıntı ve sorun giderme: [TV, konsol veya yönlendirici: Android telefondan](tv-console-router.tr.md#android-telefondan).

## Bitirdiğinizde

1. Tek bir cihazın yanındaki **Bağlantıyı kes** düğmesine dokunun veya hepsini durdurmak için Android’de **Paylaşımı kapat** düğmesine basın. VPN veya Wi-Fi kesilirse paylaşım da kendiliğinden durur.
2. Diğer cihazda elle veya otomatik proxy’yi yeniden **Kapalı** yapın; yoksa interneti olmaz.

Tanımadığınız kişilerin ücretsiz sunucuları üzerinden bankacılık uygulamalarını açmayın veya parola girmeyin ([Bu güvenli mi?](is-it-safe.tr.md)).

İkinci bir telefon, USB kablosuyla bilgisayar, telefonu proxy olarak kullanma veya iPhone için üç yöntemi görmek için [Telefon VPN’ini başka bir telefon veya bilgisayarla paylaşın](share-from-phone.tr.md) sayfasına bakın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
