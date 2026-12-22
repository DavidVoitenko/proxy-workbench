---
layout: guide
lang: pt
title: "Verifique sua própria lista de proxies"
description: "Cole a sua lista e veja quais proxies abrem o site de que você precisa."
entrance: proxies
order: 21
---

# Verifique sua própria lista de proxies

[English](check-my-list.md)

Você tem uma lista de proxies e quer saber quais deles abrem o site de que precisa.

**O botão de que você precisa: Encontrar e verificar**

## O que fazer

1. Abra o Proxy Workbench e escolha **Fontes** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../download-warnings.md#if-your-system-warns-about-a-download).
2. Desmarque **Carregar proxies das fontes**. Assim, o aplicativo não acrescenta endereços das listas abertas.
3. Em **Adicionar a sua própria lista**, cole os proxies, um por linha. Eles podem ter este formato: `203.0.113.5:8080` ou `socks5://203.0.113.5:1080`. Você também pode pressionar **↑ Escolher arquivo TXT**.
4. Escolha **Varredura** à esquerda e pressione **Início rápido**, se ainda não estiver aberto.
5. Em **Para que você precisa?**, escolha **Meu site** e digite o endereço de um site que você tem permissão para verificar.
6. Pressione **Encontrar e verificar**. A linha abaixo conta os proxies que funcionam.
7. Pressione **Copiar** para copiá-los ou abra **Resultados** para ver a velocidade de cada um.

![A página Fontes: listas abertas à esquerda e sua lista à direita](../assets/screenshots/sources-dark.png)

## Se não funcionou

- **Seus proxies têm usuário e senha.** Esta lista não aceita esses dados. Use [Meu proxy](own-proxy.pt.md) para conectar por eles ou [Meus proxies](../personal.md) para verificar vários.
- **O aplicativo parou em 20.** Em **Parar depois de encontrar**, digite quantos proxies há na sua lista.
- **Nada foi encontrado.** Abra **Resultados** e escolha **Com falha** para ver os motivos. Se as linhas não tiverem protocolo, marque **Testar HTTP, SOCKS4 e SOCKS5 para endereços sem protocolo** em **Fontes**.
- **Há endereços que não são seus.** O aplicativo se lembra do que reuniu antes.
- **Não deu tempo de verificar tudo.** Esta verificação rápida para depois de três minutos. Para uma lista longa, use o formulário completo na página **Varredura**. [O manual](../manual.en.md#check) explica como fazer.
