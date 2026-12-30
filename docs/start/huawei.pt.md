---
layout: guide
lang: pt
title: "VPN em um celular ou tablet Huawei"
description: "Veja se o seu aparelho Huawei usa EMUI/HarmonyOS 2 a 4 ou HarmonyOS NEXT (5+) para instalar o Workbench VPN ou usar um proxy."
entrance: open
order: 2.3
---

# VPN em um celular ou tablet Huawei

[English](huawei.md)

Você quer usar o Workbench VPN em um aparelho Huawei e não sabe se o arquivo `.apk` instala ou se precisa usar um proxy do computador.

## Verificar a compatibilidade com Android

Veja em Configurações → Sobre o telefone (consulte o [Suporte Huawei](https://consumer.huawei.com/en/support/) e o [Huawei Developers](https://developer.huawei.com/consumer/en/)):

| Versão do sistema | Roda o Workbench VPN? | O que fazer |
| --- | --- | --- |
| EMUI 10 a 14 | Se o aparelho aceitar Android 10 ou mais recente | Instale o Workbench VPN pelos passos abaixo |
| HarmonyOS 2 a 4 com suporte a apps Android | Se o aparelho aceitar Android 10 ou mais recente | Instale o Workbench VPN pelos passos abaixo |
| EMUI 9 ou anterior (Android 9 ou anterior) | Não | Use proxy Wi-Fi de um [computador](tv-console-router.pt.md) ou de [outro celular](share-from-phone.pt.md) |
| HarmonyOS NEXT / HarmonyOS 5+ | Não | Não roda arquivos Android `.apk`; use proxy de um [computador](tv-console-router.pt.md), de [outro celular](share-from-phone.pt.md) ou de um [roteador](home-router.pt.md) |

## Instalar no EMUI 10+ ou HarmonyOS 2 a 4 (Android)

1. Abra a [página de download](https://proxyworkbench.com/download.pt.html#android) e baixe o arquivo `.apk` `ARM64`.
2. Abra Configurações → Segurança (ou Segurança e privacidade) → Mais configurações → Instalar apps de fontes externas e permita o seu navegador.
3. Abra o `.apk` baixado. Se o HarmonyOS App Guard avisar que o app não é da AppGallery, continue só se você baixou da nossa página oficial e conferiu o SHA-256.
4. Abra o Workbench VPN, toque em **Começar**, depois em **Conectar**, e aceite o pedido de VPN.
5. Desative a permissão de fontes externas do passo 2. Se quiser, abra Configurações → Bateria → Inicialização de apps, encontre o Workbench VPN, desative Gerenciar automaticamente e mantenha Executar em segundo plano ligado para o celular não fechar a VPN.

Servidores grátis pertencem a desconhecidos, que podem ver quais sites você visita. Evite bancos e senhas neles ([É seguro?](is-it-safe.pt.md)).

## Se não funcionou

- O arquivo não abre ou diz que é incompatível. O seu aparelho pode estar no HarmonyOS NEXT (5+) ou no EMUI 9 ou anterior. Use proxy Wi-Fi de um [computador](tv-console-router.pt.md) ou de um [celular Android](share-from-phone.pt.md), ou um [roteador com o seu próprio servidor](home-router.pt.md).
- O sistema avisa sobre malware ou vírus. Pare na hora e não ignore o aviso; confira o SHA-256 do arquivo na página de download.
- A VPN desconecta quando a tela apaga. Confira a opção de inicialização de apps em Bateria no passo 5.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
