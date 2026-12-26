---
layout: guide
lang: pt
title: "Xbox pela VPN: ponto de acesso, cabo ou roteador"
description: "O Xbox não tem configuração de proxy. Use o ponto de acesso do Windows, um cabo ligado ao computador ou um roteador."
entrance: open
order: 19
---

# Xbox pela VPN: ponto de acesso, cabo ou roteador

[English](xbox.md)

O Xbox Series X|S e o Xbox One não têm configuração de proxy no menu de rede. Em Configurações → Geral → Configurações de rede → Configurações avançadas, há apenas IP, DNS, endereço MAC alternativo, porta alternativa e etiquetas de QoS. Não dá para digitar um endereço e uma porta de um celular ou computador. Use um computador com Windows e a VPN para todo o computador, ou um roteador.

**O que você precisa:** um Xbox Series X|S ou Xbox One e um computador com Windows executando o Proxy Workbench ou um roteador com seu próprio servidor.

**O botão que você precisa: Todo o computador**

## Ponto de acesso móvel no computador com Windows

1. Abra o Proxy Workbench no Windows e escolha **Internet** à esquerda. Ainda não tem o app? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Pressione **Conectar**.
2. Abra **Todos os métodos e ajustes** e ative **Todo o computador**. Pressione **Sim** quando o Windows pedir permissão e aguarde aparecer **Todos os navegadores e apps**. Veja [como escolher o que passa pela VPN](whole-computer.pt.md).
3. No Windows, abra Configurações → Rede e Internet → Ponto de acesso móvel. Escolha a conexão de internet para compartilhar, selecione Wi-Fi, anote o nome e a senha da rede e ative o Ponto de acesso móvel.
4. No Xbox, pressione o botão Xbox e abra Perfil e sistema → Configurações → Geral → Configurações de rede. Conecte-se à rede Wi-Fi do Windows.

Em algumas versões do Windows, o Ponto de acesso móvel compartilha diretamente o adaptador Wi-Fi ou Ethernet, sem usar o túnel da VPN. Verifique se a loja ou os apps do Xbox veem o país da VPN. Se o Xbox ainda mostrar seu endereço ou região habitual, use o método do cabo Ethernet ou um roteador abaixo.

## Cabo Ethernet entre o computador com Windows e o Xbox

1. Conecte o Xbox ao computador com Windows usando um cabo Ethernet. Deixe **Todo o computador** ativado no Proxy Workbench.
2. No Windows, pressione Win+R, digite `ncpa.cpl` e pressione Enter. Abra as Propriedades do adaptador de rede VPN ativo, acesse a guia Compartilhamento, permita que outros usuários da rede se conectem à internet deste computador e escolha o adaptador Ethernet ligado ao Xbox.
3. No Xbox, abra Perfil e sistema → Configurações → Geral → Configurações de rede → Configurações avançadas. Deixe as configurações de IP e DNS em Automático.

## Um roteador

Essa é a opção mais confiável para o Xbox, e o computador pode ficar desligado. Você precisa de [seu próprio servidor](i-have-a-key.pt.md). No Proxy Workbench, abra **Todos os métodos e ajustes → Conectar um celular, uma TV, um console ou um roteador** → **Roteador** e salve um arquivo para WireGuard ou OpenClash. Veja [TV, videogame ou roteador](tv-console-router.pt.md) e [configuração do roteador](../phone/other-devices.md#router).

Se você tiver um computador Linux sempre ligado e conectado ao roteador por cabo Ethernet com Docker, também pode usar a [VPN para toda a casa](home-gateway.pt.md): aponte o IP, o Gateway e o DNS do Xbox para esse contêiner sem mexer no roteador. Para jogos online e bate-papo por voz via UDP, seu próprio servidor continua melhor do que um servidor grátis.

## Xbox Cloud Gaming

De acordo com os [requisitos da Microsoft](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming), o jogo na nuvem precisa de pelo menos 20 Mbps de velocidade de download (até 18 Mbps para 1080p e até 30 Mbps para 1440p), baixa latência e pouca perda de pacotes por cabo Ethernet ou Wi-Fi de 5 GHz. No computador, confira [Velocidade e endereço](check-connection.pt.md); no Android, abra **Mais → Jogos e chamadas** e **Mais → Velocidade e endereço** ([Android](phone-android.pt.md)). Servidores grátis raramente mantêm um fluxo estável; use [seu próprio servidor](i-have-a-key.pt.md).

## Como verificar se está funcionando

Execute Testar conexão de rede nas Configurações de rede do Xbox e abra a loja ou um app de vídeo. Se a loja ou o serviço mostrar o país da VPN, e não seu endereço habitual, o tráfego está passando pela VPN.

## O que passa pela VPN e como voltar

- Quando o túnel do Windows ou o roteador encaminha o tráfego do Xbox, a loja, os apps de vídeo e os downloads passam pela VPN.
- Os jogos online e o bate-papo em grupo usam UDP. Em servidores grátis, o UDP pode ser lento ou resultar em NAT restrito. Para jogar online por UDP, um roteador com seu próprio servidor é a opção mais confiável.
- O Xbox não tem uma configuração de proxy para desativar. Quando terminar, desative o Ponto de acesso móvel ou o compartilhamento de internet no Windows e conecte o Xbox de novo ao Wi-Fi ou roteador de casa.

## Se não funcionou

- **O Xbox ainda mostra seu endereço habitual.** O Ponto de acesso móvel do Windows pode ter ignorado o adaptador VPN. Compartilhe a conexão do adaptador VPN por um cabo Ethernet ou use um roteador.
- **O jogo online ou o bate-papo por voz falha.** Muitas vezes, o motivo é o UDP ou o NAT de um servidor grátis. Tente outro servidor ou use seu próprio servidor em um roteador.
- **Não há internet depois de desconectar o cabo.** Conecte o Xbox de novo ao Wi-Fi de casa e confira se as configurações de IP e DNS estão em Automático.

Algo não funcionou? Pergunte a uma IA ou [escreva para o projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
