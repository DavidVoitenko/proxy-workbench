---
layout: guide
lang: tr
title: "Tek düğmeli tarayıcı uzantısı"
description: "Chrome, Edge, Brave, Opera veya Firefox'a uzantıyı yükleyin. Yalnızca bu tarayıcıyı denetlenmiş ücretsiz proxy'ler, kendi proxy'niz veya yerel ağ geçidi üzerinden yönlendirin."
entrance: open
order: 3.5
---

# Tek düğmeli tarayıcı uzantısı

[Русский](extension.ru.md)

Uzantı, bilgisayara hiçbir şey yüklenemeyen durumlar içindir. Yalnızca bu tarayıcının adresini değiştirir ve yönetici izni gerektirmez.

**Gereken düğme: Bağlan**

## Arşivi oluşturun

Kaynak koddan yeniden üretilebilir ZIP dosyalarını oluşturun:

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Bu komut `dist/extension` içinde Chrome ve Firefox arşivlerini, `.sha256` yan dosyalarını ve açılmış `chrome` ile `firefox` klasörlerini oluşturur. Yüklemeden önce sağlama toplamını doğrulayın.

## Chrome, Edge, Brave ve Opera'ya yükleyin

1. `proxy-workbench-extension-chrome-*.zip` dosyasını bir klasöre açın (veya `dist/extension/chrome` klasörünü kullanın).
2. Uzantılar sayfasını açın: `chrome://extensions`, `edge://extensions`, `brave://extensions` veya `opera://extensions`.
3. **Geliştirici modu**'nu açın.
4. **Paketi açılmış öğe yükle**'ye tıklayın ve `manifest.json` dosyasının bulunduğu klasörü seçin.
5. Proxy Workbench'i araç çubuğuna sabitleyin.

## Firefox'a yükleyin

1. `proxy-workbench-extension-firefox-*.zip` dosyasını bir klasöre açın (veya `dist/extension/firefox` klasörünü kullanın).
2. `about:debugging#/runtime/this-firefox` adresini açın.
3. **Geçici Eklenti Yükle**'ye tıklayın ve o klasördeki `manifest.json` dosyasını seçin.

Uzantı mağazalarda yayımlanana kadar Firefox her yeniden başlatmada geçici eklentileri unutur. Firefox'u yeniden açtıktan sonra `manifest.json` dosyasını tekrar yükleyin.

## Kullanımı

1. Uzantı simgesine tıklayın ve bir kaynak seçin:
   - **Ücretsiz ve denetlenmiş**: Bu proje için GitHub Actions tarafından üç saatte bir denetlenen HTTP ve SOCKS5 proxy'leri; yedek aynalar da kullanılır.
   - **Kendi proxy'niz**: Sunucu adresi, bağlantı noktası ve isteğe bağlı kullanıcı adı ile parola. Proxy oturum açma bilgisi istiyorsa **Proxy oturum açmaya izin ver**'e tıklayın.
   - **Yerel ağ geçidi**: Bu bilgisayarda çalışan Proxy Workbench (varsayılan olarak `127.0.0.1:8899`).
2. Ücretsiz proxy'lerde **Ülke**'yi seçin (başlangıçta **En hızlısı** seçilidir) ve **Bağlan**'a tıklayın.
3. İlk ücretsiz proxy'den önce uzantı bir uyarı gösterir. Uyarıyı okuyun ve **Anladım, bağlan**'a tıklayın.
4. Uzantı adayları sırayla denetler, her adres için 6 saniye sınırla en fazla 12 adresi dener ve ilerlemeyi **Proxy denetleniyor: 3 / 12** biçiminde gösterir.
5. Rozette **ON** görünce sitenizi açın. İşiniz bitince **Bağlantıyı kes**'e tıklayın.

## Proxy üzerinden açılan siteler

Açılır pencerenin içindeki **Ayarlar**'ı açın:

- **Tüm siteler** veya **Yalnızca listedeki siteler** seçeneklerinden birini belirleyin. YouTube, Instagram, X, ChatGPT, Discord ve Spotify için hızlı düğmelerin yanı sıra kendi alan adlarınızı ekleyebileceğiniz bir kutu bulunur.
- Bankalar gibi doğrudan açılması gereken alan adlarını **Proxy'yi atla** bölümüne ekleyin. `localhost` ve özel IP aralıkları her zaman doğrudan açılır.

## Bilmeniz gerekenler

- **Yalnızca bu tarayıcı.** Uzantı tüm bilgisayarın bağlantısını değiştirmez ve sistem VPN'i değildir. Diğer programlar doğrudan bağlanır.
- **Başkalarının sunucuları.** Ücretsiz proxy'ler başkalarına aittir. Sunucu sahibi hangi siteleri açtığınızı görebilir. Bu proxy'ler üzerinden parola girmeyin ve bankanızı açmayın.
- **Yalnızca HTTPS.** Ücretsiz proxy üzerinden yalnızca `https://` ve `wss://` adresleri geçer. Şifresiz `http://` sayfaları açık biçimde gönderilmek yerine durdurulur.
- **WebRTC.** Bağlantı sırasında, tarayıcı izin verirse uzantı `webRTCIPHandlingPolicy` değerini `disable_non_proxied_udp` yapar. Tarayıcı ilkesi bu ayarı engellerse WebRTC gerçek adresinizi gösterebilir.
- **Ülke etiketleri.** Düz `proxies.txt` dosyasında her satır için ülke etiketi yoktur. Üst verilerde yalnızca ülke başına sayılar varsa uzantı bunu açıkça belirtir.
- **Veri toplanmaz.** Hiçbir şey toplanmaz veya herhangi bir yere gönderilmez. Ayarlar bu tarayıcıda kalır.

## Çalışmadıysa

- **Çalışan proxy bulunamadı.** Uzantı en fazla 12 adres denedi ve proxy'yi kapattı. Başka bir ülke deneyin, **Listeyi yenile**'ye tıklayın veya daha sonra yeniden deneyin.
- **Proxy listesi GitHub'dan veya aynalarından yüklenemedi.** Bu ağ GitHub'ı ve aynalarını engelliyor. **Kendi proxy'niz** veya **Yerel ağ geçidi** seçeneğini kullanın.
- **Proxy kullanım sırasında çalışmayı durdurdu.** Ücretsiz proxy'lerde uzantı sıradaki adayı dener ve rozetteki durumu günceller (arama sırasında `...`, bağlanınca `ON`, hata durumunda `X`). Kendi proxy'niz ve yerel ağ geçidi başka birinin sunucusuna geçmez.
- **Banka veya yerel site açılmıyor.** Alan adını **Proxy'yi atla**'ya ekleyin ve **Kaydet**'e tıklayın.
- **Parolalı kendi proxy'niz çalışmıyor.** Kullanıcı adını ve parolayı kontrol edin, ardından **Proxy oturum açmaya izin ver**'e tıklayın.
- **Tüm bilgisayar için VPN gerekiyor.** Proxy Workbench masaüstü uygulamasını kullanın: [Engelli siteleri tek düğmeyle açın](connect.tr.md).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [proje ekibine yazın](https://github.com/DavidVoitenko/proxy-workbench/discussions).
