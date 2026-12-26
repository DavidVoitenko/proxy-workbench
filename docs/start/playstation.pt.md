---
layout: guide
lang: pt
title: "PlayStation: PS5 e PS4 pela VPN"
description: "Digite o endereço e a porta de um celular Android ou computador nas configurações de rede do PlayStation."
entrance: open
order: 17
---

# PlayStation: PS5 e PS4 pela VPN

[English](playstation.md)

Não é possível instalar um app de VPN no PlayStation, mas as configurações de rede aceitam um proxy ([guia da Sony](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). O PlayStation não aceita redes somente IPv6. Um proxy é o endereço do seu celular ou computador, que envia o tráfego da Web do console pela VPN.

**O que você precisa:** um PS5 ou PS4 e um celular Android ou computador conectado ao mesmo Wi-Fi doméstico ou ponto de acesso do celular, ou ao mesmo roteador por cabo. Uma rede Wi-Fi para convidados separa os dispositivos e não funciona.

**O botão que você precisa: Compartilhar VPN** (Android)

## Com um celular Android

1. Conecte o **Workbench VPN** no celular por um servidor. O modo direto sem servidor não permite compartilhar. Veja como instalar o app: [Android](phone-android.pt.md).
2. Abra **Mais → Compartilhar VPN** e toque em **Ativar**. Deixe esta página aberta: **Endereço** e **Porta** aparecem logo abaixo das instruções. A porta geralmente é `8899`.
3. Conecte o PlayStation ao mesmo Wi-Fi, ao ponto de acesso do celular ou ao mesmo roteador doméstico com um cabo LAN.
4. Abra as configurações de proxy no console:
   - No PS5, acesse Configurações → Rede → Configurações → Configurar conexão com a Internet. Selecione sua rede Wi-Fi ou LAN, pressione o botão Options no controle DualSense, escolha Configurações avançadas e abra Servidor proxy.
   - No PS4, acesse Configurações → Rede → Configurar conexão com a Internet, escolha Usar Wi-Fi ou Usar um cabo LAN e depois Personalizado. Deixe Configurações de endereço IP em Automático, Nome do host DHCP em Não especificar, Configurações DNS em Automático e Configurações MTU em Automático até aparecer Servidor proxy.
   - Se algum nome mudar após uma atualização do sistema, abra as configurações da rede salva e procure Servidor proxy.
5. Escolha Usar e digite o endereço e a porta mostrados no celular. O PlayStation não tem campos de login nem senha para o proxy.
6. Inicie Testar conexão com a Internet no console. O celular perguntará se o dispositivo é seu: toque em **Sim, permitir**. Inicie Testar conexão com a Internet novamente.

**Como confirmar que funciona:** o teste de conexão do PlayStation é concluído, o endereço do console aparece em **Aparelhos autorizados** no celular e a loja ou o vídeo abre no país da VPN.

## Com um computador

1. Abra o Proxy Workbench no computador e escolha **Internet** à esquerda. Ainda não tem o app? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Pressione **Conectar**.
2. Pressione **Todos os métodos e ajustes → Conectar um celular, uma TV, um console ou um roteador**, depois **TV e console**, **Console ou TV com configuração de proxy** e **Mostrar endereço e porta**. Nessa página aparecem **Endereço** e **Porta**. A porta geralmente é `8888`, `8080` ou `3128`. Em uma rede Wi-Fi pública sem senha, o app pergunta antes porque outras pessoas também usam essa rede.
3. Digite esse endereço e essa porta no PS5 ou PS4, no mesmo menu Servidor proxy, e escolha Usar.
4. Inicie Testar conexão com a Internet no PlayStation. Pressione **Sim, permitir** no computador e repita o teste de conexão no console.

**Como confirmar que funciona:** o computador mostra **Está funcionando pelo computador.** ao lado do endereço do console, e o teste do PlayStation é concluído.

## O que passa pela VPN e como voltar

- A PlayStation Store, os apps de vídeo e os downloads de jogos passam pela VPN, somente por TCP.
- Os jogos online usam principalmente UDP, que passa fora do proxy. Para jogar online, você precisa de [seu próprio servidor](i-have-a-key.pt.md) em um roteador, ou de uma [VPN para toda a casa](home-gateway.pt.md) em um computador Linux ligado por cabo com seu próprio servidor (servidores grátis servem para loja, vídeo e downloads, não para jogar online com amigos). Veja [TV, videogame ou roteador](tv-console-router.pt.md).
- No celular Android, a autorização vale só para a sessão atual. Se a VPN ou o Wi-Fi cair, o compartilhamento para automaticamente. Toque em **Desconectar** ao lado do dispositivo ou em **Desativar** para encerrar.
- No computador, o acesso continua salvo na mesma rede doméstica após reiniciar, para até 8 dispositivos ao mesmo tempo. Use **Remover** ao lado do dispositivo ou **Desativar para todos** para encerrar.
- Quando o compartilhamento parar ou o computador estiver desligado, o PlayStation ficará sem internet. Abra o mesmo menu Servidor proxy e selecione Não usar.

## Se não funcionou

- **O celular ou computador não pergunta nada.** O console precisa estar na mesma rede doméstica, não no Wi-Fi para convidados. Permita conexões de entrada se o firewall do computador perguntar.
- **Funcionou, mas parou.** O roteador pode ter dado outro endereço ao celular ou computador, ou o compartilhamento no celular pode ter parado. Confira a tela e digite no console o endereço e a porta atuais.
- **A loja abre, mas o jogo online não.** O tráfego de jogos por UDP passa fora do proxy. Para jogar online, você precisa de um roteador com seu próprio servidor.
- **Não há internet depois de desativar o compartilhamento.** No PlayStation, volte ao menu Servidor proxy e selecione Não usar.

Algo não funcionou? Pergunte a uma IA ou [escreva para o projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
