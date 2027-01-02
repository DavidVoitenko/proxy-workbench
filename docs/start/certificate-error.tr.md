---
layout: guide
lang: tr
title: "Sertifika hatası: müdahale mi, normal ağ mı?"
description: "Tarayıcı sertifika uyarısı verdiğinde sahteciliği saat, Wi-Fi veya iş ağı sorunundan ayırt etmek için neleri kontrol etmelisiniz?"
entrance: both
order: 2.5
---

# Sertifika hatası: müdahale mi, normal ağ mı?

[English](certificate-error.md)

Tarayıcınız bir site sertifikası hakkında uyarı veriyor veya bağlantının gizli olmadığını söylüyor; devam etmenin güvenli olup olmadığını bilmeniz gerekiyor.

1. Durun ve devam etmeyin. Sertifika uyarısı olan bir sayfaya asla parola, kart bilgisi veya kod girmeyin.
2. Cihazınızın tarihini ve saatini kontrol edin. Yanlış saat veya saat dilimi geçerli sertifikaların süresi dolmuş ya da henüz geçerli değilmiş gibi görünmesine neden olur ([Chrome yardımı](https://support.google.com/chrome/answer/6098869), [Firefox yardımı](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). Otomatik saati açın ve sayfayı yenileyin.
3. Herkese açık Wi-Fi ağlarını ve yabancıların sunucularını kontrol edin. Otel veya kafe giriş istiyorsa giriş sayfasını Wi-Fi ayarlarından açın. Ücretsiz bir sunucu veya proxy kullanıyorsanız başka bir sunucu deneyin. [Sertifika kontrolleri](../vpn/certificate-errors.md) ve uygulamanın herkese açık sunucuları nasıl ele aldığı hakkında bilgi edinin ([Yabancıların sunucularına karşı koruma](../vpn/strangers-servers.md)).
4. İş ağı veya antivirüs HTTPS tarayıcısı olup olmadığını kontrol edin. Sertifikayı veren kurumu görmek için uyarı ayrıntılarını açın ve BT yöneticinize sorun. Proxy Workbench’te kendi dahili HTTPS servisinizi test etmek için yalnızca o tek site adına yöneticinin SHA-256 ile doğrulanmış kök sertifikasını onaylayın ([Tek servis için kurumsal CA](../gateway/personal-ca.md), [Kurumsal CA](../gateway/corporate-ca.md)).
5. Uygulamayı Wi-Fi üzerinden kimin paylaştığını kontrol edin. [Uygulamayı internet olmadan paylaşın](without-internet.tr.md) yöntemini kullanırken tarayıcı yerel sertifika hakkında uyarı verebilir. Yalnızca güvendiğiniz birinin gösterdiği QR kodu kullanın. Sayıyı girmeden önce o kişinin ekranındaki adresi kontrol edin.
6. Sorunun tüm ağlarda yalnızca tek bir sitede olup olmadığına bakın. Diğer HTTPS siteleri normal açılıyorsa site sahibinin sertifikası süresi dolmuş veya yanlış yapılandırılmış olabilir.

## İşe yaramadıysa veya zaten devam ettiyseniz

Sayfayı kapatın. Güvendiğiniz bir bağlantıya veya [kendi sunucunuza](own-server.tr.md) geçin. Uyarıdan sonra parola veya kart numarası girdiyseniz [Ne kadar güvenli?](is-it-safe.tr.md) sayfasındaki kurtarma adımlarını izleyin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
