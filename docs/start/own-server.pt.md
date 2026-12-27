---
layout: guide
lang: pt
title: "Configure seu próprio servidor"
description: "Alugue um servidor pequeno e o aplicativo transforma-o numa VPN só sua."
entrance: expert
order: 31
---

# Configure seu próprio servidor

[English](own-server.md)

Para quem entende do assunto. Você aluga um servidor pequeno em outro país e o aplicativo configura tudo. Só você usa esse servidor, e a velocidade fica toda para você.

> **Este processo é mais difícil que os outros guias.** Você vai digitar dois comandos e pagar a uma empresa de hospedagem, que aluga servidores. Nunca abriu um terminal? Peça ajuda a alguém que possa sentar ao seu lado.

**O botão de que você precisa: Configurar o servidor**

## Primeiro, alugue o servidor

1. Abra o Terminal no Mac ou o PowerShell no Windows. Digite `ssh-keygen -t ed25519` e pressione Enter até o programa parar de perguntar. Isso cria um arquivo que permite acessar o servidor sem senha. Se perguntarem se você quer substituir um arquivo, digite `n`: você já tem um.
2. Digite `cat ~/.ssh/id_ed25519.pub`. Vai aparecer uma linha que começa com `ssh-ed25519`. Copie-a.
3. Peça o menor servidor no exterior com **Debian** ou **Ubuntu**. Confira o preço mensal e pague por mês, não por ano. Cole a linha no campo de chave SSH do pedido.

## Depois, deixe o aplicativo configurar tudo

1. Abra o Proxy Workbench e escolha **Internet** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://proxyworkbench.com/download.pt.html) e [abra-o com segurança](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pressione **Todos os métodos e ajustes**, depois **Para quem entende do assunto** e **Configurar meu próprio servidor**.
3. Cole o endereço do servidor novo em **Endereço do servidor**. Em **Arquivo da chave SSH neste computador**, digite `~/.ssh/id_ed25519`.
4. Em **Site de disfarce**, digite o endereço de um site grande do exterior que abra para você. As outras pessoas vão ver esse site no lugar do seu servidor.
5. Pressione **Ver o que vai mudar**. Compare a impressão digital com a do site de hospedagem. Se forem diferentes, pare.
6. Pressione **Configurar o servidor** e espere aparecer **Concluído**.
7. Pressione **Conectar**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Lista de alterações no servidor e a impressão digital -->

**É bom saber.** A empresa de hospedagem sabe quem paga, e o endereço pode ser bloqueado depois. O arquivo `id_ed25519` dá acesso ao servidor: nunca o envie a ninguém.

## Se não funcionou

- **“Não foi possível trabalhar com o servidor.”** Confira o endereço. Algumas empresas usam outro nome no lugar de `root`, como `ubuntu`: digite-o em **Usuário**.
- **Você recebeu só uma senha.** Abra o console do servidor no site de hospedagem e entre. Execute este comando, substituindo `LINE` pela sua linha: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **O site de hospedagem não mostra uma impressão digital.** No mesmo console, execute `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **“Este site não serve como disfarce.”** Digite o endereço de outro site grande.
- **Funcionou, mas depois parou.** Pressione **Verificar o servidor**. Se ele estiver funcionando, talvez o endereço tenha sido bloqueado. Peça outro à empresa de hospedagem.
- **Você não precisa mais dele.** Pressione **Remover do servidor**. Depois, exclua o servidor no site de hospedagem para não continuar pagando.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
