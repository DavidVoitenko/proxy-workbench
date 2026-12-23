---
layout: guide
lang: pt
title: "Passar o aplicativo e as chaves sem internet"
description: "Leve o aplicativo e as suas chaves para outro computador em um pendrive."
entrance: open
order: 11
---

# Passar o aplicativo e as chaves sem internet

[English](without-internet.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Você precisa de uma versão mais nova que a 3.3.3.** O número fica no fim da página do aplicativo. Se a [lista de versões](https://github.com/DavidVoitenko/proxy-workbench/releases) não tiver nada mais novo, estes botões ainda não existem no aplicativo.
<!-- {% endcomment %} -->

A outra pessoa não consegue abrir a página de download nem uma mensagem com a chave. Leve as duas coisas em um pendrive. As chaves vão em um arquivo com senha.

> **Alguém trouxe um pendrive para você?** Aceite só de quem você conhece. Um programa do pendrive de um desconhecido pode fazer qualquer coisa no seu computador. Quem traz o pendrive verifica o aplicativo antes: veja o passo 1.

**O botão que você procura: Criar um arquivo**

## No seu computador

1. Na [página de download](https://davidvoitenko.github.io/proxy-workbench/download.pt.html), baixe o aplicativo para o outro computador, Windows ou Mac. [Compare a soma de verificação](../download-warnings.md#step-2-compare-the-checksum) (página em inglês) e copie o arquivo para o pendrive.
2. No Proxy Workbench, escolha **Internet aberta**, depois **O celular e outras pessoas** e **Passar o aplicativo e as chaves sem internet**.
3. Em **Quais chaves passar**, escolha uma chave ou todas as que funcionam.
4. Clique em **Criar um arquivo**. O aplicativo mostra onde está o arquivo, com o nome terminado em `.pwopen`, e uma senha.
5. Copie esse arquivo para o pendrive. Escreva a senha em um papel e guarde-o separado do pendrive.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.pt.png | alt: O arquivo com as chaves foi salvo e o aplicativo mostra a senha dele -->

## No outro computador

1. Copie o aplicativo do pendrive e [abra com segurança](../download-warnings.md#step-3-open-the-file) (página em inglês). Copie também o arquivo `.pwopen`.
2. Vá ao mesmo lugar no aplicativo e clique em **Recebi um arquivo**.
3. Clique no campo **O arquivo que você recebeu (.pwopen)** e escolha o arquivo.
4. Digite a senha. Clique em **Verificar o arquivo** e depois em **Adicionar as chaves e salvar os arquivos**.
5. Clique em **Conectar**.

A primeira conexão ainda baixa cerca de 20 MB do GitHub, então esse computador precisa, uma vez, de uma rede sem bloqueios.

## Se não deu certo

- **Você não encontra o arquivo salvo.** A pasta dele pode estar oculta. Clique em **Copiar** ao lado do caminho. No Mac, aperte Cmd+Shift+G no Finder e cole. No Windows, cole na barra de endereço de uma pasta, apague o nome do arquivo no final e aperte Enter.
- **“O componente de conexão não baixou.”** O GitHub está bloqueado ali. Conecte esse computador a outra rede uma vez, por exemplo na casa de um amigo.
- **A senha não confere.** Compare com o papel, grupo por grupo. Ela nunca tem as letras I, L, O ou U.
- **Os dois aparelhos estão no mesmo cômodo.** **Compartilhar por Wi-Fi** faz a mesma coisa sem pendrive.
- **A outra pessoa tem um celular.** Passe o arquivo de Android para o celular por cabo. Ele [funciona sem chave](phone-android.pt.md). A chave para um iPhone pode ir em [um código na sua tela](phone-iphone.pt.md).

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
