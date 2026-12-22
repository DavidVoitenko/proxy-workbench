---
layout: guide
lang: pt
title: "Abrir sites bloqueados no celular Android"
description: "Instale um aplicativo e toque em um botão. Para começar, você não precisa de computador, chave nem cadastro."
entrance: open
order: 5
---

# Abrir sites bloqueados no celular Android

[English](phone-android.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Você precisa de uma versão do Workbench VPN mais nova que a 3.3.3.** A versão 3.3.3 só funciona com o seu próprio servidor Trojan/TLS e não tem este botão. Se a [lista de versões](https://github.com/DavidVoitenko/proxy-workbench/releases) não tiver nada mais novo, espere a próxima.
<!-- {% endcomment %} -->

O celular tem um aplicativo só para ele, o Workbench VPN. Para começar, você não precisa de computador, chave nem cadastro. Ele foi feito para celulares com Android 10 ou mais recente.

> **O aplicativo é novo.** Ninguém ainda o testou em celulares de verdade, então ele pode não funcionar no seu. Você pode apagá-lo quando quiser.

**O botão que você procura: Ativar (Turn on)**

## O que fazer

1. No celular, abra a [página de download](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e toque no arquivo para Android. O nome dele termina em `.apk`. Pegue o arquivo só ali, nunca em um chat.
2. Abra o arquivo baixado. O Android pergunta se o seu navegador pode instalar aplicativos. Permita e toque em **Instalar**.
3. Retire essa permissão: nas configurações do celular, procure por “apps desconhecidos”, escolha o seu navegador e desative. Assim, nenhum site consegue oferecer um aplicativo a você desse jeito.
4. Abra o **Workbench VPN**, encontre o bloco **Internet aberta** (Open internet) e toque em **Ativar** (Turn on).
5. O Android avisa que o aplicativo vai poder monitorar o seu tráfego. Ele diz isso sobre qualquer VPN. Aceite. O aplicativo mostra **Desvio do bloqueio ativado · sem servidor** (Bypass is on · no server).
6. Abra o site que antes não abria.

<!-- screenshot: ../assets/screenshots/open/android-on.pt.png | alt: O Workbench VPN no celular diz: desvio do bloqueio ativado, sem servidor -->

Esta forma esconde do filtro o nome do site. O seu endereço IP, que é o número da sua conexão, continua o mesmo. Por isso, alguns sites também precisam de uma chave.

## Adicione uma chave, se um site ainda não abrir

1. Copie [a chave](i-have-a-key.pt.md) no celular.
2. Toque em **Adicionar links ou uma assinatura** (Add links or a subscription), depois em **Colar da área de transferência** (Paste from the clipboard) e em **Próximo** (Next). O aplicativo mostra o que encontrou. Ele chama a chave de “nó” (node).
3. Toque em **Adicionar os nós** (Add the nodes) e depois em **Ativar** (Turn on). O aplicativo mostra **Conectado** (Connected).

## Se não deu certo

- **O celular dá um aviso sobre o arquivo.** “Desenvolvedor desconhecido” é comum para um aplicativo de fora da loja. Se o celular falar em vírus ou disser que o aplicativo é nocivo, pare e não desative a proteção.
- **O arquivo não instala.** Nas configurações, em **Sobre o telefone**, veja se está escrito Android 10 ou mais recente. A versão serve? Anote a mensagem e [fale conosco](it-does-not-work.pt.md).
- **Você quer ver o que está bloqueado.** Desative o aplicativo e toque em **Testar o desvio** (Test the bypass). Ele tenta abrir o YouTube, o Discord e o Instagram.
- **Há outra VPN ativada.** O Android só permite uma. Desative a outra.
- **O aplicativo de um banco não quer funcionar.** Toque em **Desativar** (Turn off) enquanto o usa.
- **Só abrem bancos e serviços do governo.** Leia [Só abrem alguns sites permitidos](allowed-sites-only.pt.md).
- **O aplicativo se comporta de um jeito estranho.** [Conte para nós o que aconteceu](it-does-not-work.pt.md), por favor. Isso ajuda a consertar o aplicativo para outras pessoas.
