---
layout: guide
lang: pt
title: "Mensagens e chamadas no WhatsApp"
description: "Resolva chamadas do WhatsApp pela VPN com UDP ou rode o proxy oficial de conversa do WhatsApp para mensagens."
entrance: open
order: 30
---

# Mensagens e chamadas no WhatsApp

[English](whatsapp.md)

As mensagens do WhatsApp não são enviadas, ou chamadas de voz e vídeo ficam reconectando e caem.

## Chamadas e mensagens em um celular Android

1. Abra o [Workbench VPN](phone-android.pt.md), toque em **Para quê: tudo** e escolha **Chamadas** para que o aplicativo escolha servidores que passam UDP com atraso baixo e constante.
2. Toque em **Conectar** e confira se conecta por um servidor, não **Sem servidor**.
3. Se as chamadas ainda engasgarem, abra **Mais** → **Jogos e chamadas** e toque em **Buscar servidor para jogos** para comparar os tempos de resposta UDP.

## Chamadas e mensagens no computador

1. Abra o Proxy Workbench, escolha **Internet**, pressione **Conectar** e ative **Todo o computador** ([Escolher o que passa pela VPN](whole-computer.pt.md)).
2. As chamadas do WhatsApp precisam das portas UDP e TCP 3478, 3480 e 3484 ([FAQ de chamadas do WhatsApp](https://faq.whatsapp.com/1318057905455179)). Um proxy apenas para o navegador não transmite chamadas.

## Proxy para mensagens sem VPN no celular

1. Em um computador Linux com Docker, use `proxy-workbench whatsapp-proxy`. Revise o plano (`plan`), verifique a imagem, depois inicie o proxy (`start`) e pegue as instruções (`guide`) ([guia do proxy do WhatsApp](../gateway/whatsapp-proxy.md)).
2. Use uma rede confiável. Qualquer pessoa que alcance as portas abertas pode usar o proxy. No celular, abra Configurações do WhatsApp → Armazenamento e dados → Proxy e informe o endereço ([FAQ de proxy do WhatsApp](https://faq.whatsapp.com/520504143274092)).

O proxy integrado de conversa do WhatsApp leva texto e mídia, não chamadas de voz ou vídeo. As mensagens continuam protegidas com criptografia de ponta a ponta pelo WhatsApp.

## Se não funcionou

- As chamadas ficam reconectando. Alguns servidores gratuitos bloqueiam ou derrubam UDP. Pressione **Outro servidor** ou escolha um país mais perto. Para chamadas frequentes, [seu próprio servidor](own-server.pt.md) é mais estável.
- O WhatsApp Web funciona, mas o aplicativo no computador não. Confira se **Todo o computador** está ativado.
- As mensagens param depois que você para o proxy Docker. Desative a configuração de proxy no WhatsApp.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
