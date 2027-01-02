---
layout: guide
lang: pt
title: "Zoom e reuniões por vídeo"
description: "Resolva chamadas do Zoom que travam ou não conectam e escolha um servidor adequado para reuniões por vídeo."
entrance: open
order: 32
---

# Zoom e reuniões por vídeo

[English](zoom.md)

As reuniões do Zoom travam, cortam o áudio ou não conectam na sua rede.

## O que fazer

1. O [guia de rede do Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) recomenda evitar proxies web para áudio e vídeo em tempo real, porque proxies aumentam o atraso. Se você concordar em deixar o Zoom ver seu endereço IP, pode deixá-lo fora da VPN usando [Um programa pela VPN](one-program.pt.md).
2. Se a sua rede bloquear o Zoom, abra o Proxy Workbench, escolha **Internet**, pressione **Conectar** e ative **Todo o computador** ([Escolher o que passa pela VPN](whole-computer.pt.md)) para que o áudio e o vídeo do Zoom via UDP (portas 3478, 3479 e de 8801 a 8810, segundo o [Suporte do Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)) passem pela VPN.
3. Escolha um país próximo em **País** ([Escolher um país](choose-country.pt.md)).
4. Pressione **Velocidade e reputação** antes da reunião para conferir a velocidade e a estabilidade ([Conferir velocidade e endereço](check-connection.pt.md)).
5. Entre em uma chamada rápida de teste para conferir seu microfone e sua câmera.

## Em um celular Android

1. Abra o [Workbench VPN](phone-android.pt.md), toque em **Para quê: tudo** e escolha **Chamadas**.
2. Toque em **Conectar** e depois confira o atraso UDP em **Mais** → **Jogos e chamadas** se o som estiver com atraso.

Servidores públicos gratuitos podem ficar lentos ou cair no meio da chamada. Para chamadas de trabalho ou reuniões longas, [seu próprio servidor](own-server.pt.md) é mais estável.

## Se não funcionou

- Áudio ou vídeo picotando. Escolha um país mais próximo ou pressione **Outro servidor**, e desative o vídeo em HD durante a chamada.
- O Zoom mostra um erro de rede. Confirme se **Todo o computador** está ativado. Em redes de trabalho ou escola, firewalls rígidos podem bloquear UDP por completo.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
