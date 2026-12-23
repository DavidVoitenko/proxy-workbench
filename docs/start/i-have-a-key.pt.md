---
layout: guide
lang: pt
title: "Tenho uma chave: conectar"
description: "Cole a chave que você recebeu, clique em um botão e abra sites bloqueados."
entrance: open
order: 2
---

# Tenho uma chave: conectar

[English](i-have-a-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Você precisa de uma versão mais nova que a 3.3.3.** O número fica no fim da página do aplicativo. Se a [lista de versões](https://github.com/DavidVoitenko/proxy-workbench/releases) não tiver nada mais novo, estes botões ainda não existem no aplicativo.
<!-- {% endcomment %} -->

Uma chave é uma linha de texto que permite ao seu computador usar um servidor em outro país. Os sites bloqueados passam a abrir por esse servidor. A chave vem de um serviço de VPN, de um amigo ou do [seu próprio servidor](own-server.pt.md).

**O botão que você procura: Conectar**

## O que fazer

1. Abra o Proxy Workbench e escolha **Internet aberta** à esquerda. Na primeira vez, clique em **Abrir sites bloqueados**. Ainda não tem o aplicativo? [Baixe aqui](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra com segurança](../download-warnings.md#if-your-system-warns-about-a-download) (página em inglês).
2. Copie a chave inteira, da primeira à última letra. Ela começa com `vless://`, `ss://`, `trojan://` ou algo parecido.
3. Cole a chave no campo grande e clique em **Adicionar uma chave**. Aparece um botão verde grande. Um proxy também serve, do jeito que o vendedor escreveu: `endereço:porta:login:senha`, uma tabela ou linhas como “Login: …”.
4. Clique nesse botão. Nele está escrito **Conectar**. Na primeira vez, está escrito **Baixar e conectar**: o aplicativo baixa uma parte dele que está faltando, cerca de 20 MB. Isso é normal.
5. Espere aparecer **Conectado. Você já pode abrir sites**.
6. Abra o site que antes não abria.

<!-- screenshot: ../assets/screenshots/open/key-connected.pt.png | alt: O aplicativo diz: Conectado. Você já pode abrir sites -->

**Terminou? Sempre clique em Desconectar.** Enquanto você está conectado, o aplicativo muda os ajustes de rede do computador. Se a internet sumir depois de uma falha ou de uma queda de energia, abra o aplicativo: ele restaura os ajustes. Se aparecer **Restaurar os ajustes**, clique. Tire uma foto deste parágrafo: sem internet, você não consegue abri-lo. Fechou o aplicativo sem desconectar? Na próxima vez que abrir, ele se conecta sozinho.

> O dono do servidor pode ver quais sites você abre. Use só chaves de pessoas e serviços em que você confia.
>
> Este projeto não vende nem envia chaves. Para dar uma chave a você, ninguém precisa de um código de SMS nem da senha do seu banco. Quem pede isso é golpista.

## Se não deu certo

- **Você recebeu um link que começa com `https://`.** Se ele veio como chave, é uma assinatura: cole do mesmo jeito, ela traz várias chaves de uma vez. O endereço de um site comum não serve aqui.
- **“Isto não parece uma chave.”** Falta uma parte da linha. Copie de novo.
- **“Nenhuma chave respondeu.”** O servidor está desligado ou bloqueado. Peça outra chave ou [descubra o que a rede bloqueia](site-does-not-open.pt.md).
- **“O componente de conexão não baixou.”** Ele vem do GitHub, que a sua rede pode bloquear. Tente outra rede, por exemplo a internet móvel do celular.
- **O Mac pede a sua senha.** Alguns Macs fazem isso antes de mudar os ajustes de rede. A janela é do próprio sistema, e o aplicativo não vê a senha.
- **Um banco ou serviço do governo não abre.** Clique em **Desconectar** enquanto usa esse site. Para evitar isso da próxima vez, abra **Chaves e ajustes** e depois **Quais sites passam pela conexão**. Escolha **Todos, exceto**, digite o site e clique em **Salvar**.
- **Um programa continua sem abrir nada.** A palavra “Conectado” vale para os navegadores e a maioria dos programas. Alguns ignoram os ajustes do computador e acessam a internet sem passar pela chave, como antes. Abra **Detalhes** e coloque o **Endereço local** que está ali nas configurações de proxy desse programa.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
