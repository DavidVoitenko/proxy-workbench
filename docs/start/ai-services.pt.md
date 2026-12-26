---
layout: guide
lang: pt
title: "ChatGPT e outros serviços de IA não abrem"
description: "Escolha os serviços de que precisa. O aplicativo procura um caminho que permita o acesso e conecta você."
entrance: open
order: 6
---

# ChatGPT e outros serviços de IA não abrem

[English](ai-services.md)

Um serviço de IA pode mostrar a página e ainda assim não aceitar o seu país ou endereço. O aplicativo verifica cada serviço conforme as regras dele. Por isso, uma página que diz “indisponível no seu país” não conta como acesso. Ele conhece ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney e Mistral.

**O botão de que você precisa: Encontrar uma forma e conectar**

## No computador

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Todos os métodos e ajustes** e depois **Para serviços de IA: ChatGPT, Claude, Gemini**.
3. Escolha só os serviços de que precisa e pressione **Verificar daqui**. Se todos aparecerem como **funciona**, o problema não é a rede.
4. Pressione **Encontrar uma forma e conectar**. Primeiro, o aplicativo tenta usar seus servidores e pede autorização antes de usar servidores de outras pessoas.
5. Espere aparecer **Você está conectado** ou **Ativado, sem servidor**. Abra o serviço e entre na sua conta normalmente.

Depois que você concordar em usar servidores públicos, o aplicativo também lê `opens.json` ao lado da lista de servidores (no máximo uma vez a cada três horas; é ignorado se tiver mais de 24 horas). Em ChatGPT, Claude, Gemini e Copilot, ele mostra quantos países permitem o acesso, por exemplo **Abre em 53 de 55 países**. Quando um país escolhido recusa um dos seus serviços, ele sugere outros países e oferece um botão para trocar. Durante a busca, os países em que todos os serviços escolhidos abriram são tentados primeiro; os desconhecidos, em seguida; e os recusados, por último. Todo servidor continua sendo testado antes do uso, e um país escolhido por você sempre vem primeiro.

<img src="../assets/screenshots/open/ai-services.pt.webp" alt="Lista de serviços de IA com o resultado da verificação" width="440">

## Em um celular Android

1. No [Workbench VPN](phone-android.pt.md), toque em **Mais** e depois em **Para serviços de IA**.
2. Escolha os serviços de que precisa. O aplicativo procura um servidor que permita acessar todos eles e se conecta.

## O que os resultados significam

- **Funciona.** O serviço aceita este endereço. O aplicativo não entra na sua conta, então não consegue ver os limites dela.
- **Indisponível no país deste endereço.** Você precisa de um servidor em outro país.
- **Este endereço foi recusado.** O país é aceito, mas o serviço bloqueou este endereço específico. Outro pode funcionar.
- **O próprio serviço está fora do ar.** Espere e tente de novo.
- **Não foi possível saber.** Abra o serviço no navegador e confira.

**É bom saber.** Usar outro país não muda os termos do serviço, que ainda pode limitar a sua conta. OpenAI e Anthropic publicam listas de países: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Se não funcionou

- **“Nenhum recurso do aplicativo conseguiu abrir estes sites.”** Escolha menos serviços e tente de novo. A mensagem informa quais recusaram.
- **O aplicativo diz “funciona”, mas o navegador pergunta se você é uma pessoa.** Confirme você mesmo no navegador. O aplicativo não faz isso por você.
- **Funcionou e parou.** O serviço bloqueou o endereço. Pressione **Encontrar uma forma e conectar** de novo.
- **Acontece com frequência.** Esses serviços bloqueiam muitos endereços gratuitos. [Seu próprio proxy](own-proxy.pt.md) costuma ser mais estável e mantém o mesmo endereço.
- **Você prefere usar o terminal.** Com o pacote Python, `proxy-workbench unblock check` verifica o acesso daqui (e mostra as mesmas contagens por país e sugestões quando um `opens.json` recente está salvo) e `proxy-workbench unblock up --auto --for chatgpt --system-proxy` encontra um caminho e conecta o navegador. Para todos os serviços, escreva `ai`. No instalador do Windows, o comando é `proxy-workbench-cli`.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
