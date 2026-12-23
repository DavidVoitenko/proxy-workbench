---
layout: guide
lang: pt
title: "Não funciona: e agora?"
description: "Encontre a mensagem que o aplicativo mostra e veja onde clicar."
entrance: both
order: 16
---

# Não funciona: e agora?

[English](it-does-not-work.md)

Comece pela linha grande no alto de **Internet aberta**. Ela diz o que está acontecendo. Não há **Internet aberta** à esquerda? Essa seção só existe em versões mais novas que a 3.3.3. O número da sua fica no fim da página do aplicativo.

**O botão que você procura: Verificar todas**

## O que a linha diz

| Você vê | O que fazer |
| --- | --- |
| **Desconectado** | Clique no botão verde grande. |
| **Conectando…** por vários minutos | Clique no botão grande para parar. Depois vá para os passos abaixo. |
| **Conectado. Você já pode abrir sites** | Recarregue a página do site. Continua sem abrir? Vá para o passo 3. |
| **A conexão caiu. Reconectando…** | Espere um minuto. O aplicativo está escolhendo outra chave. |
| **Internet em pausa** | As chaves não respondem, e a caixa **Ficar offline se a conexão cair** está marcada. Clique em **Desconectar** para ter a internet de volta. Ela passa a funcionar sem chave: o seu provedor volta a ver quais sites você abre. |
| **Não foi possível consultar o estado** | Reinicie o aplicativo: encontre o ícone dele perto do relógio (no Mac, no alto da tela), escolha **Sair** (Quit) e abra o aplicativo de novo. |

## O que fazer

1. Clique em **Chaves e ajustes**, depois em **Minhas chaves** e **Verificar todas**. Uma chave que funciona mostra um número, por exemplo **84 ms**.
2. Em todas está escrito **Não funciona**? Peça uma chave nova ou escolha [uma forma sem chave](no-key.pt.md).
3. Clique em **Por que este site não abre?**, digite o endereço e clique em **Descobrir**. Você vê o motivo e um botão que pode ajudar.

<!-- screenshot: ../assets/screenshots/open/keys-checked.pt.png | alt: A lista de chaves depois de uma verificação, com os tempos e a marca Não funciona -->

## A internet sumiu de vez

Tire agora uma foto desta parte: sem internet, você não consegue abri-la.

1. Abra o Proxy Workbench. Se aparecer **Restaurar os ajustes**, clique. Se não, clique em **Desconectar**.
2. O aplicativo não abre? Desative o proxy manualmente.
   - **Windows:** abra **Configurações → Rede e Internet → Proxy**. Em **Configuração manual de proxy**, desative **Usar um servidor proxy**. No Windows 11, clique antes no botão ao lado e, no fim, em **Salvar**.
   - **Mac:** abra **Ajustes do Sistema → Rede**, escolha a sua conexão e depois **Detalhes → Proxies**. Desative **Proxy da Web (HTTP)** e **Proxy da web seguro (HTTPS)** e clique em **OK**.

## Se não deu certo

- **O sistema não deixa você abrir o aplicativo.** Veja [como abrir com segurança](../download-warnings.md#if-your-system-warns-about-a-download) (página em inglês).
- **Há poucos proxies.** Veja [Encontrar proxies gratuitos que funcionam](find-free-proxies.pt.md).
- **Você quer perguntar a outras pessoas.** Ative o **Modo avançado**, abra **Como funciona** e clique em **Relatar um problema**. Descreva o que você fez, clique em **Copiar relatório** e publique nas [discussões do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions). Você precisa de uma conta gratuita no GitHub, e esse site é em inglês. Você pode escrever em inglês ou russo. Todos podem ler, então nunca publique as suas chaves, senhas ou endereços de servidores.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
