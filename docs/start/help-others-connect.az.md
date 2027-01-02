---
layout: guide
lang: az
title: "Başqalarının internetə çıxmasına kömək edin"
description: "Proxy Workbench-dən gündəlik limitlər və saatlarla Tor üçün Snowflake köməkçisi işə salın."
entrance: expert
order: 33.5
---

# Başqalarının internetə çıxmasına kömək edin

[English](help-others-connect.md)

İnternetiniz açıqdır və məhdud şəbəkələrdəki insanların saytlar IP ünvanınızı görmədən Tor-a çatmasına kömək etmək istəyirsiniz.

1. Tor Project-dən `snowflake-proxy` quraşdırın. [Snowflake ayrıca quraşdırma təlimatını](https://community.torproject.org/relay/setup/snowflake/) izləyin. Ayrı proqram quraşdırmamağı üstün tutursunuzsa, bunun əvəzinə [Snowflake](https://snowflake.torproject.org/) saytından brauzer genişlənməsindən istifadə edə bilərsiniz. Qalan addımlar ayrıca proqram üçündür.
2. Proxy Workbench-də köməkçi səhifəsini açın. **İnternet → Bütün üsullar və ayarlar → Təcrübəlilər üçün → Jurnal və digər alətlər → Tanımadığınız insanlara kömək et** yolunu izləyin.
3. Proqram faylını seçin. Proxy Workbench `snowflake-proxy` faylını özü tapmadısa, **Seçin…** düyməsinə basıb faylı göstərin.
4. Limitləri seçin. **Eyni anda neçə nəfər** (1-dən 100-dək), istəyə bağlı **Günlük trafik, MB** limitini və istəyə bağlı yerli saatları (**Hansı vaxtdan** və **Hansı vaxta qədər**) daxil edin. Avtomatik fasilə vermək üçün batareya və limitli şəbəkə xanalarını işarələməyin.
5. Xəbərdarlıqlara baxın və yandırın. **Nəyin dəyişəcəyinə baxın** düyməsinə basın, xəbərdarlıqları oxuyun (kömək etdiyiniz insanlar və Tor Project IP ünvanınızı görür; saytlar Tor çıxış serverini görür; fayl göndərmə sürəti zəifləyə bilər), **Oxudum və kömək etmək istəyirəm** xanasını işarələyin və **Köməyə başla** düyməsinə basın.
6. İstənilən vaxt dayandırın və ya limitləri dəyişin. Fasilə vermək və ayarları redaktə etmək üçün **Köməyi dayandır** düyməsinə basın. Tanışa birbaşa kömək etmək və ya tətbiqi internetsiz ötürmək üçün [İnternetinizi yaxınınızla paylaşın](help-relatives.az.md) və [Tətbiqi internetsiz ötürün](without-internet.az.md) səhifələrinə baxın.

## İşləmədisə

Əsl `snowflake-proxy` icra faylını seçdiyinizə əmin olun. Gecə-gündüz kömək üçün hər iki vaxt sahəsini doldurun və ya hər ikisini boş saxlayın. Sərt NAT və ya şəbəkə ekranı (firewall) köməkçiləri bloklaya bilər; daha çox variant üçün [Başqalarına giriş verin](../vpn/access-for-others.md) səhifəsinə baxın.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-da layihəyə yazın.
