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

Nem sempre dá para instalar uma VPN em um videogame ou uma TV. Seu computador ou roteador pode ajudar. Encontre seu aparelho.

| Aparelho | O que ajuda | O computador precisa ficar ligado? |
| --- | --- | --- |
| PlayStation, Nintendo Switch, TV com configuração de proxy | Um endereço do computador | Sim |
| Xbox, outras TVs | Um cabo ligado ao computador ou um roteador | Sim, ou use um roteador |
| Tudo em casa | Um roteador e seu próprio servidor | Não |

## PlayStation, Nintendo Switch ou TV com configuração de proxy

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Pressione **Conectar**.
2. Pressione **Celular e outros dispositivos**, depois **TV e console** e **Console ou TV com configuração de proxy**.
3. Pressione **Mostrar endereço e porta**.
4. No videogame, abra as configurações de rede, escolha sua rede de casa, ative o servidor proxy e digite esse endereço e a porta. Deixe o nome de usuário e a senha em branco.
5. Inicie o teste de internet no videogame. O computador pergunta se o aparelho é seu: pressione **Sim, permitir**.
6. Faça o teste mais uma vez no videogame.

A loja, os vídeos e os downloads passam a usar o computador. Na maioria dos casos, os jogos online não passam por ele; para isso, você precisa de um roteador. Quando desligar o computador, desative também o proxy no videogame, ou ele ficará sem internet.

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
