---
layout: guide
lang: az
title: "Home Assistant VPN proxy kimi"
description: "Yerli Home Assistant tətbiqi yaradın və HTTP və ya SOCKS5 proxy ayarları olan cihazı öz VLESS serverinizə qoşun."
entrance: open
order: 34.2
---

# Home Assistant VPN proxy kimi

[English](home-assistant-vpn.md)

Bunu 64 bitlik Intel, AMD və ya ARM kompüterində Supervisor ilə Home Assistant OS-də istifadə edin. Cihazda və ya tətbiqdə proxy, istifadəçi adı və şifrə üçün sahələr lazımdır. Yalnız bu proxy-yə göndərilən sorğular ondan istifadə edir. Digər tətbiqlər, DNS və UDP hələ də birbaşa gedə bilər. Televizorunuzda yalnız şlüz (gateway) və DNS sahələri varsa, [kabelli Linux şlüzündən](home-gateway.az.md) istifadə edin.

Bu yerli tətbiq şlüzlə eyni konteyner təsvirindən istifadə edir. Supervisor ona daxili şəbəkə verir. O, Home Assistant-ın marşrutlarına və DNS-inə toxunmur. [İzləmə paneli](../automation/home-assistant.md) ayrıca tətbiqdir.

## Yerli quraşdırma

1. Proxy Workbench quraşdırılmış kompüterdə yaza biləcəyiniz bir qovluqda aşağıdakı əmri icra edin. Yeni qovluq adı seçin.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. Bütün qovluğu `.dockerignore` daxil olmaqla Home Assistant-da `/addons/pw_home` qovluğuna köçürün, məsələn yerli Samba paylaşımı ilə. Açarları bu qovluqdan kənarda saxlayın.
3. **Settings → Apps → App store** (əvvəllər **Add-ons**) bölməsini açın. Menyuda yeniləmələri yoxlayın, yerli tətbiqlər arasında **Proxy Workbench Home** tətbiqini tapın və **Install** seçin. Yığım üçün versiyanızın dərc olunmuş təsviri lazımdır. Baxın: [Supervisor təlimatları](https://developers.home-assistant.io/docs/apps/tutorial/).
4. **Configuration** bölməsini açın. `server` sahəsinə TLS və ya Reality ilə bir şəxsi VLESS keçidi yapışdırın. `password` sahəsinə boşluqsuz 12-dən 255-dək çap edilə bilən ASCII simvolundan ibarət yeni təsadüfi şifrə təyin edin. Ayarlara və ehtiyat nüsxələrə girişi qoruyun. Onlarda hər iki gizli məlumat saxlanılır.
5. Yalnız etibarlı ev şəbəkəsində `7890/tcp` üçün host portunu boşdursa `7890` edin. `enabled` seçimini true edin, yadda saxlayın və **Start** basın. Tətbiq əllə işə düşür. Hər işə düşmə VPN komponentini yeni müvəqqəti qovluğa yükləyir.

## Bir tətbiqi qoşun və yoxlayın

Klientdə HTTP proxy və ya SOCKS5 seçin. Home Assistant-ın yerli ünvanını, seçdiyiniz portu, `workbench` istifadəçi adını və yeni şifrənizi daxil edin. SOCKS5 ilə mümkündürsə uzaq DNS (remote DNS) seçin. Şifrə yerli şəbəkədən şifrələnmədən keçir. Portu internet üçün qapalı saxlayın. Klientdə birbaşa bağlantıya avtomatik keçidi söndürün.

Həmin tətbiqdə [ünvanı yoxlayın](check-connection.az.md). Home Assistant tətbiqini dayandırın və yeni səhifə açın. Əgər yüklənirsə, klientin birbaşa bağlantıya keçib-keçmədiyini yoxlayın.

## Geri qaytarma

Klientin əvvəlki proxy ayarlarını bərpa edin. Tətbiqi dayandırın, `enabled` seçimini söndürün, host portunu təmizləyin və yadda saxlayın. Artıq lazım deyilsə, gizli məlumatları silin və ya tətbiqi quraşdırmadan silin.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-da layihəyə yazın.
