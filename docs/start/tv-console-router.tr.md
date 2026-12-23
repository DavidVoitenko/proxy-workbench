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

Bir oyun konsoluna ya da TV'ye her zaman VPN yüklenemez. Bilgisayarınız veya yönlendiriciniz yardımcı olabilir. Cihazınızı bulun.

| Cihaz | Gerekli olan | Bilgisayar açık kalmalı mı? |
| --- | --- | --- |
| PlayStation, Nintendo Switch, proxy ayarı bulunan TV | Bilgisayarınızdan bir adres | Evet |
| Xbox, diğer TV'ler | Bilgisayardan kablo veya yönlendirici | Evet ya da yönlendirici |
| Evdeki tüm cihazlar | Yönlendirici ve kendi sunucunuz | Hayır |

## PlayStation, Nintendo Switch veya proxy ayarı bulunan TV

1. Proxy Workbench'i açın ve soldan **İnternet**'i seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.html) ve [güvenli biçimde açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Bağlan**'a basın.
2. **Telefon ve diğer cihazlar**'a, ardından **TV ve oyun konsolu** ve **Oyun konsolu veya proxy ayarı olan TV**'ye basın.
3. **Adresi ve bağlantı noktasını gösterin**'e basın.
4. Konsolda ağ ayarlarını açın, ev ağınızı seçin, proxy sunucusunu açıp bu adresle bağlantı noktasını yazın. Kullanıcı adı ve parola alanlarını boş bırakın.
5. Konsolda internet kontrolünü başlatın. Bilgisayar cihazın size ait olup olmadığını sorar: **Evet, izin verin**'e basın.
6. Konsolda kontrolü bir kez daha başlatın.

Mağaza, video ve indirmeler artık bilgisayar üzerinden geçer. Çevrimiçi oyunlar çoğunlukla bu yolu kullanmaz; bunun için yönlendirici gerekir. Bilgisayar kapalıyken konsoldaki proxy'yi de kapatın, yoksa internet bağlantısı olmaz.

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
