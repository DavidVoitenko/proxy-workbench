---
layout: guide
lang: pt
title: "Signal: mensagens, chamadas e proxy TLS"
description: "Conecte o Signal pela VPN, abra um link de proxy ou inicie o seu próprio proxy TLS do Signal no Linux."
entrance: open
order: 31
---

# Signal: mensagens, chamadas e proxy TLS

[English](signal.md)

O Signal não envia mensagens ou não consegue conectar chamadas de voz e vídeo na sua rede.

## O que fazer

1. Primeiro tente a função integrada para contornar censura no Signal (Configurações do Signal → Privacidade → Avançado → Contorno de censura), se ela estiver disponível no seu aparelho.
2. No computador, abra o Proxy Workbench, escolha **Internet**, pressione **Conectar** e ative **Todo o computador** ([Escolher o que passa pela VPN](whole-computer.pt.md)) para que o Signal Desktop e as chamadas por UDP passem pela VPN.
3. No celular, abra um link de proxy do Signal (`https://signal.tube/#...`) enviado por alguém de confiança e confirme no Signal ([Suporte de proxy do Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Rode o seu próprio proxy do Signal

1. Você precisa do Docker no Linux, de um domínio apontando para o servidor e de um certificado já criado para esse nome em `/etc/letsencrypt/live/`. Use um endereço com a porta TCP 443 livre. Qualquer pessoa que conseguir acessar essa porta pode usar o proxy para o Signal.
2. Troque os dois exemplos pelo endereço IPv4 e pelo domínio do seu servidor. Execute este comando no terminal do servidor:

   ```sh
   proxy-workbench chat-proxy signal --host 192.168.40.3 --domain relay.example.org --confirm
   ```

3. Confira o plano e digite `yes` para iniciar. Sem `--confirm`, você vê apenas o plano. Escaneie o código QR ou abra o link exibido no celular. Confirme no Signal. Compartilhe o link só em privado.
4. Para encerrar, desative o proxy no Signal e execute o comando exibido com `--stop`. Veja o [guia do servidor](../gateway/whatsapp-proxy.md) para renovar o certificado e o [projeto oficial do Signal](https://github.com/signalapp/Signal-TLS-Proxy) para as etapas de instalação dele.

## Em um celular Android

1. Abra o [Workbench VPN](phone-android.pt.md), toque em **Para quê: tudo** e escolha **Chamadas**.
2. Toque em **Conectar** e confira **Mais** → **Jogos e chamadas** se a qualidade da voz estiver instável.

O Signal protege mensagens e chamadas com criptografia de ponta a ponta, então um servidor proxy ou VPN não lê o conteúdo das mensagens, mas o proxy vê seu endereço IP. As chamadas do Signal precisam de TCP 443 e funcionam melhor quando UDP (incluindo as portas 3478 e 10000 para chamadas em grupo) está liberado ([Suporte do Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Se não funcionou

- As mensagens funcionam, mas as chamadas falham. O servidor pode bloquear UDP. Pressione **Outro servidor** no computador ou use **Jogos e chamadas** no Android.
- O Signal Desktop continua offline. Confira se **Todo o computador** está ativado.
- Um link de proxy TLS não conecta. Confirme com quem mantém o proxy ou mude para a VPN.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
