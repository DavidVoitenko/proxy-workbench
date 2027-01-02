---
layout: guide
lang: tr
title: "Linux için kayıtsız ücretsiz VPN"
description: "AppImage’i FUSE olmadan başlatın, pipx ile yükleyin, Wayland tepsi simgesini gösterin ve GNOME ile KDE Plasma’da proxy ayarlarını geri yükleyin."
entrance: open
order: 64
---

# Linux için kayıtsız ücretsiz VPN

[English](free-vpn-linux.md)

Proxy Workbench’i hesap açmadan ve kurulum yapmadan çalıştırabilirsiniz. Ubuntu, Debian, Fedora, Arch Linux, Linux Mint ve openSUSE’de AppImage ile başlayın. Arayüzü açmak için bir tarayıcı yeterlidir.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.tr.html">Proxy Workbench’i indir</a></p>

## AppImage’i FUSE olmadan başlatın

1. [İndirme sayfasından](https://proxyworkbench.com/download.tr.html) işlemcinize uygun dosyayı seçin. Kontrol etmek için `uname -m` komutunu çalıştırın. `x86_64` için x86_64, `aarch64` için ARM64 seçin.
2. Dosyayı size ait ve yazma izniniz olan bir klasöre kaydedin. Örneklerde `Workbench.AppImage` adı kullanılıyor. `sha256sum Workbench.AppImage` çıktısını indirdiğiniz dosya için yayınlanan sağlama toplamıyla karşılaştırın.
3. O klasörde bir terminal açın ve aşağıdaki komutları normal kullanıcı hesabınızla çalıştırın.

```sh
chmod u+x Workbench.AppImage
APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
```

İlk komutu yalnızca bir kez çalıştırmanız yeterlidir. İkincisi programı bu çalıştırma için dışarı çıkarır. FUSE kuruluysa dosyayı doğrudan açabilirsiniz. Verileriniz aynı klasörde `Workbench.AppImage.profile` içinde tutulur. İkisini birlikte taşırken adlarını değiştirmeyin.

Kurulum yapmayı mı tercih ediyorsunuz? [Tek komutla yükleyiciyi](connect.tr.md#one-command) deneyin. Python 3.11 veya daha yenisi ve pipx için `pipx install proxy-workbench`, ardından `proxy-workbench` komutunu çalıştırın.

## Bağlanın ve ayarları geri yükleyin

1. **GNOME** üzerinde uygulamayı her zamanki gibi başlatın. GNOME ayarlarını değiştirme izni olan normal bir hesap kullanın. AppImage, `gsettings` ve `gdbus` komutlarına ihtiyaç duyar.
2. **KDE Plasma** üzerinde sistem proxy’si kapalı başlar. Açmak için uygulamadan tamamen çıkın ve aşağıdaki komutla yeniden başlatın. pipx için `PROXY_WORKBENCH_SYSTEM_PROXY=1 proxy-workbench` kullanın.

   ```sh
   PROXY_WORKBENCH_SYSTEM_PROXY=1 APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
   ```

3. **İnternet** bölümünü açın ve **Bağlan** düğmesine basın. Uyarıyı okuyun. Yalnızca kendi sunucularınızı kullanmak için **Yalnızca başkalarının sunucuları olmadan** seçeneğini belirleyin. Ücretsiz sunucuların işletmecileri girdiğiniz adresleri ve şifrelenmemiş verileri görebilir. [Riskleri okuyun](is-it-safe.tr.md).
4. **Bağlantıyı kes** önceki ayarları geri yükler. KDE’de bu seçeneği kapalı bırakmak için uygulamayı bir sonraki açışınızda `PROXY_WORKBENCH_SYSTEM_PROXY=1` kısmını eklemeyin.

Sistem proxy’si yalnızca masaüstünün HTTP ve HTTPS ayarlarına uyan uygulamaları etkiler. Site istisnaları yerinde kalır. Diğer uygulamalar ve DNS istekleri doğrudan gitmeye devam edebilir. KDE için proxy veya yönetici politikası tanımlanmamış standart `~/.config` klasörü gerekir. Hâlâ eski adresi kullanan bir uygulama varsa yeniden başlatın.

Uygulama çökerse ayrı bir işlem ayarlarınızı geri yüklemeye çalışır. Bir uyarı kalırsa aynı kopyayı aynı hesapla açın. **Geçit** üzerinden yapılan bir bağlantıda görünüyorsa **Kurtarmayı kontrol et**, ardından **Önceki ayarları geri yükle** seçeneğine tıklayın. Uygulama elle yaptığınız değişiklikleri korur. Bunları masaüstü ağ ayarlarından kontrol edin.

## Tüm bilgisayar ve uyku modu

Terminal araçları ve kendi ayarlarını kullanan uygulamalar için **İnternet → Tüm yöntemler ve ayarlar → [Tüm bilgisayar](whole-computer.tr.md)** yolunu açın ve sistem onayını verin. `pkexec` ve bir polkit onay penceresi gerekir. Masaüstü uygulamasını normal kullanıcı hesabınızla çalıştırın. Başka bir VPN açıksa geçiş yapmadan önce durumunu kontrol edin.

Bilgisayar uykudan uyandığında veya Wi-Fi değiştirdiğinizde bağlantıyı kontrol edin. Kesintiler sırasında korunmak için **Bağlantı koparsa internete çıkma** seçeneğini önceden açın. Ekranı olmayan bir sunucuda [beş dakikalık denemeyle](linux-whole-system.tr.md) başlayın. Bir WireGuard dosyası için [Pencereli Linux WireGuard](wireguard-linux-window.tr.md) sayfasına bakın.

## Yalnızca tek bir uygulamayı VPN’den geçirin

Yönlendirme ayarlarında **Programlar → Yalnızca bu programlar VPN üzerinden** seçeneğini belirleyin, program dosyasını ekleyin ve **Tüm bilgisayar** seçeneğini açın. Terminalde `--device --only-app /path/to/program` parametresini verin. Diğer uygulamalar ve DNS istekleri doğrudan gider. [Uygulama seçimi hakkında okuyun](whole-computer.tr.md#yalnızca-bazı-programlar).

## Wayland’da sistem tepsisi simgesi

Simge istiyorsanız `pipx install --system-site-packages 'proxy-workbench[tray]'` komutuyla kurulum yapın. Bu, uygulamanın sistem Python kütüphanelerini kullanmasını sağlar. GTK 3, PyGObject, AppIndicator ve StatusNotifier destekli bir panel gerekir. **Nasıl çalışır** bölümünde **Sistem tepsisi simgesini göster** seçeneğini işaretleyip **Uygula** düğmesine basın. Panel yoksa arayüzü aynı dosya veya komutla yeniden açın.

## Güncelleme veya kaldırma

- Güncellemeden önce bağlantıyı kesin ve uygulamadan çıkın. AppImage dosyasını ve `.profile` klasörünü birlikte yedekleyin. Ayrı bir klasörde güncellemek için [her iki kopyayı da denetleyen komutları](../program/portable.md#manage-a-linux-appimage-without-a-python-installation) kullanın. Standart bir pipx kurulumu için `pipx upgrade proxy-workbench` komutunu çalıştırın.
- Kaldırmadan önce [bilgisayar ayarlarınızı geri yükleyin](remove-the-app.tr.md). Ardından AppImage dosyasını silin veya `pipx uninstall proxy-workbench` komutunu çalıştırın. Tek komutla yükleyiciyi kullandıysanız `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` komutunu çalıştırın. Verilerinizi ayrı olarak saklayabilirsiniz.

## İşe yaramadıysa

- **AppImage açılmıyor.** Hem uygulama klasöründe hem de geçici klasörde boş alan ve dosya çalıştırma izni olup olmadığını kontrol edin. Çevrimdışı kontrol için `APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage doctor --json --api-port 0 --gateway-port 0` komutunu çalıştırın.
- **Yalnızca site adları açılmıyor.** DNS’i hangi hizmetin yönettiğini kontrol edin. systemd-resolved için `resolvectl status` veya NetworkManager için `nmcli device show` kullanın. Bu komutlar yalnızca durumu gösterir. Tam çıktıyı gizli tutun.
- **Ücretsiz sunucular sık sık kopuyor.** Düzenli kullanım için [kendi sunucunuzu](own-server.tr.md) bağlayabilirsiniz.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
