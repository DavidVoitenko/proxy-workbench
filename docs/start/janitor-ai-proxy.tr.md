---
layout: guide
lang: tr
title: "Janitor AI için proxy: ağ proxy'si değil, model adresi"
description: "IP:port proxy'leri neden Janitor AI Proxy sekmesine uymaz ve yerine ne girilmelidir."
entrance: open
order: 6.5
---

# Janitor AI için proxy: ağ proxy'si değil, model adresi

[English](janitor-ai-proxy.md)

"Janitor AI için proxy" aratıp `IP:port` adresleri buldunuz ya da Proxy Workbench'in `127.0.0.1` adresini Janitor AI'ın **Proxy** sekmesine yapıştırdınız ve hata aldınız.

Janitor AI'da (**API Settings → Proxy**), **Proxy** kelimesi bir HTTP veya SOCKS5 ağ proxy'si değil, **OpenAI uyumlu bir yapay zekâ modeli API adresi** (OpenRouter gibi bir model hizmetinin `https://` URL'si) anlamına gelir.

1. Ağ erişimini model URL'sinden ayrı tutun. Janitor AI sitesinin kendisi ağınızda açılmıyorsa önce Proxy Workbench'te tarayıcınızı [tek düğmeyle](connect.tr.md) bağlayın. Janitor AI ayarlarına `127.0.0.1` veya herhangi bir ağ proxy'si **yapıştırmayın**.
2. OpenAI uyumlu sohbet tamamlama (chat completions) API'si sunan resmi bir yapay zekâ modeli sağlayıcısı seçin (örneğin [OpenRouter](https://openrouter.ai/) veya güvendiğiniz başka bir hizmet) ve hesabınızda bir API anahtarı oluşturun. Bu anahtarı gizli tutun.
3. Sağlayıcının model listesinden tam **Model Name** (model kimliği) değerini tek bir karakter değiştirmeden kopyalayın.
4. Bir Janitor AI sohbetinde menüyü açın → **API Settings → Proxy** bölümüne gidin, bir yapılandırma ekleyin ve şu alanları doldurun:
   - **Model Name**: 3. adımdaki tam model kimliği.
   - **Proxy URL** (API URL): sağlayıcının sohbet tamamlama uç noktası (OpenRouter için: sonuna hiçbir şey eklemeden `https://openrouter.ai/api/v1/chat/completions`).
   - **API Key**: 2. adımdaki API anahtarınız.
5. **Save Settings** düğmesine basın ve **tarayıcı sekmesini yenileyin** (`F5`). Yenilemezseniz Janitor AI yeni ayarları yok sayabilir.

## İşe yaramadıysa

- **`401` veya `403` hatası.** API anahtarını fazladan boşluk olmadan yeniden yapıştırın ve sağlayıcı hesabınızda etkin olduğunu doğrulayın.
- **`404` hatası veya model bulunamadı.** URL'nin `/chat/completions` ile bittiğinden (OpenRouter için) ve model kimliğinin sağlayıcının sayfasıyla birebir aynı olduğundan emin olun.
- **`429` hatası (istek sınırı).** Ücretsiz model katmanlarında katı istek sınırları vardır; biraz bekleyin veya başka bir model kimliği seçin.
- **Janitor AI sitesinin kendisi açılmıyor.** [ChatGPT ve diğer yapay zekâ hizmetleri](ai-services.tr.md) veya [Bir site ya da mesajlaşma uygulaması açılmıyor](site-does-not-open.tr.md) sayfalarına bakın. Ücretli API anahtarlarını güvenilmeyen ücretsiz proxy'ler üzerinden asla göndermeyin ([Ne kadar güvenli?](is-it-safe.tr.md)).

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
