---
layout: guide
lang: tr
title: "Hangi ücretsiz VPN seçilmeli: dürüst karşılaştırma"
description: "Açık sunucu listelerini, bilinen VPN'lerin ücretsiz planlarını, Tor, Psiphon ve kendi sunucunuzu resmi bağlantılar, sınırlar ve risklerle karşılaştırın."
entrance: open
order: 69
---

# Hangi ücretsiz VPN seçilmeli: dürüst karşılaştırma

[English](which-free-vpn.md)

Tek bir ücretsiz VPN her işe uymaz; çünkü sunucular para tutar ve her ücretsiz seçenek fiyat yerine gizlilik, sınır veya kararlılıktan ödün verir. Gerçekten ihtiyacınız olan seçeneği aşağıdan belirleyin.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.tr.html">Proxy Workbench’i indir</a></p>

| Tür | Güçlü yönler | Sınırlar ve riskler | En uygun kullanım |
| --- | --- | --- | --- |
| **Açık genel sunucular** (Proxy Workbench, [VPN Gate](https://www.vpngate.net/)) | Ücretsiz, hesap yok, açık kaynaklı istemciler ([Bağlan](connect.tr.md), [VPN Gate notu](vpn-gate.tr.md)) | IP’nizi ve site adlarını gören yabancılar tarafından işletilir; sunucular bazen açılır, bazen kapanır | Giriş gerektirmeyen açık okuma ve video |
| **Bilinen hizmetlerin ücretsiz planları** ([Proton VPN Free](https://protonvpn.com/free-vpn), [Windscribe Free](https://windscribe.com/features/use-for-free), [Cloudflare WARP](https://www.cloudflare.com/application/terms/)) | Yayınlanmış politikalar ve yönetilen sunucular; Proton Free reklamsız ve açık kaynaklı uygulamalarla 1 cihazda sınırsız veri sunar; Windscribe Free e-postayla ayda 10 GB (e-postasız 2 GB) ve 10 ülke sunar | VPN planları için hesap gerekir; cihaz/veri/ülke sınırları vardır; Cloudflare WARP ülke değiştirici değildir ve tek başına kullanıldığında gerçek IP’nizi görür | Şirkete güveniyorsanız bu sınırlar içinde günlük kullanım |
| **[Tor](https://www.torproject.org/)** ([kılavuz](https://tb-manual.torproject.org/)) | Ücretsiz, açık kaynaklı, çok atlamalı gönüllü ağ; tek bir sunucu hem IP’nizi hem siteyi görmez; katı ağlarda [köprüler](https://tb-manual.torproject.org/bridges/) yardımcı olur | Yapısı gereği daha yüksek gecikme, oyun ve aramalara uygun değil, sık site doğrulamaları (CAPTCHA) | Gizliliğe duyarlı web gezintisi |
| **[Psiphon](https://psiphon.ca/)** | Ücretsiz, açık kaynaklı, hesap yok; VPN, SSH ve HTTP proxy aktarımları arasında otomatik geçiş yapar | Ücretsiz sürüm reklam gösterir ve anonimlikten çok erişime odaklanır | Standart VPN protokolleri engellendiğinde hızlı erişim |
| **Kendi sunucunuz (VPS)** ([kılavuz](buy-own-vpn.tr.md), [kurulum](own-server.tr.md)) | Özel IP, daha kararlı bağlantı, hesap ve e-posta için uygun; trafiğinizi hiçbir yabancı görmez (barındırma sağlayıcısı fatura ve trafiği görür) | Ayda yaklaşık 2 ile 7 ABD doları veya 2 ile 7 avro tutar, kısa kurulum ister, sunucu başına tek ülke | Günlük iş, bankacılıkta dikkat ve özel hesaplar |

Proxy Workbench, açık genel sunucular, Tor, Cloudflare WARP, kendi Psiphon kopyanız ve kendi sunucunuzla tek bir açık kaynaklı uygulamada çalışabilir ([Tor ve WARP](../vpn/tor-and-warp.md)).

## Güvenle nasıl seçilir

1. Yalnızca açık sitelere ve videoya mı, yoksa hesaplara, e-postaya ve işe mi ihtiyacınız olduğuna karar verin.
2. Bu ihtiyaca uyan satırı yukarıdan seçin: parola veya bankacılık için yabancıların açık sunucularını kullanmayın ([Ne kadar güvenli?](is-it-safe.tr.md)).
3. Yalnızca resmi siteden indirin ve verildiğinde SHA-256 sağlama toplamlarını doğrulayın ([indirme uyarıları](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Bağlandıktan sonra sitelerin gerçekte ne gördüğünü [vpn-check](https://proxyworkbench.com/vpn-check.tr.html) sayfasında kontrol edin ve [proxy, VPN, Tor veya DNS](vpn-proxy-tor-dns.tr.md) sayfasını okuyun.

## Bazı ücretsiz VPN’ler neden risklidir?

Sunucu işletmek para tutar. Bir hizmet nasıl finanse edildiğini (ücretli planlar, hibeler, reklamlar veya gönüllü aktarıcılar) açıklamıyorsa gizlilik politikasına, izinlerine ve sizi izleyip izlemediğine dikkat edin.

## Tor bir VPN ile aynı mıdır?

Hayır. Tor, tarayıcı trafiğini birkaç gönüllü aktarıcıdan geçirir; böylece tek bir aktarıcı hem kim olduğunuzu hem hangi siteyi açtığınızı görmez. Standart bir VPN ise trafiği güvendiğiniz tek bir sunucudan gönderir.

## Kendi sunucunuzu kiralamak ne zaman her ücretsiz VPN’den iyidir?

Her gün aynı ülkeye, kararlı video veya aramalara ya da IP adresinizi yabancılarla paylaşmadan hesaplara ve e-postaya erişime ihtiyaç duyduğunuzda.

## İşe yaramadıysa

- **Katı bir ağda hiçbir şey bağlanmıyor.** Tor köprülerini deneyin ([ayrıntılar](../vpn/tor-and-warp.md)) veya [Yalnızca izin verilen siteler açılıyor](allowed-sites-only.tr.md) sayfasını okuyun.
- **Siteler sürekli CAPTCHA gösteriyor.** Paylaşılan çıkışlar ek denetim tetikler; sunucu değiştirin veya [kendi sunucunuzu](own-server.tr.md) kullanın.
- **Trafiğinizi kimin gördüğünden emin değilsiniz.** Tüm yolları [proxy, VPN, Tor veya DNS](vpn-proxy-tor-dns.tr.md) sayfasında karşılaştırın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
