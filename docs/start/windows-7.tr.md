---
layout: guide
lang: tr
title: "Windows 7: daha yeni bir bilgisayardan VPN paylaşma"
description: "Bir Windows 7 bilgisayarın tarayıcı trafiğini evde daha yeni bir bilgisayarda çalışan Proxy Workbench üzerinden gönderin."
entrance: open
order: 40
---

# Windows 7: daha yeni bir bilgisayardan VPN paylaşma

[English](windows-7.md)

Proxy Workbench, Windows 7'de çalışmaz; bu yüzden eski bir Windows 7 bilgisayar aynı ev ağındaki daha yeni bir bilgisayarın VPN'ini kullanabilir.

1. Aynı ev ağındaki daha yeni bir Windows, macOS veya Linux bilgisayarda Proxy Workbench'i açın, **İnternet** bölümüne gidin ve **Bağlan** düğmesine basın.
2. **Tüm yöntemler ve ayarlar → Telefon, TV, oyun konsolu veya yönlendirici bağlayın → TV ve oyun konsolu → Oyun konsolu veya proxy ayarı olan TV** yolunu açın, ardından **Adresi ve bağlantı noktasını gösterin** düğmesine basın. **Adres** ve **Bağlantı noktası** değerlerini (genellikle `8888`, `8080` veya `3128`) not edin.
3. Windows 7 bilgisayarı aynı ev yönlendiricisine bağlayın (misafir ağı değil, Wi-Fi veya kablo).
4. Windows 7'de **Denetim Masası → Ağ ve Internet → İnternet Seçenekleri → Bağlantılar → Yerel Ağ Ayarları** bölümünü açın.
5. **Yerel ağınız için bir proxy sunucusu kullanın** kutusunu işaretleyin, yeni bilgisayardan aldığınız **Adres** ve **Bağlantı noktası** değerlerini yazın, **Yerel adresler için proxy sunucusunu atla** kutusunu işaretleyin ve iki kez **Tamam** düğmesine tıklayın.
6. Windows 7'de bir web sayfası açın (ilk seferinde açılmayabilir), yeni bilgisayarda **Evet, izin verin** düğmesine basın ve sayfayı yenileyin.

[Microsoft, Windows 7 için güvenlik güncellemelerini Ocak 2020'de sonlandırdı](https://learn.microsoft.com/en-us/lifecycle/products/windows-7). Windows 7'yi çevrimiçi bankacılık, e-posta parolaları veya önemli hesaplar için kullanmayın ve yabancıların ücretsiz sunucuları üzerinden giriş bilgileri göndermeyin ([Ne kadar güvenli?](is-it-safe.tr.md)).

Bazı programlar Windows yerel ağ proxy ayarlarını yok sayar. Firefox'ta **Sistem vekil sunucu ayarlarını kullan** seçeneğini belirleyin veya aynı adres ve bağlantı noktasını girin. Yeni bilgisayar kapatıldığında veya paylaşım durduğunda Windows 7'nin internete yeniden çıkabilmesi için **Yerel ağınız için bir proxy sunucusu kullanın** işaretini kaldırın.

## İşe yaramadıysa

- **Yeni bilgisayar izin istemiyor.** İki bilgisayarın da misafir ağı olmayan aynı ağda olduğundan emin olun. Yeni bilgisayarın güvenlik duvarı gelen bağlantıları sorarsa izin verin.
- **Çalışıyordu, yeniden başlattıktan sonra durdu.** Yönlendiriciniz yeni bilgisayara farklı bir adres vermiş olabilir. Sayfayı kontrol edip Windows 7'deki adresi güncelleyin.
- **Durdurduktan sonra internet yok.** Windows 7 **Yerel Ağ Ayarları** bölümünde **Yerel ağınız için bir proxy sunucusu kullanın** işaretini kaldırın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
