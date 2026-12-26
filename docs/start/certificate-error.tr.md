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
3. Herkese açık Wi-Fi ağlarını ve yabancıların sunucularını kontrol edin. Otel veya kafede önce ağ giriş sayfasını tamamlayın. Ücretsiz bir sunucu veya proxy açıksa bağlantıyı kesin veya sunucu değiştirin. [Sertifika kontrolleri](../vpn/certificate-errors.md) ve uygulamanın herkese açık sunucuları nasıl ele aldığı hakkında bilgi edinin ([Yabancıların sunucularına karşı koruma](../vpn/strangers-servers.md)).
4. İş ağı veya antivirüs HTTPS tarayıcısı olup olmadığını kontrol edin. Sertifika düzenleyicisini görmek için uyarı ayrıntılarını açın ve BT yöneticinize sorun. Proxy Workbench’te kendi dahili HTTPS servisinizi test etmek için yalnızca o tek site adına yöneticinin SHA-256 ile doğrulanmış kök sertifikasını onaylayın ([Tek servis için kurumsal CA](../gateway/personal-ca.md), [Kurumsal CA](../gateway/corporate-ca.md)).
5. Çevrimdışı Wi-Fi aktarımı sırasında bir yerel uyarı bekleyin. Uygulamayı [İnternetsiz paylaşma](without-internet.tr.md) yoluyla alırken, sayfa diğer kişinin cihazından sunulduğu için tarayıcı uyarı verir. Yalnızca güvendiğiniz birinin gösterdiği QR kodu kullanın. Sayıyı girmeden önce ekranındaki adresi kontrol edin.
6. Sorunun tüm ağlarda yalnızca tek bir sitede olup olmadığına bakın. Diğer HTTPS siteleri normal açılıyorsa site sahibinin sertifikası süresi dolmuş veya yanlış yapılandırılmış olabilir.

## İşe yaramadıysa veya zaten devam ettiyseniz

Yabancıların sunucularından bağlantıyı kesin ve normal bağlantınıza veya [kendi sunucunuza](own-server.tr.md) geçin. Uyarıdan sonra parola veya kart numarası girdiyseniz [Ne kadar güvenli?](is-it-safe.tr.md) sayfasındaki kurtarma adımlarını izleyin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
