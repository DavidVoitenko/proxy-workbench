---
layout: guide
lang: pt
title: "Spotify pelo Proxy Workbench"
description: "Informe o endereço de proxy local no Spotify no computador ou conecte o Spotify no Android."
entrance: open
order: 25
---

# Spotify pelo Proxy Workbench

[English](spotify.md)

O Spotify não abre na sua rede, ou você quer que só o aplicativo do Spotify no computador use o Proxy Workbench.

## No computador

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Todos os métodos e ajustes** e depois **Escolher quais sites usam a conexão**.
3. Se você concordar que outros aplicativos continuem usando a conexão normal e possam mostrar seu endereço, escolha **Só programas que eu configurar** e pressione **Salvar**. Se outros aplicativos também precisarem da VPN, mantenha o modo normal (veja [Um programa pela VPN](one-program.pt.md)).
4. Escolha um **País**, se precisar. Pressione **Conectar**.
5. Abra **Detalhes** e copie o **Endereço local** (`127.0.0.1` e o número da porta).
6. No aplicativo Spotify para computador, abra o menu do perfil → Configurações, role até Configurações de proxy, escolha HTTP ou SOCKS5, informe `127.0.0.1` e essa porta, e reinicie o Spotify.

## Em um celular Android

O Spotify no Android não tem campo de proxy. Abra o [Workbench VPN](phone-android.pt.md), escolha um país compatível em **Países** e toque em **Conectar**.

## O que dizem as regras do Spotify

O artigo [Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) avisa que VPNs ou proxies podem causar um erro de proteção e pede para desativá-los. O país da sua conta fica ligado ao local de cadastro e à forma de pagamento ([Configurações de país ou região do Spotify](https://support.spotify.com/us/article/country-region-settings/)). Não digite sua senha do Spotify nem os dados do cartão por servidores públicos gratuitos ([É seguro?](is-it-safe.pt.md)).

## Se não funcionou

- O Spotify diz que não consegue processar a solicitação. Pressione **Outro servidor** ou tente [seu próprio proxy](own-proxy.pt.md) se um endereço compartilhado estiver marcado como suspeito.
- Não aparece seção de proxy ou ela não funciona. Volte o proxy do Spotify para Sem proxy ou Detectar automaticamente, depois mude o Proxy Workbench de volta para **Tudo** e ative **Todo o computador** ([Escolher o que passa pela VPN](whole-computer.pt.md)).
- O Spotify para de funcionar depois que você fecha o Proxy Workbench. Volte as configurações de proxy do Spotify para Detectar automaticamente ou Sem proxy quando o aplicativo não estiver rodando.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
