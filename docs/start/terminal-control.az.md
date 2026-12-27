---
layout: guide
lang: az
title: "Proxy Workbench-i terminaldan idarə edin"
description: "Tətbiq pəncərəsini açmadan qoşulun, vəziyyəti və saytları yoxlayın, bağlantını kəsin."
entrance: expert
order: 35
---

# Proxy Workbench-i terminaldan idarə edin

[English](terminal-control.md)

Pəncərəni açmadan terminaldan qoşulmaq, saytın açılıb-açılmadığını yoxlamaq və bağlantını kəsmək, yaxud artıq işləyən bağlantını idarə etmək istəyirsiniz.

Python paketi ilə əmr `proxy-workbench` adlanır. Windows quraşdırıcısı ilə isə `proxy-workbench-cli` istifadə olunur.

1. Əgər yoxdursa, bağlantı komponentini bir dəfə quraşdırın: `proxy-workbench unblock install`. Yükləmə bloklanıbsa, saxlanılmış Mihomo arxivini və ya `.pwopen` faylını `--file FILE` ilə ötürün.
2. İstəyə bağlı: öz açarınızı və ya proksinizi `proxy-workbench unblock add` (sətri yapışdırıb Ctrl+D basın) və ya `proxy-workbench unblock add --file FILE` ilə yadda saxlayın. Avtomatik rejim üçün bu addımı keçin.
3. Qoşulun və bu terminalı açıq saxlayın:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   İctimai serverlərə sorğu olmadan icazə vermək üçün `--agree`, yalnız öz açarlarınız üçün `--own` əlavə edin. Yalnız yerli `127.0.0.1:PORT` proksisi (HTTP və SOCKS5) almaq üçün `--system-proxy` hissəsini çıxarın. Beş dəqiqədən sonra bağlantının öz-özünə kəsilməsi üçün `--try-minutes 5` əlavə edin.
4. İkinci terminalda vəziyyəti və saytları yoxlayın:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Sayt adı olmadan `check` süni intellekt xidmətlərini yoxlayır.
5. Birinci terminalda `Ctrl+C` basaraq bağlantını kəsin və ya başqa terminaldan `proxy-workbench unblock down` əmrini icra edin.
6. Skriptlər üçün `up`, `status`, `check` və ya `down` əmrlərinə `--json` əlavə edin.

## Alınmadısa

- **Komponent çatışmır (`core_missing`).** Əvvəlcə `proxy-workbench unblock install` icra edin və ya `up` əmrinə `--archive FILE` əlavə edin.
- **Yadda saxlanılmış açar yoxdur.** `proxy-workbench unblock add` icra edin və ya `up` əmrinə `--auto --agree` ötürün.
- **Başqa terminal bağlantını görmür.** Hər iki əmrə eyni `--data FOLDER` yolunu ötürün.
- **Qəzadan sonra şəbəkə ayarları dəyişilmiş qaldı.** `proxy-workbench unblock recover` icra edin.
- **Daha çox seçim.** Bax: [Everything about the connection](../vpn/connection-control.md) və [A Linux server without a screen](../vpn/linux-server.md).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
