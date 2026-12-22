---
layout: guide
lang: pt
title: "Um endereço para o meu programa"
description: "Coloque um endereço no seu programa e deixe o aplicativo trocar os proxies por trás dele."
entrance: proxies
order: 22
---

# Um endereço para o meu programa

[English](one-address.md)

Você não precisa trocar proxies à mão. Coloque um endereço no seu programa uma única vez. Cada nova conexão passa pelo próximo proxy que funciona, e o aplicativo pula os que falham.

Primeiro, [encontre proxies gratuitos](find-free-proxies.pt.md) ou [verifique sua própria lista](check-my-list.pt.md): o aplicativo precisa de pelo menos um proxy que funcione.

**O botão de que você precisa: Copiar endereço**

## O que fazer

1. Abra o Proxy Workbench e escolha **Gateway Rotativo** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../download-warnings.md#if-your-system-warns-about-a-download). No alto, você vê **Online** e um endereço, geralmente `127.0.0.1:8899`.
2. Aparece **Offline**? Pressione **Iniciar o proxy rotativo**.
3. Pressione **Copiar endereço**.
4. Abra as configurações de proxy do seu programa e escolha o tipo **SOCKS5** ou **HTTP**.
5. Digite `127.0.0.1` como endereço e `8899` como porta, ou os valores que o aplicativo mostrar. Se o programa pedir usuário e senha, copie-os da mesma página.
6. Nesse programa, abra uma página que mostre seu endereço IP. Ele não deve ser o seu.

![A página Gateway Rotativo antes de iniciar, com o botão Iniciar o proxy rotativo](../assets/screenshots/gateway-dark.png)

Deixe o Proxy Workbench aberto enquanto usa o programa. Você pode fechar a página dele no navegador. O endereço só fica disponível neste computador.

**É bom saber.** Os proxies gratuitos são mantidos por desconhecidos. Não configure este endereço no navegador que usa todo dia e nunca acesse seu e-mail ou banco por ele.

## Quando precisar de mais

- **Outro endereço quando um site recusar ou a cada poucos minutos.** Veja [Trocar a saída automaticamente](../exit-rotation.md).
- **Manter o mesmo endereço por algum tempo.** Coloque o nome de uma sessão no usuário. Veja [o manual](../manual.en.md#gateway).
- **Uma porta para cada país ou tarefa.** Veja [Portas de grupo](../group-ports.md).
- **Usar proxies seus ou pagos também.** Adicione-os em [Meus proxies](../personal.md) e ative-os [nas mesmas configurações](../exit-rotation.md).

## Se não funcionou

- **“Proxies no pool” mostra 0.** Nenhum proxy está funcionando no momento. Pesquise ou verifique de novo.
- **O programa não consegue se conectar.** Compare o endereço e a porta com os que aparecem no aplicativo. Tente o outro tipo, HTTP ou SOCKS5.
- **Alguns sites abrem, outros não.** Um proxy que abre um site pode ser bloqueado por outro. Verifique os proxies com o site de que precisa.
- **Seu programa é um script.** Veja exemplos prontos para [várias linguagens](../clients-other-languages.md) ou [conecte-o à API](api-mcp-n8n.pt.md).
- **Você quer voltar ao normal.** Desative o proxy nas configurações do programa.
