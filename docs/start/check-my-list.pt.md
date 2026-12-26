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

**O botão de que você precisa: Procurar**

## O que fazer

1. Abra o Proxy Workbench e escolha **Fontes** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Desative **Todas as listas públicas**. Assim, o aplicativo não adiciona nada das listas abertas.
3. Abra **Mais configurações**. Em **Adicionar a sua própria lista**, cole os proxies, um por linha. Eles podem ter este formato: `203.0.113.5:8080` ou `socks5://203.0.113.5:1080`. Você também pode pressionar **↑ Escolher arquivo TXT**.
4. Escolha **Teste** à esquerda.
5. Digite o endereço de um site que você tem permissão para verificar.
6. Pressione **Procurar**. A linha abaixo conta os proxies que funcionam.
7. Pressione **Copiar** para copiá-los ou escolha **Proxies** à esquerda para ver a velocidade de cada um.

![A página Fontes: listas públicas em grupos, cada uma com um botão](../assets/screenshots/open/sources.webp)

## Proxies que falsificam sites

Alguns proxies gratuitos mostram uma cópia falsa do site no lugar do verdadeiro, para ler o que você digita. O aplicativo procura esses proxies sozinho: a cada proxy que abriu o seu site, ele pede os certificados de dois sites conhecidos. Um proxy que mostra certificados falsos vai para **Com falha** com o motivo “Falsifica sites: mostra um certificado falso”. Não o use nem para sites sem senha.

## Se não funcionou

- **Seus proxies têm usuário e senha.** Esta lista não aceita esses dados. Use [Meu proxy](own-proxy.pt.md) para conectar por eles ou [Meus proxies](../proxies/personal.md) para verificar vários.
- **O aplicativo parou em 20.** Na página **Teste**, abra **Mais configurações** e digite em **Parar após encontrar** quantos proxies há na sua lista.
- **Nada foi encontrado.** Escolha **Proxies** à esquerda, abra **Mais configurações** e escolha **Com falha** para ver os motivos. Se as linhas não tiverem protocolo, abra **Mais configurações** em **Fontes** e marque **Testar HTTP, SOCKS4 e SOCKS5 para endereços sem protocolo**.
- **Há endereços que não são seus.** O aplicativo se lembra do que reuniu antes.
- **Não deu tempo de verificar tudo.** Esta verificação rápida para depois de três minutos. Para uma lista longa, use o formulário completo em **Mais configurações**, na página **Teste**. [O manual](../program/manual.en.md#check) explica como fazer.
- **Os nomes à esquerda são diferentes.** O **Modo avançado** está ativado. Pressione-o no alto para voltar à visualização simples descrita nesta página.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
