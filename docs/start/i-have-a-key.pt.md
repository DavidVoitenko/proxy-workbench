---
layout: guide
lang: pt
title: "Conecte seu servidor"
description: "Cole o link do seu servidor, VLESS, Shadowsocks, Trojan e outros, e conecte-se."
entrance: expert
order: 30
---

# Conecte seu servidor

[English](i-have-a-key.md)

Você não precisa disso para começar: [um botão](connect.pt.md) encontra servidores gratuitos sozinho. Comprou uma VPN? Use o aplicativo dela. Esta página é para quem administra um servidor.

Um servidor fornece um link que começa com `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://` ou `wireguard://`. Um link que começa com `https://` pode trazer vários servidores de uma vez. Ainda não tem servidor? [O aplicativo configura um](own-server.pt.md).

**O botão de que você precisa: Verificar e conectar**

## O que fazer

1. Copie a linha inteira, da primeira letra até a última.
2. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Pressione **Tenho meu próprio proxy** e cole a linha. O campo também aceita links de servidores, e o aplicativo informa o que reconheceu.
4. Pressione **Verificar e conectar**.
5. Quando aparecer **Você está conectado**, abra o site que não abria antes.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Campo com o link colado e o botão Verificar e conectar" width="440">

**É bom saber.** A empresa de hospedagem do seu servidor vê para onde vai o tráfego dele. O link dá acesso ao seu servidor: guarde-o só para você.

## Vários servidores

- Você pode colar quantos quiser. O aplicativo usa o mais rápido e passa para outro quando ele falha.
- Seus servidores sempre têm prioridade sobre os gratuitos.
- Um link `https://` também mostra quanto tráfego ainda resta e quando vence, se o servidor enviar esses dados.
- Quer passar os servidores para um celular? Veja [Android](phone-android.pt.md) e [iPhone](phone-iphone.pt.md).

## Se não funcionar

- **O aplicativo não reconhece a linha.** Está faltando uma parte. Copie tudo de novo.
- **Você recebeu um arquivo ou uma imagem com um código quadrado.** Em um celular Android, toque em **Mais**, depois em **Meu servidor ou proxy** e **Escanear um código QR**. No computador, abra **Ler código QR do servidor**. Escolha uma imagem PNG, JPEG ou WebP de até 8 MB e 16 megapixels ou pressione **Usar câmera**. **Parar leitura** fecha a câmera. Confira o link no campo antes de continuar. Um arquivo com nome terminado em `.pwopen` abre no mesmo lugar: no celular, toque em **Abrir um arquivo**; no computador, pressione **O que mais serve?** e depois **Abrir o arquivo**.
- **Nenhum servidor respondeu.** Ele pode estar desligado ou bloqueado nesta rede. Confira no painel da empresa de hospedagem ou [configure-o de novo](own-server.pt.md).
- **O servidor recusou sua conexão.** O link está desatualizado. Pegue outro no servidor.
- **Você tem um proxy com usuário e senha.** Veja [meu proxy](own-proxy.pt.md).

Não deu certo? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
