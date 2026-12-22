---
layout: guide
lang: pt
title: "Conectar um iPhone: três maneiras"
description: "Com seu servidor, com servidores gratuitos pelo computador ou sem aplicativo usando o mesmo Wi-Fi."
entrance: open
order: 3
---

# Conectar um iPhone: três maneiras

[English](phone-iphone.md)

Não temos um aplicativo próprio para iPhone. O computador prepara tudo, e o iPhone lê um código. O computador e o celular precisam estar na mesma rede Wi-Fi.

**Primeiro, no computador:** abra o Proxy Workbench, escolha **Internet aberta**, toque em **Conectar um celular** e depois em **iPhone**. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../download-warnings.md#if-your-system-warns-about-a-download).

| | O que você precisa | Funciona fora de casa |
| --- | --- | --- |
| [1. Com meu servidor](#1-com-meu-servidor) | Um link de um serviço de VPN, de alguém conhecido ou do seu servidor | Sim |
| [2. Sem meu próprio servidor](#2-sem-meu-próprio-servidor) | Nada | Sim, enquanto os servidores da lista funcionarem |
| [3. Sem aplicativos, usando este Wi-Fi](#3-sem-aplicativos-usando-este-wi-fi) | Um computador ligado | Não |

## 1. Com meu servidor

1. No computador, [adicione o link](i-have-a-key.pt.md) e escolha **Com meu servidor**. Um código aparecerá.
2. Aponte a câmera do iPhone para o código e abra a página.
3. Digite o número que aparece no computador e toque em **Receber**.
4. Toque em **Instalar** e baixe o aplicativo na App Store.
5. Volte à página e toque em **Adicionar a** junto ao nome do aplicativo.
6. Ative a conexão nesse aplicativo. O iPhone pergunta sobre a configuração de VPN. Toque em **Permitir**.
7. Abra o site que não abria antes.

<img src="../assets/screenshots/open/phone-qr.webp" alt="O computador mostra um código para o iPhone e um número para digitar" width="440">

Depois disso, o celular funciona sem o computador. O código dá acesso ao seu servidor, então não o mostre a desconhecidos.

## 2. Sem meu próprio servidor

1. No computador, escolha **Sem meu próprio servidor**.
2. Toque em **Encontrar servidores e mostrar o código**. O computador procura servidores gratuitos e verifica se funcionam.
3. No iPhone, siga as etapas 2 a 7 da primeira opção.

A lista no celular se atualiza sozinha enquanto o computador está ligado e os dois aparelhos usam a mesma rede Wi-Fi. Fora de casa, o celular mantém a última lista; os servidores gratuitos podem parar de funcionar rapidamente.

Esses servidores são mantidos por desconhecidos, que podem ver quais sites você acessa. Não digite senhas nem acesse o banco por eles.

## 3. Sem aplicativos, usando este Wi-Fi

1. No computador, toque em **Conectar** e espere aparecer **Conectado**.
2. Escolha **Sem aplicativos, usando este Wi-Fi**. Um código aparecerá.
3. Leia o código com o iPhone e toque em **Copiar endereço** na página.
4. No iPhone, abra **Ajustes → Wi-Fi** e toque no “i” ao lado da sua rede.
5. No fim da página, abra **Configurar Proxy**, escolha **Automático**, cole o endereço no campo **URL** e toque em **Salvar**.
6. Volte à página e toque em **Verificar**.

Isso funciona no Safari e na maioria dos aplicativos. Chamadas, jogos, e-mail e alguns mensageiros não passam pelo computador. A mesma página tem um botão próprio para o Telegram. O código vale para um celular e deixa de funcionar depois de duas horas.

**Quando terminar,** escolha **Desativado** no mesmo lugar. Caso contrário, quando o computador estiver desligado, os sites vão abrir muito devagar ou nem vão abrir.

## Se não funcionar

- **A página não abre no celular.** Confira se ele está na mesma rede Wi-Fi. Uma rede de convidados muitas vezes impede que os aparelhos se comuniquem.
- **O aplicativo não está na App Store da sua região.** No computador, toque em **Escolher outro aplicativo**.
- **O aplicativo pede dinheiro logo no início.** Confira se o nome do desenvolvedor é o mesmo que aparece na página: há cópias falsas. Alguns aplicativos legítimos também são pagos; nesse caso, escolha outro.
- **O celular está conectado, mas os sites não abrem.** Mostre o código de novo e envie uma lista atualizada, ou use a terceira opção.
- **Seu servidor não serve.** O computador explica o motivo. Escolha outro aplicativo ou servidor.
- **Você não tem computador.** Instale um destes aplicativos e cole o link do seu serviço de VPN: Happ, Streisand, Karing, Hiddify ou Shadowrocket.

Esses aplicativos são feitos por outras pessoas, e o projeto não é responsável por eles. Testamos as três opções sem um iPhone de verdade.
