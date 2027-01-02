---
layout: guide
lang: tr
title: "Chrome, Edge ve Firefox için ücretsiz VPN uzantısı"
description: "Masaüstü programı kurmadan veya yönetici izni olmadan Chrome, Edge, Brave, Opera ve Firefox’a açık kaynaklı VPN uzantısını yükleyin."
entrance: open
order: 66
---

# Chrome, Edge ve Firefox için ücretsiz VPN uzantısı

[English](free-vpn-browser.md)

Proxy Workbench tarayıcı uzantısı yalnızca bu tarayıcıyı denetlenmiş ücretsiz proxy’ler, kendi proxy’niz veya yerel ağ geçidi üzerinden yönlendirir. Ücretsizdir, açık kaynaklıdır, hesap istemez ve masaüstü programı kurmadan ya da yönetici izni olmadan çalışır.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.tr.html">Proxy Workbench’i indir</a></p>

## Tarayıcı uzantısı nasıl yüklenir

1. Tarayıcınız için ZIP arşivini [uzantı kılavuzundan](extension.tr.md#arşivi-indirin) (Chrome/Edge/Brave/Opera/Vivaldi/Yandex veya Firefox 109+) indirin ve saklayacağınız bir klasöre çıkarın.
2. **Chrome, Edge, Brave, Opera:** `chrome://extensions` (veya `edge://extensions`, `brave://extensions`, `opera://extensions`) adresini açın, **Geliştirici modu** seçeneğini açın, **Paketi açılmış öğe yükle** düğmesine tıklayın ve `manifest.json` dosyasının bulunduğu klasörü seçin.
3. **Firefox:** `about:debugging#/runtime/this-firefox` adresini açın, **Geçici Eklenti Yükle** düğmesine tıklayın ve `manifest.json` dosyasını seçin (Firefox kapatılınca geçici eklentileri kaldırır, bu yüzden yeniden başlatınca tekrar yükleyin).
4. Uzantı simgesine tıklayın, **Ücretsiz ve denetlenmiş** (veya **Kendi proxy'niz** / **Ağ geçidi**) seçeneğini belirleyin, ardından **Ülke** seçin ve **Bağlan** düğmesine basın.
5. Ücretsiz proxy uyarısını bir kez okuyun, rozette **ON** görünmesini bekleyin ve işiniz bitince **Bağlantıyı kes** düğmesine basın.

Ücretsiz proxy’ler yabancılara aittir ve yalnızca `https://` ile `wss://` taşır (düz `http://` seçilen sitelerde engellenir). Üzerlerinden asla parola girmeyin veya bankacılık açmayın ([Ne kadar güvenli?](is-it-safe.tr.md)). Ayrıca **Yalnızca bu site**, **Yalnızca bu sekme** (Firefox), **Yalnızca listedeki siteler**, **Proxy'yi atla** ve **Bağlantı sırasında WebRTC’yi sınırla** seçeneklerini de kullanabilirsiniz ([tam kılavuz](extension.tr.md)).

## Tarayıcı uzantısı bilgisayarımdaki diğer programları korur mu?

Hayır. Tarayıcı uzantısı tüm cihaz için VPN değil, yalnızca o tarayıcı için bir proxy’dir. Diğer tarayıcılar ve masaüstü uygulamaları doğrudan bağlanır. Tüm bilgisayar için masaüstü uygulamasını yükleyin ([Bağlantı kılavuzu](connect.tr.md), [Tüm bilgisayar](whole-computer.tr.md)).

## Neden henüz Chrome Web Mağazası veya Firefox Eklentileri’nde yok?

Uzantı henüz tarayıcı mağazalarında yayınlanmadığı için resmi ZIP arşivinden elle yüklersiniz. Güncellemeler otomatik gelmez: yeni arşivi indirin, aynı klasördeki dosyaları değiştirin ve uzantı kartını yeniden yükleyin.

## Mac’te Safari ne olacak?

İki arşiv de Safari’de çalışmaz, çünkü Safari ayrı bir yerel uzantı ve Apple imzası ister. Bunun yerine Mac masaüstü uygulamasını yükleyin; Safari sistem proxy’sini otomatik kullanır ([Mac’te Safari kılavuzu](safari-mac.tr.md)).

## İşe yaramadıysa

- **Geliştirici modu açılamıyor.** Bir şirket veya okul politikası bu tarayıcıda elle uzantı yüklemeyi engelliyor.
- **12 denemeden sonra çalışan proxy bulunamadı.** Başka bir ülke seçin, **Listeyi yenile** düğmesine tıklayın veya daha sonra tekrar deneyin.
- **Bankanız veya yerel bir site açılmıyor.** Alan adını **Proxy'yi atla** bölümüne ekleyin ve **Kaydet** düğmesine tıklayın.
- **GitHub ve aynalar engelli.** Bunun yerine **Kendi proxy'niz** veya yerel **Ağ geçidi** modunu kullanın.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
