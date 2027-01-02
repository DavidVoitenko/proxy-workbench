---
layout: guide
lang: pt
title: "Discord: voz e compartilhamento de tela"
description: "Corrija erros de voz do Discord em uma VPN com UDP e faça só o Discord passar pela VPN."
entrance: open
order: 33
---

# Discord: voz e compartilhamento de tela

[English](discord.md)

O chat do Discord não abre, a voz trava em RTC Connecting ou No Route, ou o compartilhamento de tela falha.

A página [Discord Voice Connection Errors](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) explica que a voz do Discord precisa de UDP e só funciona em VPNs compatíveis com UDP. Um proxy só para o navegador não leva o tráfego de voz do Discord.

## Só o Discord pela VPN (Windows e Linux)

1. Abra o Proxy Workbench e escolha **Internet**. Pressione **Todos os métodos e ajustes**, depois **Escolher quais sites usam a conexão**.
2. Só continue se outros programas puderem usar seu endereço real. Em **Programas**, escolha **Só estes programas pela VPN**, pressione **Escolher um aplicativo** e selecione o Discord (se as atualizações colocarem o programa em uma pasta de versão, escolha o executável do Discord dentro dela).
3. Ative **Computador inteiro, todos os programas (VPN)** para que o aplicativo consiga separar o tráfego por programa e transmitir UDP.
4. Pressione **Salvar**, depois **Conectar** ([Escolher o que passa pela VPN](whole-computer.pt.md)).

Se o seu Mac não tiver seleção por programa, ative **Todo o computador** para chamadas de voz ou use **Só os sites da minha lista** para o chat na web.

## Em um celular Android

1. Abra o [Workbench VPN](phone-android.pt.md), toque em **Para quê: tudo** e escolha **Chamadas** (ou abra **Mais** → **Jogos e chamadas**).
2. Toque em **Conectar**. Se você concordar em deixar outros aplicativos se conectarem diretamente e mostrarem seu endereço aos sites, abra **Mais → Aplicativos que usam a VPN → Só os escolhidos** e deixe apenas o Discord marcado.
3. Volte e toque em **Reconectar**, se solicitado. Se o Android bloquear conexões sem VPN, os outros aplicativos ficarão sem acesso à internet.

Alguns servidores gratuitos bloqueiam UDP. Para chamadas longas e compartilhamento de tela, considere usar [seu próprio servidor](own-server.pt.md). Não digite sua senha do Discord em servidores públicos gratuitos ([É seguro?](is-it-safe.pt.md)).

## Se não funcionou

- A voz continua em RTC Connecting ou No Route. Confira se **Todo o computador** está ativado e depois pressione **Outro servidor** para achar um que aceite UDP.
- O Discord parou de funcionar depois de uma atualização. A atualização pode mudar o arquivo do programa de lugar. Remova a linha antiga e escolha o novo arquivo do Discord.
- A voz só funciona no navegador. Confira as regras do firewall ou antivírus para o Discord, como indica o [Suporte do Discord](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
