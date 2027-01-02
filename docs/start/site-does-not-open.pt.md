---
layout: guide
lang: pt
title: "Um site ou mensageiro não abre"
description: "Digite o endereço, descubra o que está atrapalhando e veja um botão que pode ajudar."
entrance: both
order: 2
---

# Um site ou mensageiro não abre

[English](site-does-not-open.md)

Digite o endereço. O aplicativo descobre o que está atrapalhando e oferece um botão que pode ajudar.

**O botão que você precisa: Descobrir por que um site não abre**

## O que fazer

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Em um celular Android, abra o [Workbench VPN](phone-android.pt.md), toque em **Mais**, depois em **Um site não abre?**. Digite o endereço do site e toque em **Verificar**: o aplicativo explica o que fazer.
2. Pressione **Todos os métodos e ajustes** e depois **Descobrir por que um site não abre**.
3. Digite o endereço do site, como `example.org`. Para um mensageiro, digite o endereço dele: `whatsapp.com`, `signal.org` ou `discord.com`. O Telegram tem [um botão próprio](telegram.pt.md).
4. Pressione **Descobrir**. Depois de esperar um pouco, você verá uma explicação simples, por exemplo: **Sua rede bloqueia este site**.
5. Pressione o botão verde grande que aparece logo abaixo, por exemplo **Abrir por um servidor**.
6. Atualize a página do site.

<img src="../assets/screenshots/open/why-result.webp" alt="O motivo pelo qual um site não abre e um botão verde que pode ajudar" width="440">

## Que botão pode aparecer

- **Abrir por um servidor.** O site está bloqueado nesta rede. O aplicativo se conecta e abre o site.
- **Abrir um site sem servidor**, em **Outras opções**. O aplicativo procura uma forma gratuita de contornar o bloqueio sem usar um servidor intermediário. Nesse caso, o site vê o endereço IP do seu computador.
- **Trocar o endereço IP**, ou **Formas sem servidor próprio** se você não tiver um. A rede está funcionando. O próprio site está recusando seu acesso, e outro endereço pode ajudar.

**É bom saber.** Para testar um site, o aplicativo o acessa pelo seu computador. Sua rede vê essa tentativa como qualquer outra visita.

## Se não funcionar

- **“O site abre daqui.”** Sua rede não o bloqueia. Atualize a página ou desative as extensões do navegador.
- **O site abre, mas o mensageiro não.** O mensageiro também usa outros endereços. Pressione [**Conectar**](connect.pt.md).
- **“É uma suposição.”** Alguns testes não receberam resposta. Espere um minuto e pressione **Descobrir** de novo.
- **Só alguns sites abrem, como os bancos.** Leia [Só abrem sites permitidos](allowed-sites-only.pt.md).
- **Um serviço de IA recusa o seu acesso.** Veja [ChatGPT e outros serviços de IA](ai-services.pt.md).
- **Outra coisa.** Leia [Não funciona: e agora?](it-does-not-work.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
