---
layout: guide
lang: tr
title: "Başkalarının internete ulaşmasına yardım edin"
description: "Günlük sınırlar ve saatlerle Proxy Workbench içinden Tor için bir Snowflake yardımcısı çalıştırın."
entrance: expert
order: 33.5
---

# Başkalarının internete ulaşmasına yardım edin

[English](help-others-connect.md)

İnternetiniz açık; kısıtlı ağlardaki insanların, web siteleri sizin IP adresinizi görmeden Tor’a ulaşmasına yardım etmek istiyorsunuz.

1. Tor Project’ten `snowflake-proxy` programını kurun. [Snowflake bağımsız kurulum rehberini](https://community.torproject.org/relay/setup/snowflake/) izleyin. Ayrı bir program kurmak istemiyorsanız bunun yerine [Snowflake](https://snowflake.torproject.org/) tarayıcı uzantısını kullanabilirsiniz. Kalan adımlar bağımsız program içindir.
2. Proxy Workbench’te yardımcı sayfasını açın. **İnternet → Tüm yöntemler ve ayarlar → Başkalarıyla → Tanımadığınız insanlara yardım edin** bölümüne gidin.
3. Program dosyasını seçin. Proxy Workbench `snowflake-proxy` dosyasını otomatik bulamadıysa **Seçin…** düğmesine basın ve dosyayı seçin. Henüz indirmediyseniz bu bölümde **Snowflake sitesini aç** düğmesini görürsünüz.
4. Sınırları seçin. **Aynı anda kişi sayısı** (1 ile 100 arası), isteğe bağlı **Günlük veri, MB** sınırı ve isteğe bağlı yerel saatleri (**Başlangıç saati** ve **Bitiş saati**) girin. Otomatik duraklatma için pil ve internet kullanımına göre ücretlendirilen ağ kutucuklarını işaretsiz bırakın.
5. Uyarıları inceleyin ve açın. **Neyin değişeceğini gör** düğmesine basın, uyarıları okuyun (yardım ettiğiniz kişiler ve Tor Project, IP adresinizi görür; web siteleri bir Tor çıkış sunucusu görür; yüklemeler yavaşlayabilir), **Bunu okudum ve yardım etmek istiyorum** kutucuğunu işaretleyin ve **Yardıma başla** düğmesine basın.
6. İstediğiniz zaman durdurun veya sınırları değiştirin. Duraklatıp ayarları düzenlemek için **Yardımı durdur** düğmesine basın. Bunun yerine bir arkadaşınıza doğrudan yardım etmek veya uygulamayı çevrimdışı paylaşmak için [İnternetinizi bir yakınınızla paylaşın](help-relatives.tr.md) ve [İnternetsiz paylaşma](without-internet.tr.md) rehberlerine bakın.

## İşe yaramadıysa

Gerçek `snowflake-proxy` program dosyasını seçtiğinizden emin olun. Gün boyu yardım için iki saat alanını da boş bırakın ya da ikisini de doldurun. Katı NAT veya güvenlik duvarları aktarıcıları engelleyebilir; daha fazla seçenek için [Başkalarına erişim verin](../vpn/access-for-others.md) sayfasına bakın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
