---
layout: guide
lang: pt
title: "ChatGPT e outros serviços de IA não abrem"
description: "Escolha os serviços de que precisa. O aplicativo encontra um caminho que realmente funciona e conecta você."
entrance: open
order: 5
---

# ChatGPT e outros serviços de IA não abrem

[English](ai-services.md)

Um serviço de IA pode mostrar a página e ainda assim não aceitar o seu país ou endereço. O aplicativo verifica cada serviço conforme as regras dele. Por isso, uma página que diz “indisponível no seu país” não conta como acesso. Ele conhece ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney e Mistral.

**O botão de que você precisa: Encontrar uma forma e conectar**

## No computador

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Todos os métodos e ajustes** e depois **Para serviços de IA: ChatGPT, Claude, Gemini**.
3. Escolha os serviços de que precisa. ChatGPT, Claude e Gemini já vêm selecionados: pressione um deles para desmarcá-lo. Quanto mais serviços escolher, mais difícil será encontrar um endereço que funcione para todos.
4. Pressione **Verificar daqui**. Se todos aparecerem como **funciona**, o problema não é a rede e você não precisa fazer mais nada.
5. Pressione **Encontrar uma forma e conectar**. Primeiro o aplicativo tenta usar os seus servidores e pede autorização antes de usar servidores de outras pessoas.
6. Espere aparecer **Você está conectado** ou **Ativado, sem servidor**. O aplicativo só conecta quando todos os serviços escolhidos permitem o acesso. Depois, abra o serviço e entre na sua conta normalmente.

<img src="../assets/screenshots/open/ai-services.webp" alt="Lista de serviços de IA com o resultado da verificação" width="440">

## Em um celular Android

1. No [Workbench VPN](phone-android.pt.md), toque em **Mais** e depois em **Serviços de IA**.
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
- **Você prefere usar o terminal.** Com o pacote Python, `proxy-workbench unblock check` verifica o acesso daqui e `proxy-workbench unblock up --auto --for chatgpt --system-proxy` encontra um caminho e conecta o navegador. Para todos os serviços, escreva `ai`. No instalador do Windows, o comando é `proxy-workbench-cli`.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
