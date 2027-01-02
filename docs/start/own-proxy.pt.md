---
layout: guide
lang: pt
title: "Conectar pelo meu proxy"
description: "Cole o que o vendedor enviou. O aplicativo testa o proxy nos seus sites e se conecta."
entrance: open
order: 10
---

# Conectar pelo meu proxy

[English](own-proxy.md)

Você comprou um proxy e quer que o computador ou o celular acesse a internet por ele, como em uma VPN. Não precisa reescrever nada: o aplicativo entende uma linha, uma tabela, um e-mail com “Login: … Senha: …” e um link do Telegram.

**O botão que você precisa: Verificar e conectar**

## No computador

1. Copie tudo o que o vendedor enviou.
2. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Pressione **Tenho meu próprio proxy** e cole na caixa o que você copiou.
4. Pressione **Verificar e conectar**. O aplicativo identifica o tipo de proxy, verifica se os sites abrem por ele e se conecta.
5. Quando aparecer **Você está conectado**, confira o país. Se o vendedor mencionou um país e os sites mostrarem outro, o aplicativo avisa.

<img src="../assets/screenshots/open/own-proxy-checked.pt.webp" alt="A mensagem do vendedor no campo e, abaixo, o botão Verificar e conectar" width="440">

## No celular

- **Android:** no [Workbench VPN](phone-android.pt.md), toque em **Mais** e depois em **Meu servidor ou proxy**. Cole a linha e toque em **Verificar e conectar**.
- **iPhone:** adicione o proxy no computador e [passe-o com um código](phone-iphone.pt.md#3-com-meu-próprio-proxy).

## Um endereço ou vários

- **Vários proxies.** Cole todos, um por linha. O aplicativo usa o mais rápido e troca quando ele para de funcionar. Quando nenhum dos seus responde, o aplicativo pergunta antes de usar um servidor gratuito.
- **Sempre o mesmo endereço.** Abra **Todos os métodos e ajustes → Para quem entende do assunto → Meus servidores** e pressione **Usar** ao lado de um proxy. O aplicativo continuará usando esse proxy.
- **Um endereço novo a cada conexão.** Isso serve para programas, não para um navegador: [um endereço para meu programa](one-address.pt.md).
- **Testar uma lista longa nos seus sites.** Veja [verificar minha lista](check-my-list.pt.md).

**É bom saber.** O vendedor vê quais sites você acessa. Um proxy comum não criptografa a conexão, então seu provedor de internet e quem controla o Wi-Fi também veem esses sites.

## Se não funcionar

- **“Usuário ou senha incorretos”.** Copie os dados de novo. Alguns vendedores só permitem acesso de um endereço de internet que você cadastrou na sua conta no site deles.
- **O proxy não responde.** Confira na sua conta se ele está pago e ativado.
- **O aplicativo pergunta o tipo de proxy.** Procure HTTP, HTTPS ou SOCKS5 na mensagem do vendedor e escolha essa opção.
- **SOCKS4.** A VPN não aceita esse tipo antigo. Peça SOCKS5 ao vendedor.
- **Um site recusa o endereço.** Muita gente usa o mesmo proxy. Peça outro endereço.

Não deu certo? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
