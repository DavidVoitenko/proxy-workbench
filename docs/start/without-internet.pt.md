---
layout: guide
lang: pt
title: "Passe o aplicativo adiante sem internet"
description: "Entregue o aplicativo e seus servidores a alguém próximo: por Wi-Fi, com códigos ou num pendrive."
entrance: open
order: 15
---

# Passe o aplicativo adiante sem internet

[English](without-internet.md)

A outra pessoa não consegue abrir a página de download. Entregue o aplicativo e os servidores que funcionam diretamente a ela.

> **Alguém está dando o aplicativo para você?** Aceite só de alguém que conhece. Um programa de desconhecidos pode fazer qualquer coisa no seu aparelho.

**O botão de que você precisa: Compartilhar o app**

## Vocês estão no mesmo lugar: usem o Wi-Fi

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Todos os métodos e ajustes**, depois **Compartilhar o app**. Abra **O GitHub não abre?** e pressione **Compartilhar sem internet**.
3. Em **Incluir o aplicativo para**, escolha o sistema do outro aparelho.
4. Pressione **Compartilhar por Wi-Fi**. Vai aparecer um código QR e um número.
5. A outra pessoa se conecta ao mesmo Wi-Fi, aponta a câmera para o código QR e abre a página. O navegador pode avisar sobre o certificado: isso é esperado, a página está no seu computador. Depois, ela digita o número.
6. Ela baixa o aplicativo nessa página e abre o arquivo.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Código e número para o outro aparelho" width="440">

Num celular Android é mais simples: toque em **Mais**, depois em **Compartilhar o app**, **O GitHub não abre?** e **Compartilhar por Wi-Fi**. O Wi-Fi não precisa ter internet; o ponto de acesso do celular basta.

## Leve num pendrive

1. Baixe o aplicativo para o outro computador na [página de downloads](https://proxyworkbench.com/download.pt.html). [Confira a soma de verificação](../program/download-warnings.md#step-2-compare-the-checksum) e copie o arquivo para o pendrive.
2. Abra o Proxy Workbench, escolha **Internet**, depois **Todos os métodos e ajustes** e **Compartilhar o app**. Abra **O GitHub não abre?**, pressione **Compartilhar sem internet** e escolha os servidores em **Quais servidores passar**.
3. Pressione **Criar um arquivo**. Vai aparecer um arquivo com nome terminado em `.pwopen` e uma senha.
4. Copie o arquivo para o pendrive. Anote a senha num papel e guarde-a em outro lugar.
5. No outro computador, copie os dois arquivos do pendrive e [abra o aplicativo com segurança](../program/download-warnings.md#step-3-open-the-file).
6. No aplicativo, abra o mesmo lugar: **Compartilhar o app → O GitHub não abre? → Compartilhar sem internet**. Pressione **Recebi um arquivo**, escolha o arquivo que termina em `.pwopen` e digite a senha.
7. Pressione **Verificar o arquivo** e depois **Adicionar os servidores e salvar os arquivos**. Por fim, pressione **Conectar**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Arquivo salvo e senha mostrada pelo aplicativo -->

**É bom saber.** Quem recebe os seus servidores pode usá-los como você. Passe-os apenas a pessoas de confiança.

## Se não funcionou

- **Você não encontra o arquivo salvo.** Pressione **Copiar** ao lado do caminho. No Mac, pressione Cmd+Shift+G no Finder e cole o caminho. No Windows, cole-o na barra de endereço de uma pasta, apague o nome do arquivo no fim e pressione Enter.
- **O outro computador diz que falta uma parte do aplicativo.** Um antivírus provavelmente a removeu: [saiba o que fazer](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Ou pressione **Usar um arquivo** e escolha o arquivo `.pwopen`, se você colocou nele o aplicativo para esse sistema.
- **A senha não confere.** Compare com o papel, grupo por grupo. Ela nunca contém as letras I, L, O ou U.
- **O navegador avisa sobre o certificado da página.** Isso é esperado: a página está no seu computador. Confira o número.
- **A outra pessoa tem iPhone.** Veja [Conectar um iPhone](phone-iphone.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
