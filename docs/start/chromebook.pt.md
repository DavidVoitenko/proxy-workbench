---
layout: guide
lang: pt
title: "VPN no Chromebook: proxy ou aplicativo Android"
description: "Conecte um Chromebook pelo proxy de um celular ou computador, ou instale o Workbench VPN via Linux e ADB em um aparelho não gerenciado."
entrance: open
order: 3.6
---

# VPN no Chromebook: proxy ou aplicativo Android

[English](chromebook.md)

Você quer uma VPN no Chromebook, mas o ChromeOS não instala arquivos `.apk` só tocando neles como no celular Android.

## Forma mais simples: proxy de um celular ou computador

Não precisa de Linux nem de opções de desenvolvedor ([configurações de Wi-Fi do ChromeOS](https://support.google.com/chromebook/answer/1047420)):

1. Inicie o compartilhamento em um [celular Android](share-from-phone.pt.md) ou em um [computador](tv-console-router.pt.md) no mesmo Wi-Fi (não use rede de convidados).
2. No Chromebook, clique no horário no canto inferior direito → Configurações → Rede → Wi-Fi → nome da sua rede.
3. Expanda Proxy. Para configuração automática, cole o link `/proxy.pac` completo se a tela de compartilhamento oferecer um, e vá para o passo 5.
4. Para configuração manual, selecione Usar o mesmo proxy para todos os protocolos. Digite o **Endereço** e a **Porta** mostrados no celular Android ou no computador, deixando usuário e senha em branco.
5. Abra um site e toque em **Sim, permitir** no celular Android ou no computador.

Aplicativos que ignoram o proxy podem mostrar seu endereço. Quando terminar, restaure as configurações anteriores de proxy.

## Instalar o aplicativo Android via Linux e ADB

Em um Chromebook pessoal (não gerenciado) que aceita [aplicativos Android](https://support.google.com/chromebook/answer/7021273) e [Linux](https://support.google.com/chromebook/answer/9145439), você pode instalar o Workbench VPN pela [depuração ADB](https://chromeos.dev/en/android-environment/deploying-apps):

Antes de ativar o ADB, faça backup dos arquivos locais. Desativá-lo depois pode exigir restaurar o padrão de fábrica (Powerwash).

1. Abra Configurações → Desenvolvedores → Ambiente de desenvolvimento Linux e escolha Ativar.
2. Em Ambiente de desenvolvimento Linux, abra Desenvolver apps Android e ative Depuração ADB. O Chromebook vai reiniciar.
3. Baixe o `.apk` na [página de download](https://proxyworkbench.com/download.pt.html#android): escolha `x86-64` para Chromebooks Intel/AMD ou `ARM64` para Chromebooks ARM. Salve em Arquivos do Linux.
4. No terminal Linux, instale o pacote `adb`, se precisar. Execute `adb connect arc`, confirme o aviso e execute `adb install filename.apk`.
5. Abra o Workbench VPN pelo menu de aplicativos, toque em **Começar** e **Conectar**.

Chromebooks da escola ou do trabalho costumam bloquear tanto mudanças de proxy quanto o ADB.

## Se não funcionou

- A opção ADB não aparece ou está desativada (cinza). Chromebooks gerenciados pela escola ou pelo trabalho desativam o ADB local; use o proxy, se permitido, ou um [roteador com seu próprio servidor](home-router.pt.md).
- O aplicativo não instala. Confira se o arquivo corresponde ao processador (`x86-64` ou `ARM64`).
- Aviso de privacidade. Não digite senhas nem acesse o banco por servidores gratuitos de desconhecidos ([É seguro?](is-it-safe.pt.md)).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
