---
layout: guide
lang: tr
title: "Kendi sunucunuzu kurun"
description: "Küçük bir sunucu kiralayın; uygulama onu yalnızca sizin kullandığınız bir VPN'e dönüştürsün."
entrance: expert
order: 31
---

# Kendi sunucunuzu kurun

[English](own-server.md)

Deneyimli kullanıcılar içindir. Başka bir ülkede küçük bir sunucu kiralarsınız, uygulama da onu ayarlar. Başkası kullanmaz; hız yalnızca size aittir.

> **Bu işlem diğer kılavuzlardan daha zordur.** İki komut yazmanız ve sunucu kiralayan bir şirkete, yani bir barındırma şirketine ödeme yapmanız gerekir. Daha önce terminal açmadınız mı? Yanınızda oturup yardım edebilecek birinden destek alın.

**İhtiyacınız olan düğme: Sunucuyu ayarla**

## Önce sunucuyu kiralayın

1. Mac'te Terminal'i, Windows'ta PowerShell'i açın. `ssh-keygen -t ed25519` yazın ve sorular bitene kadar Enter'a basın. Bu, parola yerine sunucunuzu açan bir dosya oluşturur. Üzerine yazılsın mı diye sorarsa `n` yazın; zaten bir anahtarınız var.
2. `cat ~/.ssh/id_ed25519.pub` yazın. `ssh-ed25519` ile başlayan tek satırı kopyalayın.
3. Yurt dışında **Debian** veya **Ubuntu** kurulu en küçük sunucuyu kiralayın. Önce aylık ücrete bakın; yıllık değil, aylık ödeme yapın. Kopyaladığınız satırı sipariş sırasında SSH anahtarı sorulan yere yapıştırın.

## Sonra uygulamanın sunucuyu ayarlamasına izin verin

1. Proxy Workbench'i açıp soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm yöntemler ve ayarlar** düğmesine, ardından **Deneyimli kullanıcılar için** ve **Kendi sunucunuzu kurun** seçeneklerine basın.
3. Yeni sunucunun adresini **Sunucu adresi** alanına yapıştırın. **Bu bilgisayardaki SSH anahtar dosyası** alanına `~/.ssh/id_ed25519` yazın.
4. **Örtü sitesi** alanına bulunduğunuz yerde açılan büyük bir yabancı sitenin adresini yazın. Dışarıdan bakanlar sunucunuz yerine o siteyi görür.
5. **Neyin değişeceğini gör** düğmesine basın. Parmak izini barındırma sitesindekiyle karşılaştırın. Farklıysa durun.
6. **Sunucuyu ayarla** düğmesine basıp **Tamamlandı** yazmasını bekleyin.
7. **Bağlan** düğmesine basın.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Sunucuda yapılacak değişikliklerin listesi ve parmak izi -->

**Bilmeniz gereken bir şey var.** Barındırma şirketi ödemeyi kimin yaptığını bilir; adresiniz ileride engellenebilir. `id_ed25519` dosyası sunucunuzu açar. Bu dosyayı kimseye göndermeyin.

## Bir sunucuda üç bağlantı yöntemi

Bilgisayarınız ve Android telefonunuz için yedek bağlantı yöntemleri istiyorsanız yukarıdaki düğme yerine bu kurulumu seçin. Tek bir adres, ML-KEM-768 ve X25519 anahtar değişimli VLESS Reality, Salamander gizlemeli Hysteria 2 ve AmneziaWG sunar. Adresin tamamı engellenirse yöntem değiştirmek işe yaramaz.

Bilgisayarınızda Proxy Workbench kaynak klasörünü açın. `requirements.txt` içindeki paketlerle birlikte Python 3.11 veya daha yeni bir sürüm, OpenSSH ve `native/android-vpn/engine/go.mod` dosyasındaki Go sürümü gerekir. Go yalnızca kurulum sırasında gereklidir. Sunucuda Debian veya Ubuntu, x86-64 veya ARM64 işlemci, Python 3, systemd ve nftables ya da iptables bulunmalıdır.

4.6 penceresinde **Kendi sunucunuzu kurun** bölümünü açın. **Kurulum yöntemi** altında **Kendi sunucunuza üç farklı bağlantı yöntemi** seçeneğini belirleyin. Go veya kaynak dosyalar yoksa **Standart kurulumu seç** seçeneğine basın.

1. Alanları yukarıdaki gibi doldurun. **Neyin değişeceğini gör** düğmesine basın. VPN kapalıyken uygulama örtü sitesini doğrudan denetler ve boş bıraktıysanız sunucu anahtarını ister.
2. Bağlantı noktalarını, programları ve SSH parmak izini gözden geçirin. Parmak izi barındırma panelinizdekiyle eşleşiyorsa değişiklikleri onaylayın ve **Üç bağlantı yöntemini yapılandır** düğmesine basın. Uygulama oturum açmadan önce onayınızı bekler.
3. Bilgisayar için **Üç anahtarı kopyala** düğmesine basıp satırı anahtar alanına yapıştırın. Telefonda ise QR kodunu tarayın. **Anahtarları gizle** düğmesine basın. İki takım da ekranda gösterilen klasörde kalır.

### Terminal üzerinden

`SERVER` yerine sunucu adresini, `COVER` yerine `https://` olmadan bir örtü sitesi adını yazıp bu komutu bilgisayarınızda çalıştırın.

