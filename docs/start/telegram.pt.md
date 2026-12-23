---
layout: guide
lang: pt
title: "Fazer o Telegram voltar a funcionar no computador"
description: "Volte a trocar mensagens no Telegram sem chave e sem servidor, enquanto o aplicativo estiver aberto."
entrance: open
order: 4
---

# Fazer o Telegram voltar a funcionar no computador

[English](telegram.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Você precisa de uma versão mais nova que a 3.3.3.** O número fica no fim da página do aplicativo. Se a [lista de versões](https://github.com/DavidVoitenko/proxy-workbench/releases) não tiver nada mais novo, estes botões ainda não existem no aplicativo.
<!-- {% endcomment %} -->

Você não precisa de chave nem de servidor. O aplicativo leva o Telegram pelo endereço que o próprio site dele usa, então não há nenhum servidor de desconhecidos no caminho. O próprio Telegram criptografa as suas mensagens, como sempre. Esta forma é para mensagens. Para chamadas, você precisa de [uma chave](i-have-a-key.pt.md).

**O botão que você procura: Ativar para o Telegram**

## O que fazer

1. Abra o Proxy Workbench e escolha **Internet aberta** à esquerda. Na primeira vez, clique em **Abrir sites bloqueados**. Ainda não tem o aplicativo? [Baixe aqui](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra com segurança](../download-warnings.md#if-your-system-warns-about-a-download) (página em inglês).
2. Clique em **Opções sem chave própria** e depois em **Telegram**.
3. Clique em **Ativar para o Telegram**. O botão muda para **Abrir no Telegram**.
4. Clique em **Abrir no Telegram**. Se o navegador perguntar se pode abrir o Telegram, aceite.
5. O Telegram mostra uma janela pequena sobre um servidor proxy com o endereço `127.0.0.1`. É o seu próprio computador. Clique em **Conectar proxy** (Connect Proxy). Em alguns segundos, as suas conversas começam a se atualizar.

<!-- screenshot: ../assets/screenshots/open/telegram-on.pt.png | alt: O Telegram está ativado, com o botão Abrir no Telegram -->

O Proxy Workbench nunca pede código nem senha da sua conta do Telegram.

Deixe o aplicativo aberto enquanto usa o Telegram. Você pode fechar a página dele no navegador: ele continua funcionando até você escolher **Sair** (Quit) no menu do aplicativo, perto do relógio. Isto só funciona para o Telegram deste computador. Para o celular, veja [Android](phone-android.pt.md) ou [iPhone](phone-iphone.pt.md).

## Quando você não precisar mais

No Telegram, abra **Configurações → Avançado → Tipo de conexão** e escolha **Desativar proxy**. Se você apagar o Proxy Workbench e esquecer este passo, o Telegram continua procurando por ele e não conecta.

## Se não deu certo

- **O Telegram fica tentando conectar.** No aplicativo, clique em **Desativar** e depois, de novo, em **Ativar para o Telegram** e **Abrir no Telegram**.
- **O Telegram parou depois que você fechou o aplicativo.** Abra o aplicativo de novo ou desative o proxy como explicado acima.
- **Nada adiantou.** A sua rede pode bloquear também o site do Telegram. Nesse caso, você precisa de [uma chave](i-have-a-key.pt.md) ou de [outra forma, sem chave](no-key.pt.md).

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
