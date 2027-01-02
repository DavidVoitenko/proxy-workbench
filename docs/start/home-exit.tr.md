---
layout: guide
lang: tr
title: "Seyahatte ev internetini kullanın"
description: "Seyahatte ev internetini kullanın. IPv4 evden geçer. IPv6 doğrudan çıkabilir. Evde yönlendirme, NAT ve DNS ayarlarını yapın."
entrance: open
order: 34.3
---

# Seyahatte ev internetini kullanın

[English](home-exit.md)

Seyahatteyken web sitelerinin otel Wi-Fi ağı yerine ev bağlantınızı görmesini isteyebilirsiniz. [Ev ağ geçidi rehberi](home-gateway.tr.md) ev ağınızın içindeki cihazları kapsar. Bu sayfa evden ayrılıp dizüstü bilgisayarınızı veya telefonunuzu ev bilgisayarınız üzerinden yönlendirmeyi anlatır.

Buradaki her şey kapalı başlar. Yalnızca önizlemeyi inceleyip onayladığınızda açarsınız.

## Uygulama penceresinde

Burada komut, yönetici izni veya WireGuard gerekmez. Uygulama yönlendiricide tek bir bağlantı noktası açar, her cihazınıza kendi kodunu verir ve kimin bağlı olduğunu gösterir.

Açık ve uyanık kalan bir ev bilgisayarına ve yanınızda götüreceğiniz telefon veya dizüstü bilgisayara ihtiyacınız var. Yola çıkmadan önce evde başlayın.

1. **İnternet → Tüm yöntemler ve ayarlar → Deneyimli kullanıcılar için → Seyahatte kendi evinizden internete çıkın** bölümünü açın.
2. **Ev ağımı denetle** düğmesine basın. Uygulama, evinizin adresini yönlendiriciye ve `stun.cloudflare.com` sunucusuna sorar. Denetim hiçbir şey açmaz. Tüm bilgisayar için bir VPN açıksa önce onu kapatın.
3. Evinize dışarıdan ulaşılabiliyorsa cihaza bir ad verin ve **Neyin değişeceğini gör** düğmesine basın. Uygulama bağlantı noktalarını gösterir. Ardından **Aç** düğmesine basın.
4. Bir QR kodu görünür. Telefonda bunu Workbench VPN veya VLESS bilen başka bir VPN uygulamasıyla tarayın. Dizüstü bilgisayar için **Daveti kopyala** düğmesine basın ve Proxy Workbench’e kendi anahtarınız olarak ekleyin.
5. Yola çıkmadan önce deneyin: telefonda Wi-Fi’yi kapatıp mobil internet üzerinden bağlanın. Pencerede “Dışarıdan denendi” yazısı görünür.

Her yeni cihaz için **Cihaz ekle** düğmesine basın. Kendi cihazlarınız için trafik veya süre sınırı yoktur. Bir kod aynı anda en fazla iki adresten çalışır.

Liste hangi cihazların çevrimiçi olduğunu, her birinin en son ne zaman bağlandığını ve ne kadar veri aktardığını gösterir. Uygulama açtığınız siteleri göstermez ve kaydetmez. Bir telefonu kaybederseniz yanındaki **Kaldır** düğmesine basın; kodu hemen geçersiz olur. **Kapat** herkesin bağlantısını keser ve yönlendiricideki bağlantı noktasını kapatır. Kodlar bir sonraki kullanım için saklanır.

Elektrik kesintisinden endişe ediyorsanız **Uygulama başlarken kendiliğinden açılsın** kutusunu işaretleyin. Yeniden başlatmadan sonra uygulama ağı ve yönlendiriciyi bekler ve girişi yeniden açar. Uygulamanın kendisinin de bilgisayarla birlikte başlaması gerekir; bunu ayarlarından açabilirsiniz.

### Başkaları ne görür

- Web siteleri ev adresinizi görür. Cihazlarınızın yaptığı her şey evden yapılmış gibi görünür.
- Cihazlarınız ev ağının içine, yönlendiriciye veya bu bilgisayara erişemez. E-posta bağlantı noktası 25 kapalıdır.
- Trafik ev sağlayıcınızdan iki kez geçer: önce evinize, sonra siteye. Sınır, ev internetinizin yükleme hızıdır.

### Evinize ulaşılamadığında

| Denetim yanıtı | Ne anlama gelir | Ne yapmalı |
| --- | --- | --- |
| Yönlendirici bağlantı noktalarını kendisi açmıyor | Yönlendiricide UPnP ve NAT-PMP kapalı | İkisinden birini açıp yeniden denetleyin ya da bağlantı noktasını aşağıda anlatıldığı gibi elle açın |
| Birçok ev tek adresin arkasında (CGNAT) | Sağlayıcınız size ait bir IPv4 adresi vermemiş | Sağlayıcınızdan genel bir IPv4 adresi isteyin |
| Çift NAT | Yönlendiriciniz ikinci bir yönlendiricinin veya sağlayıcı modeminin arkasında | Dıştaki cihazı köprü moduna alın veya bağlantı noktasını ikisinde de açın |
| Yalnızca IPv6 olan ağlar | Evinize IPv4 üzerinden ulaşılamıyor ama IPv6 üzerinden ulaşılabiliyor | Açabilirsiniz. Birçok otel gibi IPv6 olmayan ağlar bağlanamaz |

