---
layout: guide
lang: pt
title: "Conectar um script, um agente de IA ou o n8n"
description: "Receba um proxy que funciona por um endereço local e escolha o jeito certo de conectar o resto."
entrance: proxies
order: 23
---

# Conectar um script, um agente de IA ou o n8n

[English](api-mcp-n8n.md)

Esta página é para quem escreve scripts ou monta automações. O seu script pergunta ao aplicativo no seu próprio computador e recebe um proxy que funciona. Nada fica aberto para a rede.

Primeiro [encontre proxies gratuitos](find-free-proxies.pt.md) ou [verifique a sua própria lista](check-my-list.pt.md). Os proxies gratuitos são mantidos por desconhecidos, então não envie senhas nem dados pessoais por eles.

**O botão de que você precisa: Copiar**

## O que fazer

1. Abra o Proxy Workbench e escolha **Gateway** à esquerda.
2. Abra **Mais configurações**. No fim da página, encontre a linha **API para os seus programas:** e clique em **Copiar**.
3. Cole o endereço copiado no navegador. Você vê um proxy que funciona. Recarregue a página para receber outro.
4. Use o mesmo endereço no seu script:

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.pt.png | alt: A linha API para os seus programas com o botão Copiar -->

## Quando você precisar de mais

- **Iniciar verificações e ler resultados em um programa.** Ative o **Modo avançado** no alto, abra **Chaves** e clique em **Emitir a primeira chave**. O segredo é mostrado uma única vez. Depois siga o [guia da API](../automation/api.md) (em inglês).
- **Um agente de IA.** Um servidor MCP local informa a ele quantos proxies funcionam e como anda uma verificação. Ele só lê até você permitir mais. [Guia do MCP](../automation/mcp-status.md) (em inglês)
- **n8n.** No seu próprio servidor n8n, instale o node da comunidade `n8n-nodes-proxy-workbench`. [Guia do n8n](../automation/n8n.md) (em inglês)

## Se não deu certo

- **O navegador mostra um erro no lugar de um proxy.** Talvez não haja nenhum proxy SOCKS5 no momento. Troque `socks5` por `all` no endereço ou busque de novo.
- **O navegador não abre o endereço.** O Proxy Workbench precisa estar aberto no mesmo computador. Compare a porta com a que aparece no aplicativo.
- **A API responde 403.** A chave não tem a permissão necessária. Emita outra com essa permissão.
- **Você usa Docker.** Dentro de um contêiner, `127.0.0.1` é o próprio contêiner. Veja o [guia do Docker](../automation/docker.md) (em inglês).
- **Os nomes à esquerda são diferentes.** O **Modo avançado** está ativado. Clique nele no alto para voltar à visualização simples descrita nesta página.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
