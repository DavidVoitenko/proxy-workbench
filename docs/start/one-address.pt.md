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

Este guia é para programas com configurações próprias de proxy. Para os sites no navegador, é mais fácil [pressionar um botão](connect.pt.md). O Proxy Workbench fornece um endereço. Informe-o uma vez: cada nova conexão passa pelo próximo proxy que funciona, e os que falham são ignorados.

Primeiro, [encontre proxies gratuitos](find-free-proxies.pt.md) ou [verifique sua própria lista](check-my-list.pt.md): o aplicativo precisa de pelo menos um proxy que funcione.

**O botão de que você precisa: Copiar**

## O que fazer

1. Abra o Proxy Workbench e escolha **Gateway** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download). No alto, aparece **Ligado** e, logo abaixo, um endereço, geralmente `127.0.0.1:8899`.
2. Aparece **Desligado**? Ligue a chave ao lado.
3. Pressione **Copiar** ao lado do endereço.
4. Abra as configurações de proxy do seu programa e escolha o tipo **SOCKS5** ou **HTTP**. Em geral, os dois funcionam.
5. Seu programa tem um único campo para tudo? Cole o que copiou na etapa 3: o login e a senha já estão incluídos. Ele tem vários campos? Digite o endereço `127.0.0.1` e a porta `8899`, ou os valores que o aplicativo mostrar, e copie o login e a senha da mesma página. O endereço não funciona sem eles.
6. Nesse programa, abra uma página que mostre seu endereço IP. Ele não deve ser o seu.

![A página com o endereço para seus programas](../assets/screenshots/open/gateway.webp)

Deixe o Proxy Workbench aberto enquanto usa o programa. Você pode fechar a página dele no navegador. O endereço só fica disponível neste computador. A senha continua a mesma depois que o aplicativo reinicia, então você só precisa informá-la uma vez. Alguém mais sabe a senha? Pressione **Nova senha** ao lado e informe a nova senha no programa.

**É bom saber.** Os proxies gratuitos são mantidos por desconhecidos. Não configure este endereço no navegador que usa todo dia e nunca acesse seu e-mail ou banco por ele.

## Quando precisar de mais

- **Outro endereço quando houver erros, a cada poucos minutos ou quando você pedir.** Veja [Trocar a saída automaticamente](../gateway/exit-rotation.md).
- **Manter o mesmo endereço por algum tempo.** Coloque o nome de uma sessão no usuário. Veja [o manual](../program/manual.en.md#gateway).
- **Uma porta para cada país ou tarefa.** Veja [Portas de grupo](../gateway/group-ports.md).
- **Usar proxies seus ou pagos também.** Adicione-os em [Meus proxies](../proxies/personal.md) e ative-os [nas mesmas configurações](../gateway/exit-rotation.md).

## Se não funcionou

- **“Proxies no pool” mostra 0.** Essa informação aparece em **Mais configurações**. Nenhum proxy está funcionando no momento: pesquise ou verifique de novo.
- **O programa não consegue se conectar.** Compare o endereço, a porta, o login e a senha com os que aparecem no aplicativo e confira se **Gateway** está ligado. Tente o outro tipo, HTTP ou SOCKS5.
- **Alguns sites abrem, outros não.** Um proxy que abre um site pode ser bloqueado por outro. Verifique os proxies com o site de que precisa.
- **Seu programa é um script.** Veja exemplos prontos para [várias linguagens](../automation/clients-other-languages.md) ou [conecte-o à API](api-mcp-n8n.pt.md).
- **Os nomes à esquerda estão diferentes.** O **Modo avançado** está ativado. Pressione-o no alto para voltar à visão simples descrita nesta página.
- **Você quer voltar ao normal.** Desative o proxy nas configurações do programa.

Não deu certo? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
