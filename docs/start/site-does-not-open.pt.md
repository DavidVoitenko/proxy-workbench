---
layout: guide
lang: pt
title: "Um site ou aplicativo de mensagens não abre"
description: "Digite o endereço, descubra o que está atrapalhando e receba um botão que pode ajudar."
entrance: open
order: 1
---

# Um site ou aplicativo de mensagens não abre

[English](site-does-not-open.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Você precisa de uma versão mais nova que a 3.3.3.** O número fica no fim da página do aplicativo. Se a [lista de versões](https://github.com/DavidVoitenko/proxy-workbench/releases) não tiver nada mais novo, estes botões ainda não existem no aplicativo.
<!-- {% endcomment %} -->

Digite o endereço. O aplicativo descobre o que está atrapalhando e mostra um botão que pode ajudar. Esta página é para o computador. No celular, comece por [Android](phone-android.pt.md) ou [iPhone](phone-iphone.pt.md).

**O botão que você procura: Descobrir**

## O que fazer

1. Abra o Proxy Workbench. Ele aparece como uma página no seu navegador. Ainda não tem o aplicativo? [Baixe aqui](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra com segurança](../download-warnings.md#if-your-system-warns-about-a-download) (página em inglês).
2. À esquerda, escolha **Internet aberta**. Na primeira vez, o aplicativo pergunta o que você quer fazer: clique em **Abrir sites bloqueados**.
3. Clique em **Por que este site não abre?** Aparece um campo para o endereço.
4. Em **Endereço do site**, digite o site, por exemplo `example.org`. Para um aplicativo de mensagens, digite o site dele: `whatsapp.com`, `signal.org` ou `discord.com`. O Telegram tem [um botão só dele](telegram.pt.md).
5. Clique em **Descobrir**. Depois de alguns instantes, você vê o motivo em palavras simples e um botão verde embaixo.
6. Clique nesse botão verde e siga a mensagem ao lado dele.
7. Recarregue a página do site.

<!-- screenshot: ../assets/screenshots/open/why-result.pt.png | alt: O motivo por que um site não abre e um botão verde que pode ajudar -->

## Que botão pode aparecer

- **Abrir um site sem servidor.** O aplicativo procura uma forma gratuita de contornar o bloqueio. Quando ele avisar que está ativado, clique em **Usar no navegador e na maioria dos programas**.
- **Adicionar uma chave.** Este site só abre por um servidor em outro país. [Tenho uma chave](i-have-a-key.pt.md) · [Não tenho chave](no-key.pt.md)
- **Abrir pela conexão.** Você já tem uma chave, e o aplicativo vai usá-la.
- **Trocar o endereço IP.** A rede está bem. É o próprio site que recusa o seu acesso.

## Se não deu certo

- **“O site abre daqui.”** A sua rede não bloqueia esse site. Recarregue a página ou desative as extensões do navegador.
- **O site abre, mas o aplicativo de mensagens não.** Ele também usa outros endereços. [Conecte com uma chave](i-have-a-key.pt.md).
- **“É uma suposição.”** Alguns testes ficaram sem resposta. Espere um minuto e clique em **Descobrir** de novo.
- **Só abrem bancos e serviços do governo.** Leia [Só abrem alguns sites permitidos](allowed-sites-only.pt.md).
- **Não há “Internet aberta” à esquerda.** Essa seção só existe em versões mais novas que a 3.3.3. O número da sua fica no fim da página do aplicativo. As novas versões aparecem na [lista de versões](https://github.com/DavidVoitenko/proxy-workbench/releases).
- **É outra coisa.** Leia [Não funciona: e agora?](it-does-not-work.pt.md)

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
