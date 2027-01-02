---
layout: guide
lang: tr
title: "VPN üzerinden tek program"
description: "Bir programı VPN dışından ya da yalnızca tek bir programı VPN üzerinden internete bağlayın."
entrance: open
order: 9
---

# VPN üzerinden tek program

[English](one-program.md)

Oyun veya banka uygulaması VPN ile çalışmıyor mu? Doğrudan internete bağlanmasını sağlayın. Ya da tam tersi: VPN'i yalnızca tek bir program kullansın.

## Bilgisayarda tek programı VPN dışında bırakın

1. Proxy Workbench'i açın ve soldan **İnternet**'i seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenli biçimde açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm yöntemler ve ayarlar**'a, ardından **Bağlantıdan geçecek siteleri seçin**'e basın.
3. **VPN kullanmayan programlar** altında **Program seç**'e basıp programın dosyasını seçin. Ayar hemen kaydedilir.
4. Program başka bir programı, örneğin başlatıcıdaki bir oyunu açıyor mu? Onu da ekleyin.

Bu programlarda siteler kendi adresinizi görür. **Adresimi her zaman gizle** açıkken liste beklemede kalır. macOS 27 yüklü Mac'te bu düğme yoktur; bu Mac programları birbirinden ayırt edemez. Bunun yerine **Şunlar dışında hepsi**'ni seçip siteleri listeye yazın.

## Bilgisayarda yalnızca tek programı VPN'e bağlayın

1. Aynı yerde **Yalnızca kendim ayarladığım programlar**'ı seçin ve **Kaydet**'e basın.
2. **Bağlan**'a basıp **Ayrıntılar**'ı açın. **Yerel adres**'i kopyalayın.
3. Programınızın ayarlarında proxy'yi bulun ve bu adresi girin.

Tarayıcı ve diğer programlar her zamanki gibi internete bağlanır.

## Android telefonda

1. [Workbench VPN](phone-android.tr.md) içinde **Daha fazla**'ya, ardından **VPN kullanan uygulamalar**'a dokunun.
2. VPN dışında kalmasını istediğiniz uygulamaları kapatın. En fazla 50 uygulama dışarıda bırakabilirsiniz.

## Çalışmadıysa

- **Program hâlâ VPN üzerinden bağlanıyor.** Programı kapatıp yeniden açın. Linux'ta programın kendisini seçin; genellikle `/usr/lib` veya `/opt` klasöründedir. Snap, Flatpak ve AppImage bu şekilde çalışmaz.
- **Satırda “bulunamadı” yazıyor.** Güncelleme programın yerini değiştirmiştir. Satırı kaldırıp programı yeniden seçin.
- **Programda proxy alanı yok.** Bu durumda dışarıda kalacak programların listesini kullanarak [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini ayarlamak daha kolaydır.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
