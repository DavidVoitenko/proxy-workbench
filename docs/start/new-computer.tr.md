---
layout: guide
lang: tr
title: "Yeni bilgisayara geçin"
description: "Proxy'leriniz, ayarlarınız ve sonuçlarınız tek klasörde. Kopyalayın, uygulama kaldığı yerden devam etsin."
entrance: open
order: 12
---

# Yeni bilgisayara geçin

[English](new-computer.md)

Proxy'leriniz, sunucularınız, ayarlarınız ve sonuçlarınız tek klasörde. Kopyalayın, uygulama kaldığı yerden devam etsin.

## Ne yapmalısınız

1. Eski bilgisayarda uygulamadan çıkın: Mac'te saatin yanındaki menüden, Windows'ta Başlat menüsündeki **Quit Proxy Workbench** seçeneğiyle. Pencereyi kapatmak yetmez.
2. Aşağıdaki tabloda belirtilen klasörü açıp bir üst klasöre çıkın. `proxy-workbench` klasörünün tamamını bir USB belleğe kopyalayın.
3. Yeni bilgisayarda [uygulamayı indirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [kullanıma hazır hâle getirin](../program/download-warnings.md#if-your-system-warns-about-a-download), ama henüz açmayın.
4. `proxy-workbench` klasörünü tablodaki konuma yerleştirin.
5. Uygulamayı açın. Proxy'leriniz ve ayarlarınız hazır. **Bağlan** düğmesine basın.
6. USB bellekteki kopyayı silin.

| Sistem | Klasörün konumu | Nasıl açılır |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\proxy-workbench` | Satırı herhangi bir klasörün adres çubuğuna yapıştırıp Enter'a basın |
| Mac | `~/Library/Application Support/proxy-workbench` | Finder'da Cmd+Shift+G tuşlarına basıp satırı yapıştırın |
| Linux | AppImage dosyasının yanında; aynı adlı ve sonunda `.profile` olan klasör | Dosyayı ve bu klasörü birlikte kopyalayın |

**Bilmeniz gereken bir şey var.** Klasörde bağlantılarınız ve parolalarınız bulunur. E-postayla göndermeyin, USB belleği ortada bırakmayın.

## İşe yaramadıysa

- **Böyle bir klasör yok.** Windows'un taşınabilir sürümünü mü kullanıyorsunuz? Verileriniz programın yanındaki `data` klasöründe; onu kopyalayın. Ya da daha önce başka bir konum seçmiş olabilirsiniz: uygulama bu konumu **Nasıl çalışır** bölümünde gösterir.
- **Yeni bilgisayardaki uygulama boş.** Klasör yanlış yerde veya aynı adlı başka bir klasörün içinde. Uygulamadan çıkın, tabloya göre konumu kontrol edip yeniden deneyin.
- **Uygulama yeniden giriş yapmanızı istiyor.** Sistemin sakladığı giriş bilgileri eski bilgisayarda kalır. Bilgileri yeniden girin.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
