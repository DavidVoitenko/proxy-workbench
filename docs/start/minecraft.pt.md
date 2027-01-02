---
layout: guide
lang: pt
title: "Servidor de Minecraft recusa VPN ou proxy"
description: "Deixe o Minecraft sair direto enquanto outros apps ficam na VPN, no computador ou no Android."
entrance: open
order: 23
---

# Servidor de Minecraft recusa VPN ou proxy

[English](minecraft.md)

Um servidor multijogador de Minecraft recusa sua conexão quando a VPN ou o proxy está ligado.

Muitos servidores multijogador bloqueiam endereços conhecidos de VPN e proxy para impedir bots e quem tenta voltar após ser banido. A [Ajuda do Minecraft](https://help.minecraft.net/hc/en-us) também recomenda verificar VPNs, proxies, firewalls, NAT e portas quando o modo multijogador falha. Só crie uma exceção se você concordar em mostrar seu endereço IP ao servidor do jogo. Outros programas que usam o mesmo arquivo Java também podem sair fora da VPN.

## No computador

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Todos os métodos e ajustes**, depois **Escolher quais sites usam a conexão**.
3. No Windows ou no Linux, em **Apps sem VPN**, pressione **Escolher um aplicativo** e adicione o Minecraft Launcher e também o arquivo do jogo ou do Java que ele abre (veja [Um programa pela VPN](one-program.pt.md)).
4. Se o seu Mac não tiver seletor de aplicativo, escolha **Todos, exceto** e digite o domínio do servidor. Isso também cobre os subdomínios dele.
5. Pressione **Salvar**, reinicie o Minecraft e entre no servidor de novo.

## Em um celular Android

1. Abra o [Workbench VPN](phone-android.pt.md) e toque em **Mais**, depois em **Aplicativos que usam a VPN**.
2. Escolha **Todos, exceto os escolhidos** e desative o Minecraft. O servidor do jogo verá seu endereço. Se o Android bloquear conexões sem VPN, o jogo ficará sem internet.
3. Volte, toque em **Reconectar** se o app pedir e reinicie o Minecraft.

No computador, a lista de exceções fica pausada enquanto **Sempre ocultar meu endereço** estiver ativo. Siga sempre as regras de cada servidor sobre VPNs e proxies.

## Se não funcionou

- O servidor ainda recusa sua conexão. Confira se você adicionou o executável Java usado pelo Minecraft Launcher.
- O próprio Minecraft está bloqueado na sua rede. Deixe a VPN ligada, ative **Todo o computador** e tente **Outro servidor** ou o [seu próprio proxy](own-proxy.pt.md) em vez de excluir o jogo.
- Outros erros de multijogador. Confira se a versão do jogo combina com a do servidor e veja as dicas de conta ou firewall na [Ajuda do Minecraft](https://help.minecraft.net/hc/en-us).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
