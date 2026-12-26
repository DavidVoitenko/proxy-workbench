---
layout: guide
lang: pt
title: "VPN grátis no iPhone pelo Telegram Mini App"
description: "Como nossa página de um toque para iPhone funciona no Safari e dentro do Telegram, por que o Safari abre antes do app de VPN e o que fazer se o Telegram estiver bloqueado."
entrance: open
order: 14.8
---

# VPN grátis no iPhone pelo Telegram Mini App

[English](iphone-telegram.md)

O Telegram não consegue ligar uma VPN no iPhone sozinho: a Apple permite isso apenas para aplicativos instalados. Um Telegram Mini App não consegue nem abrir outro aplicativo diretamente, porque o Telegram só deixa abrir links normais `http` e `https`.

Nossa [página de VPN no iPhone](https://proxyworkbench.com/iphone.pt.html) funciona tanto direto no Safari quanto como um Telegram Mini App, sem servidor nem backend de bot.

## Como conectar

1. Abra a [página de VPN no iPhone](https://proxyworkbench.com/iphone.pt.html) (ou abra pelo bot do projeto dentro do Telegram assim que estiver publicado).
2. Escolha **Karing**, **Hiddify** ou **Happ** e instale pela App Store se ainda não tiver.
3. Escolha um país (evite o seu próprio país) ou deixe **All countries**.
4. Toque em **Add to Karing** (ou no aplicativo escolhido).
   - No **Safari**, o navegador pede para abrir o aplicativo na hora.
   - No **Telegram**, o Safari abre primeiro com um botão. Toque em **Abrir** lá e confirme no aviso.
5. Confirme a adição da assinatura no aplicativo e pressione conectar. Na primeira vez, o iPhone pede permissão para a configuração de VPN: toque em **Permitir** e digite sua senha de desbloqueio.

Para capturas de tela passo a passo e solução de problemas de cada aplicativo, veja [VPN grátis no iPhone sem computador](iphone-without-computer.pt.md), a [tabela de cinco aplicativos grátis](iphone-apps.pt.md) e o [seletor de método para iPhone](iphone.pt.md).

## Segurança e privacidade

- Desconhecidos operam os servidores gratuitos e veem quais sites você abre. Não digite senhas nem abra seu banco por eles.
- **Outras pessoas fazem os aplicativos.** Confira o nome do desenvolvedor na App Store (Supernova Nebula LLC para Karing, Holistic Resilience para Hiddify, Flyfrog LLC para Happ).
- **Nada é lido do Telegram.** Nossa página não carrega script externo de `telegram.org`. Quando aberta dentro do Telegram, ela remove os dados de inicialização do Telegram (nome, ID da conta e idioma) do endereço da página imediatamente, nunca os lê e não envia nada ao projeto. O GitHub vê seu endereço IP ao carregar a página e a lista de servidores, como qualquer site.

## O Telegram não abre?

Um Mini App não carrega quando o próprio Telegram está bloqueado. Abra a [página de VPN no iPhone](https://proxyworkbench.com/iphone.pt.html) diretamente no Safari ou veja [Proxy grátis funcionando para o Telegram](free-telegram-proxy.pt.md) para proxies SOCKS5 gratuitos e a ponte local no computador.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
