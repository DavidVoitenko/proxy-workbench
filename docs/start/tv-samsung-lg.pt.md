---
layout: guide
lang: pt
title: "TVs Samsung e LG pela VPN"
description: "Nosso app de VPN não instala em Tizen nem em webOS. Use o gateway doméstico ou um computador ou celular perto da TV."
entrance: open
order: 20.3
---

# TVs Samsung e LG pela VPN

[English](tv-samsung-lg.md)

As TVs Samsung usam Tizen e as TVs LG usam webOS. Nosso app não pode ser instalado nelas. Os ajustes de rede deixam digitar endereço, máscara, gateway e DNS ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), mas não têm menu de proxy HTTP, então não há onde digitar endereço e porta do nosso programa.

## Pelo gateway doméstico

**O que você precisa:** um computador Linux sempre ligado e conectado ao roteador por cabo. [Configure o gateway](home-gateway.pt.md) primeiro; ele mostra os quatro números para a TV.

1. Samsung: abra Configurações → Geral (ou Conexão) → Rede → Status da Rede → Configurações de IP. Mude Config. de IP e Config. de DNS para Digitar manualmente.
2. LG com webOS 6 ou mais recente: abra Todas as Configurações → Geral → Rede, escolha a conexão a cabo ou Wi-Fi e depois Editar (no Wi-Fi: Configurações avançadas de Wi-Fi). Desative Definir automaticamente. Em modelos antigos, comece por Todas as Configurações → Rede ou Conexão.
3. Digite o endereço IP, a máscara de sub-rede, o gateway e o DNS fornecidos pelo gateway e conecte.
4. Para voltar ao normal, coloque tudo em automático de novo.

Também [confira o IPv6](home-gateway.pt.md#verifique-o-ipv6) no roteador, senão parte do tráfego passa fora da VPN.

<a id="through-a-windows-computer"></a>

## Por um computador com Windows

A TV entra no Wi-Fi criado pelo próprio computador.

1. No Proxy Workbench, escolha **Internet**, pressione **Conectar**, abra **Todos os métodos e ajustes** e ative **Todo o computador**. Clique em **Sim** quando o Windows perguntar.
2. No Windows, abra Configurações → Rede e internet → Ponto de acesso móvel e ative.
3. Na TV, conecte-se a essa rede Wi-Fi.

Algumas versões do Windows compartilham a conexão comum fora da VPN. Se a TV ainda mostrar seu país de sempre, use o gateway ou um [cabo saindo do computador](xbox.pt.md#cabo-ethernet-entre-o-computador-com-windows-e-o-xbox).

## Espelhar a tela do computador ou celular

Assim o vídeo toca no seu aparelho, pela VPN dele, e a TV só mostra a imagem.

- Um cabo HDMI ligado ao computador é o jeito mais simples.
- Sem cabo: no Windows pressione [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display), no Mac use o [espelhamento de tela](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac), no celular use o [espelhamento Samsung](https://www.samsung.com/us/support/answer/ANS10001896/) ou o [espelhamento LG](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809). Nem todo modelo aceita cada opção.
- Espelhe a tela inteira. O botão de transmitir dentro do vídeo faz a TV carregar o vídeo sozinha, fora da VPN.
- A Samsung recomenda desligar a VPN se o espelhamento mostrar erro de ajuste de VPN. Nesse caso, use o cabo. Alguns serviços pagos bloqueiam o espelhamento.

O ponto de acesso do celular não ajuda: nosso app de celular compartilha a VPN por endereço e porta, e essas TVs não têm onde digitá-los.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
