---
layout: guide
lang: pt
title: "Um só endereço para o meu programa"
description: "Coloque um endereço no seu programa, e o aplicativo troca os proxies por trás dele."
entrance: proxies
order: 14
---

# Um só endereço para o meu programa

[English](one-address.md)

Você não precisa trocar proxies à mão. Coloque um endereço no seu programa, uma única vez. Cada nova conexão passa pelo próximo proxy que funciona, e o aplicativo pula os que falham.

Primeiro [encontre proxies gratuitos](find-free-proxies.pt.md) ou [verifique a sua própria lista](check-my-list.pt.md): o aplicativo precisa de pelo menos um que funcione.

> **Não coloque este endereço no navegador que você usa todo dia.** Os proxies gratuitos são mantidos por desconhecidos. Nunca acesse por eles o seu e-mail, o seu banco nem serviços do governo.

**O botão que você procura: Copiar endereço**

## O que fazer

1. Abra o Proxy Workbench e escolha **Gateway Rotativo** à esquerda. No alto, você vê **Online** e um endereço, normalmente `127.0.0.1:8899`.
2. Está escrito **Offline**? Clique em **Iniciar o proxy rotativo**.
3. Clique em **Copiar endereço**.
4. Abra as configurações de proxy do seu programa. Escolha o tipo **SOCKS5** ou **HTTP**. Coloque `127.0.0.1` como endereço e `8899` como porta, ou o que o aplicativo mostrar.
5. Nesse programa, abra qualquer página que mostre o seu endereço IP. Não deve ser o seu.

![A página Gateway Rotativo antes do início, com o botão Iniciar o proxy rotativo](../assets/screenshots/gateway-dark.png)

Deixe o Proxy Workbench aberto enquanto o seu programa trabalha. Você pode fechar a página dele no navegador. O endereço só está disponível para este computador.

## Se não deu certo

- **“Proxies no pool” mostra 0.** Nenhum proxy funciona no momento. Busque ou verifique de novo.
- **O programa não conecta de jeito nenhum.** Compare o endereço e a porta com os do aplicativo. Tente o outro tipo, HTTP ou SOCKS5.
- **Alguns sites abrem e outros não.** Um proxy que abre um site pode estar bloqueado em outro. Verifique os proxies com o site de que você precisa.
- **O seu programa é um script.** Veja exemplos prontos para [várias linguagens](../clients-other-languages.md) (em inglês) ou [conecte-o à API](api-mcp-n8n.pt.md).
- **Você quer voltar a como era antes.** Desative o proxy nas configurações do seu programa.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
