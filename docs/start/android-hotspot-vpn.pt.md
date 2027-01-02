---
layout: guide
lang: pt
title: "O ponto de acesso do Android não compartilha a VPN"
description: "Por que o ponto de acesso comum do Android pula a VPN e como compartilhar o Workbench VPN com notebook, tablet, TV ou console."
entrance: open
order: 2.2
---

# O ponto de acesso do Android não compartilha a VPN

[English](android-hotspot-vpn.md)

O Android comum manda o tráfego do ponto de acesso direto para a operadora e pula qualquer app de VPN ([ponto de acesso do Android](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). É por isso que aparelhos conectados ao seu ponto de acesso veem seu endereço normal. Para fazê-los passar pela VPN, ative **Compartilhar VPN** no **Workbench VPN**.

Quando o ponto de acesso está ligado, o **Workbench VPN** mostra esta linha na tela principal: **“Você está compartilhando sua internet. Esses dispositivos passam fora da VPN.”**

**O botão de que você precisa: Compartilhar VPN** (no Android)

## Como compartilhar a VPN no Android

1. Conecte o **Workbench VPN** por um servidor. O modo sem servidor não consegue compartilhar.
2. Ligue o ponto de acesso do celular ou conecte os dois aparelhos à mesma rede Wi-Fi.
3. Na tela principal, toque em **Compartilhar VPN com uma TV** (ou abra **Mais → Compartilhar VPN**) e toque em **Ativar**. Aparecem um código QR, **Endereço** e **Porta** (normalmente porta `8899`).
4. Conecte o outro aparelho ao mesmo ponto de acesso ou Wi-Fi e configure:
   - **Celular ou tablet:** aponte a câmera para o código QR. Abre uma página de configuração com os passos e botões para copiar. No iPhone e no iPad, use **Ajustes → Wi-Fi → i → Configurar Proxy → Automático** com o endereço `/proxy.pac` dessa página. Em outro celular Android com **Workbench VPN**, toque em **Conectar por este celular**.
   - **Computador, TV ou console:** abra as configurações de rede, escolha proxy manual e digite **Endereço** e **Porta** mostrados no celular. Deixe usuário e senha em branco.
5. Quando o outro aparelho abrir de fato um site pelo proxy, o primeiro celular pergunta se ele é seu. Toque em **Sim, permitir**.

Abrir a página de configuração ou `/proxy.pac` não dispara o pedido de permissão. Cada aparelho liberado fica autorizado apenas durante esta sessão.

## O que passa pela VPN

- Por configuração de proxy (computador, iPhone, iPad, TV, console): navegadores, vídeos e downloads passam pelo celular (apenas TCP). A maioria dos jogos online por UDP e dos apps que ignoram proxy passa por fora.
- **Em outro celular Android com Workbench VPN:** todos os apps passam pelo primeiro celular, incluindo chamadas e jogos por UDP se o servidor ativo aceitar UDP.
- **Android TV ou TV box:** é melhor instalar o [Workbench VPN direto na TV](android-tv.pt.md).

Mais detalhes e solução de problemas: [TV, console ou roteador: pelo celular Android](tv-console-router.pt.md#pelo-celular-android).

## Ao terminar

1. Toque em **Desconectar** ao lado de um aparelho específico ou em **Desativar** no Android para parar para todos. O compartilhamento também para sozinho se a VPN ou o Wi-Fi cair.
2. No outro aparelho, volte o proxy manual ou automático para **Desativado**, senão ele ficará sem internet.

Não abra banco nem digite senhas em servidores gratuitos de desconhecidos ([É seguro?](is-it-safe.pt.md)).

Para conectar um segundo celular ou um computador por cabo USB, usar o celular como proxy ou ver três formas com um iPhone, consulte [Compartilhar a VPN do celular com outro celular ou computador](share-from-phone.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
