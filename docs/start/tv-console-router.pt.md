---
layout: guide
lang: pt
title: "TV, videogame ou roteador"
description: "Use a VPN na TV, no PlayStation, no Switch, no Xbox ou em toda a casa."
entrance: open
order: 18
---

# TV, videogame ou roteador

[English](tv-console-router.md)

Nem sempre dá para instalar uma VPN em um videogame ou uma TV. Seu computador, celular Android ou roteador pode ajudar. Encontre seu aparelho.

| Aparelho | O que ajuda | O computador precisa ficar ligado? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.pt.md), [Nintendo Switch e Switch 2](nintendo-switch.pt.md), TV com configuração de proxy | Um endereço do celular Android ou do computador | Sim (ou um celular) |
| [Android TV, Google TV, aparelhos e Fire TV](android-tv.pt.md) | Nosso aplicativo direto na TV | Não |
| [Xbox](xbox.pt.md), [TVs sem Android (Samsung, LG)](android-tv.pt.md#tvs-sem-android-samsung-lg-e-outras) | Um ponto de acesso do Windows, um cabo ligado ao computador ou um roteador | Sim, ou use um roteador |
| Tudo em casa | Um roteador e seu próprio servidor | Não |

Guias rápidos por aparelho: [PlayStation](playstation.pt.md) · [Nintendo Switch](nintendo-switch.pt.md) · [Xbox](xbox.pt.md) · [Android TV, Samsung e LG](android-tv.pt.md).

## PlayStation, Nintendo Switch ou TV com configuração de proxy

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Pressione **Conectar**.
2. Pressione **Celular e outros dispositivos**, depois **TV e console** e **Console ou TV com configuração de proxy**.
3. Pressione **Mostrar endereço e porta**.
4. No videogame, abra as configurações de rede, escolha sua rede de casa, ative o servidor proxy e digite esse endereço e a porta. Deixe o nome de usuário e a senha em branco.
5. Inicie o teste de internet no videogame. O computador pergunta se o aparelho é seu: pressione **Sim, permitir**.
6. Faça o teste mais uma vez no videogame.

A loja, os vídeos e os downloads passam a usar o computador. Na maioria dos casos, os jogos online não passam por ele; para isso, você precisa de um roteador. Quando desligar o computador, desative também o proxy no videogame, ou ele ficará sem internet.

## Usar um celular Android

Em uma Android TV ou caixa de TV, instale o Workbench VPN direto na TV. Para um PlayStation, Switch, outra TV ou tablet na mesma rede Wi-Fi ou no ponto de acesso do celular, o celular pode compartilhar a VPN:

1. Conecte o Workbench VPN no celular a um servidor. O modo de desvio direto não permite compartilhar.
2. Abra **Compartilhar VPN com a TV** e ative o compartilhamento. A página mostra um endereço e uma porta locais.
3. Na TV, no videogame ou no tablet, abra as configurações de rede, conecte-se à mesma rede Wi-Fi ou ao ponto de acesso, escolha um proxy manual e informe o endereço e a porta. Deixe o nome de usuário e a senha em branco.
4. Quando o aparelho se conectar, o celular perguntará se ele é seu. Toque em **Sim, permitir**. O aparelho só fica autorizado durante esta sessão.

A loja, os vídeos e os downloads passam pelo celular. Os jogos online e os aplicativos que ignoram o proxy do aparelho não passam por ele. O compartilhamento para automaticamente quando a VPN ou o Wi-Fi cai. Você também pode desconectar qualquer aparelho autorizado a qualquer momento. Depois, desative o proxy na TV ou no videogame para que volte a ter internet.

## Outra TV ou um Xbox

- Conecte o computador à TV com um cabo HDMI e abra o vídeo no computador.
- O botão para transmitir um vídeo não resolve: nesse caso, a TV carrega o vídeo sem passar pela VPN. Espelhe a tela inteira.
- O Xbox não tem configuração de proxy. Para ele, só funciona com um roteador.

## Para quem entende do assunto: um roteador

O roteador precisa de [um servidor seu](i-have-a-key.pt.md). Servidores gratuitos param de funcionar com frequência; aí, a casa inteira fica sem internet. Em **Celular e outros dispositivos → Roteador**, o aplicativo cria um arquivo para um roteador com WireGuard ou OpenClash e explica o que fazer com ele.

## Se não funcionou

- **O computador não pergunta nada.** O videogame precisa estar na mesma rede de casa. Uma rede de convidados mantém os aparelhos separados. Se o computador perguntar sobre conexões de entrada, permita-as.
- **Funcionou, mas parou.** O roteador deu outro endereço ao computador. A página mostra o novo endereço: digite-o no videogame.

Algo não funcionou? Pergunte a uma IA ou [escreva para o projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
