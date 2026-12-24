---
layout: guide
lang: pt
title: "Escolher o que passa pela VPN"
description: "O computador inteiro ou só o navegador; todos os sites ou apenas alguns."
entrance: open
order: 7
---

# Escolher o que passa pela VPN

[English](whole-computer.md)

No início, a VPN protege o navegador e a maioria dos programas. Alguns ignoram a VPN e acessam a internet como antes. Um botão inclui todos os programas.

**O botão que você precisa: Todo o computador**

## O computador inteiro

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Conectar** e espere aparecer **Você está conectado**.
3. Pressione **Todos os métodos e ajustes** e ative **Todo o computador**. Aparece **Ativado, sem servidor** e não há essa chave? O aplicativo está funcionando sem servidor. Pressione **Conectar por um servidor** e depois ative **Todo o computador**. Para passar por um servidor sempre, escolha **Todos os métodos e ajustes → Escolher quais sites usam a conexão**, marque **Sempre ocultar meu endereço**, pressione **Salvar** e conecte de novo.
4. O sistema pedirá permissão. Digite sua senha no Mac ou Linux, ou pressione **Sim** no Windows. Essa janela é do sistema; o aplicativo não vê sua senha.
5. Espere aparecer **Todos os navegadores e apps** abaixo do botão.

![O botão Todo o computador está ativado; abaixo aparece Todos os navegadores e aplicativos](../assets/screenshots/open/whole-computer.webp)

Enquanto a chave estiver ligada, o aplicativo usa apenas opções que passam por um servidor. Desligue-a para a VPN voltar a proteger só o navegador e a maioria dos programas. Nada é instalado no sistema, então ele pedirá permissão de novo quando você reiniciar o aplicativo.

## Só alguns sites

1. Pressione **Todos os métodos e ajustes** e depois em **Escolher quais sites usam a conexão**.
2. Escolha uma das três opções:
   - **Tudo.**
   - **Só os sites da minha lista.** Os outros abrem direto, sem VPN.
   - **Todos, exceto.** É útil para o banco e outros sites que recusam VPN.
3. Digite os sites, um por linha.
4. Pressione **Salvar**.

Os sites que abrem direto sempre veem seu próprio endereço.

## Se a VPN cair

Para que os sites não vejam seu endereço real se a VPN cair, abra **Todos os métodos e ajustes → Escolher quais sites usam a conexão**, marque **Ficar offline se a conexão cair** e pressione **Salvar**. Os sites no navegador esperam a VPN voltar. Os programas que ignoram a VPN continuam passando direto: para eles, ative também **Todo o computador**. Fechar o aplicativo ou pressionar **Desconectar** encerra essa proteção.

## Se não funcionar

- **Você fechou a janela do sistema.** Ative o botão de novo e aceite.
- **Você usa um computador da empresa ou da escola.** Talvez ele não permita isso. Deixe o botão desativado; o navegador funciona sem essa opção.
- **Outra VPN está ativa.** Desative a outra primeiro.
- **O Linux não mostra a chave.** O ambiente de trabalho precisa do `pkexec`. Instale o pacote `polkit` (em alguns sistemas, `pkexec`) e abra o aplicativo novamente.
- **Um site se recusa a abrir.** Adicione-o à lista **Todos, exceto**.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
