# Kişisel çıkışları elle seçme

*Türkçe · [İngilizce orijinal](vpn-personal.md). Metinler farklıysa İngilizce sürüm geçerlidir.*

`vpn_personal.PersonalPool`, açık olan bir [kişisel çalışma alanını](personal.md) [özel çıkış modeline](vpn-foundation.md) bağlar. Yalnızca kaydedilmiş kişisel kontrollerle çalışır. Herkese açık sonuçları içe aktarmaz, hiçbir uç noktayı yoklamaz, işlem başlatmaz ve sistem ayarlarını değiştirmez.

## İçe aktarmadan özel yapılandırmaya

1. **Kaynaklar → Proxy’lerimi ekle** bölümünü açın. Dört alanlı `ip:port:user:pass` satırlarını, proxy URL’lerini, sağlayıcıdan gelen etiketli bir mesajı veya desteklenen bir JSON belgesini yapıştırın. Tablo başlıkları ile Proxy-Cheap ve Proxy-Seller biçimleri için [kişisel içe aktarma aracına](personal-import.md) bakın. Dört alanlı satırlarda varsayılan protokol HTTP’dir. URL’de, paroladaki `@` karakterini `%40` olarak kodlayın. JSON alanında veya etiketli mesajda `%40` üç karakter olarak kalır.
2. Sayıları ve reddedilen satırları inceleyin. Depolama yerini seçin ve içe aktarmayı onaylayın. Aynı ana bilgisayar ve porttaki iki kullanıcı adı ayrı hesaplardır. Bunları erişim kimliğine ve revizyona göre seçin. **Proxy’lerim** listesi adresleri gösterir. VPN seçicisi ve biçim raporu ana bilgisayarları, kullanıcı adlarını ve parolaları göstermez.
3. **Proxy’lerim** bölümünde, seçilen hesapları kullanma izniniz olan bir hedefe karşı kontrol edin. Bu adım ağ istekleri gönderir. İçe aktarma tek başına VPN havuzuna erişim vermez.
4. [VPN önizlemesinde](vpn-preview.ru.md) uygun hesapları seçin ve size ait olduklarını onaylayın. Yapılandırmayı sabitlenmiş çekirdek sürümüyle kontrol edin veya [cihaza dışa aktarma uyumluluğunu](vpn-devices.md) inceleyin. Yapılandırma ve özel sağlayıcı dosyası kimlik bilgilerini içerir. Cihaz için dışa aktarılan dosyalarda kimlik bilgileri varsayılan olarak yer almaz; eklenmeleri ayrı bir onay gerektirir. Parola içeren dosyaları koruyun. Bir profili dışa aktarmak ana makinedeki tüneli açmaz.

Düz JSON için bir kayıt dizisi verin veya diziyi en üst düzeydeki tek anahtar olan `proxies` altına yerleştirin. Her kayıtta `protocol`, `host` ve `port` zorunludur. Kimlik doğrulama için `username` ve `password` alanlarının ikisini de verin ya da ikisini de çıkarın. Desteklenen protokoller `http`, `https`, `socks5` ve `socks5h`’dir. Fazladan alanlar, eksik kimlik bilgileri veya aynı erişim için çelişen parolalar belgenin tamamının reddedilmesine yol açar. Aşağıdaki kurgusal örnekler girdinin yapısını gösterir.

```json
{
  "proxies": [
    {"protocol":"http","host":"edge.invalid","port":8080,"username":"demo-one","password":"example-1"},
    {"protocol":"socks5h","host":"relay.invalid","port":1080,"username":"demo-two","password":"example-2"}
  ]
}
```

## Bir aboneliğin orijinal çıkışlarını inceleme

