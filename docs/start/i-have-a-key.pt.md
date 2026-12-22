---
layout: guide
lang: pt
title: "Usar meu próprio servidor ou proxy"
description: "Cole o link do seu serviço de VPN, de alguém conhecido ou do seu servidor e conecte-se."
entrance: expert
order: 30
---

# Usar meu próprio servidor ou proxy

[English](i-have-a-key.md)

Você não precisa ter um servidor próprio: o aplicativo encontra servidores gratuitos. Um servidor seu costuma ser mais estável e seguro, porque você sabe quem o administra.

Você recebe uma linha de texto de um serviço de VPN, de alguém conhecido ou do [seu próprio servidor](own-server.pt.md). Ela começa com `vless://`, `ss://`, `trojan://` ou algo parecido. Algumas pessoas chamam isso de chave. Um link que começa com `https://` pode trazer vários servidores de uma vez.

**O botão que você precisa: Adicionar e conectar**

## O que fazer

1. Copie a linha inteira, da primeira letra até a última.
2. Abra o Proxy Workbench e escolha **Internet aberta** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../download-warnings.md#if-your-system-warns-about-a-download).
3. Toque em **Meu servidor ou proxy**. Um campo grande será aberto.
4. Cole a linha. O aplicativo informa o que reconheceu.
5. Toque em **Adicionar e conectar**. Na primeira vez, o aplicativo também baixa uma parte que falta, com cerca de 20 MB.
6. Quando aparecer **Conectado**, abra o site que não abria antes.

<img src="../assets/screenshots/open/own-server-added.webp" alt="O campo com o link colado e o botão Adicionar e conectar" width="440">

**É bom saber.** O dono do servidor vê quais sites você acessa. Use links apenas de pessoas e serviços em que confia. Este projeto não vende nada. Ninguém precisa de um código de SMS nem da senha do seu banco para lhe passar um link. Quem pedir isso está tentando aplicar um golpe.

## Vários servidores

- Você pode colar quantos quiser. O aplicativo usa o mais rápido e passa para outro quando ele falha.
- Seus servidores sempre têm prioridade sobre os gratuitos.
- Uma VPN paga mostra quanto tráfego ainda resta e quando vence, se o vendedor informar esses dados.
- Quer passar os servidores para um celular? Veja [Android](phone-android.pt.md) e [iPhone](phone-iphone.pt.md).

## Se não funcionar

- **O aplicativo não reconhece a linha.** Está faltando uma parte. Copie tudo de novo.
- **Você recebeu um arquivo ou uma imagem com um código quadrado.** No celular, use o botão de leitura. No computador, peça o link em texto.
- **Nenhum servidor respondeu.** Ele pode estar desligado ou bloqueado na sua rede. Peça outro link ao vendedor ou à pessoa que o enviou.
- **O servidor recusou sua conexão.** O link venceu ou não foi pago. Peça um novo.
- **Você tem um proxy com usuário e senha.** Veja [meu proxy](own-proxy.pt.md).
