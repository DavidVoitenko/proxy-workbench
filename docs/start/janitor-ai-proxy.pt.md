---
layout: guide
lang: pt
title: "Proxy para Janitor AI: endereço de modelo, não proxy de rede"
description: "Por que proxies IP:port não servem na aba Proxy do Janitor AI e o que preencher no lugar."
entrance: open
order: 6.5
---

# Proxy para Janitor AI: endereço de modelo, não proxy de rede

[English](janitor-ai-proxy.md)

Você procurou por um "proxy para Janitor AI" e recebeu endereços `IP:port`, ou colou o endereço `127.0.0.1` do Proxy Workbench na aba **Proxy** do Janitor AI e recebeu um erro.

No Janitor AI (**API Settings → Proxy**), a palavra **Proxy** significa o **endereço de API de um modelo de IA compatível com OpenAI** (uma URL `https://` de um serviço de modelos como o OpenRouter), e não um proxy de rede HTTP ou SOCKS5.

1. Mantenha o acesso à rede separado da URL do modelo. Se o próprio site do Janitor AI não abre na sua rede, conecte o navegador com [um botão](connect.pt.md) no Proxy Workbench primeiro. **Não** cole `127.0.0.1` nem um proxy de rede nas configurações do Janitor AI.
2. Escolha um provedor oficial de modelos de IA com uma API de chat compatível com OpenAI (por exemplo, [OpenRouter](https://openrouter.ai/) ou outro serviço em que você confie) e crie uma chave de API na sua conta lá. Mantenha essa chave privada.
3. Copie o **Model Name** (ID do modelo) exato da lista de modelos do provedor sem alterar nenhum caractere.
4. Em um chat do Janitor AI, abra o menu → **API Settings → Proxy**, adicione uma configuração e preencha:
   - **Model Name**: o ID exato do modelo do passo 3.
   - **Proxy URL** (API URL): o endpoint de chat do provedor (para OpenRouter: `https://openrouter.ai/api/v1/chat/completions`, sem nada extra no final).
   - **API Key**: sua chave de API do passo 2.
5. Pressione **Save Settings** e **recarregue a aba do navegador** (`F5`). Sem recarregar, o Janitor AI pode ignorar as novas configurações.

## Se não funcionou

- **Erro `401` ou `403`.** Cole a chave de API novamente sem espaços extras e confirme que ela está ativa na conta do provedor.
- **Erro `404` ou modelo não encontrado.** Confira se a URL termina em `/chat/completions` (para OpenRouter) e se o ID do modelo corresponde exatamente à página do provedor.
- **Erro `429` (limite de requisições).** Planos gratuitos de modelos têm limites rígidos de pedidos; espere um pouco ou escolha outro ID de modelo.
- **O próprio site do Janitor AI não abre.** Veja [ChatGPT e outros serviços de IA](ai-services.pt.md) ou [Um site ou mensageiro não abre](site-does-not-open.pt.md). Nunca envie chaves de API pagas por proxies gratuitos não confiáveis ([É seguro?](is-it-safe.pt.md)).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
