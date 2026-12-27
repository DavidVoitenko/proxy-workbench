---
layout: guide
lang: pt
title: "O Gemini está indisponível mesmo com VPN"
description: "Confira o endereço do servidor, os cookies do navegador e o país da conta Google passo a passo."
entrance: open
order: 28
---

# O Gemini está indisponível mesmo com VPN

[English](gemini.md)

O Google Gemini diz que não está disponível no seu país ou não abre mesmo com a VPN conectada.

## O que verificar passo a passo

1. No computador, abra **Todos os métodos e ajustes**, depois **Para serviços de IA: ChatGPT, Claude, Gemini**, marque Gemini e pressione **Encontrar uma forma e conectar** ([ChatGPT e outros serviços de IA](ai-services.pt.md)). No Android, abra **Mais** → **Para serviços de IA** e escolha Gemini.
2. Veja qual país os sites enxergam na [página de verificação de conexão](https://proxyworkbench.com/vpn-check.pt.html) e compare com os [países compatíveis com o Gemini](https://support.google.com/gemini/answer/13594961) do Google.
3. Abra `gemini.google.com` em uma nova janela anônima para testar sem cookies salvos.
4. Confira o país da sua conta Google, a idade mínima e o perfil de pagamentos. O Google avalia o vínculo da conta e regras de trabalho, escola ou Family Link, não só o seu endereço IP. Se você se mudou de vez e o país listado estiver errado, veja o [formulário de associação de país do Google](https://policies.google.com/country-association-form).
5. Se você usa o aplicativo móvel do Gemini, saiba que a lista de países compatíveis pode ser diferente da versão na web e também depende do país do Google Play.

Servidores públicos gratuitos costumam ser bloqueados pelo Google ou sinalizados para verificação. Não digite sua senha do Google em servidores de desconhecidos ([É seguro?](is-it-safe.pt.md)); para entrar com frequência, use [seu próprio servidor](own-server.pt.md) ou [seu próprio proxy](own-proxy.pt.md).

## Se não funcionou

- O servidor é recusado. Tente **Outro servidor** ou escolha outro país em **Para serviços de IA**.
- Conta de trabalho, escola ou gerenciada. Um administrador pode desativar o Gemini mesmo com outra localização ou VPN.
- O Google pede para provar que você é humano. Faça a verificação você mesmo no navegador. O Proxy Workbench nunca resolve isso por você.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
