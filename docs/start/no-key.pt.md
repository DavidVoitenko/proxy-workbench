---
layout: guide
lang: pt
title: "Não tenho chave nem servidor"
description: "Abra um site bloqueado de graça, sem chave, sem servidor e sem cadastro."
entrance: open
order: 3
---

# Não tenho chave nem servidor

[English](no-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Você precisa de uma versão mais nova que a 3.3.3.** O número fica no fim da página do aplicativo. Se a [lista de versões](https://github.com/DavidVoitenko/proxy-workbench/releases) não tiver nada mais novo, estes botões ainda não existem no aplicativo.
<!-- {% endcomment %} -->

O próprio aplicativo tenta abrir o site, sem chave e sem o servidor de ninguém. É de graça. Funciona com alguns bloqueios e com outros não, por isso é preciso tentar.

**O botão que você procura: Procurar uma forma**

## O que fazer

1. Abra o Proxy Workbench e escolha **Internet aberta** à esquerda. Na primeira vez, clique em **Abrir sites bloqueados**. Ainda não tem o aplicativo? [Baixe aqui](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra com segurança](../download-warnings.md#if-your-system-warns-about-a-download) (página em inglês).
2. Clique em **Não tenho chave**. Aparece uma lista de opções.
3. Clique em **Abrir um site sem servidor** e digite o endereço do site.
4. Clique em **Procurar uma forma**. O aplicativo testa várias formas, uma depois da outra. Se uma funcionar, aparece uma mensagem que começa com **Ativado.** Ela tem números: você não precisa deles.
5. Embaixo da mensagem, clique em **Usar no navegador e na maioria dos programas**. Na primeira vez, o aplicativo baixa uma parte dele que está faltando, cerca de 20 MB.
6. Espere aparecer **Conectado. Você já pode abrir sites** e então abra o site.

<!-- screenshot: ../assets/screenshots/open/no-key-found.pt.png | alt: Foi encontrada uma forma de abrir o site, com o botão Usar no navegador e na maioria dos programas -->

Precisa de mais um site? Repita os passos 3 a 5 para ele. Todos os outros sites abrem direto, como antes. Quando terminar, clique em **Desconectar**.

**O que isso não esconde.** Os sites continuam vendo o seu endereço IP, e o seu provedor vê aonde você vai. O endereço IP é o número da sua conexão. Ele mostra o provedor e mais ou menos a cidade, não a sua rua.

*Para os curiosos:* muitos bloqueios reconhecem um site pelo nome. O aplicativo envia o nome em pedaços, e alguns filtros não percebem.

## Se não deu certo

**“Nenhuma forma funcionou para este site”** quer dizer que você precisa do servidor de alguém. Tente estas opções, uma por uma.

- **Tor.** Grátis, privado e lento. Você precisa do Tor Browser, do site [torproject.org](https://www.torproject.org/). Esse site está bloqueado? Envie a palavra `windows` ou `osx` para gettor@torproject.org, e o robô do próprio Tor responde com links. Depois volte, abra **Tor** na mesma lista e clique em **Ativar**. Quando aparecer que o Tor está ativo, clique no botão grande **Conectar**, no alto. O seu provedor pode perceber que você usa o Tor, mas não quais sites você abre.
- **Chave gratuita Cloudflare WARP.** Ela fica em **Mais**, no fim da página. Leia os termos, marque a caixa, clique em **Obter uma chave** e depois em **Conectar**. As redes que bloqueiam VPNs muitas vezes também bloqueiam esta opção.
- **Um amigo ou parente no exterior.** Essa pessoa pode [compartilhar a internet dela com você](help-relatives.pt.md).
- **[Seu próprio servidor](own-server.pt.md).** Custa dinheiro, mas ninguém mais o usa.
- **Servidores públicos.** A última opção, porque são mantidos por desconhecidos. O dono vê quais sites você abre. Nunca digite senhas nem acesse o seu banco por eles.

Se só abrem bancos e serviços do governo, leia [Só abrem alguns sites permitidos](allowed-sites-only.pt.md).

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
