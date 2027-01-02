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
2. Toque em **Conectar** e confira se ele conecta por um servidor, e não em **Sem servidor**.
3. Se as chamadas ainda engasgarem, abra **Mais** → **Jogos e chamadas** e toque em **Buscar servidor para jogos** para comparar os tempos de resposta UDP.

## Chamadas e mensagens no computador

1. Abra o Proxy Workbench, escolha **Internet**, pressione **Conectar** e ative **Todo o computador** ([Escolher o que passa pela VPN](whole-computer.pt.md)).
2. As chamadas do WhatsApp precisam das portas UDP e TCP 3478, 3480 e 3484 ([FAQ de chamadas do WhatsApp](https://faq.whatsapp.com/1318057905455179)). Um proxy apenas para o navegador não transmite chamadas.

## Proxy para mensagens sem VPN no celular

1. No seu servidor Linux com Docker, troque o exemplo pelo endereço IPv4 privado dele. Use uma rede confiável. Qualquer pessoa que alcance as portas TCP 443 e 587 pode usar o proxy.

   ```sh
   proxy-workbench chat-proxy whatsapp --host 192.168.40.2 --confirm
   ```

2. Leia o plano e digite `yes` para baixar a imagem oficial e iniciá-la. Tire `--confirm` se quiser só ver uma prévia. Guarde o comando exibido com `--stop`.
3. Escaneie o código QR em um celular que alcance o servidor. Abrir o link pode enviar o endereço ao WhatsApp. Para configurar manualmente, abra **Configurações → Armazenamento e dados → Proxy** ([ajuda do WhatsApp](https://faq.whatsapp.com/520504143274092)).
4. Para encerrar, desative o proxy no celular e execute o comando salvo. Para arquivos de configuração privados e o comando `whatsapp-proxy` já existente, veja o [guia do servidor](../gateway/whatsapp-proxy.md).

O proxy integrado de conversa do WhatsApp transmite texto e mídia, não chamadas de voz ou vídeo. As mensagens continuam protegidas com criptografia de ponta a ponta pelo WhatsApp.

## Se não funcionou

- As chamadas ficam reconectando. Alguns servidores gratuitos bloqueiam ou derrubam UDP. Pressione **Outro servidor** ou escolha um país mais perto. Para chamadas frequentes, [seu próprio servidor](own-server.pt.md) é mais estável.
- O WhatsApp Web funciona, mas o aplicativo no computador não. Confira se **Todo o computador** está ativado.
- As mensagens param depois que você encerra o proxy Docker. Desative a configuração de proxy no WhatsApp.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
