---
layout: guide
lang: pt
title: "Verificar minha própria lista de proxies"
description: "Cole a sua lista e veja quais proxies abrem o site de que você precisa."
entrance: proxies
order: 13
---

# Verificar minha própria lista de proxies

[English](check-my-list.md)

Você tem uma lista de proxies e quer saber quais deles abrem o site de que precisa.

**O botão que você procura: Encontrar e verificar**

## O que fazer

1. Abra o Proxy Workbench e escolha **Fontes** à esquerda. Ainda não tem o aplicativo? [Baixe aqui](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra com segurança](../download-warnings.md#if-your-system-warns-about-a-download) (página em inglês).
2. Desmarque **Carregar proxies das fontes**. Agora o aplicativo não acrescenta nada das listas abertas.
3. Em **Adicionar a sua própria lista**, cole os seus proxies, um por linha. Eles são assim: `203.0.113.5:8080` ou `socks5://203.0.113.5:1080`. Você também pode clicar em **↑ Escolher arquivo TXT**.
4. Escolha **Varredura** à esquerda e clique em **Início rápido**, se ainda não estiver aberto.
5. Em **Para que precisa do proxy?**, escolha **Meu site** e digite o endereço de um site que você tem permissão para verificar.
6. Em **Parar após encontrar**, digite quantos proxies a sua lista tem. Senão, a busca termina quando chegar a 20.
7. Clique em **Encontrar e verificar**. A linha abaixo conta os proxies que funcionam.
8. Clique em **Copiar** para pegar os proxies ou em **Resultados** para ver a velocidade de cada um.

![A página Fontes: listas abertas à esquerda, a sua própria lista à direita](../assets/screenshots/sources-dark.png)

## Se não deu certo

- **Os seus proxies têm login e senha.** Esta lista não os aceita. Use [Meus proxies](../personal.md) (em inglês).
- **Nada foi encontrado.** Abra **Resultados** e escolha **Com falha** para ver os motivos. Se as linhas não têm protocolo, marque **Testar HTTP, SOCKS4 e SOCKS5 para endereços sem protocolo** em **Fontes**.
- **Há endereços que não são seus.** O aplicativo se lembra do que reuniu antes.
- **Não deu tempo de verificar tudo.** Esta verificação rápida termina depois de três minutos. Para uma lista longa, use o formulário completo na página **Varredura**. [O manual](../manual.en.md#check) (em inglês) explica como.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
