---
layout: guide
lang: pt
title: "Configurar seu próprio servidor"
description: "Alugue um servidor pequeno no exterior, e o aplicativo faz dele a sua saída particular."
entrance: open
order: 8
---

# Configurar seu próprio servidor

[English](own-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Você precisa de uma versão mais nova que a 3.3.3.** O número fica no fim da página do aplicativo. Se a [lista de versões](https://github.com/DavidVoitenko/proxy-workbench/releases) não tiver nada mais novo, estes botões ainda não existem no aplicativo.
<!-- {% endcomment %} -->

Você aluga um servidor pequeno em outro país, e o aplicativo o configura. Ninguém mais o usa.

> **Este é mais difícil que os outros guias.** Você digita dois comandos e paga uma empresa de hospedagem. Nunca abriu um terminal? Peça a alguém que já abriu para sentar ao seu lado.

**O botão que você procura: Configurar o servidor**

## O que fazer

1. Abra o Terminal no Mac ou o PowerShell no Windows. Digite `ssh-keygen -t ed25519` e aperte Enter até ele parar de perguntar. Isso cria um arquivo de chave no lugar de uma senha. Se ele perguntar se deve substituir o arquivo (Overwrite), digite `n`: você já tem um.
2. Digite `cat ~/.ssh/id_ed25519.pub`. Você vê uma linha que começa com `ssh-ed25519`. Copie essa linha.
3. Contrate no exterior o menor servidor que houver, com **Debian** ou **Ubuntu**. Antes, veja o preço por mês e descubra se a empresa aceita o seu cartão. Pague por mês, não por ano. Ao fazer o pedido, cole a linha no campo da chave SSH.
4. No Proxy Workbench, escolha **Internet aberta**, depois **Mais**, no fim da página, e **Seu próprio servidor**.
5. Cole o endereço do novo servidor em **Endereço do servidor**. Em **Arquivo da chave SSH neste computador**, digite `~/.ssh/id_ed25519`.
6. Em **Site de disfarce**, digite um site estrangeiro grande que abra onde você está. Pessoas de fora vão ver esse site no lugar do seu servidor.
7. Clique em **Ver o que vai mudar**. Você vê uma lista de mudanças e a impressão digital do servidor.
8. Compare a impressão digital com a que está no site da hospedagem. É diferente? Pare aqui.
9. Clique em **Configurar o servidor** e espere aparecer **Concluído**.
10. Clique em **Conectar**, no alto.

<!-- screenshot: ../assets/screenshots/open/own-server-review.pt.png | alt: A lista de mudanças no servidor e a impressão digital dele -->

- O arquivo `id_ed25519` dá acesso ao seu servidor. Nunca o envie a ninguém.
- A empresa de hospedagem sabe quem paga pelo servidor.
- Um endereço pode ser bloqueado mais tarde, e ninguém pode prometer o contrário.

## Se não deu certo

- **“Não foi possível trabalhar com o servidor.”** Confira o endereço. Algumas empresas de hospedagem usam outro nome no lugar de `root`, por exemplo `ubuntu`: digite esse nome em **Usuário**.
- **Você só recebeu uma senha.** Abra o console do servidor no site da hospedagem e faça login. Execute este comando com a sua linha do passo 2 no lugar de `LINE`: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **O site da hospedagem não mostra a impressão digital.** No mesmo console, execute `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **“Este site não serve como disfarce.”** Digite outro site grande.
- **Funcionava e parou.** Clique em **Verificar o servidor**. Se o servidor funciona, o endereço dele pode estar bloqueado: peça outro à empresa de hospedagem.
- **Você não precisa mais dele.** Clique em **Remover do servidor**. Depois apague o servidor no site da hospedagem, senão você continua pagando.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