Bir bağlantı noktasını elle açmak için yönlendirici sayfanızda “Bağlantı noktası yönlendirme” (Port forwarding) bölümünü bulun. Uygulamanın belirttiği bağlantı noktası numarasını ve bilgisayar adresini TCP ve UDP ile girin. Numara içeride ve dışarıda aynıdır. Ardından pencerede “Yönlendiricideki bağlantı noktasını kendim açtım” kutusunu işaretleyin. Aynı yönlendirici sayfasında internet adresini (WAN) penceredeki adresle karşılaştırın. Farklılarsa eviniz sağlayıcının adresinin arkasındadır ve bağlantı noktası açmak işe yaramaz.

Ağı değiştiremiyorsanız iki yol daha çalışır. [Tailscale](#yöntem-2-tailscale-çıkış-düğümü) bu tür ağlardan kendiliğinden geçer. [Kendi sunucunuz](buy-own-vpn.tr.md) ev internetinize bağlı değildir, ancak web siteleri evinizin değil sunucunun adresini görür.

### Evinizin adresi değiştiğinde

Sağlayıcınız evinize başka bir adres verebilir. O zaman eski kodlar çalışmayı bırakır ve listedeki cihaz yeni bir kod ister. Bunu seyahatte yapmak zordur; bu nedenle adresi takip eden bir ad (DDNS) önceden ayarlayın — birçok yönlendirici bunu destekler. Çıkışı açmadan önce bu adı **Varsa evinizin internet adı (DDNS)** alanına girin.

## Yöntem 1: WireGuard komutları

Seyahatte ev bilgisayarınızın bağlantısını iki yerleşik yolla kendiniz için kullanabilirsiniz:

Seyahatteki cihaz IPv4 trafiğini ev bilgisayarınız üzerinden gönderir. Önce evde yönlendirme, NAT ve DNS ayarlarını yapın. IPv6 doğrudan gitmeye devam edebilir. Normal ağınıza dönmek için tüneli kapatın.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Ev bilgisayarını uyanık tutun. `HOST` yerine erişilebilir bir WireGuard adresi yazın. CGNAT arkasındaysanız mevcut bir aktarıcı gerekebilir (`--endpoint` yerine `--relay HOST:PORT`). Önizleme, bağlantı noktası açmadan veya erişilebilirliği denemeden girdilerinizi kontrol eder. Adres verilmezse varsayılan değer yalnızca bu bilgisayar için yereldir.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

## 2. CODE → WireGuard

Aynı ev bilgisayarında ve aynı veri klasörüyle iki dakika içinde `CODE` yerine önizlemeden aldığınız onay kodunu yazın. İki komutu sırayla çalıştırın. İkinci komut girdi beklediğinde tek kullanımlık bileti yapıştırın. Varsayılan olarak 15 dakika sonra süresi dolar.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Diğer cihaza yalnızca oluşan istemci profilini özel olarak gönderin ve WireGuard’a içe aktarın. Sonraki komuttan çıkan ana bilgisayar profilini ev bilgisayarında saklayın. Orada uygulayın ve bağlanmadan önce güvenlik duvarınızla erişimi sınırlayın. Komutlar dosyaları hazırlar. WireGuard, yönlendirme ve bağlantı noktası kısıtlamaları ayrıca ayarlanmalıdır. Bu doğrudan bağlantı geçerli VPN dışında çalışır. Korumanızla çakışıyorsa kapalı tutun.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Tüneli kapatın, kimliği bulun ve `PEER_ID` yerine yazın. Erişim iptal edildikten veya süresi dolduktan sonra güncellenmiş ana bilgisayar profilini uygulayın ya da eşi WireGuard’da kaldırın. Daha önce içe aktarılmış bir kopya güncellenene kadar etkin kalır.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

## Yöntem 2: Tailscale çıkış düğümü

Kendi cihazlarınızda zaten Tailscale kullanıyorsanız yönlendiricide değişiklik yapmadan NAT geçişini sizin yerinize halleder:

1. Ev bilgisayarınıza Tailscale kurun ve kişisel hesabınızla oturum açın.
2. Ev bilgisayarındaki Tailscale ayarlarında **Advertise exit node** seçeneğini açın (Linux’ta: `tailscale set --advertise-exit-node`).
3. Tailscale yönetim konsolunda ev bilgisayarını çıkış düğümü olarak onaylayın. Linux’ta Workbench’in yönetmesini istiyorsanız kişisel ve etiketsiz bırakın.
4. Seyahat cihazınızda:
   - **Proxy Workbench yüklü Linux:** [Kişisel Tailscale çıkış düğümü kullanın](../gateway/tailnet-exit.md) rehberini izleyin veya önce `proxy-workbench tailnet-exit list`, sonra `preview`, ardından `apply --confirm` komutlarını çalıştırın. Masaüstü uygulamasında **Geçit → Tailscale üzerinden ev çıkışı** bölümünü de açabilirsiniz.
   - **Windows, macOS, Android, iPhone:** Tailscale uygulamasını açın, **Exit Node** seçin ve ev bilgisayarınızı belirleyin.
5. İşiniz bittiğinde çıkış düğümünü Tailscale’de kapatın (veya Linux’ta `proxy-workbench tailnet-exit clear --node <NODE_ID> --confirm` komutunu çalıştırın).

[Tüm ev için VPN: konsol, TV, iPhone](home-gateway.tr.md) · [Kendi sunucunuzu kurun](own-server.tr.md)

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
