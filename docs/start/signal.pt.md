---
layout: guide
lang: pt
title: "Signal: mensagens, chamadas e proxy TLS"
description: "Conecte mensagens e chamadas do Signal pela VPN ou informe um link de proxy TLS do Signal."
entrance: open
order: 31
---

# Signal: mensagens, chamadas e proxy TLS

[English](signal.md)

O Signal não envia mensagens ou não consegue conectar chamadas de voz e vídeo na sua rede.

## O que fazer

1. Primeiro tente a função integrada para contornar censura no Signal (Configurações do Signal → Privacidade → Avançado → Censorship circumvention), se ela estiver disponível no seu aparelho.
2. No computador, abra o Proxy Workbench, escolha **Internet**, pressione **Conectar** e ative **Todo o computador** ([Escolher o que passa pela VPN](whole-computer.pt.md)) para que o Signal Desktop e as chamadas por UDP passem pela VPN.
3. No celular, abra um link de proxy do Signal (`https://signal.tube/#...`) enviado por alguém de confiança e confirme no Signal ([Suporte de proxy do Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).
4. Para rodar seu próprio proxy TLS em um servidor, siga o guia oficial [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy). O Proxy Workbench não configura um proxy TLS do Signal automaticamente.

## Em um celular Android

1. Abra o [Workbench VPN](phone-android.pt.md), toque em **Para quê: tudo** e escolha **Chamadas**.
2. Toque em **Conectar** e confira **Mais** → **Jogos e chamadas** se a qualidade da voz estiver instável.

O Signal protege mensagens e chamadas com criptografia de ponta a ponta, então um servidor proxy ou VPN não lê o conteúdo das mensagens, mas o proxy vê seu endereço IP. As chamadas do Signal precisam de TCP 443 e funcionam melhor quando UDP (incluindo as portas 3478 e 10000 para chamadas em grupo) está liberado ([Suporte do Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Se não funcionou

- As mensagens funcionam, mas as chamadas falham. O servidor pode bloquear UDP. Pressione **Outro servidor** no computador ou use **Jogos e chamadas** no Android.
- O Signal Desktop continua offline. Confira se **Todo o computador** está ativado.
- Um link de proxy TLS não conecta. Confirme com quem mantém o proxy ou mude para a VPN.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
