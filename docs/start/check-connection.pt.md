---
layout: guide
lang: pt
title: "Confira a velocidade e o endereço"
description: "Um botão mostra a velocidade do servidor, como os sites veem o endereço dele e se algo passa por fora da VPN."
entrance: open
order: 13
---

# Confira a velocidade e o endereço

[English](check-connection.md)

Você está conectado e quer saber se o servidor é bom? Um botão responde a três perguntas: ele é rápido, os sites aceitam o endereço dele e algo passa por fora da VPN?

**O botão que você precisa: Velocidade e reputação**

## Confira a conexão neste navegador

Abra [VPN ligada?](https://proxyworkbench.com/vpn-check.pt.html). O botão **Run deeper check** (por enquanto disponível só nas versões em inglês e russo) é opcional. Ele verifica o DNS pelo bash.ws, o WebRTC pelo STUN da Cloudflare e o seu endereço visível pela Cloudflare. Esses serviços veem o endereço usado no teste. Feche a página para encerrar. O resultado no navegador não confirma como outro aplicativo se conecta.

No computador, **Pelo endereço de saída** significa que o aplicativo verificou o endereço visto pelos sites. **Pela lista** e **Pelo nome ou endereço do servidor** são pistas. Confira o horário da verificação. **Ainda não verificado** significa que ainda não há medição.

## No computador

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). Pressione **Conectar**.
2. Pressione **Velocidade e reputação**. Três cartões são preenchidos um após o outro, geralmente em menos de meio minuto.
3. Um cartão mostra um resultado ruim? Pressione **Outro servidor** nele. O aplicativo passa para o próximo e verifica de novo.

<img src="../assets/screenshots/open/speed-check.pt.webp" alt="Três cartões: velocidade, endereço limpo e vazamentos" width="440">

## No celular Android

1. Em [Workbench VPN](phone-android.pt.md), espere aparecer **Conectado**, depois toque em **Mais** e **Velocidade e endereço**. A mesma página abre pelo cartão de tráfego na página inicial.
2. Toque em **Verificar**. Leva cerca de meio minuto e usa até 25 MB. Se estiver nos dados móveis, o aplicativo pergunta antes.
3. O resultado foi ruim? Toque em **Outro servidor** e escolha outro país ou servidor.

## O que significam as palavras

- **Velocidade.** A melhor opção basta para vídeos em 4K; **Boa**, para vídeos em HD; **Lenta**, só para sites e mensagens.
- **Reputação do IP.** O endereço do servidor está em listas de bloqueio? Os sites o identificam como VPN? Isso acontece bastante com servidores gratuitos: o ChatGPT e as lojas podem pedir que você prove que não é um robô. Está em uma lista? Escolha outro servidor.
- **Vazamentos.** Os sites conseguem ver seu endereço real mesmo com a VPN? Apareceu **Há um vazamento**? Conecte de novo. Se continuar, escolha outro servidor.
- **Não foi possível descobrir, indefinido ou não verificado.** Isso não quer dizer que o servidor tenha um problema: algum serviço não respondeu ou dois serviços deram respostas diferentes. Tente de novo mais tarde.

**Uma coisa importante.** Um endereço limpo não torna um servidor de desconhecidos confiável: não use senhas nem acesse o banco por servidores gratuitos. O aplicativo consulta serviços externos sobre o endereço do servidor. Veja quais na página [Privacidade](../privacy.md).

## Se não funcionou

- **Tudo fica lento, seja qual for o servidor.** Desconecte e confira de novo. Assim, o aplicativo mede a velocidade da sua internet normal.
- **Um site não aceita você, embora o endereço esteja limpo.** Ele pode recusar todos os endereços de centros de dados. [Seu próprio proxy](own-proxy.pt.md) com um endereço residencial costuma ajudar mais.
- **Chamadas no navegador.** A verificação no celular não detecta vazamentos dentro de um navegador. No computador, ela verifica apenas o navegador em que você abrir a página.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
