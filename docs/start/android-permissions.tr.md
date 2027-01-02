---
layout: guide
lang: tr
title: "Workbench VPN Android’de hangi izinleri ister?"
description: "Android’in neden VPN erişimi, kamera, bildirimler ve güncellemeler için izin istediğini kontrol edin."
entrance: open
order: 2.1
---

# Workbench VPN Android’de hangi izinleri ister?

[English](android-permissions.md)

Telefonunuz uygulamanın trafiği izleyebileceğini söyler ve izin verip vermeyeceğinize karar vermeniz gerekir.

1. Bu izin isteğinin [Workbench VPN](phone-android.tr.md) içinde **Bağlan** seçeneğine dokunduktan sonra geldiğini kontrol edin. Bağlantıyı siz başlatmadıysanız iptal edin.
2. Bağlantıda kime güvendiğinize karar verin. VPN erişimi uygulamanın trafiği yönlendirmesini sağlar. Sunucuyu işleten kişi hangi sitelere girdiğinizi görebilir. [Kim neyi görür?](is-it-safe.tr.md)
3. Diğer istekleri aşağıdaki listeyle karşılaştırın. [Android’in talimatlarını](https://support.google.com/android/answer/9431959) kullanarak telefon ayarlarında izinleri gözden geçirin.

## İzinler ne işe yarar?

| İzin | Amaç |
| --- | --- |
| İnternet ve ağ durumu | Sunuculara bağlanmak ve ağ değişikliklerini algılamak. |
| Ön plan hizmeti ve VPN’lere özel türü | Uygulamadan çıktığınızda bağlantıyı çalışır durumda tutmak. |
| Bildirimler | Bağlantı durumunu ve VPN denetimlerini göstermek. |
| Yeniden başlatma sonrası başlama | Önceki VPN durumunu kontrol edip yeniden bağlanmak veya VPN’in kapalı olduğunu bildirmek. |
| Kamera | Siz istediğinizde QR kodu taramak. Bunun yerine bağlantı yapıştırabilirsiniz. |
| Biyometri | Uygulama kilidini etkinleştirdiyseniz sistemden kimliğinizi doğrulamasını istemek. |
| Paket yükleme ve yeniden sormadan güncelleme | Android’e Workbench VPN’in doğrulanmış bir güncellemesini vermek. İzin verildiğinde Android bunu kendiliğinden kurabilir. |

Uygulama seçebilmeniz için VPN, Android’den hangi uygulamaların yüklü olduğunu öğrenir. Uygulama adları telefonunuzda kalır. [AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) izin listesinde mikrofon, kişiler, mesajlar, konum veya tüm dosyalara erişim yoktur. Seçtiğiniz bir dosyayı açmak yalnızca o dosyaya erişim verir. Uygulamanın neleri sakladığını ve nereye bağlandığını görmek için [Gizlilik](../privacy.md) sayfasına bakın.

## Tanımadığınız bir izin isteği görürseniz

İptal edin ve [uygulamanın nereden geldiğini kontrol edin](phone-android.tr.md). Bir sohbette birinin isteği üzerine fazladan izin vermeyin. Yardım almak için kodlar veya kişisel bilgiler olmadan yalnızca izin isteği metnini paylaşın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
