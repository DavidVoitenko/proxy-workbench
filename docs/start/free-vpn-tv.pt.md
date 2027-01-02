---
layout: guide
lang: pt
title: "VPN grátis para Smart TV e TV box"
description: "Instale o Workbench VPN direto na Android TV, Google TV e Fire TV (Fire OS 7+), ou veja opções reais para Samsung, LG e Apple TV."
entrance: open
order: 65
---

# VPN grátis para Smart TV e TV box

[English](free-vpn-tv.md)

Na Android TV, Google TV (Android 8+) e Fire TV (Fire OS 7+), você pode instalar o **Workbench VPN** direto na TV de graça e sem conta. Em Samsung (Tizen), LG (webOS), Apple TV (tvOS) e Roku, nosso app não instala, então use espelhamento HDMI, roteador ou outra opção abaixo.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pt.html">Baixar o Proxy Workbench</a></p>

## Como instalar na Android TV, Google TV ou Fire TV

1. Confira o sistema da TV em **Configurações → Sobre** ([guia por marca](tv-brands.pt.md)). Você precisa de Android 8 ou mais recente, ou Fire OS 7 ou mais recente ([guia do Fire TV](fire-tv.pt.md)).
2. Envie o APK (`android-arm64.apk`, ou `android-armv7.apk` se for recusado) para a TV usando o navegador da TV ou o Downloader na [página de download](https://proxyworkbench.com/download.pt.html), um pen drive USB ou **Compartilhar por Wi-Fi** a partir de um celular Android ([detalhes](android-tv.pt.md)).
3. Libere as opções do desenvolvedor (pressione OK 7 vezes em Número da versão/nome do aparelho) e permita instalar apps desconhecidos pelo navegador, Downloader ou gerenciador de arquivos.
4. Instale e abra o **Workbench VPN**. O foco já fica em **Conectar**: pressione **OK**, escolha **Entendi, conectar** ou **Sem servidores de outras pessoas** e confirme o pedido de VPN do Android.
5. Desative depois a permissão de apps desconhecidos. Use **Mais → Ativar automaticamente** se quiser a VPN sempre ativa após reiniciar.

Servidores grátis são mantidos por desconhecidos e podem cair durante vídeos: não entre em contas importantes por eles ([É seguro?](is-it-safe.pt.md)). Para assistir todo dia com estabilidade, [seu próprio servidor](own-server.pt.md) funciona melhor.

## Posso instalar o app em TV Samsung, LG ou Apple TV?

Não. Modelos comuns de Samsung (Tizen), LG (webOS), Apple TV (tvOS), Roku, VIDAA e Titan OS não executam APKs Android. Use um cabo HDMI ou espelhamento da tela inteira de um computador, um roteador com [seu próprio servidor](tv-console-router.pt.md), o [gateway doméstico](home-gateway.pt.md) em Linux ou uma VPN grátis da App Store no tvOS 17+ ([Samsung e LG](tv-samsung-lg.pt.md), [Apple TV](apple-tv.pt.md)).

## Qual arquivo APK serve para minha TV box?

Tente `android-arm64.apk` primeiro. Se a TV ou a TV box recusar por incompatibilidade, instale `android-armv7.apk` na mesma [página de download](https://proxyworkbench.com/download.pt.html#android).

## Transmitir do player de vídeo do celular usa a VPN do celular?

Geralmente não. O botão de transmitir ou AirPlay dentro de um app de vídeo manda a TV carregar o vídeo direto, ignorando a VPN do celular. Espelhe a tela inteira ou ligue um computador por HDMI (alguns serviços pagos bloqueiam espelhamento).

## Se não funcionou

- **O APK não instala.** Confirme se é Android 8 ou mais recente e tente `android-armv7.apk`.
- **Não aparece o pedido de VPN do Android.** Algumas TV boxes removem a tela de VPN do sistema. Use um cabo HDMI ou um roteador.
- **A TV perdeu a internet depois que o compartilhamento manual de proxy parou.** Desative o proxy manual nas configurações de rede da TV.
- **O vídeo trava ou para em servidores grátis.** Troque para outro país ou use [seu próprio servidor](own-server.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
