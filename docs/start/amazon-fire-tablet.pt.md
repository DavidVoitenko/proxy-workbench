---
layout: guide
lang: pt
title: "VPN em um tablet Amazon Fire"
description: "Veja se o seu tablet Fire usa o Fire OS 7 ou uma versão anterior e instale o Workbench VPN ou use um proxy Wi-Fi."
entrance: open
order: 3.7
---

# VPN em um tablet Amazon Fire

[English](amazon-fire-tablet.md)

Os tablets Amazon Fire não trazem o Google Play, e as versões antigas do Fire OS são antigas demais para o Workbench VPN (aplicativo Android).

## Verifique a versão do Fire OS

Abra **Configurações → Opções do dispositivo → Atualizações do sistema** para ver a versão do Fire OS (veja a [lista de modelos de tablet da Amazon](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (baseado no Android 11, API 30) atende ao requisito de versão do Android. Exemplos incluem Fire 7 (12ª geração, 2022), Fire HD 8 (12ª geração, 2022 e 2024), Fire HD 10 (13ª geração, 2023) e Fire Max 11 (13ª geração, 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (baseado no Android 9) também serve.
- Fire OS 6 (baseado no Android 7.1) ou anterior: o Workbench VPN exige Android 8 ou mais recente e não vai instalar. Use um proxy Wi-Fi de um [celular](share-from-phone.pt.md) ou [computador](tv-console-router.pt.md), ou um [roteador](home-router.pt.md).

## Instale o aplicativo Android no Fire OS 7+

1. Abra o Silk Browser no tablet, acesse a [página de download](https://proxyworkbench.com/download.pt.html#android) e baixe o arquivo `.apk` `ARM64`. Se ele não instalar, tente `ARMv7`.
2. Abra **Configurações → Segurança e privacidade → Apps de fontes desconhecidas** (ou Instalar apps desconhecidos).
3. Permita que o Silk Browser (ou o aplicativo de arquivos com que você vai abrir o `.apk`) instale aplicativos.
4. Abra o `.apk` baixado e toque em **Instalar**.
5. Volte à mesma opção do passo 2 e desative a permissão de novo.
6. Abra o Workbench VPN, toque em **Começar**, depois em **Conectar**, e confirme o pedido de VPN.

Servidores gratuitos pertencem a desconhecidos, que podem ver quais sites você acessa. Evite banco e senhas neles ([É seguro?](is-it-safe.pt.md)).

## Se não funcionou

- **“There was a problem parsing the package.”** Na maioria das vezes, o tablet usa Fire OS 6 ou anterior (Android 7.1 ou anterior), ou o download ficou incompleto. Apague o arquivo e verifique primeiro a versão do Fire OS.
- Erro de arquitetura errada. Tente o `.apk` `ARMv7` na mesma página de download.
- Aviso de desenvolvedor desconhecido. Isso é normal fora da Amazon Appstore. Se o aviso falar em malware ou vírus, pare e não desative as verificações de segurança.
- Precisa de outra opção. Compartilhe a VPN por proxy Wi-Fi a partir de um [computador](tv-console-router.pt.md) ou de um [celular Android](share-from-phone.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
