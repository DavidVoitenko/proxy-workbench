# Yol haritası

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

## Sırada ne var

Amaç: **evdeki her cihazda interneti açan tek bir tuş.** Sıradaki işler:

| Ne | Neden | Neler gelecek |
| --- | --- | --- |
| **Mağazalarda tarayıcı eklentisi** | Hiçbir şey yüklenemeyen bilgisayarlar için | Chrome, Firefox ve Edge: tek tuş ve site listesi; tarayıcı mağazalarından yüklenir. |
| **Yönlendirici** | Bir kez kurun, evin tamamı çalışsın | Aynı tuşa sahip OpenWrt yönlendiricileri için bir paket, ardından başka yönlendiriciler. |
| **iPhone ve Apple TV için kendi uygulamamız** | Başka uygulamalar aramanıza gerek kalmasın | Önce ücretli bir Apple geliştirici hesabı gerekiyor. |
| **Windows ve Mac için imzalı uygulamalar** | Sistemin uyarılarını görmeden yüklemek | Windows ve Mac için imzalı yükleyiciler; ayrıca WinGet, Microsoft Store ve Homebrew. |
| **Google Play ve F-Droid** | Android uygulamasını tek adımda yükleyip güncellemek | Workbench VPN’i Google Play ve F-Droid’de yayımlamak. |
| **Telefon VPN’ini paylaşırken UDP ve ses** | Yönlendirici olmadan telefon üzerinden çevrimiçi oyun ve sesli sohbet | Android VPN’i paylaşılırken UDP ve sesli sohbet aktarımı (mağazalar, videolar ve indirmeler şimdiden proxy üzerinden geçiyor). |
| **Oyun denetiminde paket kaybı** | Maçtan önce kararsız sunucuları fark etmek | Android’de ve bilgisayarda yanıt süresinin yanı sıra UDP paket kaybını ölçmek. |
| **VPN’i yalnızca bu uygulamalar kullansın** | Tarayıcı VPN’den, banka ve oyunlar doğrudan internete çıksın | Android’deki gibi, bilgisayarda tek bir düğme. |
| **Nerede neyin çalıştığını gösteren harita** | Operatörünüzde hangi yolun işe yarayacağını önceden bilin | Adres veya ad içermeyen gönüllü bildirimler, ülkelere göre özet. |
| **Aile sunucusu** | Yakınlarınız için tek sunucu, onların kurulum yapmasına gerek yok | Bağlantıyla davet, kullanım sınırları, eski adres kapandığında yeni adres. |
| **Bağımsız güvenlik incelemesi** | Sözümüze güvenmek zorunda kalmayın | VPN’in ve Android uygulamasının dışarıdan denetlenmesi, raporun yayımlanması. |
| **Film ve video siteleri için kılavuzlar** | Bir filmin hangi ülkede açılacağını öğrenmek için | Bilinen video hizmetleri için adım adım kılavuzlar. Oynat’a basmadan önce kontrol edin. |
| **Bilgisayar kamerasının önünde QR kodu** | Yazı yazmadan sunucuyu telefondan bilgisayara aktarmak | Uygulama kodu kamerayla ya da bir görüntüden okur. |

Bunlar söz değil, plan: tarih yok ve sıralama değişebilir. [Önce ne yapılacağını oylayın](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas) · [Kendi önerinizi paylaşın](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose) · [Küçük bir görev alın](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue)

## 4.1.0’da zaten var

Bilgisayarda ve Android’de (kumandalı Android TV dâhil) VPN’i tek tuşla açma, “Mühürlü” ve çift koruma, bilgisayarda ve telefonda ücretsiz proxy’ler, iPhone’u bilgisayar üzerinden internete bağlama; oyun konsolu, televizyon veya yönlendiriciyi de bilgisayar üzerinden bağlama. Telefon VPN’ini QR koduyla paylaşır, tanımadığı bir Wi-Fi ağına bağlanınca VPN’i kendi açar, başka bir simge ve kilit arkasına gizlenebilir, tek kodla yeni telefona taşınır ve sunucu yanıt vermeyi keserse yaklaşık üç saniyede başka sunucuya geçer. Sunucu yapılacak işe göre seçilir: video, arama, oyun veya yapay zekâ. GitHub, sunucu ve ücretsiz proxy listesini üç saatte bir denetler. [Uygulamanın yapabildikleri](../../README.md#everything)

Özelliklerin ve durumlarının tam listesi [etkileşimli haritada](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), Rusça olarak yer alıyor.
