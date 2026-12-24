---
layout: guide
lang: pt
title: "Um programa pela VPN"
description: "Deixe um programa fora da VPN ou use a VPN somente em um programa."
entrance: open
order: 17
---

# Um programa pela VPN

[English](one-program.md)

Um jogo ou aplicativo de banco não funciona com a VPN? Deixe-o acessar a internet diretamente. Ou o contrário: só um programa precisa da VPN.

## Um programa fora da VPN, no computador

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Todos os métodos e ajustes** e depois **Escolher quais sites usam a conexão**.
3. Em **Apps sem VPN**, pressione **Escolher um aplicativo** e escolha o arquivo dele. A alteração é salva na hora.
4. O programa abre outro, como um jogo aberto por um inicializador? Adicione esse outro também.

Nesses programas, os sites veem seu próprio endereço. A lista fica inativa enquanto **Sempre ocultar meu endereço** estiver ativado. Em um Mac com macOS 27, esse botão não aparece: o sistema não diferencia os programas. Escolha **Todos, exceto** e informe os sites no lugar.

## Só um programa pela VPN, no computador

1. No mesmo lugar, escolha **Só programas que eu configurar** e pressione **Salvar**.
2. Pressione **Conectar** e abra **Detalhes**. Copie o **Endereço local**.
3. Nas configurações do programa, encontre a opção de proxy e informe esse endereço.

O navegador e todos os outros programas continuam acessando a internet como antes.

## No celular Android

1. Em [Workbench VPN](phone-android.pt.md), toque em **Mais** e depois em **Aplicativos que usam a VPN**.
2. Desative os aplicativos que devem ficar de fora. Há espaço para 50.

## Se não funcionou

- **O programa continua usando a VPN.** Feche-o e abra de novo. No Linux, escolha o próprio programa, geralmente em `/usr/lib` ou `/opt`. Isso não funciona com Snap, Flatpak e AppImage.
- **A linha diz “Provedor não encontrado neste armazenamento. Atualize a lista”.** Uma atualização pode ter mudado o local do programa. Remova a linha e escolha o programa de novo.
- **O programa não tem um campo de proxy.** Nesse caso, [**Todo o computador**](whole-computer.pt.md), com uma lista de programas fora da VPN, é mais simples.

Algo não funcionou? Pergunte a uma IA ou [escreva para o projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