```sh
python3 -m proxy_workbench.unblock.servers.strong install SERVER --cover COVER
```

1. SSH parmak izini barındırma panelindekiyle karşılaştırın. Eşleşiyorsa `yes` yazın. Varsayılan değerler `root`, bağlantı noktası 22 ve `~/.ssh/id_ed25519` dosyasıdır. Bunları değiştirmek için her komuta kendi değerlerinizle `--user ubuntu`, `--ssh-port 2222` veya `--identity PATH` ekleyin. Kullanıcının parola sormadan yönetici yetkisine sahip olması gerekir.
2. Değişiklikleri gözden geçirin. Varsayılan bağlantı noktaları TCP ve UDP için 443, UDP için 51820'dir. Başka bağlantı noktaları seçmek için `--port` ve `--awg-port` kullanın. Program sunucu güvenlik duvarını ayarlar. Barındırma sağlayıcınızın ayrı bir güvenlik duvarı varsa aynı bağlantı noktalarını orada da açın. Kurmak için `yes` yazın. Bilgisayar eksik Go modüllerini indirir, sunucu ise Mihomo'yu GitHub'dan alır. İki hizmet de `pwb-strong` adlı ayrı bir hesap altında çalışır.
3. Gösterilen klasörü açın. `computer.txt` dosyasındaki satırın tamamını **İnternet** altındaki anahtar alanına yapıştırın. Otomatik geçiş için **Sırayla ilk çalışan** seçeneğini belirleyin. Android'de Workbench VPN içindeki QR tarayıcıyı açıp bilgisayar ekranınızdaki `phone.svg` kodunu tarayın. Üç kayıt bulunduğunu denetleyin ve otomatik seçimi açık bırakın. Listenizde zaten başka sunucular varsa uygulama onları da seçebilir.
4. Her cihaz kendi takımını alır. `.txt` ve `.svg` dosyaları aynı erişimi sağlar. Bunları parola gibi koruyun ve paylaşılan klasörlerden uzak tutun.

### Bağlantı noktalarını, örtü sitesini ve anahtarları değiştirme

İki yeni boş bağlantı noktası seçin ve `NEW-COVER` yerine başka bir site adı yazın.

```sh
python3 -m proxy_workbench.unblock.servers.strong rotate SERVER --cover NEW-COVER --port 8443 --awg-port 51821
```

Önceki girişler açık kalır. Yeni takımları iki cihaza da ekleyin ve yeni girişleri tek tek deneyin. Eski anahtarlar siz kapatana kadar geçerli kalır. Ardından şu iki komuttan birini çalıştırın:

- Eski girişleri kapatıp yenilerini tutmak için `python3 -m proxy_workbench.unblock.servers.strong finish SERVER` komutunu çalıştırın.
- Yalnızca önceki girişleri tutmak için `python3 -m proxy_workbench.unblock.servers.strong rollback SERVER` komutunu çalıştırın.

### Güncellemeler ve kaldırma

Otomatik güncellemeler kapalıdır. Yeni bir Mihomo sürümü için projenin GitHub'daki listesini her gün denetlemek üzere `python3 -m proxy_workbench.unblock.servers.strong updates-on SERVER` komutunu çalıştırın. Sunucu arşivin ve programın SHA-256 sağlama toplamlarını doğrular ve yapılandırmayı denetler. Yeniden başlatma Reality ve Hysteria 2 bağlantılarını kesebilir. Yeni çekirdek bağlantı noktalarını açamazsa önceki sürüm geri yüklenir. Temiz bir kurulum AmneziaWG'yi ayrıca yeniden derler. Güncellemeleri kapatmak için `python3 -m proxy_workbench.unblock.servers.strong updates-off SERVER` komutunu çalıştırın.

Bu kurulumun hizmetlerini, zamanlayıcısını, dosyalarını, güvenlik duvarı kurallarını ve hesabını sunucudan kaldırmak için `python3 -m proxy_workbench.unblock.servers.strong remove SERVER` komutunu çalıştırın. Cihazlarınızdaki eski kayıtları ve dosyaları silin, barındırma panelinde açtığınız bağlantı noktalarını da kapatın. Kiralamayı iptal edene kadar barındırma ücretleri devam eder.

<a id="işe-yaramadıysa"></a>

## İşe yaramadıysa

- **“Sunucuyla çalışılamadı.”** Adresi denetleyin. Bazı şirketlerde `root` yerine başka bir kullanıcı adı kullanılır; örneğin **Kullanıcı** alanına `ubuntu` yazın.
- **Yalnızca parola aldınız.** Barındırma sitesinde sunucunun konsolunu açıp oturum açın. `LINE` yerine kendi satırınızı koyarak şu komutu çalıştırın: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Barındırma sitesinde parmak izi görünmüyor.** Aynı konsolda `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` komutunu çalıştırın.
- **“Bu paravan site uygun değil.”** Başka, büyük bir site yazın.
- **Çalışıyordu, sonra durdu.** **Sunucuyu denetle** düğmesine basın. Çalışıyorsa adres engellenmiş olabilir; barındırma şirketinden başka adres isteyin.
- **Artık ihtiyacınız yok.** **Sunucudan kaldır** düğmesine basın. Ödemeye devam etmemek için barındırma sitesindeki sunucuyu da silin.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
