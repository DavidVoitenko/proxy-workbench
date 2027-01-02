---
layout: guide
lang: pt
title: "Fire TV Stick: instale nosso app de VPN"
description: "Instale o Workbench VPN em um Fire TV com Fire OS 7 ou mais recente, use com o controle remoto e remova quando quiser."
entrance: open
order: 20.6
---

# Fire TV Stick: instale nosso app de VPN

[English](fire-tv.md)

**O botão de que você precisa: Conectar**

## Vai servir no meu Fire TV

Abra Configurações → Meu Fire TV (ou Dispositivo e Software) → Sobre e veja a versão do sistema.

- **Fire OS 7 ou mais recente:** o app pode ser instalado. Segundo a [lista da Amazon](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html), entram aí Fire TV Stick 4K (2023), 4K Max (2023) e 4K Plus (2025). O Stick de 3ª geração, o Stick Lite e o primeiro 4K Max também servem.
- **Fire OS 6 ou mais antigo:** não instala, porque nosso app exige Android 8 e o [Fire OS 6 é Android 7.1](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** nosso arquivo Android não instala nesse sistema. São, por exemplo, o 4K Select e os sticks de 2026; veja [a lista](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

Se não servir, use um cabo HDMI vindo do computador ou um [roteador com seu próprio servidor](tv-console-router.pt.md#para-quem-entende-do-assunto-um-roteador).

## Instale nosso app Android

1. Abra Configurações → Meu Fire TV → Sobre, selecione o nome do aparelho e aperte o botão central 7 vezes. As Opções do desenvolvedor aparecem.
2. Na Amazon Appstore, instale um app que baixe arquivos por endereço, como o Downloader.
3. Em Opções do desenvolvedor, [permita apps de fontes desconhecidas](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (ou Instalar apps desconhecidos) para esse app.
4. Dentro dele, abra a [página de download](https://proxyworkbench.com/download.pt.html) e baixe o arquivo `android-armv7.apk` ([qual arquivo escolher](../phone/personal-vpn-android.md#which-file-to-take)). Se o Fire TV recusar, pegue o `android-arm64.apk`.
5. Instale, abra o **Workbench VPN** e desative novamente a permissão do passo 3.
6. Pressione **Conectar**, escolha **Entendi, conectar** (inclui servidores de desconhecidos) ou **Sem servidores de outras pessoas** e aceite o pedido de VPN.

Não digite senhas nem abra o banco usando servidores de desconhecidos.

## O controle remoto no nosso app Android

- As setas movem o contorno brilhante, o botão central confirma e Voltar retorna à tela anterior.
- Aperte para baixo depois da última linha para chegar a **Início**, **Países** e **Mais**.
- A TV não tem câmera: não dá para ler o código QR do seu próprio servidor ali.
- Se o app disser que o Android não mostrou a janela de permissão, a VPN não consegue iniciar. Desative outra VPN marcada como permanente; se não resolver, use o cabo ou o roteador.

## Remover o app

Pressione **Desconectar** e, no Fire TV, abra Configurações → Aplicativos → Gerenciar aplicativos instalados → Workbench VPN → [Desinstalar](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
