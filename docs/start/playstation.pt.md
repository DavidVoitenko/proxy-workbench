---
layout: guide
lang: pt
title: "PlayStation: PS5 e PS4 pela VPN"
description: "Digite o endereço e a porta de um celular Android ou computador nas configurações de rede do PlayStation."
entrance: open
order: 18.1
---

# PlayStation: PS5 e PS4 pela VPN

[English](playstation.md)

Não dá para instalar um app de VPN no PlayStation, mas as configurações de rede aceitam um proxy. Use um celular Android ou computador na mesma rede doméstica.

**O botão que você precisa: Compartilhar VPN com a TV** (Android)

## Com um celular Android

1. Conecte o **Workbench VPN** no celular por um servidor. O modo sem servidor não permite compartilhar. Veja como instalar o app: [Android](phone-android.pt.md).
2. Abra **Mais → Compartilhar VPN com a TV** e toque em **Ativar**. A tela mostra um endereço e uma porta. Deixe essa página aberta.
3. Conecte o PlayStation à mesma rede Wi-Fi, ao ponto de acesso do celular ou ao mesmo roteador doméstico com um cabo de rede.
4. Abra as configurações de proxy no console:
   - No PS5, vá a Configurações → Rede → Configurações → Configurar conexão com a Internet, escolha sua rede, pressione o botão Options no controle, abra Configurações avançadas e procure Servidor proxy.
   - No PS4, vá a Configurações → Rede → Configurar conexão com a Internet, escolha Wi-Fi ou Cabo LAN e depois Personalizado. Deixe IP, DHCP, DNS e MTU automáticos ou sem especificar até aparecer Servidor proxy.
   - Se o nome de uma opção mudar após uma atualização do sistema, abra as configurações da rede salva e procure Servidor proxy.
5. Escolha Usar e digite o endereço e a porta do celular. O PlayStation não tem campos de login nem de senha para o proxy.
6. Faça o teste de conexão com a Internet. No celular, quando aparecer a pergunta se o aparelho é seu, toque em **Sim, permitir**. Repita o teste no PlayStation.

## Com um computador

1. Abra o Proxy Workbench no computador e escolha **Internet** à esquerda. Ainda não tem o app? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Pressione **Conectar**.
2. Pressione **Celular e outros dispositivos**, depois **TV e console**, **Console ou TV com configuração de proxy** e **Mostrar endereço e porta**.
3. Digite esse endereço e essa porta no PS5 ou PS4, no mesmo menu Servidor proxy.
4. Faça o teste de conexão com a Internet no PlayStation. No computador, pressione **Sim, permitir** e repita o teste no console.

## O que passa pela VPN e como voltar

- A PlayStation Store, os apps de vídeo e os downloads de jogos passam pela VPN.
- Os jogos online usam principalmente UDP e passam fora do proxy. Para isso, você precisa de um roteador com [seu próprio servidor](i-have-a-key.pt.md). Veja [TV, videogame ou roteador](tv-console-router.pt.md).
- A autorização no celular vale só para a sessão atual. Se a VPN ou o Wi-Fi cair, o compartilhamento para automaticamente.
- Quando o compartilhamento parar ou o computador desligar, o PlayStation ficará sem internet. No mesmo menu de rede, mude Servidor proxy para Não usar.

## Se não funcionou

- **O celular ou computador não pergunta nada.** O console precisa estar na mesma rede doméstica. Uma rede para convidados separa os aparelhos. Permita conexões de entrada se o computador perguntar.
- **Funcionou, mas parou.** O roteador pode ter dado outro endereço ao celular ou computador, ou o compartilhamento no celular pode ter parado. Confira o endereço e digite-o de novo.
- **A loja abre, mas o jogo online não.** O tráfego de jogos por UDP passa fora do proxy. Para jogar online, você precisa de um roteador.

Algo não funcionou? Pergunte a uma IA ou [escreva para o projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
