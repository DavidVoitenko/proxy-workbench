---
layout: guide
lang: pt
title: "VPN gratuita por proxies gratuitos"
description: "O aplicativo encontra proxies gratuitos, testa se abrem seus sites e se conecta por um deles."
entrance: open
order: 11
---

# VPN gratuita por proxies gratuitos

[English](free-proxies-vpn.md)

O botão **Conectar** já tenta proxies gratuitos quando não encontra uma opção melhor. Use esta página quando quiser usar exatamente esses proxies, por exemplo, para um site.

**O botão de que você precisa: Encontrar e conectar**

## O que fazer

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Todos os métodos e ajustes** e depois **Formas grátis: sem servidor, Telegram**.
3. Abra **Proxies grátis encontrados e verificados pelo app**.
4. Digite o site que você precisa ou deixe o campo vazio.
5. Marque **Entendo o risco e não vou digitar senhas** e pressione **Encontrar e conectar**. O aplicativo consulta listas públicas e mostra a contagem: **Verificando quais funcionam**.
6. Quando aparecer **Você está conectado**, abra o site.

<img src="../assets/screenshots/open/free-proxies.webp" alt="O aplicativo conta os proxies gratuitos que já foram verificados" width="440">

## O que o aplicativo verifica

- Se o site que você indicou realmente abre pelo proxy.
- Se ninguém está trocando o certificado desse site naquele momento. Se detectar essa troca, o aplicativo descarta o proxy.
- Se o proxy ainda funciona. Quando ele para, o aplicativo usa o próximo e avisa quando restam poucos.

## O que o dono do proxy vê

Esses proxies são mantidos por desconhecidos. O dono vê seu endereço e quais sites você acessa. Ele não vê o que você lê ou escreve em sites com `https://`. Seu provedor de internet ainda vê quais sites você acessa.

**Quando não usar:** para banco, e-mail, trabalho e qualquer coisa que exija senha. Para isso, use [seu próprio proxy](own-proxy.pt.md).

## Se não funcionar

- **Nenhum proxy foi encontrado.** Deixe vazio o campo do site e pressione o botão de novo.
- **Está lento.** Isso é comum com proxies gratuitos. Pressione **Encontrar mais proxies grátis**.
- **Funcionou e parou.** Proxies gratuitos duram horas, não meses. Faça outra busca.
- **Você precisa dos próprios endereços.** Veja [encontrar proxies gratuitos que funcionam](find-free-proxies.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
