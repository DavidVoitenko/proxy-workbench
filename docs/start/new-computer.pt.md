---
layout: guide
lang: pt
title: "Mude para outro computador"
description: "Seus proxies, servidores, ajustes e resultados ficam numa pasta. Copie-a para continuar de onde parou."
entrance: open
order: 12
---

# Mude para outro computador

[English](new-computer.md)

Seus proxies, servidores, ajustes e resultados ficam numa pasta. Copie-a para continuar de onde parou.

## O que fazer

1. No computador antigo, feche o aplicativo: no Mac, pelo menu ao lado do relógio; no Windows, escolha **Quit Proxy Workbench** no menu Iniciar. Fechar a janela não basta.
2. Abra a pasta indicada na tabela abaixo e suba um nível. Copie a pasta inteira `proxy-workbench` para um pendrive.
3. No computador novo, [baixe o aplicativo](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [prepare-o](../program/download-warnings.md#if-your-system-warns-about-a-download), mas ainda não o abra.
4. Coloque a pasta `proxy-workbench` no local indicado na tabela.
5. Abra o aplicativo. Seus proxies e ajustes estarão lá. Pressione **Conectar**.
6. Apague a cópia do pendrive.

| Sistema | Onde fica a pasta | Como abrir |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\proxy-workbench` | Cole o caminho na barra de endereço de qualquer pasta e pressione Enter |
| Mac | `~/Library/Application Support/proxy-workbench` | No Finder, pressione Cmd+Shift+G e cole o caminho |
| Linux | Ao lado do arquivo AppImage, com o mesmo nome e `.profile` no fim | Copie juntos o arquivo e esta pasta |

**Atenção:** a pasta contém seus links e senhas. Não a envie por e-mail nem deixe o pendrive dando sopa.

## Se não funcionar

- **A pasta não existe.** Você usa a versão portátil do Windows? Os dados ficam na pasta `data`, ao lado do programa: copie essa pasta. Ou escolheu outro local antes? O aplicativo mostra onde em **Como funciona**.
- **O aplicativo está vazio no computador novo.** A pasta está no lugar errado ou dentro de outra pasta com o mesmo nome. Feche o aplicativo, confira a tabela e tente de novo.
- **O aplicativo pede seu login novamente.** Os logins guardados pelo próprio sistema continuam no computador antigo. Digite-os mais uma vez.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
