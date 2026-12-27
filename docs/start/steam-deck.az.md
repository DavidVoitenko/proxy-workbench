---
layout: guide
lang: az
title: "Steam Deck: ilk yeniləmə və Oyun Rejimində VPN"
description: "Yeni Steam Deck-i VPN şəbəkəsi ilə yeniləyin və SteamOS-u dəyişmədən WireGuard VPN-i Oyun Rejimində aktiv saxlayın."
entrance: open
order: 19.5
---

# Steam Deck: ilk yeniləmə və Oyun Rejimində VPN

[English](steam-deck.md)

Yeni Steam Deck məhdud şəbəkədə ilk yeniləməsini yükləyə bilmir və ya Oyun Rejiminə qayıtdıqda VPN kəsilir.

## İlk açılış və yeniləmə

İlk quraşdırma ekranında proksi sahəsi yoxdur və adi Android giriş nöqtəsi VPN-dən yan keçir. Steam Deck-i artıq VPN daşıyan şəbəkəyə qoşun:

- [Öz serveriniz olan yönləndirici](home-router.az.md) və ya [Linux-da ev şlüzü](home-gateway.az.md).
- **Entire computer** (Bütün kompüter) rejimi açıq olan və giriş nöqtəsi üçün internet paylaşımı qurulmuş Proxy Workbench işləyən Windows kompüteri (bax: [Xbox](xbox.az.md)).

[Valve təlimatına](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28) əsasən, LCD modellər batareya saxlama rejimində göndərilir: Deck-i açmazdan əvvəl enerji adapterini qısa müddət qoşun.

## Oyun Rejimində VPN

Masaüstü rejimində WireGuard profili əlavə etdikdə, o, yalnız oxunan SteamOS sistem fayllarını dəyişmədən NetworkManager daxilində saxlanılır ([Steam Deck Masaüstü FAQ](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. STEAM → Power → Switch to Desktop düyməsinə basın (sağ trekpad siçanı hərəkət etdirir; STEAM + X klaviaturanı açır).
2. [Öz serveriniz](i-have-a-key.az.md) üçün WireGuard `.conf` faylını saxlayın və Steam Deck-ə kopyalayın.
3. System Settings → Connections (və ya Network) → + → Import VPN connection açın, `.conf` faylını seçin və yadda saxlayın.
4. Yeni VPN bağlantısında Connect düyməsinə basın və brauzerdə saytın açıldığını yoxlayın.
5. Masaüstündə Return to Gaming Mode üzərinə iki dəfə klikləyin. Rejimi dəyişdikdən sonra VPN-in hələ də aktiv olduğunu yoxlayın. Yuxu rejimindən və ya yenidən başlatmadan sonra qalacağını güman etməyin. Söndürmək üçün Masaüstü rejiminə qayıdın və bağlantını kəsin.

Öz serveriniz yoxdursa, Masaüstü rejimi şəbəkə ayarlarında [Android VPN-i paylaş](share-from-phone.az.md) və ya kompüterdən götürdüyünüz **Ünvan** və **Port** ilə əl ilə HTTP/HTTPS proksi təyin edə bilərsiniz. Yalnız proksidən istifadə edən tətbiqlər TCP trafikini ondan keçirir. UDP ilə işləyən onlayn oyunlar ünvanınızı göstərə bilər.

## Alınmadısa

- Yuxu rejimindən və ya yeniləmədən sonra VPN yox oldu. Masaüstü rejiminə keçin və saxlanmış WireGuard profilini yenidən qoşun. `pacman` vasitəsilə VPN alətləri quraşdırmayın, çünki SteamOS yeniləmələri sistem səviyyəsində dəyişiklikləri silir.
- Paylaşımı dayandırdıqdan sonra internet yoxdur. Masaüstü rejimi şəbəkə ayarlarında əl ilə proksini söndürün.
- İlk yeniləmə ilişir. VPN-i olan yönləndiriciyə qoşulmuş naqilli Ethernet adapterini və ya daha yaxın serveri sınayın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
