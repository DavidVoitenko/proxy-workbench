---
layout: guide
lang: pt
title: "Abra sites bloqueados com um botão"
description: "Toque em Conectar. O aplicativo encontra sozinho uma forma que funciona, de graça e sem cadastro."
entrance: open
order: 1
---

# Abra sites bloqueados com um botão

[English](connect.md)

Esta é uma VPN gratuita para computador. Toque em um botão e o aplicativo procura uma forma que funcione. Você não precisa de cadastro nem de ajustes.

**O botão que você precisa: Conectar**

## O que fazer

1. Abra o Proxy Workbench e escolha **Internet aberta** à esquerda. Ainda não tem o aplicativo? [Baixe-o](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e [abra-o com segurança](../download-warnings.md#if-your-system-warns-about-a-download). Você verá um botão redondo grande.
2. Toque em **Conectar**. Na primeira vez, o aplicativo pergunta sobre servidores gratuitos.
3. Toque em **Entendi, conectar**. Prefere não usar esses servidores? Toque em **Só sem servidores de outras pessoas**. Assim, o aplicativo terá menos opções para tentar.
4. Espere. Geralmente leva menos de um minuto. Você verá **Procurando um servidor** e as etapas da busca. Na primeira vez, o aplicativo também baixa uma parte que falta, com cerca de 20 MB.
5. Quando aparecer **Conectado**, abra o site que não abria antes.
6. Terminou? Toque em **Desconectar**.

![O aplicativo está conectado: botão redondo grande, país e velocidade](../assets/screenshots/open/connected.webp)

**É bom saber.** Os servidores gratuitos pertencem a desconhecidos, e o dono pode ver quais sites você acessa. Tudo bem para sites e vídeos, mas é melhor não usá-los para senhas nem para acessar o banco.

## Se não funcionar

- **“Ainda não”.** A internet funciona, mas esta rede bloqueou tudo o que o aplicativo encontrou. Toque em **Tentar de novo**.
- **Não ajudou.** Conecte-se a outra rede Wi-Fi ou ao ponto de acesso de um celular e toque em **Conectar**.
- **Nada ajuda.** Toque em **Pedir para alguém próximo compartilhar**. Alguém que mora onde os sites abrem pode [compartilhar a internet com você](help-relatives.pt.md).
- **A parte que falta não baixa.** Toque no botão de novo. O download continua de onde parou.
- **Um site continua sem abrir.** Toque em **Um site não abre?** e [digite o endereço](site-does-not-open.pt.md).
- **Um programa não passa pela VPN.** Ative [**Todo o computador**](whole-computer.pt.md).
- **O banco não funciona.** Toque em **Desconectar** enquanto usa o banco ou [deixe o banco passar fora da VPN](whole-computer.pt.md#só-alguns-sites).
- **A internet sumiu depois de uma falha.** Abra o aplicativo de novo. [Saiba mais](it-does-not-work.pt.md#a-internet-sumiu-por-completo).

## O que mais você pode fazer

- **Escolher um país.** Toque em **País**. No início, a opção é **A mais rápida**.
- **Não fazer nada quando um servidor parar.** O aplicativo passa para o próximo sozinho.
- **Fechar a janela.** A conexão continua. O menu perto do relógio mostra o estado e permite desconectar.
- **Reiniciar o computador.** Se você estava conectado, o aplicativo se conecta de novo ao iniciar.
- **Indicar sites que precisam abrir.** Toque em **Mais ajustes** e depois em **Escolher quais sites passam pela conexão**. O aplicativo só se conecta por um servidor que abra todos eles, até oito sites.
- **Esconder sempre seu endereço.** Algumas opções abrem o site sem servidor, e então o site vê seu endereço. Marque **Sempre ocultar meu endereço** para o aplicativo ignorá-las.
- **Usar o Tor.** Instale o Tor Browser em [torproject.org](https://www.torproject.org/). Em **Mais ajustes**, abra **Tor** e toque em **Ativar**. Depois, toque em **Conectar**. O Tor é lento. Seu provedor pode perceber que você o usa, mas não vê quais sites acessa.
- **Usar o Cloudflare WARP.** Ele também está em **Mais ajustes**. É gratuito, mas você precisa aceitar os termos da Cloudflare.
