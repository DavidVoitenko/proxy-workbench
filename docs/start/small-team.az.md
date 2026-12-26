---
layout: guide
lang: az
title: "Kiçik ofis, işdən çıxan əməkdaşlar və müştəri profilləri"
description: "On nəfərədək giriş paylaşın, kimsə ayrılanda girişi ləğv edin və agentliyin müştəri hesablarını ayrı saxlayın."
entrance: expert
order: 34
---

# Kiçik ofis, işdən çıxan əməkdaşlar və müştəri profilləri

[English](small-team.md)

Kiçik komanda və ya agentlik idarə edirsiniz və on nəfərədək insanı dəvət etmək, kimsə işdən çıxanda girişi kəsmək və müştəri hesablarını ayrı saxlamaq istəyirsiniz.

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Əvvəlcə etibarlı serverlər hazırlayın. Lisenziya və iş yeri qaydalarını yoxlayın ([Proxy Workbench-i işdə istifadə edə bilərəmmi?](use-at-work.az.md)). İş məlumatları üçün heç vaxt tanımadığınız şəxslərin pulsuz serverlərini deyil, [öz serverinizi](own-server.az.md) və ya komandaya məxsus ödənişli proksiləri istifadə edin.
2. Limit və bitmə tarixi ilə on nəfərədək dəvət edin. **Internet → All ways and settings → For experienced people → Share my internet** (İnternet → Bütün üsullar və ayarlar → Təcrübəli istifadəçilər üçün → İnternetimi paylaş) bölməsində qonaq sayını (20-yədək), adam başına gündəlik trafiki və günləri (1-dən 365-dək) təyin edin, açıq portlara baxın və hər kəsə öz dəvətini göndərin ([Başqalarına giriş verin](../vpn/access-for-others.md)). Qonaqların açdığı saytlar sizin IP ünvanınızı görəcək. Hər cihaz üçün özəl abunəliklər üçün (32-yədək aktiv icazə, 60 saniyədən 90 günədək) [Device grants](../vpn/vpn-grants.md) bölməsindən istifadə edin. Hovuzlara və ya kolleksiyalara yalnız oxumaq üçün API v1 girişi üçün [Team access](../gateway/team-access.md) bölməsinə baxın.
3. Kimsə işdən çıxanda girişi ləğv edin. **Share my internet** (İnternetimi paylaş) bölməsində həmin şəxsin sətrindəki **Turn off** (Söndür) düyməsinə basın ki, qalanları işləməyə davam etsin (Hysteria 2 qonaqları yenidən qoşulmalı ola bilər). Cihaz abunəlikləri üçün **Sources → Manage device access** (Mənbələr → Cihaz girişini idarə et) bölməsini açın və **Revoke access** (Girişi ləğv et) seçin (və ya `vpn-grants revoke` əmrini icra edin). API açarları üçün `team-access revoke --key-id <ID>` əmrini icra edin.
4. Paylaşılan statik açarları dəyişin. Abunəliyi ləğv etmək gələcək yükləmələri dayandırır, amma köhnə cihazda artıq saxlanmış statik server açarını silə bilmir. Həmin açarı serverinizdə dəyişin.
5. Agentliyin müştəri hesablarını ayırın (müştərinin icazəsi ilə). Hər müştərinin öz proksisini **My proxies** (Proksilərim) bölməsində saxlayın və ya **Rotating Gateway → Group ports** (Dəyişən şlüz → Qrup portları) bölməsində hər müştəri üçün bir yerli TCP port yaradın ([Group ports](../gateway/group-ports.md)).
6. Hər müştəri portunu öz brauzer profilinə bağlayın. Portları brauzer əlavəsi üçün ixrac edin ([Browser groups](../gateway/browser-groups.md)) və ya **To an antidetect browser** (Antidetekt brauzerə) düyməsi ilə ayrı profillərə göndərin ([Antidetect browsers](../gateway/antidetect.md)).

## Alınmadısa

Provayderiniz daxil olan paylaşımı bloklayırsa, [öz serverinizi](own-server.az.md) düşünün. Tətbiq yenidən başladıqdan sonra qrup portları söndürülmüş olur, lazım olanda onları yenidən başladın. Keçmiş əməkdaş hələ də qoşulursa, cihazında ayrıca statik açarın kopyalanıb qalmadığından əmin olun.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
