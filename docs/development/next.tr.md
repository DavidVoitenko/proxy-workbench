# Yol haritası

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

## Sırada ne var?

Amacımız: **evdeki her cihazda interneti tek düğmeyle açmak.** Bilgisayarlar ve Android telefonlar hazır. Sıradakiler:

| Ne | Neden | İlk adım |
| --- | --- | --- |
| **Telefon bilgisayarın yerini alsın** | Bilgisayar olmadan yalnızca telefon yeterli olsun | Ücretsiz proxy bulma, mutlaka açılması gereken siteler, sunucusuz Telegram ve 32 bit işlemcili telefonlar. |
| **Televizyon** | Ülkenizde kullanılamayan videoları ve uygulamaları açmak | Kumandayla kullanılacak Workbench VPN sürümünü Android TV ve Google TV için hazırlamak. Diğer televizyonlarda yönlendirici veya bilgisayar üzerinden kullanmak. |
| **PlayStation, Xbox, Nintendo Switch** | Oyun konsoluna VPN kurulamaz | Bilgisayar veya telefon, korumalı bağlantıyı konsolla paylaşır. Oyunları ayrıca gecikme, sesli sohbet ve NAT türü açısından kontrol ederiz. |
| **Yönlendirici** | Bir kez kurup evdeki tüm cihazlarda kullanmak | Aynı düğmenin bulunduğu bir OpenWrt paketi, ardından diğer yönlendiriciler. |
| **iPhone ve Apple TV için kendi uygulamamız** | Başka uygulama aramak zorunda kalmamak | Bunun için ücretli bir Apple geliştirici hesabı gerekir. |
| **Tarayıcı eklentisi** | Örneğin iş bilgisayarına program kurulamıyorsa kullanmak | Chrome, Firefox ve Edge için tek düğme ve site listesi. |
| **Oyun modu** | Gecikmeyi azaltıp sesli sohbeti çalıştırmak | Sunucuyu gecikme ve paket kaybına göre seçmek, UDP desteği ve oyun başlamadan önce kontrol. |
| **Saatte bir yenilenen, kontrol edilmiş liste** | İlk çalışan proxy’yi saniyeler içinde bulmak | Proje sunucusu açık listeleri kontrol eder ve uygulamaya imzalı bir sonuç gönderir. Başkalarının trafiği bu sunucudan geçmez. |
| **Nerede neyin çalıştığını gösteren harita** | Operatörünüzde hangi yolun işe yarayacağını önceden bilmek | Adres ve ad içermeyen gönüllü bildirimler, ülkelere göre özet. |
| **Aile sunucusu** | Yakınlarınızın ayar yapmasına gerek kalmadan tek sunucu kullanmak | Bağlantıyla davet, kullanım sınırları ve eski adres kapatılırsa yeni adres. |
| **Uygulama mağazaları** | Tek adımda kurmak | F-Droid, Google Play, Microsoft Store, Homebrew. |
| **Bağımsız güvenlik incelemesi** | Söylediklerimize dayanarak güvenmek zorunda kalmamak | VPN ve Android uygulaması için dışarıdan denetim ve herkese açık rapor. |

Bunlar söz değil, plan: tarih yok ve sıralama değişebilir. [Öneri sunun veya bir görev alın](https://github.com/DavidVoitenko/proxy-workbench/issues).

## Şu anda tamamladıklarımız

[Rusça etkileşimli takip tablosu](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [Doğrulanması gerekenler](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) · [Devam edenler](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) · [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

[Русский](next.md#ru) · [Mevcut özellikler](../program/manual.en.md) · [İndir](https://github.com/DavidVoitenko/proxy-workbench#download)

| Alan | Sıradaki işler |
| --- | --- |
| Açık internet | Engellemeyi aşma yollarını ve izin verilen sitelerle sınırlı ağlar için yardımcıyı gerçek engellemelerin olduğu ağlarda denemek, operatör bildirimleri toplamak. |
| Telefonlar ve modemler | Android uygulamasını, anahtarların iPhone'a aktarılmasını ve modemin adres değiştirmesini gerçek cihazlarda denemek. |
| Windows, Mac ve Linux | Sistem proxy’sini, şifreli DNS’i ve sistem tünelini farklı bilgisayarlarda; uyku modundan ve ağ değişikliğinden sonra da denemek. |
| Kurulum ve güncellemeler | Windows ve Mac uygulamalarını imzalamak, WinGet ve PyPI paketlerini yayımlamak. |
| Kişisel proxy’ler ve bulut hizmetleri | Adres değişikliğini ve maliyet hesaplarını gerçek sağlayıcı hesaplarında kontrol etmek. |
| Kod | Davranışı değiştirmeden modülleri klasörlere ayırmak. |

Bazı özellikler belirli sistemlerde şimdiden çalışıyor. Yayın tarihleri henüz belirlenmedi. [Ayrıntılı Rusça takip tablosunda](implementation.ru.md) ertelenen istekler ve ürünün sınırları ayrıca listeleniyor.
