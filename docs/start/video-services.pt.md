---
layout: guide
lang: pt
title: "Serviços de vídeo e streaming"
description: "Escolha um servidor rápido para vídeo, confira o que ele abre e entenda por que apps de streaming bloqueiam VPNs."
entrance: open
order: 29
---

# Serviços de vídeo e streaming

[English](video-services.md)

Um site de vídeo ou aplicativo de streaming fica carregando, diz que o conteúdo está indisponível ou pede para desligar a VPN ou o proxy.

Grandes plataformas de streaming bloqueiam ativamente endereços conhecidos de VPN e data centers por causa de licenças regionais. Por exemplo, a [Ajuda da Netflix](https://help.netflix.com/en/node/277) explica por que VPNs e proxies causam erros de proxy e informa que VPNs não são compatíveis com planos com anúncios nem eventos ao vivo. Nenhuma VPN garante acesso a todos os catálogos.

## No computador

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **País** e escolha o país que precisa ([Escolher um país](choose-country.pt.md)).
3. Abra **Todos os métodos e ajustes** → **Definir quais sites devem abrir** → **Quais sites precisam abrir?**, digite o endereço do site (por exemplo `youtube.com`), pressione **Salvar** e pressione **Conectar**.
4. Clique em **Velocidade e reputação** para conferir a velocidade e se o endereço do servidor está marcado como proxy ([Conferir velocidade e endereço](check-connection.pt.md)).
5. Se você usa um aplicativo de vídeo no computador em vez do navegador, ative **Todo o computador** ([Escolher o que passa pela VPN](whole-computer.pt.md)).

## Em um celular Android

1. Abra o [Workbench VPN](phone-android.pt.md), toque em **Para quê: tudo** e escolha **Vídeo** para que o aplicativo prefira servidores mais rápidos e estáveis.
2. Escolha um país em **Países**, se precisar, e toque em **Conectar**. Confira **Mais** → **O que abre** para testar sites comuns.

## Se não funcionou

- O serviço diz que você usa VPN ou proxy. Servidores públicos gratuitos costumam ser reconhecidos. Tente **Outro servidor**, use [seu próprio proxy](own-proxy.pt.md), ou use **Todos, exceto** somente se concordar em mostrar seu endereço IP ao site e aos subdomínios dele.
- O vídeo continua travando. No computador, [teste a conexão de vídeo](../vpn/network-modes.md) pelo servidor atual. Isso mede velocidade e pausas. Não verifica o acesso a um filme específico.
- Assistindo em uma TV ou videogame. Veja [Uma TV, um videogame ou um roteador](tv-console-router.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