**Sürüm 3.2.0.** **Kaynaklar → VPN kurulumu** bölümünü açın ve **Yenile** seçeneğini kullanın. Her etkin aboneliğin altında, en eski uygun kontrolün geçerlilik bitiş zamanına veya kullanılamayan çıkışların sayısına bakın. Cihaz daha küçük bir liste isteyebilir, ancak sunucu izni kontrol ettiğinde orijinal kayıtların tümü hâlâ koşulları karşılamalıdır. [Android istemcisinin güncelleme zamanlayıcısı](vpn-subscription.md#refresh-a-remote-profile-in-sing-box-for-android) Desktop’ta kontrol çalıştırmaz. Aboneliğin süresini uzatmak, bir ölçümün geçerliliğini uzatmaz.

1. Cihaz kimliğinin yanındaki **Orijinal çıkışları incele** seçeneğini kullanın. Workbench geçerli izni yeniden okur, **Proxy’lerim** bölümündeki kimlikleri, depolamayı ve revizyonları kontrol eder ve yalnızca bu kayıtları önceden seçer. Hiçbir proxy’ye veya harici hizmete istek göndermez.
2. Hedefi inceleyin ve **Seçilenleri kontrol et** seçeneğini kullanın. Normal elle kontrol, seçtiğiniz hedefi ve trafik bütçesini kullanır. Kontrolü yalnızca denetiminizdeki bir hizmet için başlatın. Revizyon değişmişse istek iptal edilir.
3. Kontrolden sonra **VPN kurulumu** bölümünü yenileyin ve yeni bitiş zamanına bakın. Bir kayıt kaldırılmış, kilitlenmiş, değiştirilmiş veya kullanımdaysa yeniden incelemeden önce bu sorunu giderin. Uygulama onun yerine başka bir kayıt koymaz. İptal edilmiş bir iznin yeniden verilmesi gerekir.

Kimliği doğrulanmış `POST /api/personal/vpn-preview` isteğinin `status` yanıtı, sunulan izinler için `exit_checks` alanını içerir. `unavailable`, uygun listede bulunmayan orijinal erişim revizyonlarının sayısıdır. Bu değer sıfırsa `earliest_expiry`, en erken kontrol bitiş zamanını Unix saniyesi olarak verir. Aksi halde bitiş zamanı null olur. Geçerli yaş sınırı 15 dakikadır. Bu, anlık bir görüntüdür. Süre, kota, kimlik bilgisi, politika ve bağlantı kontrolleri her teslimat için geçerliliğini korur. Bir kaydı yeniden kontrol etmek hiçbir zaman izni yenilemez ve cihazın güncellenmiş dosyayı içe aktardığını kanıtlamaz.

## Kontrol sürelerini izleme

Etkin bir cihazın yanında **Kaynaklar → VPN kurulumu → Kontrol sürelerini izle** bölümünü açın. Bu bölüm açık ve görünür olduğu sürece Desktop yerel durumu yeniden okur. Bölümü kapatmak, sekme değiştirmek veya Desktop’ı kapatmak bu görünümü sonlandırır. Görünümü açmak veya kapatmak proxy kontrolü göndermez; hiçbir zamanlayıcıyı, onayı veya cihaz süresini değiştirmez. Bir değişiklikten sonra güncel görünüm için bölümü yeniden açın.

Liste, orijinal izindeki sırayı izler. Her satır bir çıkışı kimliğinin son karakterleri ve revizyonuyla tanımlar, geçerli kontrolünün bitiş zamanını gösterir, ardından eşleşen kişisel zamanlayıcıları kimlik, aralık ve sonraki deneme bilgisiyle listeler. Önceden onaylanmış bir zamanlayıcı bu cihazın yalnızca bir kısmını kapsayabilir veya başka kayıtlar da içerebilir. En az bir zamanlayıcı, hem bu kontrolün süresi dolmadan hem de cihaz izni sona ermeden **önce** deneme yapabiliyorsa çıkış bir kez sayılır. Duraklatılmış veya meşgul bir zamanlayıcı, onaylanmamış bir ağ, değişmiş bir profil, kısmi yeniden denemede atlanan bir üye ve hâlihazırda süren bir deneme hesaba katılmaz. Hizmet gecikmeleri, profilin bekleme süresi ve zamanlayıcının o anki beklemesi dikkate alınır. Eksik veya uygun olmayan bir kontrolün kalan süresi yoktur.

**Normal zamanlayıcılarda en kısa aralık 15 dakikadır. Başarılı bir kontrol 15 dakikadan daha yeni olmalıdır.** Yeni bir normal zamanlayıcı ilk boşluğu önleyemez. Örneğin saat 10:00’daki bir kontrolün süresi 10:15’te dolar. 10:01’de oluşturulan bir zamanlayıcının ilk çalışma zamanı 10:16 veya sonrasıdır. 10:06’da yapılan başarılı bir elle kontrol, bu çıkışın bitiş zamanını 10:21’e taşıyabilir. Planlanan çalışma zamanı yalnızca başlangıç için bir tahmindir. Diğer işler, güç tasarrufu, trafik sınırları veya başarısız bir kontrol güncellemeleri yine de kesintiye uğratabilir. Planlı bir indirmeden önce tüm orijinal çıkışları inceleyin.

### Eşleşen bir zamanlama oluşturma veya geri yükleme

1. Tüm orijinal kontroller koşulları karşılarken **Proxy’lerim bölümündeki zamanlamaları incele** seçeneğini kullanın. Uygulama bu cihaz için **Zamanlamalar** bölümünü açar. Kullanılamayan kontroller için önce **Orijinal çıkışları incele** seçeneğini kullanın. Sistem deposundaki kayıtlar her zaman elle kontrol gerektirir.
2. Mevcut zamanlayıcıları inceleyin. Yeni bir tane eklemek için aynı depodaki kayıtlı bir profili kullanın veya **Kontrol profilini kaydet** seçeneğiyle denetiminizdeki bir hedefi girip kurallarını kaydedin. Aralığı en az profilin bekleme süresi kadar ayarlayın, ardından **Zamanlama oluştur** seçeneğini kullanın. Onaylamadan önce hedefi, cihazı, aralığı ve orijinal revizyonları kontrol edin. Bu işlem her zaman o depodaki orijinal grubun tamamını kullanır. Tablodaki onay kutularını değiştirmek grubu değiştirmez. Oturum ve dosya kayıtları karışıksa her depoyu ayrı ayrı inceleyin.
3. Desktop’ı yeniden başlattıktan sonra aynı şifreli dosyanın kilidini açın, kayıtları kontrol edin ve yeni bir cihaz bağlantısı oluşturun. Eski bağlantı kurtarılamaz. Yeni cihaz incelemesinde, eşleşen kayıtlı planın yanındaki **Sürdür** seçeneğini kullanın. Burada yalnızca dosya üyeleri birebir aynı olan doğrulanmış bir plan sürdürülebilir. Bekleme süresini, bekleyen kayıtları ve gereken yeni ağ onaylarını inceleyin. İptal ederseniz zamanlayıcı kapalı kalır. Oturum zamanlayıcıları çıkışta silinir.
4. Belirli bir zamanlayıcıyı durdurmak için **Kaldır** seçeneğini kullanın. Daha geniş kapsamlı planları ve güncelliğini yitirmiş seçimleri normal **Proxy’lerim → Zamanlamalar** bölümünden yönetin. Bunlar bağımsız [kişisel zamanlamalardır](personal-schedule.md). Bir cihaz bağlantısının iptal edilmesi veya süresinin dolması normal zamanlayıcıları durdurmaz. Bir zamanlayıcıyı durdurmak hiçbir zaman cihaz erişimini uzatmaz veya hizmet beklemesini kaldırmaz.

Zamanlamaları değiştirirken **Kontrol sürelerini izle** bölümünü açık tutabilirsiniz. Desktop, isteğinizi kontrol etmeden önce eşzamanlı bir yerel okumanın bitmesini kısa süre bekler. Onaylanmış bir değişikliği yalnızca bir kez gönderir. Desktop meşgul kalırsa başka bir işlemi onaylamadan önce hangi değişikliklerin uygulandığını görmek için **Zamanlamalar** bölümünü yeniden açın. Orijinal bir kayıt değiştiyse kayıtları yeniden inceleyin.

Desktop’ın sahip uç noktası, yerel gözlem için `exit-schedules`, eşleşen planlar için `exit-schedule-review`, onaylanmış tek bir oluşturma veya sürdürme işlemi için `exit-schedule-start` kullanır. Bir zamanlayıcıyı kabul etmeden önce geçerli izni, teslimat revizyonunu, orijinal erişim kimliklerini, depolamayı ve profil kurallarını yeniden kontrol eder. Bir kontrolü yetkilendirmek için hiçbir zaman cihaz URL’si kullanmaz.

Yalnızca İngilizce: [bağlantının geçerlilik süresi içinde yeniden kontrol](vpn-personal.md#recheck-only-during-this-links-lifetime) · [Python entegrasyonu](vpn-personal.md#integration) · [uygunluk ve geçersiz kılma](vpn-personal.md#eligibility-and-invalidation) · [kontrollerin neyi gösterdiği](vpn-personal.md#what-the-checks-establish)
