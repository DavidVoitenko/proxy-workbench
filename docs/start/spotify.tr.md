---
layout: guide
lang: tr
title: "Proxy Workbench üzerinden Spotify"
description: "Bilgisayardaki Spotify'a yerel proxy adresini girin ya da Android'de Spotify'ı bağlayın."
entrance: open
order: 25
---

# Proxy Workbench üzerinden Spotify

[English](spotify.md)

Spotify ağınızda açılmıyor ya da yalnızca Spotify masaüstü uygulamasının Proxy Workbench'i kullanmasını istiyorsunuz.

## Bilgisayarda

1. Proxy Workbench'i açıp soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm yöntemler ve ayarlar** düğmesine, ardından **Bağlantıdan geçecek siteleri seçin** seçeneğine basın.
3. Diğer uygulamaların normal bağlantınızı kullanmasını ve adresinizi göstermesini kabul ediyorsanız **Yalnızca kendim ayarladığım programlar** seçeneğini seçip **Kaydet** düğmesine basın. Diğer uygulamaların da VPN'e ihtiyacı varsa normal modu koruyun (bkz. [VPN üzerinden tek program](one-program.tr.md)).
4. Gerekirse bir **Ülke** seçin. **Bağlan** düğmesine basın.
5. **Ayrıntılar** bölümünü açıp **Yerel adres** bilgisini (`127.0.0.1` ve bağlantı noktası numarası) kopyalayın.
6. Spotify masaüstü uygulamasında profil menüsü → Ayarlar bölümünü açın, Proxy ayarları bölümüne inin, HTTP veya SOCKS5 seçin, `127.0.0.1` ile o bağlantı noktasını girin ve Spotify'ı yeniden başlatın.

## Android telefonda

Android'deki Spotify'da proxy alanı yoktur. [Workbench VPN](phone-android.tr.md) uygulamasını açın, **Ülkeler** altında desteklenen bir ülke seçin ve **Bağlan** düğmesine dokunun.

## Spotify kuralları ne diyor

[Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) sayfası, VPN veya proxy'lerin bir koruma hatasına yol açabileceğini belirtir ve kullanıcılardan bunları kapatmasını ister. Hesap ülkeniz kayıt olduğunuz yere ve ödeme yönteminize bağlıdır ([Spotify Country or region settings](https://support.spotify.com/us/article/country-region-settings/)). Ücretsiz herkese açık sunucular üzerinden Spotify parolanızı veya ödeme kartınızı girmeyin ([Ne kadar güvenli?](is-it-safe.tr.md)).

## İşe yaramadıysa

- Spotify isteği işleyemediğini söylüyor. Paylaşılan bir adres işaretlendiyse **Başka sunucu** düğmesine basın ya da [kendi proxy'nizi](own-proxy.tr.md) deneyin.
- Proxy bölümü yok ya da işe yaramıyor. Spotify proxy ayarını yeniden No Proxy veya Auto-detect yapın, ardından Proxy Workbench'te **Hepsi** seçeneğine dönüp **Tüm bilgisayar** ayarını açın ([VPN'den nelerin geçeceğini seçin](whole-computer.tr.md)).
- Proxy Workbench'i kapattıktan sonra Spotify çalışmıyor. Uygulama çalışmıyorken Spotify proxy ayarlarını yeniden Auto-detect veya No Proxy yapın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
