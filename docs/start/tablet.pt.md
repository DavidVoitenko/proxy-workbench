---
layout: guide
lang: pt
title: "VPN para tablet: Android e iPad"
description: "Instale o Workbench VPN em um tablet Android (Android 8 ou mais recente) ou use um app grátis da App Store com nossa lista aberta no iPad."
entrance: open
order: 3.5
---

# VPN para tablet: Android e iPad

[English](tablet.md)

Sim, funciona em tablets. Um tablet Android (Android 8 ou mais recente) roda diretamente o nosso app grátis **Workbench VPN**. Um iPad (iPadOS 15 ou mais recente) conecta por um app grátis da App Store com a nossa lista aberta de servidores, ou por um computador ou celular Android.

**O botão de que você precisa: Conectar**

## Em um tablet Android

Você precisa de Android 8 ou mais recente e não precisa criar conta.

1. No tablet, abra a [página de download](https://proxyworkbench.com/download.pt.html#android) e toque no arquivo Android (`.apk`). Baixe primeiro o `ARM64`; se o tablet recusar, use `ARMv7` (ou `x86-64` em um Chromebook ou emulador).
2. Abra o arquivo baixado. Permita que o navegador instale apps quando pedido e toque em **Instalar**.
3. Abra o **Workbench VPN**, toque em **Começar** e depois em **Conectar**.
4. Escolha **Entendi, conectar** para incluir servidores grátis de desconhecidos, ou **Sem servidores de outras pessoas** para deixá-los de fora.
5. Confirme o pedido de permissão de VPN do Android ([Google](https://support.google.com/android/answer/9089766)).
6. Espere aparecer **Conectado** e desative nas configurações do Android a permissão de instalar apps desconhecidos para o navegador.

Para erros de instalação no Android (incluindo o **Bloqueador Automático** da Samsung), instalação por USB e outras opções, veja [Abra sites bloqueados em um celular Android](phone-android.pt.md#does-not-install).

## Em um iPad

Nosso próprio app não está na App Store. Em vez disso, instale um app gratuito de terceiros (feito fora deste projeto) e adicione nossa lista aberta de servidores, verificada a cada 3 horas:

1. Instale o **Hiddify Proxy & VPN** pela [App Store](https://apps.apple.com/app/id6596777532) (desenvolvedor Holistic Resilience, iPadOS 15.5 ou mais recente). Se não aparecer na sua região, instale o **Karing** pela [App Store](https://apps.apple.com/app/id6472431552) (desenvolvedor Supernova Nebula LLC, iPadOS 15.0 ou mais recente).
2. Abra a [página de servidores](https://proxyworkbench.com/servers.pt.html) no iPad e role até **Países**.
3. No Hiddify, toque em **Hiddify** na linha de qualquer país que não seja o seu, confirme **Adicionar perfil?** → **OK** e toque em **Toque para conectar**. No Karing, toque em **Copiar link** e importe como mostrado no [guia para iPhone e iPad](iphone-without-computer.pt.md#se-o-hiddify-não-estiver-na-sua-app-store).
4. Permita a configuração de VPN quando o iPadOS pedir ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)) e espere aparecer **Conectado**.

Você também pode conectar um iPad [por um computador](phone-iphone.pt.md) ou [a partir de um celular Android](android-hotspot-vpn.pt.md).

## O que saber

- Servidores gratuitos pertencem a desconhecidos, e os donos deles veem quais sites você abre. Servem para sites e vídeos, não para senhas, banco ou documentos. Veja [É seguro?](is-it-safe.pt.md).
- Para transferir seus próprios servidores entre aparelhos Android, use **Mais → Mudar para outro celular** (também funciona em tablets).
- Servidores gratuitos aparecem e somem. Para uma conexão estável todo dia, adicione [seu próprio servidor](i-have-a-key.pt.md) ou [seu próprio proxy](own-proxy.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
