---
layout: guide
lang: pt
title: "Conectar pelo meu proxy"
description: "Cole o que o vendedor enviou. O aplicativo testa o proxy nos seus sites e se conecta."
entrance: open
order: 4
---

# Conectar pelo meu proxy

[English](own-proxy.md)

Você comprou um proxy ou recebeu um do trabalho. Não precisa transformar a mensagem do vendedor em outro formato. O aplicativo entende uma linha, uma tabela, um e-mail com “Login: … Senha: …” e um link do Telegram.

**O botão que você precisa: Adicionar e conectar**

## No computador

1. Copie tudo o que o vendedor enviou.
2. Abra o Proxy Workbench e escolha **Internet aberta** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../download-warnings.md#if-your-system-warns-about-a-download).
3. Toque em **Meu servidor ou proxy** e cole o conteúdo.
4. Toque em **Adicionar e conectar**. O aplicativo identifica o tipo de proxy, verifica se os sites abrem por ele e se conecta.
5. Quando aparecer **Conectado**, confira o país. O aplicativo avisa se não for o país prometido pelo vendedor.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Proxy colado após a verificação, com o país e o tempo de resposta" width="440">

## No celular

- **Android:** no [Workbench VPN](phone-android.pt.md), toque em **Mais**, depois em **Meu servidor** e em **Tem um proxy?**
- **iPhone:** adicione o proxy no computador e [passe-o com um código](phone-iphone.pt.md#1-com-meu-servidor).

## Um endereço ou vários

- **Vários proxies.** Cole todos, um por linha. O aplicativo usa o mais rápido e troca quando ele para de funcionar.
- **Sempre o mesmo endereço.** Escolha um proxy em **Mais ajustes → Escolher ou verificar minhas chaves**. O aplicativo continuará usando esse proxy.
- **Um endereço novo a cada conexão.** Isso serve para programas, não para um navegador: [um endereço para meu programa](one-address.pt.md).
- **Testar uma lista longa nos seus sites.** Veja [verificar minha lista](check-my-list.pt.md).

**É bom saber.** O vendedor vê quais sites você acessa. Um proxy comum também não esconde essa informação da sua rede.

## Se não funcionar

- **“Usuário ou senha incorretos”.** Copie os dados de novo. Alguns vendedores só permitem acesso a partir de um endereço que você indica na sua conta.
- **O proxy não responde.** Confira na sua conta se ele está pago e ativado.
- **O aplicativo pergunta o tipo de proxy.** Procure HTTP, HTTPS ou SOCKS5 na mensagem do vendedor e escolha essa opção.
- **SOCKS4.** A VPN não aceita esse tipo antigo. Peça SOCKS5 ao vendedor.
- **Um site recusa o endereço.** Muita gente usa o mesmo proxy. Peça outro endereço.
