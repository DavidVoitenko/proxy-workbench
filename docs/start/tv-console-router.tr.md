---
layout: guide
lang: tr
title: "TV, oyun konsolu veya yönlendirici"
description: "VPN'i televizyona, PlayStation'a, Switch'e, Xbox'a ya da tüm eve bağlayın."
entrance: open
order: 18
---

# TV, oyun konsolu veya yönlendirici

[English](tv-console-router.md)

Bir oyun konsoluna ya da TV'ye her zaman VPN yüklenemez. Bilgisayarınız, Android telefonunuz veya yönlendiriciniz yardımcı olabilir. Cihazınızı bulun.

| Cihaz | Gerekli olan | Bilgisayar açık kalmalı mı? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.tr.md), [Nintendo Switch ve Switch 2](nintendo-switch.tr.md), proxy ayarı bulunan TV | Android telefondan veya bilgisayarınızdan bir adres | Evet (veya telefon) |
| [Android TV, Google TV, TV kutuları, Fire TV](android-tv.tr.md) | Uygulamamız doğrudan TV'de | Hayır |
| [Xbox](xbox.tr.md), [Android olmayan TV'ler (Samsung, LG)](android-tv.tr.md#android-olmayan-tvler-samsung-lg-ve-diğerleri) | Windows erişim noktası, bilgisayardan kablo veya yönlendirici | Evet ya da yönlendirici |
| Evdeki tüm cihazlar | Yönlendirici ve kendi sunucunuz | Hayır |

Cihaza göre kısa kılavuzlar: [PlayStation](playstation.tr.md) · [Nintendo Switch](nintendo-switch.tr.md) · [Xbox](xbox.tr.md) · [Android TV, Samsung ve LG](android-tv.tr.md).

## PlayStation, Nintendo Switch veya proxy ayarı bulunan TV

1. Proxy Workbench'i açın ve soldan **İnternet**'i seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.html) ve [güvenli biçimde açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Bağlan**'a basın.
2. **Telefon ve diğer cihazlar**'a, ardından **TV ve oyun konsolu** ve **Oyun konsolu veya proxy ayarı olan TV**'ye basın.
3. **Adresi ve bağlantı noktasını gösterin**'e basın.
4. Konsolda ağ ayarlarını açın, ev ağınızı seçin, proxy sunucusunu açıp bu adresle bağlantı noktasını yazın. Kullanıcı adı ve parola alanlarını boş bırakın.
5. Konsolda internet kontrolünü başlatın. Bilgisayar cihazın size ait olup olmadığını sorar: **Evet, izin verin**'e basın.
6. Konsolda kontrolü bir kez daha başlatın.

Mağaza, video ve indirmeler artık bilgisayar üzerinden geçer. Çevrimiçi oyunlar çoğunlukla bu yolu kullanmaz; bunun için yönlendirici gerekir. Bilgisayar kapalıyken konsoldaki proxy'yi de kapatın, yoksa internet bağlantısı olmaz.

## Android telefondan

Android TV veya TV kutusuna Workbench VPN'i doğrudan TV'ye yükleyin. PlayStation, Switch, başka bir TV veya aynı Wi-Fi'daki ya da telefonun erişim noktasına bağlı bir tablet için telefon VPN bağlantısını paylaşabilir:

1. Telefonda Workbench VPN'i bir sunucuya bağlayın. Doğrudan geçiş modu paylaşım yapamaz.
2. **VPN'yi TV ile paylaş** seçeneğini açıp paylaşımı başlatın. Sayfada yerel adres ve bağlantı noktası gösterilir.
3. TV'de, konsolda veya tablette ağ ayarlarını açın, aynı Wi-Fi'ye ya da erişim noktasına bağlanın, el ile proxy seçip bu adresi ve bağlantı noktasını girin. Kullanıcı adı ve parolayı boş bırakın.
4. Cihaz bağlanınca telefon bunun size ait olup olmadığını sorar. **Evet**'e dokunun. Cihaza yalnızca bu oturum için izin verilir.

Mağaza, videolar ve indirmeler telefondan geçer. Çevrimiçi oyunlar ve cihaz proxy'sini kullanmayan uygulamalar bu yolu kullanmaz. VPN veya Wi-Fi kesilince paylaşım otomatik durur; izin verilen cihazların bağlantısını istediğiniz zaman kesebilirsiniz. Sonra TV veya konsoldaki proxy'yi kapatın, böylece interneti yeniden kullanabilir.

## Başka bir TV veya Xbox

- Bilgisayarı HDMI kablosuyla TV'ye bağlayıp videoyu bilgisayarda açın.
- Videodaki yayın düğmesi işe yaramaz: TV videoyu VPN dışından, doğrudan kendisi açar. Bunun yerine tüm ekranı yansıtın.
- Xbox'ta proxy ayarı yoktur. Yalnızca yönlendirici yardımcı olur.

## Deneyimli kullanıcılar için: yönlendirici

Yönlendirici için [kendi sunucunuz](i-have-a-key.tr.md) gerekir. Ücretsiz sunucular sık sık kapanırsa tüm ev internetsiz kalır. **Telefon ve diğer cihazlar → Yönlendirici** bölümünde uygulama, WireGuard veya OpenClash kullanan yönlendirici için bir dosya hazırlar ve ne yapmanız gerektiğini anlatır.

## Çalışmadıysa

- **Bilgisayar sormuyor.** Konsol ve bilgisayar aynı ev ağına bağlı olmalı. Misafir ağı cihazları birbirinden ayırır. Bilgisayar gelen bağlantılar için izin isterse izin verin.
- **Çalıştı ama sonra durdu.** Yönlendirici bilgisayarınıza yeni bir adres vermiştir. Sayfada yeni adres görünür; onu konsola yazın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [proje ekibine yazın](https://github.com/DavidVoitenko/proxy-workbench/discussions).
