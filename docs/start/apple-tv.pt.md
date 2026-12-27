---
layout: guide
lang: pt
title: "Apple TV pela VPN"
description: "Configure VPN na Apple TV (tvOS 17 ou mais recente) com um app grátis da App Store para seu próprio servidor, ou use o gateway doméstico em Linux sem instalar apps."
entrance: open
order: 20.8
---

# Apple TV pela VPN

[English](apple-tv.md)

Nosso app próprio não roda na Apple TV. Você tem duas opções principais: instalar um app grátis de VPN de terceiros na Apple TV (tvOS 17 ou mais recente) onde você adiciona seu próprio servidor ou nossa lista aberta, ou rodar nosso [gateway doméstico](home-gateway.pt.md) em um computador Linux com cabo de rede sem instalar nada na Apple TV.

## 1. App grátis da App Store na Apple TV (tvOS 17 ou mais recente)

Desde o [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes), a Apple TV HD e a Apple TV 4K aceitam apps nativos de VPN. Estes clientes são grátis na App Store e sem compras dentro do app (verificado na loja dos EUA; são feitos fora deste projeto e a disponibilidade depende do país da sua conta Apple):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), desenvolvedor Supernova Nebula LLC, tvOS 17.0 ou mais recente).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), desenvolvedor Flyfrog LLC, tvOS 17.6 ou mais recente).

Passos:

1. Abra a App Store na Apple TV e instale o **Karing** ou o **Happ - Proxy Utility for TV**. Confira o nome do desenvolvedor para não instalar uma cópia parecida.
2. Prepare um link para [seu próprio servidor](i-have-a-key.pt.md) ou copie o link de uma lista por país na [página de servidores](https://proxyworkbench.com/servers.pt.html).
3. Siga a tela de importação do app (pelo celular ou endereço web) para adicionar o link na Apple TV.
4. Inicie a conexão e aceite o pedido de VPN do tvOS.

Servidores grátis da lista aberta pertencem a desconhecidos que veem quais sites são abertos: não entre em contas sensíveis nem em bancos por eles ([É seguro?](is-it-safe.pt.md)).

## 2. Gateway doméstico em Linux (sem app na Apple TV)

Funciona em qualquer modelo de Apple TV, inclusive os mais antigos, sem mexer no roteador. Você precisa de um computador Linux sempre ligado, conectado ao roteador por cabo Ethernet e rodando Docker. Primeiro confira [se vai servir para mim](home-gateway.pt.md#vai-servir-para-mim).

1. Inicie o contêiner e rode o comando `steps` de [VPN para a casa inteira](home-gateway.pt.md#configuração).
2. Na Apple TV, abra **Ajustes → Rede** e selecione sua conexão **Wi-Fi** ou **Ethernet**.
3. Abra **Configurar IP**, escolha **Manual** e digite o endereço IP do aparelho, a máscara de sub-rede e o roteador (endereço do contêiner) mostrados por `steps`.
4. Abra **Configurar DNS**, escolha **Manual** e digite o endereço do contêiner.
5. Desative o IPv6 nas configurações do roteador para o tráfego não escapar do gateway só IPv4 ([conferir IPv6](home-gateway.pt.md#verifique-o-ipv6)).

Para voltar a Apple TV à internet normal, mude **Configurar IP** e **Configurar DNS** de volta para **Automático**.

## Outras opções

- **Espelhamento de tela inteira por AirPlay:** ligue a VPN em um Mac, iPhone ou iPad e espelhe a tela inteira para a Apple TV ([Apple AirPlay](https://support.apple.com/en-us/102661)). O botão AirPlay dentro de um reprodutor de vídeo pula a VPN porque a própria Apple TV baixa o vídeo.
- **Cabo HDMI ou roteador:** ligue um computador por HDMI ou configure um [roteador com seu próprio servidor](tv-console-router.pt.md#para-quem-entende-do-assunto-um-roteador).

Os modelos comuns da Apple TV não têm menu de proxy manual nas configurações de Wi-Fi; proxy manual no tvOS exige perfis de configuração MDM.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
