---
layout: guide
lang: pt
title: "Faça o Telegram voltar"
description: "Ative as mensagens do Telegram sem servidor nem conta adicional enquanto o aplicativo estiver aberto."
entrance: open
order: 7
---

# Faça o Telegram voltar

[English](telegram.md)

No computador, você não precisa de servidor. O aplicativo inicia um web-proxy local em `127.0.0.1` (MTProto/SOCKS5) e leva o Telegram por TLS WebSocket até a entrada web oficial (`web.telegram.org`, [transportes MTProto do Telegram](https://core.telegram.org/mtproto/mtproto-transports)), sem servidores de outras pessoas. Quando há um contorno sem servidor ativo, o aplicativo direciona a entrada web por ele; se os endereços web falharem enquanto a VPN estiver conectada, ele recorre à VPN em execução. Seu provedor pode ver esse endereço. Como sempre, o Telegram protege suas mensagens com criptografia. Esta forma serve para mensagens. Para chamadas, [conecte com um botão](connect.pt.md) e ative [**Todo o computador**](whole-computer.pt.md). Prefere um proxy SOCKS5 verificado? Veja [proxies gratuitos que funcionam para o Telegram](free-telegram-proxy.pt.md).

**O botão de que você precisa: Ativar para o Telegram**

## No computador

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Todos os métodos e ajustes**, depois **Formas grátis: sem servidor, Telegram** e **Telegram**.
3. Pressione **Ativar para o Telegram**. Quando o botão mudar para **Abrir no Telegram**, pressione-o de novo.
4. O Telegram mostra uma pequena janela sobre um servidor proxy com o endereço `127.0.0.1`. Esse é o seu computador. Pressione **Conectar Proxy**.
5. Em alguns segundos, as conversas começam a atualizar.

<img src="../assets/screenshots/open/telegram-on.pt.webp" alt="Telegram ativo, com o botão Abrir no Telegram" width="440">

**É bom saber.** O Proxy Workbench nunca pede o código nem a senha da sua conta do Telegram.

Deixe o aplicativo aberto enquanto usa o Telegram. Você pode fechar a página no navegador: ele funciona até você sair do aplicativo (no Mac, pelo menu ao lado do relógio; no Windows, com **Sair do Proxy Workbench** no menu Iniciar). Depois de cada vez que abrir o aplicativo, ative-o aqui novamente. Isso só funciona no Telegram deste computador.

## Em um celular Android

1. Abra o [Workbench VPN](phone-android.pt.md) e toque em **Conectar**.
2. Espere aparecer **Conectado** e confira a linha abaixo. Ela mostra um país? Então o Telegram passa por um servidor. Abra o Telegram.
3. A linha diz **Sem servidor**? Outros sites podem abrir, mas o Telegram talvez não. Toque em **Países**, escolha um país e conecte de novo: agora o aplicativo usa apenas servidores.

No iPhone, escolha uma destas [três maneiras](phone-iphone.pt.md).

## Quando não precisar mais

No Telegram, abra **Configurações → Avançado → Tipo de conexão** e escolha **Desativar proxy**. Se excluir o Proxy Workbench sem fazer isso, o Telegram continuará tentando se conectar pelo proxy.

## Se não funcionou

- **O Telegram continua tentando se conectar.** No aplicativo, pressione **Desativar**, depois **Ativar para o Telegram** e **Abrir no Telegram** de novo.
- **O Telegram parou depois que você fechou o aplicativo ou reiniciou o computador.** Abra o aplicativo, volte ao mesmo lugar e pressione **Ativar para o Telegram**. O Telegram se conecta de novo sozinho. Ou desative o proxy como explicado acima.
- **Nada resolveu.** Talvez a sua rede também bloqueie o site do Telegram. Nesse caso, [conecte com um botão](connect.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
