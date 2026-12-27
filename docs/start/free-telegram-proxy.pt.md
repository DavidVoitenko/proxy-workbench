---
layout: guide
lang: pt
title: "Proxy grátis funcionando para o Telegram"
description: "Faça o Telegram funcionar com uma ponte local sem servidores de desconhecidos, proxies SOCKS5 grátis verificados a cada 3 horas ou VPN com um botão."
entrance: open
order: 7.5
---

# Proxy grátis funcionando para o Telegram

[English](free-telegram-proxy.md)

No Proxy Workbench você tem três opções: uma ponte local no computador sem servidor de terceiros, proxies SOCKS5 grátis verificados da [página de servidores](https://proxyworkbench.com/servers.pt.html#links-proxies) ou do app, ou a VPN completa com um botão.

**O botão de que você precisa: Ativar para o Telegram**

## 1. Ponte local no computador (sem servidor de terceiros)

A melhor opção para mensagens no computador sem mandar tráfego por desconhecidos:

1. Abra o Proxy Workbench e escolha **Internet**.
2. Abra **Todos os métodos e ajustes → Formas grátis: sem servidor, Telegram → Telegram**.
3. Pressione **Ativar para o Telegram** e depois **Abrir no Telegram**.
4. No Telegram, pressione **Connect Proxy** (`127.0.0.1`). Deixe o Proxy Workbench aberto enquanto conversa.

Passos completos e como desativar depois: [Faça o Telegram voltar](telegram.pt.md).

## 2. Proxies SOCKS5 grátis verificados

- **Na página ao vivo:** abra [servers.pt.html](https://proxyworkbench.com/servers.pt.html#links-proxies) e copie `proxies/socks5.txt` (atualizado a cada 3 horas pelas verificações do GitHub; use o link **espelho** se o GitHub não abrir). Cole um endereço nas configurações de proxy do Telegram.
- **No app de computador:** escolha **Teste → Mais configurações**, selecione **Página web do Telegram** em **Para que precisa do proxy?** e pressione **Procurar**. Pressione **Copiar** para obter a lista de endereços que funcionam, ou ative **Gateway** (`127.0.0.1:8899`) e pressione **Abrir no Telegram Desktop**. Veja [Encontre proxies gratuitos](find-free-proxies.pt.md) e [Um endereço para o meu programa](one-address.pt.md).
- **No celular Android:** no **Workbench VPN**, abra **Mais → Proxies gratuitos → Encontrar proxies**, filtre por **SOCKS5**, copie um endereço e cole nas configurações de proxy do Telegram.

## Falando francamente sobre proxies grátis para o Telegram

- **Chamadas de voz e vídeo:** marcar **Página web do Telegram** testa só a página pública na web, não chamadas. A maioria dos proxies SOCKS5 grátis e o gateway local não passam UDP. Para chamadas, conecte com um botão e ative [**Todo o computador**](whole-computer.pt.md) (ou use o **Workbench VPN** no Android com um servidor que passe UDP).
- **Vida curta:** proxies grátis param de funcionar rápido. Teste de novo logo antes de usar.
- **Segurança:** desconhecidos controlam os proxies grátis. O Proxy Workbench nunca pede código de login nem senha do Telegram ([FAQ do Telegram](https://telegram.org/faq)). O próprio Telegram criptografa suas mensagens, como sempre.
- **Seus próprios proxies:** se você tem uma lista própria de SOCKS5 ou MTProto, veja [Transferir ajustes pessoais de SOCKS5 e MTProto](../gateway/telegram-profile.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
