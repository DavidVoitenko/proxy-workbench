---
layout: guide
lang: pt
title: "Escolher o que passa pela VPN"
description: "O computador inteiro ou só o navegador; todos os sites ou apenas alguns."
entrance: open
order: 9
---

# Escolher o que passa pela VPN

[English](whole-computer.md)

No início, a VPN protege o navegador e a maioria dos programas. Alguns ignoram a VPN e acessam a internet como antes. Um botão inclui todos os programas.

**O botão que você precisa: Todo o computador**

## O computador inteiro

1. Abra o Proxy Workbench e escolha **Internet aberta** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../download-warnings.md#if-your-system-warns-about-a-download).
2. Toque em **Conectar** e espere aparecer **Conectado**.
3. Ative **Todo o computador**.
4. O sistema pedirá permissão. Digite sua senha no Mac ou Linux, ou toque em **Sim** no Windows. Essa janela é do sistema; o aplicativo não vê sua senha.
5. Espere aparecer **Todos os navegadores e aplicativos** abaixo do botão.

<!-- screenshot: ../assets/screenshots/open/whole-computer.png | alt: O botão Todo o computador está ativado; abaixo aparece Todos os navegadores e aplicativos -->

Desative o botão para a VPN voltar a proteger só o navegador e a maioria dos programas. Nada é instalado no sistema, então ele pedirá permissão de novo quando você reiniciar o aplicativo.

## Só alguns sites

1. Toque em **Mais ajustes** e depois em **Escolher quais sites passam pela conexão**.
2. Escolha uma das três opções:
   - **Todos.**
   - **Só os sites da minha lista.** Os outros abrem direto, sem VPN.
   - **Todos, exceto.** É útil para o banco e outros sites que recusam VPN.
3. Digite os sites, um por linha.
4. Toque em **Salvar**.

Os sites que abrem direto sempre veem seu próprio endereço.

## Bloquear tudo quando a VPN cair

No mesmo lugar, marque **Ficar offline se a conexão cair**. Se a VPN parar, os sites esperam até ela voltar. Para acessar a internet sem a VPN, toque em **Desconectar**.

## Se não funcionar

- **Você fechou a janela do sistema.** Ative o botão de novo e aceite.
- **Você usa um computador da empresa ou da escola.** Talvez ele não permita isso. Deixe o botão desativado; o navegador funciona sem essa opção.
- **Outra VPN está ativa.** Desative a outra primeiro.
- **O Linux não mostra a janela da senha.** O ambiente de trabalho precisa do `pkexec`. Instale o pacote `polkit` e tente de novo.
- **Um site se recusa a abrir.** Adicione-o à lista **Todos, exceto**.
