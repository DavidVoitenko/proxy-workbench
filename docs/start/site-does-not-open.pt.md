---
layout: guide
lang: pt
title: "Um site ou mensageiro não abre"
description: "Digite o endereço, descubra o que está atrapalhando e veja um botão que pode ajudar."
entrance: open
order: 9
---

# Um site ou mensageiro não abre

[English](site-does-not-open.md)

Digite o endereço. O aplicativo descobre o que está atrapalhando e oferece um botão que pode ajudar.

**O botão que você precisa: Um site não abre?**

## O que fazer

1. Abra o Proxy Workbench e escolha **Internet aberta** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../download-warnings.md#if-your-system-warns-about-a-download). No celular, abra o [Workbench VPN](phone-android.pt.md).
2. Toque em **Um site não abre?**
3. Digite o endereço do site, como `example.org`. Para um mensageiro, digite o endereço dele: `whatsapp.com`, `signal.org` ou `discord.com`. O Telegram tem [um botão próprio](telegram.pt.md).
4. Toque em **Descobrir**. Depois de esperar um pouco, você verá uma explicação simples, por exemplo: **Seu provedor bloqueia este site**.
5. Toque no botão verde grande que aparecer, por exemplo **Abrir pela conexão**.
6. Atualize a página do site.

<img src="../assets/screenshots/open/why-result.webp" alt="O motivo pelo qual um site não abre e um botão verde que pode ajudar" width="440">

## Que botão pode aparecer

- **Abrir pela conexão.** O site está bloqueado nesta rede. O aplicativo se conecta e abre o site.
- **Abrir um site sem servidor.** O aplicativo procura uma forma gratuita de contornar o bloqueio sem usar um servidor intermediário. Nesse caso, o site vê o endereço IP do seu computador.
- **Trocar o endereço IP.** A rede está funcionando. O próprio site está recusando seu acesso, e outro endereço pode ajudar.

**É bom saber.** Para testar um site, o aplicativo o acessa pelo seu computador. Sua rede vê essa tentativa como qualquer outra visita.

## Se não funcionar

- **“O site abre daqui.”** Sua rede não o bloqueia. Atualize a página ou desative as extensões do navegador.
- **O site abre, mas o mensageiro não.** O mensageiro também usa outros endereços. Toque em [**Conectar**](connect.pt.md).
- **“É uma suposição.”** Alguns testes não receberam resposta. Espere um minuto e toque em **Descobrir** de novo.
- **Só alguns sites abrem, como os bancos.** Leia [só sites permitidos abrem](allowed-sites-only.pt.md).
- **Um serviço de IA não aceita você.** Veja [ChatGPT e outros serviços de IA](ai-services.pt.md).
- **Outra coisa.** Leia [não funciona: e agora?](it-does-not-work.pt.md).
