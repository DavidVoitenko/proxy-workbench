---
layout: guide
lang: pt
title: "VPN grátis para Android sem cadastro"
description: "Instale o Workbench VPN no Android 8 ou mais recente sem conta, sem anúncios e com permissões mínimas, direto pelo APK."
entrance: open
order: 63
---

# VPN grátis para Android sem cadastro

[English](free-vpn-android.md)

O **Workbench VPN** é um app grátis e de código aberto (GPL-3.0) para celulares e tablets com Android 8 ou mais recente. Não pede conta, não mostra anúncios, não precisa de computador e conecta com um toque.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pt.html">Baixar o Proxy Workbench</a></p>

## Como instalar e conectar no Android

1. No celular, abra a [página de download](https://proxyworkbench.com/download.pt.html#android) e baixe o arquivo `.apk`. O `ARM64` serve para quase todo celular atual; aparelhos antigos e algumas TV boxes precisam do `ARMv7`.
2. Abra o arquivo. Permita que o navegador instale apps quando o Android pedir e toque em **Instalar**.
3. Abra o **Workbench VPN**, toque em **Começar** e depois em **Conectar**. Leia o aviso sobre servidores grátis e escolha **Entendi, conectar** ou **Sem servidores de outras pessoas**.
4. Confirme o pedido de VPN do Android. Quando aparecer **Conectado**, abra o site ou app de que precisa.
5. Depois, abra as configurações do Android, pesquise “apps desconhecidos” e desative a permissão de instalação para o navegador.

Guia completo com **Países**, **Para quê** (Vídeo, Chamadas, Jogos, IA), proteção **Selada** e **Dupla**, e **Compartilhar VPN**: [guia para celular Android](phone-android.pt.md). Servidores grátis pertencem a desconhecidos: evite banco e senhas por eles ([É seguro?](is-it-safe.pt.md)).

## Por que o app é um APK em vez de estar no Google Play?

O app é publicado no GitHub Releases como um APK assinado com somas de verificação SHA-256, sem conta de loja e sem anúncios. Baixe sempre apenas pela página de download do projeto, nunca por chats. Se o Android exigir verificação de desenvolvedor para apps não verificados, você também pode [instalar por cabo USB](phone-android.pt.md#by-cable).

## De qual versão do Android e de quais permissões ele precisa?

Precisa de Android 8 ou mais recente. Pede só a permissão de VPN, a câmera apenas ao ler um código QR e permissão para instalar as próprias atualizações. Nunca pede contatos, localização, arquivos nem mensagens ([permissões explicadas](android-permissions.pt.md)).

## Como deixar o app do banco fora da VPN?

Abra **Mais → Aplicativos que usam a VPN** e desative o app do seu banco na lista. Você também pode pesquisar apps pelo nome e deixar Android Auto, SMS/RCS ou chamadas por Wi-Fi fora da VPN.

## Se não funcionou

- **A Samsung bloqueia a instalação.** Desative o **Bloqueador Automático** em **Configurações → Segurança e privacidade** durante a instalação e ative-o de novo depois.
- **“Houve um problema ao analisar o pacote.”** Confira em **Configurações → Sobre o telefone**: é necessário Android 8 ou mais recente. Celulares antigos podem usar uma VPN compartilhada de um computador ([detalhes](tv-console-router.pt.md)).
- **“App não instalado porque não é compatível com seu celular.”** Tente o APK `ARMv7` na página de download (ou `x86-64` em Chromebook ou emulador).
- **Outra VPN está ativa.** O Android permite apenas uma VPN por vez. Desconecte o outro app primeiro.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
