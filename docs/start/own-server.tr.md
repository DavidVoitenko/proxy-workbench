---
layout: guide
lang: tr
title: "Kendi sunucunuzu kurun"
description: "Yurt dışında küçük bir sunucu kiralayın, uygulama onu size özel bir çıkış yoluna dönüştürsün."
entrance: open
order: 8
---

# Kendi sunucunuzu kurun

[English](own-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3'ten yeni bir sürüm gerekiyor.** Sürüm numarası, uygulama sayfasının en altında yazar. [Sürümler listesinde](https://github.com/DavidVoitenko/proxy-workbench/releases) daha yenisi yoksa bu düğmeler uygulamaya henüz gelmemiş demektir.
<!-- {% endcomment %} -->

Başka bir ülkede küçük bir sunucu kiralarsınız, uygulama da onu ayarlar. Bu sunucuyu sizden başka kimse kullanmaz.

> **Bu, diğer kılavuzlardan daha zordur.** İki komut yazacak ve sunucu kiraya veren bir şirkete para ödeyeceksiniz. Hiç terminal açmadınız mı? Daha önce açmış birinden yanınıza oturmasını isteyin.

**Size gereken düğme: Sunucuyu ayarla**

## Ne yapmalısınız

1. Mac'te Terminal'i, Windows'ta PowerShell'i açın. `ssh-keygen -t ed25519` yazın ve soru sormayı bırakana kadar Enter'a basın. Böylece parola yerine geçen bir anahtar dosyası oluşur. Dosyanın üzerine yazılıp yazılmayacağını sorarsa `n` yazın: zaten bir anahtarınız var.
2. `cat ~/.ssh/id_ed25519.pub` yazın. `ssh-ed25519` ile başlayan tek bir satır görürsünüz. Onu kopyalayın.
3. Yurt dışında, **Debian** veya **Ubuntu** yüklü en küçük sunucuyu sipariş edin. Önce aylık fiyata bakın ve şirketin kartınızı kabul edip etmediğini öğrenin. Yıllık değil, aylık ödeyin. Siparişte SSH anahtarı istenen yere kopyaladığınız satırı yapıştırın.
4. Proxy Workbench'te **Açık internet** bölümünü, ardından en alttaki **Daha fazla** ve **Kendi sunucunuz** başlıklarını seçin.
5. Yeni sunucunun adresini **Sunucu adresi** alanına yapıştırın. **Bu bilgisayardaki SSH anahtar dosyası** alanına `~/.ssh/id_ed25519` yazın.
6. **Örtü sitesi** alanına, bulunduğunuz yerde açılan büyük bir yabancı site yazın. Dışarıdan bakanlar sunucunuz yerine onu görür.
7. **Neyin değişeceğini gör** düğmesine tıklayın. Değişikliklerin listesini ve sunucunun parmak izini görürsünüz.
8. Parmak izini, sunucuyu kiraladığınız sitedekiyle karşılaştırın. Farklı mı? Burada durun.
9. **Sunucuyu ayarla** düğmesine tıklayın ve **Hazır** yazısını bekleyin.
10. Üstteki **Bağlan** düğmesine tıklayın.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Sunucudaki değişikliklerin listesi ve sunucunun parmak izi -->

- `id_ed25519` dosyası sunucunuzu açar. Onu asla kimseye göndermeyin.
- Sunucuyu kiraya veren şirket, parayı kimin ödediğini bilir.
- Adres ileride engellenebilir, bunun olmayacağına kimse söz veremez.

## İşe yaramadıysa

- **“Sunucuyla çalışılamadı.”** Adresi kontrol edin. Bazı şirketler `root` yerine başka bir ad kullanır, örneğin `ubuntu`: onu **Kullanıcı** alanına yazın.
- **Size yalnızca bir parola verildi.** Sunucuyu kiraladığınız sitede sunucunun konsolunu açıp giriş yapın. `LINE` yerine 2. adımdaki satırınızı koyup şu komutu çalıştırın: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Sunucuyu kiraladığınız sitede parmak izi görünmüyor.** Aynı konsolda `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` komutunu çalıştırın.
- **“Bu örtü sitesi uygun değil.”** Başka bir büyük site yazın.
- **Çalışıyordu, sonra durdu.** **Sunucuyu denetle** düğmesine tıklayın. Sunucu çalışıyorsa adresi engellenmiş olabilir: şirketten başka bir adres isteyin.
- **Artık gerekmiyor.** **Sunucudan kaldır** düğmesine tıklayın. Sonra sunucuyu kiraladığınız siteden silin, yoksa para ödemeye devam edersiniz.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
