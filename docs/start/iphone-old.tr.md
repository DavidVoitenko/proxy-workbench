---
layout: guide
lang: tr
title: "Eski iPhone: iOS sürümünüze hangi ücretsiz uygulama yüklenir"
description: "iOS sürümüne göre ücretsiz App Store uygulamaları tablosu ve iOS 12, 13 veya 14 kullanan bir iPhone’da yapılacaklar."
entrance: open
order: 14.2
---

# Eski iPhone: iOS sürümünüze hangi ücretsiz uygulama yüklenir

[English](iphone-old.md)

iOS sürümünüzü **Ayarlar → Genel → Hakkında** bölümünden kontrol edin ([Apple](https://support.apple.com/109065)). iOS 15 ve üzerinde beş ana ücretsiz App Store uygulamasının tümü doğrudan yüklenir. iOS 12–14 sürümlerinde [Fair VPN](https://apps.apple.com/app/id1533873488), [OneClick](https://apps.apple.com/app/id1545555197) kullanın veya iPhone’a uygulama kurmadan ev Wi-Fi ağınızdaki bir bilgisayar üzerinden bağlanın.

| iOS sürümü | Ücretsiz uygulama (geliştirici) | Bilmeniz iyi olur |
| --- | --- | --- |
| iOS 15.5 veya üzeri | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) ve tüm iOS 15.0 uygulamaları | [Sunucular sayfasında](https://proxyworkbench.com/servers.tr.html) tek dokunuşluk **Hiddify** düğmesi vardır |
| iOS 15.0 veya üzeri | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC), [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.), [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | [Sunucular sayfasından](https://proxyworkbench.com/servers.tr.html) abonelik bağlantısını yapıştırın; [beş uygulama tablosuna](iphone-apps.tr.md) bakın |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD), [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick; Shadowsocks, Trojan ve VMess destekler; [şifreli DNS profilimiz](iphone-dns-proxy.tr.md) de çalışır ([Apple](https://support.apple.com/102400)) |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.), [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1 şifreli DNS ve WARP sunar ancak katı ağlar bunu engelleyebilir |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | VLESS, VMess, Trojan ve Shadowsocks destekler |

En düşük iOS sürümleri ve uygulamaların ücretsiz olup olmadığı App Store üzerinden kontrol edildi (`itunes.apple.com/lookup`).

## iOS 12–14’te ne yapılır

1. [Fair VPN](https://apps.apple.com/app/id1533873488) (iOS 12+) veya [OneClick](https://apps.apple.com/app/id1545555197) (iOS 14+) yükleyin. Hangi uygulamaların indirilebileceği Apple hesabınızın ülkesine bağlıdır.
2. [Sunucular sayfasını](https://proxyworkbench.com/servers.tr.html) açın ve kendi ülkeniz dışındaki bir ülkenin bağlantısını kopyalayın ya da kendi sunucu anahtarınızı yapıştırın. Eski uygulamalar yeni protokolleri (REALITY veya Hysteria2 gibi) atlayabilir; bu nedenle düz VLESS, VMess, Trojan veya Shadowsocks kayıtlarını ya da kendi sunucunuzu tercih edin.
3. iPhone’a hiçbir uygulama yüklenmiyorsa bir bilgisayardan **Uygulamasız, bu Wi‑Fi üzerinden** yöntemini ([rehber](phone-iphone.tr.md#2-uygulamasız-bu-wi-fide)) veya bir Linux [ev ağ geçidi](home-gateway.tr.md) kullanın. İkisi de Wi-Fi bulunan herhangi bir iOS sürümünde çalışır.

Bu uygulamaları başkaları geliştirir ve bu proje onları denetlemez. Ücretli bir kopya yüklememek için App Store’da geliştirici adını kontrol edin.

Ücretsiz sunucuları yabancılar işletir ve hangi siteleri açtığınızı görür. Bu sunucular üzerinden parola girmeyin veya bankanızı açmayın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
