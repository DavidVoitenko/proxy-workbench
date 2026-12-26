---
layout: guide
lang: pt
title: "VPN grátis para Windows sem cadastro"
description: "Instale o Proxy Workbench no Windows 10 ou 11 sem conta nem anúncios, confira o arquivo e conecte com um botão."
entrance: open
order: 61
---

# VPN grátis para Windows sem cadastro

[English](free-vpn-windows.md)

O Proxy Workbench é uma VPN grátis e de código aberto para Windows 10 e 11 (64 bits), sem conta, sem anúncios e sem documentos. Pressione **Conectar** e o app procura um servidor ou proxy funcionando, mantendo os ajustes do navegador fáceis de restaurar.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pt.html">Baixar o Proxy Workbench</a></p>

## Como conectar no Windows

1. Baixe o instalador do Windows (ou o arquivo portátil) na [página de download](https://proxyworkbench.com/download.pt.html) e compare a soma SHA-256 antes de abrir. Você também pode usar o PowerShell: `irm https://proxyworkbench.com/install.ps1 | iex` ([detalhes do comando único](connect.pt.md#one-command)).
2. Execute o arquivo. Se o Windows mostrar “O Windows protegeu o computador”, clique em **Mais informações** e em **Executar assim mesmo** ([por que o aviso aparece](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Abra o Proxy Workbench, escolha **Internet** à esquerda e pressione **Conectar**.
4. Leia o aviso inicial sobre servidores grátis: desconhecidos mantêm esses servidores e veem quais sites você abre. Pressione **Entendi, conectar**, ou **Só sem servidores de outros** para pulá-los.
5. Espere aparecer **Você está conectado** ou **Ativado, sem servidor**. Para apps fora do navegador, ative [**Todo o computador**](whole-computer.pt.md). Pressione **Desconectar** ao terminar.

Servidores grátis pertencem a desconhecidos: bons para páginas públicas e vídeos, não para senhas, banco nem documentos de trabalho ([É seguro?](is-it-safe.pt.md)). O código-fonte é aberto sob AGPL-3.0-only.

## Por que o Windows SmartScreen avisa sobre o instalador?

A versão para Windows ainda não tem assinatura paga de editor, então o SmartScreen mostra “Editor desconhecido” mesmo para o arquivo real. Confira primeiro a soma SHA-256 na página de download e nunca desative o Smart App Control nem os avisos do antivírus.

## Funciona no Windows 7 ou com o Smart App Control?

O Proxy Workbench não roda no Windows 7; um PC antigo pode usar a conexão compartilhada de um computador mais novo na mesma rede de casa ([guia do Windows 7](windows-7.pt.md)). O Smart App Control bloqueia apps sem assinatura, então mantenha-o ativado e use outro computador ou um [celular Android](phone-android.pt.md).

## Posso direcionar só um programa do Windows pela VPN?

Sim. Em **Todos os métodos e ajustes → Escolher quais sites usam a conexão → Programas**, escolha **Só estes programas pela VPN**, adicione o programa e ative **Computador inteiro, todos os programas (VPN)** ([detalhes](one-program.pt.md)).

## Se não funcionou

- **O antivírus apaga `mihomo-`.** Esse é o componente de rede de código aberto incluído no app. Siga [os passos exatos](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) em vez de desligar o antivírus.
- **Só o navegador usa a VPN.** Ative [**Todo o computador**](whole-computer.pt.md) e confirme a janela de permissão do Windows.
- **Sem internet após uma falha.** Abra o Proxy Workbench de novo para restaurar os ajustes de proxy ou leia [Corrigir a internet após uma VPN](fix-internet.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
