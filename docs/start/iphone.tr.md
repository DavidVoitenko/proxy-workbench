---
layout: guide
lang: tr
title: "iPhone’unuz: size uyan tek yol"
description: "En fazla üç kısa soruyu yanıtlayın ve iPhone ya da iPad’de engelli siteleri açmak için tüm adımlarıyla tek ve net bir yol alın."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# iPhone’unuz: size uyan tek yol

[English](iphone.md)

App Store’da kendi uygulamamız yok. Ücretsiz sing-box uygulamasına profilimizi ekleyin veya yerleşik VPN’i kullanın. Başkalarının sunucularından sorumlu değiliz.

[sing-box · Ek ayarlı profil](iphone-auto-switch.tr.md) · [Uygulama ve App Store olmadan](iphone-built-in-vpn.tr.md) · [Proxy Workbench’i Ana Ekran’a ekle](iphone-home-screen.tr.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>Ücretsiz sunucular hakkında:</strong> bunları yabancılar işletir ve hangi siteleri açtığınızı görürler. Ücretsiz sunucular üzerinden bankanızı açmayın ve parola girmeyin.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Soru {done} / {total}" data-done-label="Yolunuz hazır" data-next-tpl="Deneyin: {way}" data-announce-tpl="Önerilen yol: {way}" data-reset-announce="Yanıtlar temizlendi. İlk sorudan başlayın." markdown="1">
<section class="iphone-picker plate" aria-label="iPhone’unuz için bir yol seçin" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Soru 1 / 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Baştan başla</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Yanınızda bir bilgisayar var mı?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Evet</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Hayır</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Kendi anahtarınız veya sunucunuz var mı?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Evet</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Hayır</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Bunun ne olduğunu bilmiyorum</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Neyi açmak istiyorsunuz?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Tarayıcıdaki siteler</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Tüm uygulamalar</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Sonraki adımı görmek için yukarıdaki bir yanıta dokunun.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Listemizle Hiddify" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizin için en uygun yol</span></p>

## Tek dokunuşla listemiz ve Hiddify

Bu yöntem iPhone veya iPad’inizdeki tüm uygulamalarda çalışır ve bilgisayar gerekmez. App Store’dan ücretsiz bir uygulama yükleyip açık sunucu listemizi (3 saatte bir denetlenir) eklersiniz.

1. [App Store](https://apps.apple.com/app/id6596777532)’dan **Hiddify Proxy & VPN** uygulamasını yükleyin (geliştirici: Holistic Resilience). Ücretsizdir ve iOS veya iPadOS 15.5 ya da daha yeni bir sürüm gerekir.
2. Hiddify’ı açın. İlk açılışta **Bölge** (Region) altında şu an bulunduğunuz ülkeyi, listede yoksa **Diğer** (Other) seçeneğini seçin ve **Başlat** (Start) düğmesine dokunun.
3. iPhone’da tam sunucu listemizi eklemek için aşağıdaki tek dokunuş düğmesine dokunun (veya [sunucular sayfasını](https://proxyworkbench.com/servers.tr.html) açıp kendi ülkeniz dışındaki herhangi bir ülke satırında **Hiddify** bağlantısına dokunun). Hiddify’ın açılmasına izin verin.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Listemizi Hiddify’a ekleyin</a></p>

4. Hiddify **Profil ekle?** (Add profile?) diye sorar. **Tamam** (OK) düğmesine dokunun ve liste eklenene kadar bekleyin.
5. Büyük yuvarlak **Bağlanmak için dokunun** (Tap to connect) düğmesine dokunun. Hiddify en hızlı sunucuyu kendi seçer.
6. iPhone bir VPN yapılandırması sorar: **İzin Ver** düğmesine dokunun, ardından iPhone parolanızı girin. Bunu yalnızca bir kez yaparsınız.
7. **Bağlı** (Connected) yazısını bekleyin ve ihtiyacınız olan siteyi veya uygulamayı açın.

Bir site hâlâ açılmıyorsa Hiddify kendi ülkenizdeki bir sunucuyu seçmiş olabilir: büyük düğmenin altındaki sunucu kartına dokunun ve başka bir ülkedeki sunucuyu seçin.

Tek dokunuş bağlantısı hiçbir şey yapmıyorsa [sunucular sayfasını](https://proxyworkbench.com/servers.tr.html) açın, **Bağlantıyı kopyalayın** düğmesine dokunun (veya yanındaki **ayna** bağlantısına basılı tutup kopyalayın), sonra Hiddify’da sağ üstteki **+** işaretine ve **Pano** (Clipboard) seçeneğine dokunun. Daha sonra güncel liste almak için profil kartındaki çift oklu düğmeye dokunun. Hiddify’ı başkaları geliştirir ve bu proje onu denetlemez.

<div class="caution" role="note"><p>Bu ücretsiz sunucuları yabancılar işletir ve hangi siteleri açtığınızı görürler. Bunlar üzerinden parola girmeyin ve bankanızı açmayın.</p></div>

Daha fazla ayrıntı: [iPhone’da bilgisayarsız ücretsiz VPN](iphone-without-computer.tr.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">İşe yaramıyor mu?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Sonraki yolu dene</button>
    <button type="button" class="station iphone-prev" hidden>Önceki yol</button>
    <a class="iphone-alt-link" href="it-does-not-work.tr.html" hidden>Yardım rehberini aç</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizin için en uygun yol</span></p>

## Karing (Hiddify çalışmadığında ikinci uygulama)

Hiddify App Store’unuzda yoksa, bağlanmayı reddediyorsa veya aşağıdaki iPhone Kestirmeler otomasyonunu istiyorsanız **Karing** kullanın. Karing ücretsizdir (geliştirici: Supernova Nebula LLC, iOS veya iPadOS 15.0 ya da daha yenisi).

1. App Store’dan [Karing](https://apps.apple.com/app/id6472431552)’i yükleyin.
2. iPhone’da [sunucular sayfasını](https://proxyworkbench.com/servers.tr.html) açın ve istediğiniz ülke satırında **Bağlantıyı kopyalayın** düğmesine dokunun (kendi ülkenizden kaçının). GitHub açılmıyorsa yanındaki **ayna** bağlantısına parmağınızı basılı tutup kopyalayın.
3. Karing’i açın ve **Kabul Et ve Devam Et** (Accept & Continue) düğmesine dokunun. Dilinizi seçin ve sağ üstteki **Sonraki** (Next) düğmesine dokunun. **Ülke veya Bölge** (Country Or Region) altında şu an bulunduğunuz yeri seçin. Başka bir şey değiştirmeden **Sonraki**, son ekranda ise **Bitti** (Done) düğmesine dokunun. Liste ekleme menüsü kendiliğinden açılır.
4. **Panodan İçe Aktar** (Import From Clipboard) seçeneğine dokunun ve iPhone sorarsa yapıştırmaya izin verin.
5. **Profil Bağlantısı Ekle** (Add Profile Link) ekranında adres zaten doludur. **Açıklama** (Remark) boşsa herhangi bir ad yazın. Sağ üstteki onay işaretine dokunun, **Başarıyla eklendi** (Added successfully) yazısını bekleyin ve **Tamam** (Ok) düğmesine dokunun.
6. Ana ekrana dönmek için sol üstteki oka, ardından alttaki kırmızı kalkanlı yuvarlak düğmeye dokunun. iPhone VPN yapılandırması sorduğunda **İzin Ver** düğmesine dokunun ve parolanızı girin.
7. Kalkan yeşile döndüğünde ihtiyacınız olan siteyi veya uygulamayı açın.

VPN’i kapatmak için aynı kalkana dokunun. Karing listeyi 12 saatte bir kendi günceller. Elle yenilemek için **Profillerim** (My Profiles) bölümünü açın ve oklu bulut simgesine dokunun. Ücretli benzer bir uygulama kurmamak için App Store’daki geliştirici adını (Supernova Nebula LLC) denetleyin.

<div class="caution" role="note"><p>Bu ücretsiz sunucuları yabancılar işletir ve hangi siteleri açtığınızı görürler. Bunlar üzerinden parola girmeyin ve bankanızı açmayın.</p></div>

Daha fazla ayrıntı: [iPhone’da bilgisayarsız ücretsiz VPN](iphone-without-computer.tr.md#hiddify-app-storeunuzda-yoksa).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">İşe yaramıyor mu?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Sonraki yolu dene</button>
    <button type="button" class="station iphone-prev" hidden>Önceki yol</button>
    <a class="iphone-alt-link" href="it-does-not-work.tr.html" hidden>Yardım rehberini aç</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="kendi anahtarınız" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizin için en uygun yol</span></p>

## Kendi anahtarınız veya sunucunuz

Zaten bir sunucu bağlantınız (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) veya `https://` aboneliğiniz varsa doğrudan iPhone’a ekleyin. Bilgisayarsız çalışır ve evden çıktığınızda da çalışmaya devam eder.

1. İlk harfinden son harfine kadar tüm satırı kopyalayın.
2. [App Store](https://apps.apple.com/app/id6596777532)’dan **Hiddify Proxy & VPN** uygulamasını yükleyin (geliştirici: Holistic Resilience). App Store’unuzda yoksa [Karing](https://apps.apple.com/app/id6472431552)’i yükleyin (geliştirici: Supernova Nebula LLC).
3. Hiddify’da sağ üstteki **+** işaretine ve **Pano** (Clipboard) seçeneğine dokunun (sorarsa yapıştırmaya izin verin). Karing’de **Profillerim** (My Profiles) bölümünü (veya ekleme menüsünü) açın, **Panodan İçe Aktar** (Import From Clipboard) seçeneğine dokunun, boşsa **Açıklama** (Remark) alanına bir ad yazın ve sağ üstteki onay işaretine dokunun.
4. Büyük bağlan düğmesine (Karing’de yuvarlak kalkana) dokunun. iPhone VPN yapılandırması sorduğunda **İzin Ver** düğmesine dokunun ve parolanızı girin.
5. İhtiyacınız olan siteyi veya uygulamayı açın.

**Kullanıcı adı ve parolalı ücretli bir proxy’niz mi var veya QR kodunu bilgisayarın hazırlamasını mı istiyorsunuz?** Bilgisayarda Proxy Workbench’i açın, **İnternet** bölümünü seçin, **Kendi proxy’m var** seçeneğine basın, satırı yapıştırın ve **Denetleyin ve bağlanın** düğmesine basın. Ardından **Tüm yöntemler ve ayarlar**, **Telefon, TV, oyun konsolu veya yönlendirici bağlayın**, **iPhone ve Apple TV** ve **Kendi sunucumla** seçeneklerine basın. Kodu iPhone kamerasıyla tarayın ve sayfayı izleyin.

Bağlantınızı gizli tutun: elinde olan herkes sunucunuzu kullanabilir. Barındırma şirketi veya proxy satıcısı trafiğin nereye gittiğini görür. Rehberler: [Kendi sunucunuzu bağlayın](i-have-a-key.tr.md) · [Kendi proxy’mle bağlanın](own-proxy.tr.md) · [Kendi sunucunuzu kurun](own-server.tr.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">İşe yaramıyor mu?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Sonraki yolu dene</button>
    <button type="button" class="station iphone-prev" hidden>Önceki yol</button>
    <a class="iphone-alt-link" href="it-does-not-work.tr.html" hidden>Yardım rehberini aç</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="aynı Wi-Fi’deki bilgisayar" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizin için en uygun yol</span></p>

## Aynı Wi-Fi’deki bilgisayar üzerinden (tek QR kod)

iPhone’da hiçbir uygulama gerekmez. Bilgisayarınız açık kalır ve ev Wi-Fi ağınız üzerinden VPN bağlantısını Safari ve çoğu uygulamayla paylaşır. Henüz Proxy Workbench yok mu? [Bilgisayarınız için indirin](https://proxyworkbench.com/download.tr.html).

1. Bilgisayarda Proxy Workbench’i açın, **İnternet** bölümünü seçin, **Bağlan** düğmesine basın ve **Bağlandınız** yazısını bekleyin.
2. **Tüm yöntemler ve ayarlar**, ardından **Telefon, TV, oyun konsolu veya yönlendirici bağlayın**, **iPhone ve Apple TV** ve **Uygulamasız, bu Wi-Fi üzerinden** seçeneklerine basın. Bir QR kod görürsünüz.
3. iPhone kamerasını koda tutun ve sayfayı açın. O sayfada **Adresi kopyala** düğmesine dokunun.
4. iPhone’da **Ayarlar → Wi-Fi** bölümünü açın ve ağınızın yanındaki “i” işaretine dokunun.
5. En alttaki **Proxy’yi Yapılandır** seçeneğini açın, **Otomatik** seçin, adresi **URL** alanına yapıştırın ve **Kaydet** düğmesine dokunun.
6. Telefon sayfasına dönün ve **Denetle** düğmesine dokunun.

**Bilmekte fayda var:** aramalar, oyunlar, e-posta ve bazı mesajlaşma uygulamaları bilgisayarı atlar (Telegram’ın aynı sayfada kendi düğmesi vardır). Aynı anda en fazla 8 cihaz bağlanabilir. Bilgisayar kapanırsa veya yaklaşık bir buçuk dakika bağlantısını kaybederse iPhone sessizce doğrudan internete döner. **İşiniz bitince Proxy’yi Yapılandır ayarını yeniden Kapalı yapın**; yoksa bilgisayar kapalıyken siteler takılır.

<div class="caution" role="note"><p>Bilgisayar ücretsiz sunucu kullanıyorsa bunları yabancılar işletir ve hangi siteleri açtığınızı görürler. Bunlar üzerinden parola girmeyin ve bankanızı açmayın.</p></div>

Daha fazla ayrıntı: [iPhone’u bağlayın: üç yol](phone-iphone.tr.md#2-uygulamasız-bu-wi-fide).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">İşe yaramıyor mu?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Sonraki yolu dene</button>
    <button type="button" class="station iphone-prev" hidden>Önceki yol</button>
    <a class="iphone-alt-link" href="it-does-not-work.tr.html" hidden>Yardım rehberini aç</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="ev ağ geçidi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizin için en uygun yol</span></p>

## Ev ağ geçidi (tüm uygulamalar, iPhone’da uygulama yok)

Bu yöntem evde açık kalan ve yönlendiriciye Ethernet kablosuyla bağlı bir Linux bilgisayar içindir (Docker kurulu bir NAS, Raspberry Pi veya mini bilgisayar; [gereksinimlere](home-gateway.tr.md#bana-uyar-mı) bakın). Linux bilgisayarda Wi-Fi çalışmaz. Windows ve Mac üzerindeki Docker ise kapsayıcıya ev ağınızda kendi adresini veremez. iPhone’a hiçbir şey kurulmaz ve ev Wi-Fi ağındayken her uygulamanın IPv4 trafiği ağ geçidinden geçer (trafiğin dışarı kaçmaması için yönlendiricinizde IPv6’yı kapatın).

1. [compose.gateway.yml](../../compose.gateway.yml) dosyasını Linux makinenizdeki bir klasöre indirin.
2. Yanına `ip route` değerlerini kullanarak bir `.env` dosyası oluşturun (değerleri tek tırnak içine yazın):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Kendi anahtarınız veya aboneliğiniz var mı? `PW_VPN_KEY='...'` satırına yazın ve `PW_VPN_STRANGERS` satırını silin.
3. Kapsayıcıyı başlatın: `docker compose -f compose.gateway.yml up -d`.
4. `docker compose -f compose.gateway.yml ps` çıktısı `healthy` gösterene kadar bekleyin.
5. iPhone’unuz için tam sayıları yazdırın:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Yönlendiriciniz IPv6 dağıtıyorsa önce yönlendirici ayarlarından IPv6’yı kapatın; yoksa trafiğin bir kısmı VPN’in dışına çıkar.

6. iPhone’da **Ayarlar → Wi-Fi** bölümünü açın ve ev ağınızın yanındaki “i” işaretine dokunun. **IP’yi Yapılandır** bölümünü açın, **Elle** seçin, yukarıdaki çıktıdaki **IP Adresi**, **Alt Ağ Maskesi** ve **Yönlendirici** değerlerini girin ve **Kaydet** düğmesine dokunun. Ardından **DNS’yi Yapılandır** bölümünü açın, **Elle** seçin, eski DNS kayıtlarını silin, çıktıdaki **DNS** adresini ekleyin ve **Kaydet** düğmesine dokunun.

Evden çıktığınızda veya normal interneti geri istediğinizde **IP’yi Yapılandır** ve **DNS’yi Yapılandır** ayarlarını yeniden **Otomatik** konumuna alın. Hiçbir VPN sunucusu yanıt vermezse IPv4 trafiği doğrudan çıkmak yerine durur (yönlendiricide IPv6 kapalıysa hiçbir şey doğrudan çıkmaz).

<div class="caution" role="note"><p><code>PW_VPN_STRANGERS='yes'</code> ayarında sunucuları yabancılar işletir ve hangi siteleri açtığınızı görürler (adres gizleme açık değilse listemizdeki bankalar, ödeme servisleri, satıcı hesapları ve devlet servisleri doğrudan gider). Ücretsiz sunucular üzerinden parola girmeyin ve bankanızı açmayın.</p></div>

Daha fazla ayrıntı: [Tüm ev için VPN: konsol, TV, iPhone](home-gateway.tr.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">İşe yaramıyor mu?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Sonraki yolu dene</button>
    <button type="button" class="station iphone-prev" hidden>Önceki yol</button>
    <a class="iphone-alt-link" href="it-does-not-work.tr.html" hidden>Yardım rehberini aç</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Kendiliğinden açılsın

Apple’ın **Kestirmeler** (Shortcuts) uygulamasını ve **Karing**’i kullanarak, seçtiğiniz bir uygulamayı açtığınızda iPhone’unuzun VPN’i başlatmasını sağlayabilirsiniz. iOS’un VPN yapılandırmasını kaydetmesi için önce Karing içinde en az bir kez elle bağlanın.

1. iPhone’da **Kestirmeler** uygulamasını açın ve alttaki **Otomasyon** sekmesine gidin.
2. Yeni bir otomasyon oluşturmak için **+** işaretine dokunun, ardından **Uygulama** seçin.
3. İstediğiniz uygulamayı seçin, **Açıldığında** işaretli kalsın, **Hemen Çalıştır** seçin ve **Sonraki** düğmesine dokunun.
4. **Yeni Boş Otomasyon** seçeneğine dokunun, **Karing** arayın, VPN anahtar eylemini ekleyin ve **AÇIK** anahtarını açık konuma getirin.
5. **Bitti** düğmesine dokunun. Artık o uygulamayı açtığınızda Karing’den bağlanması istenir. Uygulamadan çıkarken VPN’i kapatmak için **Kapatıldığında** seçeneği ve aynı anahtarın kapalı konumuyla ikinci bir otomasyon oluşturun.

**Her zaman bağlı kalsın (İsteğe Bağlı Bağlan):** Karing, iOS’un **İsteğe Bağlı Bağlan** (Connect On Demand) özelliğini de destekler. **Ayarlar → VPN** bölümünü açın, **Karing** yanındaki “i” işaretine dokunun ve **İsteğe Bağlı Bağlan** (veya Karing içinde **Always keep connected**) ayarını açın.

**Hiddify hakkında:** Hiddify, bir uygulama açıldığında VPN’i başlatmak için bir iOS Kestirmeler eylemi sunmaz; çünkü iOS tüneli uygulama içinden başlar (ayarlarında yalnızca kopmadan sonra yeniden bağlanmak için **Always-on VPN** bulunur). Belirli bir uygulamayı açtığınızda VPN’in başlamasını istiyorsanız **Karing** kullanın. Bazı iOS sürümlerinde Karing’in Kestirmeler anahtarı durumu güncellemeyebilir: böyle olursa Karing içinde kalkanı açın.

</section>

Daha fazla iPhone rehberi: [beş ücretsiz uygulamanın tümü](iphone-apps.tr.md) · [eski iPhone (iOS 12–14)](iphone-old.tr.md) · [Wi-Fi veya uygulama bazında otomatik başlatma](iphone-auto-vpn.tr.md) · [tek bir uygulama için VPN’i atlama](iphone-exclude-app.tr.md) · [iOS güncellemesinden sonra bozuldu](iphone-after-update.tr.md) · [şifreli DNS ve Wi-Fi proxy](iphone-dns-proxy.tr.md).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
